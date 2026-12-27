"""ai_testgen.prd_loader 与 test_points schema 单元测试。"""

from __future__ import annotations

from pathlib import Path

import docx

from ai_testgen.prd_loader import load_prd
from ai_testgen.test_points import load_schema, validate_points


def test_read_docx_preserves_heading_and_table_order(tmp_path: Path):
    doc_path = tmp_path / "sample.docx"
    document = docx.Document()
    document.add_heading("接口需求", level=1)
    document.add_paragraph("前置说明")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "字段"
    table.cell(0, 1).text = "说明"
    table.cell(1, 0).text = "symbol"
    table.cell(1, 1).text = "交易对|必填"
    document.add_heading("异常处理", level=2)
    document.add_paragraph("后置说明")
    document.save(str(doc_path))

    text = load_prd(doc_path)
    pos_h1 = text.index("# 接口需求")
    pos_pre = text.index("前置说明")
    pos_tbl = text.index("| 字段 | 说明 |")
    pos_sep = text.index("| --- | --- |")
    pos_esc = text.index("交易对\\|必填")
    pos_h2 = text.index("## 异常处理")
    pos_post = text.index("后置说明")

    assert pos_h1 < pos_pre < pos_tbl < pos_sep < pos_esc < pos_h2 < pos_post


def test_schema_and_validation_allow_trace_method():
    schema = load_schema()
    methods = schema["properties"]["test_points"]["items"]["properties"]["method"]["enum"]
    assert "TRACE" in methods

    catalog = {
        "operations": [
            {
                "operation_id": "trace_echo",
                "method": "TRACE",
                "path": "/echo",
                "destructive": True,
                "parameters": [],
                "request_body": None,
                "responses": {"200": {"description": "ok", "content": {}}},
            }
        ]
    }
    points_doc = {
        "test_points": [
            {
                "requirement_id": "REQ-TRACE-1",
                "operation_id": "trace_echo",
                "method": "TRACE",
                "path": "/echo",
                "scenario": "trace echo",
                "type": "other",
                "priority": "P3",
                "request": {},
                "expected": {"status": 200, "assertions": ["echo ok"]},
                "destructive": True,
            }
        ]
    }
    errors, _ = validate_points(points_doc, catalog)
    assert errors == []
