"""HTTP 客户端 fixture。"""

from __future__ import annotations

import pytest

from api.client import ApiClient
from api.settings import ApiSettings


@pytest.fixture(scope="session")
def api_client(api_settings: ApiSettings, api_token: str | None):
    if not api_settings.base_url:
        pytest.skip("未配置 API_BASE_URL，跳过接口测试")

    client = ApiClient(api_settings, token=api_token)
    yield client
    client.close()


@pytest.fixture(scope="session")
def unauth_api_client(api_settings: ApiSettings):
    """不依赖登录 fixture 的无鉴权客户端，用于健康检查与 401/未登录用例。"""
    if not api_settings.base_url:
        pytest.skip("未配置 API_BASE_URL，跳过接口测试")

    client = ApiClient(api_settings, token="")
    yield client
    client.close()
