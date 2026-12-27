"""加载 OpenAPI 文档并应用运行配置。"""

from __future__ import annotations

import json
from urllib.parse import urlsplit

import httpx
import schemathesis
import yaml

from api.settings import ApiSettings


def _same_origin(url_a: str, url_b: str) -> bool:
    if not url_a or not url_b:
        return False
    a = urlsplit(url_a)
    b = urlsplit(url_b)
    return bool(a.scheme and a.netloc and (a.scheme, a.netloc) == (b.scheme, b.netloc))


def _load_remote_spec(settings: ApiSettings) -> dict:
    headers: dict[str, str] = {"Accept": "application/json, application/yaml;q=0.9, */*;q=0.8"}
    if settings.token and _same_origin(settings.openapi_url, settings.base_url):
        headers["Authorization"] = f"Bearer {settings.token}"

    response = httpx.get(
        settings.openapi_url,
        headers=headers,
        timeout=settings.timeout,
        verify=settings.verify_tls,
        follow_redirects=True,
    )
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").lower()
    if "json" in content_type or settings.openapi_url.lower().endswith(".json"):
        spec = json.loads(response.text)
    else:
        try:
            spec = json.loads(response.text)
        except json.JSONDecodeError:
            spec = yaml.safe_load(response.text)
    if not isinstance(spec, dict):
        raise ValueError("远程 OpenAPI 文档顶层必须是对象")
    return spec


def load_schema(settings: ApiSettings):
    """返回 (schema, error)。

    - URL 优先，其次本地文件。
    - 远程 URL 先按 settings.timeout / settings.verify_tls 下载，再交给 Schemathesis。
    - 本地文件必须显式提供 API_BASE_URL，否则 Schemathesis 无法确定请求地址。
    - 加载失败不抛出，由调用方决定 skip 还是 fail。
    """
    if (
        not settings.openapi_url
        and settings.openapi_path is not None
        and not settings.openapi_path.exists()
    ):
        return None, f"OpenAPI 文件不存在：{settings.openapi_path}"

    source = settings.openapi_source
    if not source:
        return None, "未配置 OpenAPI 文档（API_OPENAPI_URL 或 API_OPENAPI_PATH）"

    if not settings.base_url:
        return None, "未配置 API_BASE_URL"

    try:
        if source.startswith(("http://", "https://")):
            raw_spec = _load_remote_spec(settings)
            schema = schemathesis.openapi.from_dict(raw_spec)
        else:
            schema = schemathesis.openapi.from_path(source)

        schema.config.update(
            base_url=settings.base_url,
            tls_verify=settings.verify_tls,
            request_timeout=settings.timeout,
        )
        return schema, None
    except Exception as exc:  # noqa: BLE001 - 收集阶段需要把错误转成 skip 原因
        return None, f"{type(exc).__name__}: {exc}"
