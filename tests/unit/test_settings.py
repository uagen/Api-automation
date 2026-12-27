"""api.settings 单元测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from api import settings as settings_mod


def _clear_api_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "API_ENV",
        "TEST_ENV",
        "API_BASE_URL",
        "API_OPENAPI_URL",
        "API_OPENAPI_PATH",
        "API_TIMEOUT",
        "API_VERIFY_TLS",
        "API_HEALTH_PATH",
        "API_EXAMPLE_PATH",
        "API_LOGIN_PATH",
        "API_LOGIN_METHOD",
        "API_USERNAME",
        "API_PASSWORD",
        "API_LOGIN_USERNAME_FIELD",
        "API_LOGIN_PASSWORD_FIELD",
        "API_TOKEN",
        "API_TOKEN_JSON_PATH",
        "API_CONTRACT_MAX_EXAMPLES",
        "API_ALLOW_WRITE_OPERATIONS",
        "API_ENABLE_STATEFUL",
    ):
        monkeypatch.delenv(key, raising=False)
    settings_mod.get_settings.cache_clear()


def _write_env_yaml(root: Path, name: str, content: str) -> None:
    env_dir = root / "config" / "environments"
    env_dir.mkdir(parents=True, exist_ok=True)
    (env_dir / f"{name}.yaml").write_text(content, encoding="utf-8")


def test_unknown_env_raises_instead_of_falling_back_to_dev(monkeypatch, tmp_path):
    _clear_api_env(monkeypatch)
    _write_env_yaml(tmp_path, "dev", "environment: dev\napi:\n  base_url: 'https://api-dev.example.com'\n")
    monkeypatch.setattr(settings_mod, "ROOT", tmp_path)
    monkeypatch.setenv("API_ENV", "staging")

    with pytest.raises(FileNotFoundError, match="staging"):
        settings_mod.get_settings()


@pytest.mark.parametrize("bad_env", ["../dev", "dev/sub", ".hidden", "bad name"])
def test_invalid_env_name_raises(monkeypatch, tmp_path, bad_env):
    _clear_api_env(monkeypatch)
    monkeypatch.setattr(settings_mod, "ROOT", tmp_path)
    monkeypatch.setenv("API_ENV", bad_env)

    with pytest.raises(ValueError, match="无效的环境名"):
        settings_mod.get_settings()


def test_yaml_null_values_do_not_become_literal_none(monkeypatch, tmp_path):
    _clear_api_env(monkeypatch)
    _write_env_yaml(
        tmp_path,
        "dev",
        "\n".join(
            [
                "environment: dev",
                "api:",
                "  base_url:",
                "  openapi_url:",
                "  openapi_path:",
                "  example_path:",
                "  health_path:",
            ]
        ),
    )
    monkeypatch.setattr(settings_mod, "ROOT", tmp_path)

    cfg = settings_mod.get_settings()
    assert cfg.base_url == ""
    assert cfg.openapi_url == ""
    assert cfg.openapi_path is None
    assert cfg.example_path == ""
    assert cfg.health_path == "health"


@pytest.mark.parametrize(
    ("env_key", "bad_val", "expected_msg"),
    [
        ("API_TIMEOUT", "abc", "API_TIMEOUT"),
        ("API_CONTRACT_MAX_EXAMPLES", "ten", "API_CONTRACT_MAX_EXAMPLES"),
        ("API_VERIFY_TLS", "maybe", "API_VERIFY_TLS"),
        ("API_ALLOW_WRITE_OPERATIONS", "sometimes", "API_ALLOW_WRITE_OPERATIONS"),
    ],
)
def test_invalid_typed_env_values_raise(monkeypatch, tmp_path, env_key, bad_val, expected_msg):
    _clear_api_env(monkeypatch)
    _write_env_yaml(tmp_path, "dev", "environment: dev\napi:\n  base_url: ''\n")
    monkeypatch.setattr(settings_mod, "ROOT", tmp_path)
    monkeypatch.setenv(env_key, bad_val)

    with pytest.raises(ValueError, match=expected_msg):
        settings_mod.get_settings()


@pytest.mark.parametrize("prod_env", ["prod", "production", "PROD"])
@pytest.mark.parametrize("flag", ["API_ALLOW_WRITE_OPERATIONS", "API_ENABLE_STATEFUL"])
def test_prod_env_blocks_dangerous_switches(monkeypatch, tmp_path, prod_env, flag):
    _clear_api_env(monkeypatch)
    _write_env_yaml(tmp_path, prod_env, f"environment: {prod_env}\napi:\n  base_url: 'https://api.example.com'\n")
    monkeypatch.setattr(settings_mod, "ROOT", tmp_path)
    monkeypatch.setenv("API_ENV", prod_env)
    monkeypatch.setenv(flag, "true")

    with pytest.raises(ValueError, match="禁止在生产环境"):
        settings_mod.get_settings()
