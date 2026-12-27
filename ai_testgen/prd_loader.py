"""需求文档加载：Markdown / txt / docx / pdf -> Markdown 文本。"""

from __future__ import annotations

from pathlib import Path

from ai_testgen.state import ROOT, TestgenError


def resolve_input_path(value: str) -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    for base in (Path.cwd(), ROOT):
        candidate = base / path
        if candidate.exists():
            return candidate.resolve()
    return (ROOT / path).resolve()


def _read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise TestgenError(f"无法解码文件（尝试过 UTF-8/GB18030）：{path}")


def _iter_docx_blocks(document):
    """按文档原始顺序遍历段落与表格。"""
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, document)
        elif isinstance(child, CT_Tbl):
            yield Table(child, document)


def _format_docx_paragraph(paragraph) -> str:
    text = paragraph.text.strip()
    if not text:
        return ""
    style_name = (paragraph.style.name if paragraph.style else "") or ""
    if style_name.startswith("Heading "):
        suffix = style_name.split(" ", 1)[1].strip()
        if suffix.isdigit():
            level = max(1, min(6, int(suffix)))
            return f"{'#' * level} {text}"
    if style_name == "Title":
        return f"# {text}"
    return text


def _format_docx_table(table) -> str:
    rows: list[str] = []
    for row in table.rows:
        cells = [
            cell.text.strip().replace("\n", " ").replace("|", "\\|")
            for cell in row.cells
        ]
        rows.append("| " + " | ".join(cells) + " |")
    if not rows:
        return ""
    if len(rows) >= 2:
        col_count = len(table.rows[0].cells)
        separator = "| " + " | ".join(["---"] * col_count) + " |"
        return "\n".join([rows[0], separator, *rows[1:]])
    return "\n".join(rows)


def _read_docx(path: Path) -> str:
    try:
        import docx
        from docx.table import Table
    except ImportError as exc:  # pragma: no cover - 依赖缺失时给出明确提示
        raise TestgenError("读取 .docx 需要安装 python-docx：pip install python-docx") from exc

    document = docx.Document(str(path))
    parts: list[str] = []
    for block in _iter_docx_blocks(document):
        if isinstance(block, Table):
            rendered = _format_docx_table(block)
        else:
            rendered = _format_docx_paragraph(block)
        if rendered:
            parts.append(rendered)
    return "\n\n".join(parts).strip()


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover
        raise TestgenError("读取 .pdf 需要安装 pypdf：pip install pypdf") from exc

    reader = PdfReader(str(path))
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(f"## PDF 第 {index} 页\n\n{text}")
    content = "\n\n".join(pages).strip()
    if not content:
        raise TestgenError(
            "PDF 未提取到文本，可能是扫描件；请先转成 Markdown/txt 后再上传"
        )
    return content


def load_prd(source: Path) -> str:
    suffix = source.suffix.lower()
    if not source.exists():
        raise TestgenError(f"需求文档不存在：{source}")
    if suffix in {".md", ".markdown", ".txt"}:
        text = _read_text(source)
    elif suffix == ".docx":
        text = _read_docx(source)
    elif suffix == ".pdf":
        text = _read_pdf(source)
    elif suffix == ".doc":
        raise TestgenError("不支持旧版 .doc，请另存为 .docx 或 .md 后再导入")
    else:
        raise TestgenError(
            f"不支持的需求文档格式：{suffix}（支持 .md / .txt / .docx / .pdf）"
        )
    text = text.strip()
    if not text:
        raise TestgenError(f"需求文档内容为空：{source}")
    return text + "\n"
