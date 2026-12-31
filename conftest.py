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
    from api.utils.logging import configure_logging, get_logger

    try:
        log_path = configure_logging()
        logger = get_logger("session")
    except Exception as exc:
        print(f"\n[api] 日志初始化失败: {type(exc).__name__}: {exc}")
        logger = None
        log_path = None

    try:
        desc = get_settings().describe()
        print(f"\n[api] {desc}")
        if logger is not None:
            logger.info("session start: %s (log_file=%s)", desc, log_path)
    except Exception as exc:  # 配置异常不应阻断收集，具体测试会给出更明确的错误
        msg = f"配置加载失败: {type(exc).__name__}: {exc}"
        print(f"\n[api] {msg}")
        if logger is not None:
            logger.error("session start %s", msg)


def pytest_runtest_logreport(report):
    from api.utils.logging import get_logger

    if report.when == "call" or (report.when in {"setup", "teardown"} and report.failed):
        logger = get_logger("test")
        if hasattr(report, "wasxfail"):
            outcome = "XPASS" if report.passed else "XFAIL"
        else:
            outcome = report.outcome.upper()
        duration_ms = getattr(report, "duration", 0.0) * 1000
        if report.failed:
            logger.error("%s %s (%.1fms)", outcome, report.nodeid, duration_ms)
        elif report.skipped:
            logger.info("%s %s (%.1fms)", outcome, report.nodeid, duration_ms)
        else:
            logger.info("%s %s (%.1fms)", outcome, report.nodeid, duration_ms)


def pytest_sessionfinish(session, exitstatus):
    from api.utils.logging import get_logger

    get_logger("session").info(
        "session finish: exitstatus=%s, testscollected=%s",
        exitstatus,
        getattr(session, "testscollected", 0),
    )
