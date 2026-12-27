"""生成用例的静态校验：编译、收集、密钥扫描、AST 标记与断言强度。"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from ai_testgen.state import PATHS, ROOT

_SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_WRITE_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

SECRET_PATTERNS = [
    (
        "error",
        re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
        "疑似模型/API Key 明文",
    ),
    (
        "error",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "疑似 AWS Access Key 明文",
    ),
    (
        "error",
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
        "疑似 GitHub Token 明文",
    ),
    (
        "error",
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
        "疑似私钥内容",
    ),
    (
        "error",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        "疑似 JWT 明文",
    ),
    (
        "error",
        re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{8,}"),
        "疑似 Bearer token 明文",
    ),
    (
        "error",
        re.compile(r"https?://[^/\s:@]+:[^/\s@]+@"),
        "URL 中包含明文账号密码",
    ),
    (
        "warning",
        re.compile(
            r"(?i)['\"]?(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|jwt|session[_-]?id|cookie|authorization)['\"]?\s*[:=]\s*['\"][^'\"]{3,}['\"]"
        ),
        "字面量中包含敏感字段值，请确认是否为测试数据",
    ),
]


def _scan_text_lines(label: str, text: str) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for severity, pattern, message in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append((severity, f"{label}:{line_number} {message}"))
    return findings


def scan_secrets(directory: Path, extra_files: list[Path] | None = None) -> list[tuple[str, str]]:
    findings: list[tuple[str, str]] = []
    if directory.exists():
        for path in sorted(directory.glob("*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            findings.extend(_scan_text_lines(path.name, text))
    for path in extra_files or []:
        if path and path.exists():
            text = path.read_text(encoding="utf-8", errors="replace")
            findings.extend(_scan_text_lines(path.name, text))
    return findings


def _marker_names(func: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    for dec in func.decorator_list:
        node = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(node, ast.Attribute):
            # pytest.mark.generated -> "generated"
            names.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
    return names


def _is_trivial_assert(node: ast.Assert) -> bool:
    test = node.test
    if isinstance(test, ast.Constant):
        return True
    return False


def _detect_http_methods(func: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    methods: set[str] = set()
    for node in ast.walk(func):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr.lower()
            if attr in {"get", "post", "put", "patch", "delete", "head", "options"}:
                methods.add(attr.upper())
            elif attr == "request" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    methods.add(first.value.upper())
    return methods


def _has_status_code_assert(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(func):
        if not isinstance(node, ast.Assert):
            continue
        for sub in ast.walk(node.test):
            if isinstance(sub, ast.Attribute) and sub.attr == "status_code":
                return True
    return False


def check_generated_ast(directory: Path) -> tuple[list[str], list[str]]:
    """通过 AST 检查生成测试文件的必要标记、写操作保护、状态码断言与断言强度。

    返回 (errors, warnings)。
    """
    errors: list[str] = []
    warnings: list[str] = []

    for path in sorted(directory.glob("test_*.py")):
        source = path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as exc:
            errors.append(f"{path.name}: 语法错误无法解析 AST: {exc}")
            continue

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test_"):
                continue

            label = f"{path.name}::{node.name}"
            markers = _marker_names(node)

            for required in ("api", "generated", "requirement"):
                if required not in markers:
                    errors.append(f"{label} 缺少 @pytest.mark.{required} 标记")

            methods = _detect_http_methods(node)
            if (methods & _WRITE_HTTP_METHODS) and "destructive" not in markers:
                errors.append(
                    f"{label} 调用了写操作 ({sorted(methods & _WRITE_HTTP_METHODS)}) "
                    "但缺少 @pytest.mark.destructive 标记"
                )

            real_asserts = [
                sub
                for sub in ast.walk(node)
                if isinstance(sub, ast.Assert) and not _is_trivial_assert(sub)
            ]
            trivial_asserts = [
                sub
                for sub in ast.walk(node)
                if isinstance(sub, ast.Assert) and _is_trivial_assert(sub)
            ]
            if trivial_asserts:
                warnings.append(f"{label} 包含恒真/常量断言（例如 assert True）")

            if not _has_status_code_assert(node):
                errors.append(f"{label} 缺少 response.status_code 状态码断言")

            if len(real_asserts) <= 1:
                warnings.append(
                    f"{label} 只有状态码断言，需补充业务断言或标记 needs_human_review"
                )

    return errors, warnings


def check_assertion_strength(directory: Path) -> list[str]:
    """兼容旧调用：返回断言强度相关的 warning 列表。"""
    _, warnings = check_generated_ast(directory)
    return warnings


def compile_check(directory: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, "-m", "compileall", "-q", str(directory)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (result.stdout or "") + (result.stderr or "")
    return result.returncode == 0, output.strip()


def collect_check(directory: Path) -> tuple[bool, str]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            str(directory),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = ((result.stdout or "") + "\n" + (result.stderr or "")).strip()
    return result.returncode == 0, output


def _truncate(text: str, limit: int = 4000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... (已截断，共 {len(text)} 字符)"


def validate_generated(
    run_dir: Path,
    points_doc: dict,
    catalog: dict,
) -> dict:
    generated_dir = run_dir / PATHS["generated_dir"]
    points_file = run_dir / PATHS["points"]
    checks: list[dict] = []

    def add(name: str, passed: bool, detail: str = "") -> None:
        checks.append({"name": name, "passed": passed, "detail": detail})

    files = sorted(generated_dir.glob("test_*.py")) if generated_dir.exists() else []
    add(
        "生成文件存在",
        bool(files),
        f"found {len(files)} file(s)"
        if files
        else f"{PATHS['generated_dir'].as_posix()} 下没有 test_*.py",
    )

    if files:
        # 先做纯静态扫描与 AST 检查，再执行会导入模块的 pytest --collect-only
        findings = scan_secrets(generated_dir, extra_files=[points_file])
        secret_errors = [message for severity, message in findings if severity == "error"]
        secret_warnings = [message for severity, message in findings if severity == "warning"]
        add(
            "敏感信息扫描",
            not secret_errors,
            "\n".join(secret_errors + secret_warnings) or "未发现明文密钥",
        )

        ast_errors, ast_warnings = check_generated_ast(generated_dir)
        add(
            "AST 标记与写操作保护",
            not ast_errors,
            "\n".join(ast_errors) or "标记、写操作保护与状态码断言均通过",
        )
        add(
            "断言强度检查",
            True,
            "\n".join(ast_warnings) or "所有生成用例均已包含额外断言",
        )

        compile_ok, compile_output = compile_check(generated_dir)
        add("compileall", compile_ok, compile_output or "OK")

        if not secret_errors and compile_ok:
            collect_ok, collect_output = collect_check(generated_dir)
            add("pytest --collect-only", collect_ok, _truncate(collect_output))
        else:
            add(
                "pytest --collect-only",
                False,
                "因敏感信息扫描或编译失败，已跳过模块导入收集",
            )

    catalog_map = {op["operation_id"]: op for op in catalog.get("operations", [])}
    destructive_errors = []
    for index, point in enumerate(points_doc.get("test_points", [])):
        operation = catalog_map.get(point.get("operation_id"))
        if operation and operation["destructive"] and point.get("destructive") is not True:
            destructive_errors.append(
                f"test_points[{index}] {point.get('requirement_id')}: "
                "写操作未标记 destructive"
            )
    add(
        "写操作保护",
        not destructive_errors,
        "\n".join(destructive_errors) or "所有写操作均已标记 destructive",
    )

    passed = all(check["passed"] for check in checks)
    result = {"passed": passed, "checks": checks}
    report_path = run_dir / PATHS["validation"]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 生成用例校验报告",
        "",
        f"- 结果：{'PASS' if passed else 'FAIL'}",
        f"- 检查项：{len(checks)}",
        "",
        "## 检查结果",
        "",
    ]
    for check in checks:
        status = "PASS" if check["passed"] else "FAIL"
        lines.append(f"### [{status}] {check['name']}")
        lines.append("")
        if check.get("detail"):
            lines.append("```text")
            lines.append(check["detail"])
            lines.append("```")
        lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    result["report_path"] = report_path
    return result
