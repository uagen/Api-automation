"""ai_testgen.cli 与 test_stateful 单元测试。"""

from __future__ import annotations

import importlib
import json
from argparse import Namespace
from pathlib import Path

import yaml

from ai_testgen import cli, state as state_mod
from api import schemathesis_loader, settings as settings_mod


def _setup_workspace(monkeypatch, tmp_path: Path):
    work_root = tmp_path / "work" / "api-testgen"
    published_root = tmp_path / "test_cases" / "api" / "generated"
    monkeypatch.setattr(state_mod, "WORK_ROOT", work_root)
    monkeypatch.setattr(state_mod, "LATEST_FILE", work_root / "latest.txt")
    monkeypatch.setattr(state_mod, "PUBLISHED_ROOT", published_root)
    monkeypatch.setattr(cli, "PUBLISHED_ROOT", published_root)
    return work_root, published_root


def _create_approved_spec_run(project: str, run_id: str, ops: list[dict]) -> Path:
    st = state_mod.create_run(project, run_id, run_id, "openapi.yaml", "prd.md")
    directory = state_mod.run_dir(project, run_id)
    catalog_path = directory / state_mod.PATHS["catalog"]
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_text(json.dumps({"operations": ops}), encoding="utf-8")
    state_mod.set_waiting_review(st, "spec")
    state_mod.save_state(st)
    state_mod.approve(project, run_id, "spec", "ok")
    return directory


