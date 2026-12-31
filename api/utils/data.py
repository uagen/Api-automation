"""测试数据辅助函数与 YAML 用例加载。"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import yaml


def unique_suffix() -> str:
    """短唯一后缀，用于用户名、订单号等测试数据。"""
    return uuid.uuid4().hex[:12]


def unique_email(prefix: str = "api_test") -> str:
    return f"{prefix}_{unique_suffix()}@example.com"


def load_yaml_cases(path: str | Path) -> list[dict[str, Any]]:
    """从 YAML 文件加载数据驱动测试用例列表。

    支持顶层直接为列表，或包含 ``cases`` 列表的对象。
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"测试数据文件不存在：{file_path}")

    raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        cases = raw.get("cases")
    else:
        cases = raw

    if not isinstance(cases, list) or not cases:
        raise ValueError(f"测试数据文件格式无效，应为非空列表或含 cases 列表的对象：{file_path}")

    for index, item in enumerate(cases):
        if not isinstance(item, dict):
            raise ValueError(f"测试数据第 {index} 项必须是对象：{file_path}")
    return cases
