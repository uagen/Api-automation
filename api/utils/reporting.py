"""Allure 报告辅助函数。"""

from __future__ import annotations

import json

import allure

SENSITIVE_HEADER_NAMES = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-auth-token",
        "x-api-key",
        "x-csrf-token",
        "x-session-id",
    }
)
DEFAULT_MAX_BODY_CHARS = 8192


def redact_headers(headers) -> dict[str, str]:
    """对敏感响应头做脱敏处理。"""
    sanitized: dict[str, str] = {}
    for key, value in dict(headers).items():
        if str(key).lower() in SENSITIVE_HEADER_NAMES:
            sanitized[str(key)] = "***REDACTED***"
        else:
            sanitized[str(key)] = str(value)
    return sanitized


def _truncate_body(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n... (已截断，原始长度 {len(text)} 字符)"


def attach_response(
    response,
    name: str = "response",
    *,
    max_body_chars: int = DEFAULT_MAX_BODY_CHARS,
) -> None:
    """把响应状态、脱敏后的 headers 和截断后的 body 挂到 Allure。

    不记录请求头，并对敏感响应头脱敏、限制响应体大小，避免泄漏与报告膨胀。
    """
    allure.attach(
        str(response.status_code),
        name=f"{name} status",
        attachment_type=allure.attachment_type.TEXT,
    )
    allure.attach(
        json.dumps(redact_headers(response.headers), ensure_ascii=False, indent=2),
        name=f"{name} headers",
        attachment_type=allure.attachment_type.JSON,
    )
    content_type = str(response.headers.get("content-type", "")).lower()
    raw_text = response.text or ""
    body_text = _truncate_body(raw_text, max_body_chars)
    attachment_type = (
        allure.attachment_type.JSON
        if "json" in content_type and len(raw_text) <= max_body_chars
        else allure.attachment_type.TEXT
    )
    allure.attach(
        body_text,
        name=f"{name} body",
        attachment_type=attachment_type,
    )
