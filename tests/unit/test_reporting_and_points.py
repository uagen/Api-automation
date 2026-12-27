"""api.utils.reporting、test_health 解耦与 ai_testgen.test_points 单元测试。"""

from __future__ import annotations

import inspect

import httpx

from ai_testgen.test_points import validate_points
from api.utils import reporting
from test_cases.api import test_health


def test_redact_headers_masks_sensitive_keys():
    raw = {
        "Content-Type": "application/json",
        "Set-Cookie": "sid=secret123; HttpOnly",
        "Authorization": "Bearer abcdef",
        "X-Auth-Token": "tok-123",
        "X-Request-Id": "req-1",
    }
    sanitized = reporting.redact_headers(raw)
    assert sanitized["Content-Type"] == "application/json"
    assert sanitized["X-Request-Id"] == "req-1"
    assert sanitized["Set-Cookie"] == "***REDACTED***"
    assert sanitized["Authorization"] == "***REDACTED***"
    assert sanitized["X-Auth-Token"] == "***REDACTED***"


def test_attach_response_truncates_large_body_and_redacts_headers(monkeypatch):
    attached = []

    def fake_attach(body, name, attachment_type):
        attached.append((name, body, attachment_type))

    monkeypatch.setattr(reporting.allure, "attach", fake_attach)
    resp = httpx.Response(
        200,
        headers={
            "content-type": "application/json",
            "set-cookie": "session=secret",
        },
        text='{"data":"' + ("x" * 200) + '"}',
    )

    reporting.attach_response(resp, "big", max_body_chars=50)
    names = [item[0] for item in attached]
    assert names == ["big status", "big headers", "big body"]
    assert "***REDACTED***" in attached[1][1]
    assert "session=secret" not in attached[1][1]
    assert "已截断" in attached[2][1]
    assert attached[2][2] == reporting.allure.attachment_type.TEXT


def test_health_smoke_uses_unauth_client():
    params = list(inspect.signature(test_health.test_health).parameters.keys())
    assert "unauth_api_client" in params
    assert "api_client" not in params


def test_validate_points_allows_auth_permission_state_4xx_and_checks_empty_body():
    catalog = {
        "operations": [
            {
                "operation_id": "create_order",
                "method": "POST",
                "path": "/orders",
                "destructive": True,
                "parameters": [
                    {"name": "region", "in": "query", "required": True, "schema": {"type": "string"}}
                ],
                "request_body": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["symbol"],
                                "properties": {"symbol": {"type": "string"}},
                            }
                        }
                    },
                },
                "responses": {
                    "201": {"description": "created", "content": {}},
                    "401": {"description": "unauthorized", "content": {}},
                    "403": {"description": "forbidden", "content": {}},
                    "409": {"description": "conflict", "content": {}},
                },
            }
        ]
    }

    # auth / permission / state 预期 4xx 时允许缺必填字段（降级为 warning）
    points_4xx = {
        "test_points": [
            {
                "requirement_id": f"REQ-{t}",
                "operation_id": "create_order",
                "scenario": f"{t} 4xx",
                "type": t,
                "priority": "P1",
                "request": {},
                "expected": {"status": status, "assertions": ["返回错误"]},
                "destructive": True,
            }
            for t, status in (("auth", 401), ("permission", 403), ("state", 409))
        ]
    }
    errors, warnings = validate_points(points_4xx, catalog)
    assert errors == []
    assert any("region" in w for w in warnings)

    # 正向用例传入空 body: {} 必须报错（缺少必填字段 symbol）
    points_empty_pos = {
        "test_points": [
            {
                "requirement_id": "REQ-POS",
                "operation_id": "create_order",
                "scenario": "empty positive body",
                "type": "positive",
                "priority": "P1",
                "request": {"query": {"region": "us"}, "body": {}},
                "expected": {"status": 201, "assertions": ["创建成功"]},
                "destructive": True,
            }
        ]
    }
    pos_errors, _ = validate_points(points_empty_pos, catalog)
    assert any("symbol" in e for e in pos_errors)
