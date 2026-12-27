"""ai_testgen.spec_index 单元测试。"""

from __future__ import annotations

import pytest

from ai_testgen import spec_index, state as state_mod


def test_swagger2_body_ref_and_path_level_param_preserved():
    spec = {
        "swagger": "2.0",
        "info": {"title": "Example Swagger 2", "version": "1.0"},
        "definitions": {
            "OrderBody": {
                "type": "object",
                "required": ["symbol"],
                "properties": {"symbol": {"type": "string"}},
            }
        },
        "parameters": {
            "RefOrderBody": {
                "in": "body",
                "name": "body",
                "required": True,
                "schema": {"$ref": "#/definitions/OrderBody"},
            }
        },
        "paths": {
            "/orders": {
                "parameters": [{"$ref": "#/parameters/RefOrderBody"}],
                "post": {
                    "operationId": "create_order",
                    "responses": {"201": {"description": "created"}},
                },
            }
        },
    }

    catalog = spec_index.build_catalog(spec)
    op = catalog["operations"][0]
    assert op["request_body"] is not None
    assert op["request_body"]["required"] is True
    schema = op["request_body"]["content"]["application/json"]["schema"]
    assert schema["required"] == ["symbol"]
    assert "symbol" in schema["properties"]


def test_fallback_operation_id_collision_is_disambiguated():
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "Example", "version": "1.0"},
        "paths": {
            "/users/{id}": {
                "get": {"responses": {"200": {"description": "ok"}}},
            },
            "/users/id": {
                "get": {"responses": {"200": {"description": "ok"}}},
            },
        },
    }

    catalog = spec_index.build_catalog(spec)
    ids = [op["operation_id"] for op in catalog["operations"]]
    assert len(ids) == 2
    assert len(set(ids)) == 2


def test_explicit_duplicate_operation_id_still_raises():
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "Example", "version": "1.0"},
        "paths": {
            "/a": {"get": {"operationId": "dup", "responses": {"200": {"description": "ok"}}}},
            "/b": {"get": {"operationId": "dup", "responses": {"200": {"description": "ok"}}}},
        },
    }

    with pytest.raises(state_mod.TestgenError, match="operationId 重复"):
        spec_index.build_catalog(spec)


def test_resolve_refs_handles_bad_pointer_and_depth_limit():
    bad = {"$ref": "#/components/items/not_an_int"}
    assert spec_index.resolve_refs(bad, {"components": {"items": [1]}}) == {
        "$ref": "#/components/items/not_an_int",
        "_unresolved": "invalid ref",
    }

    deep = {"a": 1}
    node = deep
    for _ in range(spec_index.MAX_REF_DEPTH + 5):
        node["next"] = {"x": 1}
        node = node["next"]

    resolved = spec_index.resolve_refs(deep, deep)
    assert "_unresolved" in str(resolved)
