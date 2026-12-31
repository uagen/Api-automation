"""基于 YAML 的数据驱动接口测试示例（针对 example.schemathesis.io 靶场）。

运行方式（PowerShell）：
    $env:API_BASE_URL = "https://example.schemathesis.io"
    .\\.venv\\Scripts\\python.exe -m pytest test_cases\\api\\test_ddt_schemathesis_demo.py -v
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from api.utils.data import load_yaml_cases
from api.utils.reporting import attach_response

DATA_FILE = Path(__file__).parent / "data" / "schemathesis_demo_cases.yaml"
RAW_CASES = load_yaml_cases(DATA_FILE)

_TYPE_MAP: dict[str, type] = {
    "str": str,
    "int": int,
    "bool": bool,
    "list": list,
    "dict": dict,
}

_PARAMS = [
    pytest.param(
        case,
        id=case["id"],
        marks=(
            pytest.mark.xfail(strict=False, reason=case["xfail"])
            if case.get("xfail")
            else ()
        ),
    )
    for case in RAW_CASES
]


def _assert_type(field: str, value: Any, type_name: str) -> None:
    expected_type = _TYPE_MAP[type_name]
    if type_name == "int":
        assert isinstance(value, int) and not isinstance(value, bool), (
            f"字段 {field!r} 期望 int，实际 {type(value).__name__}: {value!r}"
        )
    else:
        assert isinstance(value, expected_type), (
            f"字段 {field!r} 期望 {type_name}，实际 {type(value).__name__}: {value!r}"
        )


@pytest.mark.api
@pytest.mark.example
@pytest.mark.parametrize("case", _PARAMS)
def test_schemathesis_demo_yaml(case: dict[str, Any], api_settings, api_client, unauth_api_client):
    if not api_settings.base_url:
        pytest.skip("未配置 API_BASE_URL，跳过 YAML 数据驱动靶场示例")
    if "example.schemathesis.io" not in api_settings.base_url:
        pytest.skip("当前 API_BASE_URL 不是 example.schemathesis.io，跳过靶场示例")

    client = unauth_api_client if case.get("unauth") else api_client
    response = client.request(
        case["method"],
        case["path"].lstrip("/"),
        params=case.get("params") or None,
        raise_for_status=False,
    )
    attach_response(response, case["id"])

    expected = case["expected"]
    assert response.status_code not in (expected.get("forbidden_status") or []), (
        f"[{case['id']}] 返回了禁止的状态码 {response.status_code}: {response.text[:300]}"
    )
    assert response.status_code == expected["status"], (
        f"[{case['id']}] 期望状态码 {expected['status']}，实际 {response.status_code}: {response.text[:300]}"
    )

    if expected.get("content_type_contains"):
        content_type = response.headers.get("content-type", "")
        assert expected["content_type_contains"] in content_type.lower(), (
            f"[{case['id']}] 期望 Content-Type 包含 {expected['content_type_contains']!r}，实际 {content_type!r}"
        )

    need_json = any(
        expected.get(key)
        for key in ("required_keys", "forbidden_keys", "json_types", "is_dict")
    )
    if need_json:
        payload = response.json()
        if expected.get("is_dict"):
            assert isinstance(payload, dict), f"[{case['id']}] 期望 JSON 对象，实际 {type(payload).__name__}"
        for key in expected.get("required_keys") or []:
            assert isinstance(payload, dict) and key in payload, (
                f"[{case['id']}] 缺少必填字段 {key!r}: {payload!r}"
            )
        for key in expected.get("forbidden_keys") or []:
            assert isinstance(payload, dict) and key not in payload, (
                f"[{case['id']}] 不应包含字段 {key!r}: {payload!r}"
            )
        for key, type_name in (expected.get("json_types") or {}).items():
            assert isinstance(payload, dict) and key in payload, (
                f"[{case['id']}] 缺少字段 {key!r}: {payload!r}"
            )
            _assert_type(key, payload[key], type_name)
