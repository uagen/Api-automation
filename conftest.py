"""pytest 全局配置与 fixture 注册。"""

from __future__ import annotations

import os

import pytest

pytest_plugins = [
    "api.fixtures.settings",
    "api.fixtures.auth",
    "api.fixtures.client",
]


def pytest_collection_modifyitems(config, items):
    """AI 生成的草稿默认跳过，评审后通过 RUN_GENERATED_TESTS=true 显式运行。"""
    if os.getenv("RUN_GENERATED_TESTS", "").strip().lower() in {"1", "true", "yes", "on"}:
        return
    skip_generated = pytest.mark.skip(
        reason="AI 生成用例默认跳过；评审后设置 RUN_GENERATED_TESTS=true 运行"
    )
    for item in items:
        if item.get_closest_marker("generated"):
            item.add_marker(skip_generated)


def pytest_sessionstart(session):
    from api.settings import get_settings

    try:
        print(f"\n[api] {get_settings().describe()}")
    except Exception as exc:  # 配置异常不应阻断收集，具体测试会给出更明确的错误
        print(f"\n[api] 配置加载失败: {type(exc).__name__}: {exc}")
