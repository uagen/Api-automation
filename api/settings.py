"""API 测试配置加载。

优先级：环境变量 > config/environments/<env>.yaml > 内置默认值。
环境选择：API_ENV > TEST_ENV > dev。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False)

_ENV_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_PROD_ENV_NAMES = frozenset({"prod", "production"})


def _as_bool(value, default: bool = False, *, name: str = "") -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    label = f" {name}" if name else ""
    raise ValueError(f"无效的布尔配置{label}: {value!r}")


def _as_int(value, default: int, *, name: str = "") -> int:
    if value is None or str(value).strip() == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        label = f" {name}" if name else ""
        raise ValueError(f"无效的整数配置{label}: {value!r}") from exc


def _as_float(value, default: float, *, name: str = "") -> float:
    if value is None or str(value).strip() == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        label = f" {name}" if name else ""
        raise ValueError(f"无效的浮点配置{label}: {value!r}") from exc


def _cfg_str(api_cfg: dict, key: str, default: str = "") -> str:
    value = api_cfg.get(key)
    if value is None:
        return default
    return str(value)


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip() != "":
            return value.strip()
    return default


def _resolve_path(value: str) -> Path | None:
    value = str(value or "").strip()
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class ApiSettings:
    env: str
    base_url: str
    openapi_url: str
    openapi_path: Path | None
    timeout: float
    verify_tls: bool
    health_path: str
    example_path: str
    login_path: str
    login_method: str
    login_username: str
    login_password: str
    login_username_field: str
    login_password_field: str
    token: str
    token_json_path: str
    contract_max_examples: int
    allow_write_operations: bool
    enable_stateful: bool

    @property
    def openapi_source(self) -> str | None:
        """返回可用的 OpenAPI 来源：URL 优先，其次本地文件。"""
        if self.openapi_url:
            return self.openapi_url
        if self.openapi_path and self.openapi_path.exists():
            return str(self.openapi_path)
        return None

    @property
    def login_configured(self) -> bool:
        return bool(self.login_path and self.login_username and self.login_password)

    @property
    def auth_configured(self) -> bool:
        return bool(self.token or self.login_configured)

    def describe(self) -> str:
        source = self.openapi_source or "未配置"
        return (
            f"env={self.env}, base_url={self.base_url or '未配置'}, "
            f"openapi={source}, auth={'已配置' if self.auth_configured else '未配置'}, "
            f"allow_write={self.allow_write_operations}, stateful={self.enable_stateful}"
        )


@lru_cache(maxsize=1)
def get_settings() -> ApiSettings:
    env = _env("API_ENV", "TEST_ENV", default="dev")
    if not _ENV_NAME_RE.fullmatch(env):
        raise ValueError(f"无效的环境名：{env!r}")

    config_path = ROOT / "config" / "environments" / f"{env}.yaml"
    if not config_path.exists():
        raise FileNotFoundError(
            f"未找到环境配置文件：{config_path}（env={env!r}）；请检查 API_ENV/TEST_ENV"
        )

    with config_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    api_cfg = raw.get("api", {}) if isinstance(raw, dict) else {}

    base_url = _env("API_BASE_URL", default=_cfg_str(api_cfg, "base_url"))
    openapi_url = _env("API_OPENAPI_URL", default=_cfg_str(api_cfg, "openapi_url"))
    openapi_path_value = _env(
        "API_OPENAPI_PATH", default=_cfg_str(api_cfg, "openapi_path")
    )
    openapi_path = _resolve_path(openapi_path_value)

    allow_write_operations = _as_bool(
        _env(
            "API_ALLOW_WRITE_OPERATIONS",
            default=_cfg_str(api_cfg, "allow_write_operations", "false"),
        ),
        False,
        name="API_ALLOW_WRITE_OPERATIONS",
    )
    enable_stateful = _as_bool(
        _env(
            "API_ENABLE_STATEFUL",
            default=_cfg_str(api_cfg, "enable_stateful", "false"),
        ),
        False,
        name="API_ENABLE_STATEFUL",
    )

    if env.lower() in _PROD_ENV_NAMES and (allow_write_operations or enable_stateful):
        raise ValueError(
            f"禁止在生产环境 ({env!r}) 开启写操作契约测试或 stateful 状态流转测试"
        )

    return ApiSettings(
        env=env,
        base_url=base_url.rstrip("/"),
        openapi_url=openapi_url,
        openapi_path=openapi_path,
        timeout=_as_float(
            _env("API_TIMEOUT", default=_cfg_str(api_cfg, "timeout", "10")),
            10.0,
            name="API_TIMEOUT",
        ),
        verify_tls=_as_bool(
            _env("API_VERIFY_TLS", default=_cfg_str(api_cfg, "verify_tls", "true")),
            True,
            name="API_VERIFY_TLS",
        ),
        health_path=_env(
            "API_HEALTH_PATH", default=_cfg_str(api_cfg, "health_path", "health")
        ).lstrip("/"),
        example_path=_env(
            "API_EXAMPLE_PATH", default=_cfg_str(api_cfg, "example_path")
        ).lstrip("/"),
        login_path=_env(
            "API_LOGIN_PATH", default=_cfg_str(api_cfg, "login_path", "auth/login")
        ).lstrip("/"),
        login_method=_env(
            "API_LOGIN_METHOD", default=_cfg_str(api_cfg, "login_method", "POST")
        ).upper(),
        login_username=_env("API_USERNAME", default=""),
        login_password=_env("API_PASSWORD", default=""),
        login_username_field=_env(
            "API_LOGIN_USERNAME_FIELD",
            default=_cfg_str(api_cfg, "login_username_field", "username"),
        ),
        login_password_field=_env(
            "API_LOGIN_PASSWORD_FIELD",
            default=_cfg_str(api_cfg, "login_password_field", "password"),
        ),
        token=_env("API_TOKEN", default=""),
        token_json_path=_env(
            "API_TOKEN_JSON_PATH",
            default=_cfg_str(api_cfg, "token_json_path", "access_token"),
        ),
        contract_max_examples=_as_int(
            _env(
                "API_CONTRACT_MAX_EXAMPLES",
                default=_cfg_str(api_cfg, "contract_max_examples", "50"),
            ),
            50,
            name="API_CONTRACT_MAX_EXAMPLES",
        ),
        allow_write_operations=allow_write_operations,
        enable_stateful=enable_stateful,
    )