def test_cmd_points_with_file_syncs_only_on_success(monkeypatch, tmp_path: Path):
    _setup_workspace(monkeypatch, tmp_path)
    ops = [
        {
            "operation_id": "get_health",
            "method": "GET",
            "path": "/health",
            "destructive": False,
            "parameters": [],
            "request_body": None,
            "responses": {"200": {"description": "ok", "content": {}}},
        }
    ]
    run_dir = _create_approved_spec_run("demo", "run-1", ops)
    canonical = run_dir / state_mod.PATHS["points"]

    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text(
        yaml.safe_dump(
            {
                "run_id": "run-1",
                "test_points": [
                    {
                        "requirement_id": "REQ-1",
                        "operation_id": "unknown_op",
                        "scenario": "bad",
                        "type": "positive",
                        "priority": "P1",
                        "request": {},
                        "expected": {"status": 200},
                        "destructive": False,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    rc_bad = cli.cmd_points(Namespace(project="demo", run_id="run-1", file=str(bad_file)))
    assert rc_bad == 1
    assert not canonical.exists()

    good_file = tmp_path / "good.yaml"
    good_file.write_text(
        yaml.safe_dump(
            {
                "run_id": "run-1",
                "test_points": [
                    {
                        "requirement_id": "REQ-1",
                        "operation_id": "get_health",
                        "scenario": "health ok",
                        "type": "positive",
                        "priority": "P1",
                        "request": {},
                        "expected": {"status": 200},
                        "destructive": False,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    rc_ok = cli.cmd_points(Namespace(project="demo", run_id="run-1", file=str(good_file)))
    assert rc_ok == 0
    assert canonical.exists()
    assert "get_health" in canonical.read_text(encoding="utf-8")


def _prepare_publishable_run(project: str, run_id: str, files: dict[str, str]) -> Path:
    directory = _create_approved_spec_run(project, run_id, [])
    st = state_mod.load_state(project, run_id)
    st["approved"]["points"] = {"at": state_mod.now_iso(), "note": "ok"}
    st["approved"]["cases"] = {"at": state_mod.now_iso(), "note": "ok"}
    st["validation_passed"] = True
    st["current_stage"] = "publish"
    st["status"] = "ready_to_publish"
    state_mod.save_state(st)

    gen_dir = directory / state_mod.PATHS["generated_dir"]
    gen_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (gen_dir / name).write_text(content, encoding="utf-8")
    st["validation_digest"] = state_mod.compute_generated_digest(gen_dir)
    state_mod.save_state(st)
    return directory


def test_cmd_publish_preserves_other_runs_and_cleans_own_stale_files(monkeypatch, tmp_path: Path):
    _, published_root = _setup_workspace(monkeypatch, tmp_path)
    _prepare_publishable_run("demo", "run-a", {"test_a.py": "# a\n"})
    _prepare_publishable_run("demo", "run-b", {"test_b.py": "# b\n"})

    assert cli.cmd_publish(Namespace(project="demo", run_id="run-a", clean=False)) == 0
    assert cli.cmd_publish(Namespace(project="demo", run_id="run-b", clean=False)) == 0

    target = published_root / "demo"
    assert (target / "test_a.py").exists()
    assert (target / "test_b.py").exists()

    # republish run-a with renamed file: removes test_a.py, keeps test_b.py
    gen_a = state_mod.run_dir("demo", "run-a") / state_mod.PATHS["generated_dir"]
    (gen_a / "test_a.py").unlink()
    (gen_a / "test_a_v2.py").write_text("# a v2\n", encoding="utf-8")
    st_a = state_mod.load_state("demo", "run-a")
    st_a["current_stage"] = "publish"
    st_a["status"] = "ready_to_publish"
    st_a["validation_digest"] = state_mod.compute_generated_digest(gen_a)
    state_mod.save_state(st_a)

    assert cli.cmd_publish(Namespace(project="demo", run_id="run-a", clean=False)) == 0
    assert not (target / "test_a.py").exists()
    assert (target / "test_a_v2.py").exists()
    assert (target / "test_b.py").exists()

    # explicit --clean wipes everything from earlier runs
    assert cli.cmd_publish(Namespace(project="demo", run_id="run-a", clean=True)) == 0
    assert (target / "test_a_v2.py").exists()
    assert not (target / "test_b.py").exists()


def test_approve_and_publish_reject_tampered_generated_files(monkeypatch, tmp_path: Path):
    import pytest

    _setup_workspace(monkeypatch, tmp_path)
    directory = _create_approved_spec_run("demo", "run-tamper", [])
    st = state_mod.load_state("demo", "run-tamper")
    st["approved"]["points"] = {"at": state_mod.now_iso(), "note": "ok"}
    st["current_stage"] = "cases"
    st["status"] = "waiting_review"
    st["validation_passed"] = True

    gen_dir = directory / state_mod.PATHS["generated_dir"]
    gen_dir.mkdir(parents=True, exist_ok=True)
    case_file = gen_dir / "test_demo.py"
    case_file.write_text("# original\n", encoding="utf-8")
    st["validation_digest"] = state_mod.compute_generated_digest(gen_dir)
    state_mod.save_state(st)

    # 校验后篡改文件，approve 必须拒绝
    case_file.write_text("# tampered\n", encoding="utf-8")
    with pytest.raises(state_mod.GateError, match="发生变更"):
        state_mod.approve("demo", "run-tamper", "cases", "ok")

    # 即使强行处于 publish 阶段，publish 也必须拒绝篡改后的文件
    st = state_mod.load_state("demo", "run-tamper")
    st["approved"]["cases"] = {"at": state_mod.now_iso(), "note": "ok"}
    st["current_stage"] = "publish"
    st["status"] = "ready_to_publish"
    state_mod.save_state(st)
    with pytest.raises(state_mod.TestgenError, match="发生变更"):
        cli.cmd_publish(Namespace(project="demo", run_id="run-tamper", clean=False))


def test_approve_gate_lists_explicit_review_files(monkeypatch, tmp_path: Path, capsys):
    import pytest

    _setup_workspace(monkeypatch, tmp_path)
    st = state_mod.create_run("demo", "run-files", "demo", "openapi.yaml", "prd.md")
    directory = state_mod.run_dir("demo", "run-files")
    catalog = directory / state_mod.PATHS["catalog"]
    summary = directory / state_mod.PATHS["summary"]
    catalog.parent.mkdir(parents=True, exist_ok=True)
    catalog.write_text('{"operations": []}', encoding="utf-8")
    summary.write_text("# summary\n", encoding="utf-8")
    state_mod.set_waiting_review(st, "spec")
    state_mod.save_state(st)

    manifest = (directory / "manifest.md").read_text(encoding="utf-8")
    assert "## 待人工确认文件" in manifest
    assert "spec/01-operations.json" in manifest
    assert "spec/01-operations-summary.md" in manifest

    with pytest.raises(state_mod.GateError) as exc_info:
        state_mod.require_approved(st, "spec")
    assert "01-operations.json" in str(exc_info.value)
    assert "01-operations-summary.md" in str(exc_info.value)

    capsys.readouterr()
    assert cli.cmd_status(Namespace(project="demo", run_id="run-files", json=True)) == 0
    status_payload = json.loads(capsys.readouterr().out)
    assert any("01-operations.json" in p for p in status_payload["review_files"])
    assert any("01-operations-summary.md" in p for p in status_payload["review_files"])

    assert cli.cmd_approve(Namespace(project="demo", run_id="run-files", stage="spec", note="ok")) == 0
    approve_out = capsys.readouterr().out
    assert "已确认文件:" in approve_out
    assert "01-operations.json" in approve_out
    assert "01-operations-summary.md" in approve_out
    approved_state = state_mod.load_state("demo", "run-files")
    assert approved_state["approved"]["spec"]["files"] == [
        "spec/01-operations.json",
        "spec/01-operations-summary.md",
    ]

    # cases 阶段应展开生成目录下的 *.py 与 traceability.md，加上 04-validation.md
    gen_dir = directory / state_mod.PATHS["generated_dir"]
    gen_dir.mkdir(parents=True, exist_ok=True)
    (gen_dir / "test_alpha.py").write_text("# alpha\n", encoding="utf-8")
    (gen_dir / "traceability.md").write_text("# trace\n", encoding="utf-8")
    val_report = directory / state_mod.PATHS["validation"]
    val_report.parent.mkdir(parents=True, exist_ok=True)
    val_report.write_text("# val\n", encoding="utf-8")

    case_files = [p.name for p in state_mod.review_files_for_stage(directory, "cases")]
    assert case_files == ["test_alpha.py", "traceability.md", "04-validation.md"]


def test_stateful_module_skips_schema_load_when_disabled(monkeypatch):
    calls = []

    def fake_load_schema(settings):
        calls.append(settings)
        return None, "should not be called"

    monkeypatch.setenv("API_ENABLE_STATEFUL", "false")
    monkeypatch.setenv("API_OPENAPI_URL", "https://api-dev.example.com/openapi.json")
    monkeypatch.setenv("API_BASE_URL", "https://api-dev.example.com")
    settings_mod.get_settings.cache_clear()
    monkeypatch.setattr(schemathesis_loader, "load_schema", fake_load_schema)

    from test_cases.api import test_stateful

    importlib.reload(test_stateful)
    assert calls == []
