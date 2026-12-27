"""ai_testgen.render 单元测试。"""

from __future__ import annotations

import ast
import datetime
from decimal import Decimal
from pathlib import Path

from ai_testgen.render import _build_request_block, _safe_docstring, render_cases
from ai_testgen.state import PATHS


def _catalog(operations: list[dict]) -> dict:
    return {"operations": operations}


def test_safe_docstring_handles_trailing_quotes_and_backslashes():
    samples = [
        '创建"市价单"',
        '结尾引号""',
        '三引号"""结尾',
        '带反斜杠\\"',
        "正常说明",
        '中间包含"""三引号"""文本',
        "末尾反斜杠\\",
    ]
    for sample in samples:
        escaped = _safe_docstring(sample)
        source = f'def f():\n    """{escaped}"""\n'
        tree = ast.parse(source)
        doc = ast.get_docstring(tree.body[0], clean=False)
        assert doc == sample


def test_render_cases_normalizes_yaml_dates_decimals_and_avoids_name_error(tmp_path: Path):
    run_dir = tmp_path / "run-001"
    catalog = _catalog(
        [
            {
                "operation_id": "create_order",
                "method": "POST",
                "path": "/orders",
                "request_body": {"required": True, "content": {}},
            }
        ]
    )
    points_doc = {
        "run_id": "run-001",
        "test_points": [
            {
                "requirement_id": "REQ-001",
                "operation_id": "create_order",
                "method": "POST",
                "path": "/orders",
                "scenario": '提交订单日期"边界"',
                "type": "positive",
                "priority": "P1",
                "request": {
                    "body": {
                        "trade_date": datetime.date(2026, 12, 26),
                        "created_at": datetime.datetime(2026, 12, 26, 10, 30, 0),
                        "amount": Decimal("1.25"),
                        "score": float("nan"),
                    }
                },
                "expected": {"status": 201},
                "destructive": True,
            }
        ],
    }

    files = render_cases(points_doc, catalog, run_dir)
    assert len(files) == 1
    code = files[0].read_text(encoding="utf-8")
    tree = ast.parse(code)
    assert "datetime.date(" not in code
    assert "Decimal(" not in code
    assert "'2026-12-26'" in code
    assert "'2026-12-26T10:30:00'" in code
    assert "'1.25'" in code
    assert "'nan'" in code
    assert tree.body


def test_render_cases_avoids_filename_collision(tmp_path: Path):
    run_dir = tmp_path / "run-002"
    catalog = _catalog(
        [
            {"operation_id": "get-order", "method": "GET", "path": "/a"},
            {"operation_id": "get_order", "method": "GET", "path": "/b"},
            {"operation_id": "查询订单", "method": "GET", "path": "/c"},
            {"operation_id": "取消订单", "method": "POST", "path": "/d"},
        ]
    )
    points_doc = {
        "run_id": "run-002",
        "test_points": [
            {
                "requirement_id": "R1",
                "operation_id": "get-order",
                "scenario": "s1",
                "type": "positive",
                "priority": "P1",
                "request": {},
                "expected": {"status": 200},
                "destructive": False,
            },
            {
                "requirement_id": "R2",
                "operation_id": "get_order",
                "scenario": "s2",
                "type": "positive",
                "priority": "P1",
                "request": {},
                "expected": {"status": 200},
                "destructive": False,
            },
            {
                "requirement_id": "R3",
                "operation_id": "查询订单",
                "scenario": "s3",
                "type": "positive",
                "priority": "P1",
                "request": {},
                "expected": {"status": 200},
                "destructive": False,
            },
            {
                "requirement_id": "R4",
                "operation_id": "取消订单",
                "scenario": "s4",
                "type": "positive",
                "priority": "P1",
                "request": {},
                "expected": {"status": 200},
                "destructive": True,
            },
        ],
    }

    files = render_cases(points_doc, catalog, run_dir)
    assert len(files) == 4
    assert len({p.name for p in files}) == 4
    trace = (run_dir / PATHS["generated_dir"] / "traceability.md").read_text(encoding="utf-8")
    for req in ("R1", "R2", "R3", "R4"):
        assert req in trace


def test_request_block_preserves_empty_body_only_for_body_methods():
    post_block = _build_request_block("POST", "/orders", {}, {}, {}, has_request_body=True)
    assert "json={}" in post_block

    post_list_block = _build_request_block("POST", "/orders", {}, {}, [], has_request_body=True)
    assert "json=[]" in post_list_block

    get_block = _build_request_block("GET", "/orders", {}, {}, {}, has_request_body=False)
    assert "json=" not in get_block
