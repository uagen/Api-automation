"""api.utils.data YAML 数据驱动加载与靶场用例文件校验单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from api.utils.data import load_yaml_cases

DEMO_YAML = (
    Path(__file__).resolve().parents[2]
    / "test_cases"
    / "api"
    / "data"
    / "schemathesis_demo_cases.yaml"
)


def test_load_yaml_cases_supports_list_and_mapping(tmp_path: Path):
    list_file = tmp_path / "list.yaml"
    list_file.write_text("- id: c1\n  path: /a\n- id: c2\n  path: /b\n", encoding="utf-8")
    assert [c["id"] for c in load_yaml_cases(list_file)] == ["c1", "c2"]

    map_file = tmp_path / "map.yaml"
    map_file.write_text("cases:\n  - id: m1\n    path: /x\n", encoding="utf-8")
    assert [c["id"] for c in load_yaml_cases(map_file)] == ["m1"]


def test_load_yaml_cases_rejects_missing_and_invalid(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_yaml_cases(tmp_path / "nope.yaml")

    empty_file = tmp_path / "empty.yaml"
    empty_file.write_text("cases: []\n", encoding="utf-8")
    with pytest.raises(ValueError, match="格式无效"):
        load_yaml_cases(empty_file)

    bad_item = tmp_path / "bad_item.yaml"
    bad_item.write_text("- not_a_dict\n", encoding="utf-8")
    with pytest.raises(ValueError, match="必须是对象"):
        load_yaml_cases(bad_item)


def test_schemathesis_demo_yaml_is_valid_and_read_only():
    cases = load_yaml_cases(DEMO_YAML)
    assert len(cases) == 8
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["method"].upper() == "GET"
        assert case["path"].startswith("/")
        assert isinstance(case["expected"]["status"], int)
