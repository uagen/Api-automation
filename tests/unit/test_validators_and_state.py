"""ai_testgen.validators 与 ai_testgen.state 单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_testgen import state as state_mod, validators


def test_check_generated_ast_flags_missing_markers_destructive_and_status_assert(tmp_path: Path):
    test_file = tmp_path / "test_bad.py"
    test_file.write_text(
        '''
import pytest

def test_missing_everything(api_client):
    """assert fake docstring line"""
    # assert fake comment line
    resp = api_client.post("/orders", json={})
    assert True
''',
        encoding="utf-8",
    )

    errors, warnings = validators.check_generated_ast(tmp_path)
    joined_errors = "\n".join(errors)
    joined_warnings = "\n".join(warnings)
    assert "@pytest.mark.api" in joined_errors
    assert "@pytest.mark.generated" in joined_errors
    assert "@pytest.mark.requirement" in joined_errors
    assert "@pytest.mark.destructive" in joined_errors
    assert "status_code" in joined_errors
    assert "常量断言" in joined_warnings


def test_check_generated_ast_accepts_valid_write_test(tmp_path: Path):
    test_file = tmp_path / "test_good.py"
    test_file.write_text(
        """
import pytest

@pytest.mark.api
@pytest.mark.generated
@pytest.mark.destructive
@pytest.mark.requirement("REQ-1")
def test_create_order(api_client):
    response = api_client.request("POST", "/orders", json={"symbol": "BTCUSDT"}, raise_for_status=False)
    assert response.status_code == 201
    assert response.json()["status"] == "NEW"
""",
        encoding="utf-8",
    )

    errors, warnings = validators.check_generated_ast(tmp_path)
    assert errors == []
    assert warnings == []


def test_scan_secrets_catches_common_formats_and_extra_files(tmp_path: Path):
    gen_dir = tmp_path / "cases" / "03-generated"
    gen_dir.mkdir(parents=True)
    # 动态拼接避免触发外部密钥扫描
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "abc123def456"
    fake_aws = "AKIA" + "IOSFODNN7EXAMPLE"
    fake_gh = "ghp_" + "a" * 24
    fake_pem = "-----BEGIN " + "PRIVATE KEY-----"
    (gen_dir / "test_secret.py").write_text(
        f'x = "{fake_jwt}"\ny = "{fake_aws}"\nz = "{fake_gh}"\np = "{fake_pem}"\nu = "https://user:pass@example.com"\n',
        encoding="utf-8",
    )
    points_file = tmp_path / "points" / "02-test-points.yaml"
    points_file.parent.mkdir(parents=True)
    points_file.write_text(f"token: '{fake_jwt}'\n", encoding="utf-8")

    findings = validators.scan_secrets(gen_dir, extra_files=[points_file])
    messages = "\n".join(msg for sev, msg in findings if sev == "error")
    assert "JWT" in messages
    assert "AWS" in messages
    assert "GitHub" in messages
    assert "私钥" in messages
    assert "明文账号密码" in messages
    assert "02-test-points.yaml" in messages


def test_validate_generated_skips_collect_when_secret_scan_fails(monkeypatch, tmp_path: Path):
    gen_dir = tmp_path / state_mod.PATHS["generated_dir"]
    gen_dir.mkdir(parents=True)
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "abc123def456"
    (gen_dir / "test_bad.py").write_text(
        f'import pytest\nTOKEN = "{fake_jwt}"\n',
        encoding="utf-8",
    )

    collected = []
    monkeypatch.setattr(validators, "collect_check", lambda d: collected.append(d) or (True, "ok"))

    result = validators.validate_generated(tmp_path, {"test_points": []}, {"operations": []})
    assert result["passed"] is False
    assert collected == []


def test_resolve_run_raises_on_duplicate_run_id_across_projects(monkeypatch, tmp_path: Path):
    work_root = tmp_path / "work" / "api-testgen"
    monkeypatch.setattr(state_mod, "WORK_ROOT", work_root)
    monkeypatch.setattr(state_mod, "LATEST_FILE", work_root / "latest.txt")

    state_mod.create_run("proj-a", "v1", "A", "spec.yaml", "prd.md")
    state_mod.create_run("proj-b", "v1", "B", "spec.yaml", "prd.md")

    with pytest.raises(state_mod.TestgenError, match="多个项目包含 run-id v1"):
        state_mod.resolve_run(project=None, run_id="v1")


@pytest.mark.parametrize("bad_project", ["CON", "nul", "COM1.txt", "proj.", "proj "])
def test_validate_project_rejects_windows_reserved_and_trailing_chars(bad_project):
    with pytest.raises(state_mod.TestgenError):
        state_mod.validate_project(bad_project)
