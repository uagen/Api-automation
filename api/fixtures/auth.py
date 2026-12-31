"""登录与鉴权 fixture。"""

from __future__ import annotations

import logging

import httpx
import pytest

from api.settings import ApiSettings

logger = logging.getLogger("api.auth")


def _extract_json_path(data, path: str):
    """按点号路径取值，支持列表下标，例如 data.items.0.token。"""
    value = data
    for part in path.split("."):
        if part == "":
            continue
        if isinstance(value, list):
            try:
                value = value[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(value, dict):
            value = value.get(part)
        else:
            return None
    return value


@pytest.fixture(scope="session")
def api_token(api_settings: ApiSettings) -> str | None:
    """获取 token：优先 API_TOKEN，其次登录接口；都未配置时返回 None。"""
    if api_settings.token:
        logger.info("auth: 使用 API_TOKEN 直接鉴权")
        return api_settings.token

    if not api_settings.base_url or not api_settings.login_configured:
        logger.info("auth: 未配置鉴权凭证，按匿名模式运行")
        return None

    payload = {
        api_settings.login_username_field: api_settings.login_username,
        api_settings.login_password_field: api_settings.login_password,
    }
    logger.info("auth: 请求登录接口 %s %s", api_settings.login_method, api_settings.login_path)
    with httpx.Client(
        base_url=api_settings.base_url.rstrip("/") + "/",
        timeout=api_settings.timeout,
        verify=api_settings.verify_tls,
        follow_redirects=True,
    ) as client:
        response = client.request(
            api_settings.login_method,
            api_settings.login_path,
            json=payload,
        )
        logger.info("auth: 登录响应状态码 -> %s", response.status_code)
        response.raise_for_status()
        payload_json = response.json()

    token = _extract_json_path(payload_json, api_settings.token_json_path)
    if not token:
        logger.error("auth: 登录成功但未取到 token，path=%s", api_settings.token_json_path)
        raise RuntimeError(
            "登录成功但未取到 token，请检查 API_TOKEN_JSON_PATH="
            f"{api_settings.token_json_path}"
        )
    logger.info("auth: 成功提取 token（长度=%d）", len(str(token)))
    return str(token)


@pytest.fixture(scope="session")
def auth_headers(api_token: str | None) -> dict[str, str]:
    if not api_token:
        return {}
    return {"Authorization": f"Bearer {api_token}"}
