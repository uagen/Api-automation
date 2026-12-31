"""统一日志配置（按大小轮转的文件日志 + 可选控制台 + 敏感信息脱敏）。"""

from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOG_FILE = Path("reports/logs/api-automation.log")
DEFAULT_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_HANDLER_ATTR = "_api_automation_handler"

_REDACT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}"), r"\1***REDACTED***"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
        "***REDACTED_JWT***",
    ),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "***REDACTED_KEY***"),
    (
        re.compile(
            r"(?i)(['\"]?(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|cookie|set-cookie)['\"]?\s*[:=]\s*['\"]?)([^'\"\s,;}{]{3,})"
        ),
        r"\1***REDACTED***",
    ),
]


def redact_text(text: str) -> str:
    """对日志文本中的常见敏感凭证做脱敏。"""
    result = text
    for pattern, repl in _REDACT_PATTERNS:
        result = pattern.sub(repl, result)
    return result


class RedactingFilter(logging.Filter):
    """在写入 handler 前自动脱敏日志消息中的敏感凭证。"""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:
            return True
        sanitized = redact_text(rendered)
        if sanitized != rendered:
            record.msg = sanitized
            record.args = ()
        return True


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_level(level: str | int | None) -> int:
    if isinstance(level, int):
        return level
    raw = (level if level is not None else os.getenv("API_LOG_LEVEL", "INFO")).strip().upper()
    if not raw:
        return logging.INFO
    value = logging.getLevelName(raw)
    if not isinstance(value, int):
        raise ValueError(f"无效的日志级别 API_LOG_LEVEL={raw!r}，可选：DEBUG/INFO/WARNING/ERROR/CRITICAL")
    return value


def _resolve_log_path(log_file: str | Path | None) -> Path:
    raw = log_file if log_file is not None else os.getenv("API_LOG_FILE", str(DEFAULT_LOG_FILE))
    path = Path(str(raw).strip() or str(DEFAULT_LOG_FILE))
    return path if path.is_absolute() else ROOT / path


def _clear_managed_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_ATTR, False):
            logger.removeHandler(handler)
            handler.close()


def configure_logging(
    *,
    log_file: str | Path | None = None,
    level: str | int | None = None,
    console: bool | None = None,
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
    logger_name: str = "api",
) -> Path:
    """初始化框架日志并返回日志文件路径（幂等，重复调用不会叠加 handler）。"""
    resolved_level = _resolve_level(level)
    resolved_path = _resolve_log_path(log_file)
    resolved_console = (
        console if console is not None else _as_bool(os.getenv("API_LOG_CONSOLE"), False)
    )

    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(logger_name)
    logger.setLevel(resolved_level)
    _clear_managed_handlers(logger)

    formatter = logging.Formatter(fmt=DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT)
    redactor = RedactingFilter()

    file_handler = RotatingFileHandler(
        resolved_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(resolved_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)
    setattr(file_handler, _HANDLER_ATTR, True)
    logger.addHandler(file_handler)

    if resolved_console:
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(resolved_level)
        stream_handler.setFormatter(formatter)
        stream_handler.addFilter(redactor)
        setattr(stream_handler, _HANDLER_ATTR, True)
        logger.addHandler(stream_handler)

    logger.propagate = False
    return resolved_path


def get_logger(name: str = "api") -> logging.Logger:
    """获取挂在 ``api`` 命名空间下的 logger。"""
    if name == "api" or name.startswith("api."):
        return logging.getLogger(name)
    return logging.getLogger(f"api.{name}")
