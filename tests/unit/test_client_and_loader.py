"""api.client 与 api.schemathesis_loader 单元测试。"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from api import schemathesis_loader
from api.client import ApiClient
from api.settings import ApiSettings


def _make_settings(**overrides) -> ApiSettings:
    defaults = dict(
        env="dev",
        base_url="https://api-dev.example.com",
        openapi_url="",
        openapi_path=None,
        timeout=7.5,
        verify_tls=False,
        health_path="health",
        example_path="",
        login_path="auth/login",
        login_method="POST",
        login_username="",
        login_password="",
        login_username_field="username",
        login_password_field="password",
        token="default-secret-token",
        token_json_path="access_token",
        contract_max_examples=5,
        allow_write_operations=False,
        enable_stateful=False,
    )
    defaults.update(overrides)
    return ApiSettings(**defaults)


def test_client_explicit_empty_token_does_not_fallback_to_settings():
    cfg = _make_settings(token="default-secret-token")
    with ApiClient(cfg, token="") as client:
        assert client.token is None
        assert "Authorization" not in client._client.headers


def test_client_none_token_uses_settings_token():
    cfg = _make_settings(token="default-secret-token")
    with ApiClient(cfg) as client:
        assert client.token == "default-secret-token"
        assert client._client.headers["Authorization"] == "Bearer default-secret-token"


def test_client_override_token_replaces_settings_token():
    cfg = _make_settings(token="default-secret-token")
    with ApiClient(cfg, token="override-token") as client:
        assert client.token == "override-token"
        assert client._client.headers["Authorization"] == "Bearer override-token"


def test_load_schema_remote_respects_tls_timeout_and_same_origin_auth(monkeypatch):
    captured = {}
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "Example API", "version": "1.0.0"},
        "paths": {"/health": {"get": {"responses": {"200": {"description": "ok"}}}}},
    }

    def fake_get(url, *, headers, timeout, verify, follow_redirects):
        captured["url"] = url
        captured["headers"] = headers
        captured["timeout"] = timeout
        captured["verify"] = verify
        captured["follow_redirects"] = follow_redirects
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            text=json.dumps(spec),
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(schemathesis_loader.httpx, "get", fake_get)
    cfg = _make_settings(
        openapi_url="https://api-dev.example.com/openapi.json",
        timeout=12.0,
        verify_tls=False,
        token="same-origin-token",
    )

    schema, err = schemathesis_loader.load_schema(cfg)
    assert err is None
    assert schema is not None
    assert captured["timeout"] == 12.0
    assert captured["verify"] is False
    assert captured["headers"]["Authorization"] == "Bearer same-origin-token"


def test_load_schema_remote_does_not_leak_token_cross_origin(monkeypatch):
    captured = {}
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "Example API", "version": "1.0.0"},
        "paths": {},
    }

    def fake_get(url, *, headers, timeout, verify, follow_redirects):
        captured["headers"] = headers
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            text=json.dumps(spec),
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(schemathesis_loader.httpx, "get", fake_get)
    cfg = _make_settings(
        base_url="https://api-dev.example.com",
        openapi_url="https://specs.other.example.org/openapi.json",
        token="do-not-leak",
    )

    schema, err = schemathesis_loader.load_schema(cfg)
    assert err is None
    assert schema is not None
    assert "Authorization" not in captured["headers"]


def test_load_schema_missing_local_file_reports_path(tmp_path: Path):
    missing = tmp_path / "missing.yaml"
    cfg = _make_settings(openapi_url="", openapi_path=missing)

    schema, err = schemathesis_loader.load_schema(cfg)
    assert schema is None
    assert err is not None
    assert "missing.yaml" in err
