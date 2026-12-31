"""api.utils.logging 日志配置、轮转与敏感信息脱敏单元测试。"""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest

from api.client import ApiClient
from api.settings import ApiSettings
from api.utils import logging as log_mod


def _cleanup_logger(name: str = "api") -> None:
    log_mod._clear_managed_handlers(logging.getLogger(name))


def _make_settings(**overrides) -> ApiSettings:
    defaults = dict(
        env="dev",
        base_url="https://api-dev.example.com",
        openapi_url="",
        openapi_path=None,
        timeout=5.0,
        verify_tls=True,
        health_path="health",
        example_path="",
        login_path="auth/login",
        login_method="POST",
        login_username="",
        login_password="",
        login_username_field="username",
        login_password_field="password",
        token="super-secret-token-12345",
        token_json_path="access_token",
        contract_max_examples=5,
        allow_write_operations=False,
        enable_stateful=False,
    )
    defaults.update(overrides)
    return ApiSettings(**defaults)


def test_configure_logging_writes_file_and_is_idempotent(tmp_path: Path):
    log_path = tmp_path / "logs" / "run.log"
    name = "api_test_idempotent"
    try:
        out1 = log_mod.configure_logging(log_file=log_path, level="INFO", logger_name=name)
        out2 = log_mod.configure_logging(log_file=log_path, level="DEBUG", logger_name=name)
        assert out1 == log_path
        assert out2 == log_path

        logger = logging.getLogger(name)
        assert len(logger.handlers) == 1

        logger.info("hello log")
        for h in logger.handlers:
            h.flush()
        content = log_path.read_text(encoding="utf-8")
        assert content.count("hello log") == 1
        assert "| INFO" in content
    finally:
        _cleanup_logger(name)


def test_configure_logging_rejects_invalid_level(tmp_path: Path):
    with pytest.raises(ValueError, match="API_LOG_LEVEL"):
        log_mod.configure_logging(log_file=tmp_path / "bad.log", level="NOT_A_LEVEL")


def test_redacting_filter_masks_secrets(tmp_path: Path):
    log_path = tmp_path / "redact.log"
    name = "api_test_redact"
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "abc123def456"
    fake_sk = "sk-" + "a" * 24
    try:
        log_mod.configure_logging(log_file=log_path, level="INFO", logger_name=name)
        logger = logging.getLogger(name)
        logger.info(
            'hdr=Bearer my-secret-bearer jwt=%s key=%s password="my-real-password"',
            fake_jwt,
            fake_sk,
        )
        for h in logger.handlers:
            h.flush()
        text = log_path.read_text(encoding="utf-8")
        assert "my-secret-bearer" not in text
        assert fake_jwt not in text
        assert fake_sk not in text
        assert "my-real-password" not in text
        assert "***REDACTED***" in text
    finally:
        _cleanup_logger(name)


def test_api_client_logs_request_response_without_leaking_token(tmp_path: Path):
    log_path = tmp_path / "client.log"
    api_logger = logging.getLogger("api")
    prev_handlers = list(api_logger.handlers)
    prev_level = api_logger.level
    prev_propagate = api_logger.propagate
    for h in prev_handlers:
        api_logger.removeHandler(h)
    try:
        log_mod.configure_logging(log_file=log_path, level="DEBUG", logger_name="api")
        cfg = _make_settings()
        with ApiClient(cfg) as client:
            req = httpx.Request("GET", "https://api-dev.example.com/orders", headers=client._client.headers)
            resp = httpx.Response(200, request=req, text='{"ok": true}')
            client._log_request(req)
            client._log_response(resp)

        for h in api_logger.handlers:
            h.flush()
        text = log_path.read_text(encoding="utf-8")
        assert "REQ GET https://api-dev.example.com/orders" in text
        assert "RES GET https://api-dev.example.com/orders -> 200" in text
        assert "super-secret-token-12345" not in text
        assert "***REDACTED***" in text
    finally:
        _cleanup_logger("api")
        api_logger.setLevel(prev_level)
        api_logger.propagate = prev_propagate
        for h in prev_handlers:
            api_logger.addHandler(h)
