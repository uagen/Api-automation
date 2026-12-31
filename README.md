# API Automation Framework

[![CI](https://github.com/uagen/Api-automation/actions/workflows/ci.yml/badge.svg)](https://github.com/uagen/Api-automation/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.13-blue)
![pytest](https://img.shields.io/badge/pytest-9.x-0A9EDC)
![Schemathesis](https://img.shields.io/badge/schemathesis-4.x-4B32C3)
[![License](https://img.shields.io/badge/license-MITNC--1.1-orange)](LICENSE)

> 基于 **pytest + httpx + Pydantic v2 + Schemathesis 4** 的接口自动化测试框架。

用 OpenAPI/Swagger 自动生成契约测试，用 pytest 手写业务场景，用 Pydantic 校验响应模型，用 Allure 输出报告。

> 当前状态：框架骨架已搭建，依赖已锁定，已通过本地 mock API 自检。  
> 接入真实环境只需配置 `.env` 和 OpenAPI 文档。

---

## 目录

- [1. 特性](#1-特性)
- [2. 技术栈](#2-技术栈)
- [3. 目录结构](#3-目录结构)
- [4. 快速开始](#4-快速开始)
- [5. 配置说明](#5-配置说明)
- [6. 运行测试](#6-运行测试)
- [7. 框架设计](#7-框架设计)
- [8. 编写用例](#8-编写用例)
- [9. CI 集成](#9-ci-集成)
- [10. 安全约定](#10-安全约定)
- [11. 常见问题](#11-常见问题)
- [12. 常用命令速查](#12-常用命令速查)
- [13. AI 辅助生成（跨 agent）](#13-ai-辅助生成跨-agent)

---

## 1. 特性

| 能力 | 说明 |
| --- | --- |
| 契约测试 | Schemathesis 读取 OpenAPI，自动生成参数、边界、响应 Schema、状态码检查 |
| 业务测试 | pytest + httpx 手写，承接 PRD 中的业务规则、权限、幂等和异常分支 |
| 状态流转 | Schemathesis stateful，默认关闭，只在隔离环境启用 |
| 响应校验 | Pydantic v2 模型，支持别名、额外字段限制、金额 Decimal |
| 统一客户端 | 连接池、超时、鉴权、日志统一在 `ApiClient` 中维护 |
| 登录与 token | 支持直接提供 token 或通过登录接口获取 |
| 报告 | pytest-html + Allure，请求/响应可挂附件 |
| 安全默认 | 契约默认只测 GET；写操作和 stateful 必须显式开启 |
| 可跳过 | 未配置 API 或 OpenAPI 时自动 skip，不会误请求未知环境 |
| AI 辅助生成 | 跨 agent 流水线：Swagger + PRD → 测试点 → pytest 草稿，每阶段人工审批 |

---

## 2. 技术栈

| 组件 | 版本 | 用途 |
| --- | --- | --- |
| Python | 3.11+（推荐 3.13） | 运行环境 |
| pytest | 9.1.1 | 用例组织、fixture、标记、并行 |
| httpx | 0.29.0 | HTTP 客户端 |
| Pydantic | 2.14.4 | 响应建模与校验 |
| Schemathesis | 4.36.0 | OpenAPI 契约与状态机测试 |
| Hypothesis | 6.173.2 | Schemathesis 的生成引擎 |
| Allure | 2.16.2 | 测试报告 |
| pytest-html | 4.2.0 | HTML 报告 |
| openapi-spec-validator | 0.9.0 | OpenAPI 合法性校验 |
| datamodel-code-generator | 0.111.0 | OpenAPI → Pydantic 模型 |
| Jinja2 | 3.1.6 | AI 生成用例模板渲染 |
| jsonschema | 4.26.0 | 测试点 Schema 校验 |
| python-docx | 1.2.0 | 读取 .docx 需求文档 |
| pypdf | 7.3.1 | 读取 .pdf 需求文档 |

完整依赖见 [`requirements.txt`](requirements.txt)。

---

## 3. 目录结构

```text
Api-automation/
├── api/
│   ├── client.py                 # httpx 客户端封装
│   ├── settings.py               # 配置加载（环境变量 > YAML > 默认值）
│   ├── schemathesis_loader.py    # OpenAPI 加载 + base_url 注入
│   ├── fixtures/
│   │   ├── settings.py           # api_settings
│   │   ├── auth.py               # api_token / auth_headers
│   │   └── client.py             # api_client
│   ├── schemas/
│   │   └── manual.py             # 手写业务模型
│   └── utils/
│       ├── data.py               # 唯一测试数据
│       └── reporting.py          # Allure 附件
├── config/
│   ├── environments/
│   │   └── dev.yaml              # 环境配置
│   └── openapi/                  # OpenAPI 文件目录
├── ai_testgen/                   # 跨 agent 测试生成 CLI（状态机 + 校验 + 渲染）
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── prd_loader.py
│   ├── state.py
│   ├── spec_index.py
│   ├── test_points.py
│   ├── render.py
│   ├── validators.py
│   ├── schemas/test_points.schema.json
│   └── templates/test_case.py.j2
├── docs/ai-testgen/WORKFLOW.md   # 跨 agent 工作流规范
├── prompts/                      # 给 agent 的分阶段提示词
│   ├── 01-spec-review.md
│   ├── 02-test-points.md
│   └── 03-case-review.md
├── scripts/
│   ├── validate_spec.py          # 校验 OpenAPI
│   └── generate_models.py        # 生成 Pydantic 模型
├── test_cases/
│   └── api/
│       ├── test_health.py        # 健康检查冒烟
│       ├── test_contract.py      # 契约测试（默认只读）
│       ├── test_business_example.py  # 业务用例模板
│       ├── test_stateful.py      # 状态流转（默认关闭）
│       └── generated/
│           └── <project>/        # 按项目保存审核通过的 AI 生成用例
├── tests/
│   └── unit/                     # 框架与 ai_testgen 自身单元测试
├── work/api-testgen/<project>/<run-id>/  # 过程产物（gitignore，含 state.json）
├── AGENTS.md                     # 跨 agent 统一入口与硬规则
├── CLAUDE.md                     # Claude Code 入口（指向 AGENTS.md）
├── conftest.py                   # fixture 注册与标记
├── pytest.ini                    # pytest 配置
├── requirements.txt              # 依赖锁定
├── .env.example                  # 环境变量模板
└── README.md
```

---

## 4. 快速开始

### 4.1 创建虚拟环境并安装依赖

Windows PowerShell：

```powershell
cd F:\TinyTrader\Api-automation

py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果目录下已经有 `.venv`，直接安装依赖即可：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

验证：

```powershell
.\.venv\Scripts\python.exe -m pytest --version
.\.venv\Scripts\schemathesis.exe --version
```

### 4.2 配置环境变量

```powershell
Copy-Item .env.example .env
```

编辑 `.env`，至少填写：

```dotenv
# 被测服务（禁止填生产）
API_BASE_URL=https://api-dev.example.com

# OpenAPI：URL 优先；没有 URL 就用本地文件
API_OPENAPI_URL=https://api-dev.example.com/openapi.json
# API_OPENAPI_PATH=config/openapi/api.yaml

# 鉴权二选一
API_TOKEN=your-token
# 或
# API_USERNAME=api_test_user
# API_PASSWORD=your-password
# API_LOGIN_PATH=auth/login
```

### 4.3 放入并校验 OpenAPI

如果使用本地文件，把 Swagger/OpenAPI 放到：

```text
config/openapi/api.yaml
```

然后校验：

```powershell
.\.venv\Scripts\python.exe scripts\validate_spec.py config\openapi\api.yaml
```

成功输出类似：

```text
[PASS] 合法 OpenAPI 文档：config/openapi/api.yaml
       title='Your API'
       version=3.0.3
       paths=42, operations=87
```

### 4.4 运行冒烟

```powershell
.\.venv\Scripts\python.exe -m pytest test_cases\api -m smoke -v
```

健康检查默认请求 `GET {API_BASE_URL}/{API_HEALTH_PATH}`，路径可通过 `API_HEALTH_PATH` 修改。

### 4.5 运行契约测试

```powershell
.\.venv\Scripts\python.exe -m pytest test_cases\api\test_contract.py -v
```

默认只对 `GET` 生成请求。写操作必须显式开启，见 [配置说明](#5-配置说明)。

---

## 5. 配置说明

配置优先级：

```text
环境变量 > config/environments/<env>.yaml > 内置默认值
```

环境选择：

```text
API_ENV > TEST_ENV > dev
```

### 5.1 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `API_ENV` | `dev` | 对应 `config/environments/<env>.yaml` |
| `API_BASE_URL` | 空 | 被测服务地址，不要填生产 |
| `API_OPENAPI_URL` | 空 | OpenAPI 文档 URL，优先使用 |
| `API_OPENAPI_PATH` | `config/openapi/api.yaml` | 本地 OpenAPI 文件 |
| `API_TIMEOUT` | `10` | 请求总超时（秒） |
| `API_VERIFY_TLS` | `true` | 是否校验 TLS 证书 |
| `API_HEALTH_PATH` | `health` | 冒烟健康检查路径 |
| `API_EXAMPLE_PATH` | 空 | 业务用例模板使用的接口路径 |
| `API_TOKEN` | 空 | 直接提供 Bearer token |
| `API_LOGIN_PATH` | `auth/login` | 登录接口路径 |
| `API_LOGIN_METHOD` | `POST` | 登录接口方法 |
| `API_USERNAME` | 空 | 登录账号 |
| `API_PASSWORD` | 空 | 登录密码 |
| `API_LOGIN_USERNAME_FIELD` | `username` | 登录请求用户名 key |
| `API_LOGIN_PASSWORD_FIELD` | `password` | 登录请求密码 key |
| `API_TOKEN_JSON_PATH` | `access_token` | token 在响应 JSON 中的点号路径 |
| `API_CONTRACT_MAX_EXAMPLES` | `50` | 每个 operation 生成用例数 |
| `API_ALLOW_WRITE_OPERATIONS` | `false` | 允许契约测试生成写请求 |
| `API_ENABLE_STATEFUL` | `false` | 启用状态流转 |

### 5.2 安全开关

| 开关 | 默认 | 打开后会发生什么 |
| --- | --- | --- |
| `API_ALLOW_WRITE_OPERATIONS` | `false` | 契约测试会发送 `POST/PUT/PATCH/DELETE`，可能修改数据 |
| `API_ENABLE_STATEFUL` | `false` | 状态机会自动串联创建、查询、修改、删除流程 |

**这两个开关只允许在隔离测试环境打开，禁止指向生产。**

### 5.3 登录方式

方式一：直接给 token

```dotenv
API_TOKEN=eyJhbGciOi...
```

方式二：登录接口

```dotenv
API_USERNAME=api_test_user
API_PASSWORD=your-password
API_LOGIN_PATH=auth/login
API_LOGIN_METHOD=POST
API_LOGIN_USERNAME_FIELD=username
API_LOGIN_PASSWORD_FIELD=password
API_TOKEN_JSON_PATH=access_token
```

如果 token 在响应中的路径是嵌套的，例如：

```json
{"data": {"token": "xxx"}}
```

则设置：

```dotenv
API_TOKEN_JSON_PATH=data.token
```

---

## 6. 运行测试

### 6.1 按标记运行

pytest 标记：

| 标记 | 含义 |
| --- | --- |
| `api` | 所有 API 测试 |
| `contract` | OpenAPI 契约测试 |
| `smoke` | 冒烟测试 |
| `example` | 业务用例模板 |
| `stateful` | 状态流转 |
| `destructive` | 会修改数据的用例 |
| `generated` | AI 生成的测试草稿（默认跳过，设置 `RUN_GENERATED_TESTS=true` 后运行） |
| `needs_review` | 需要人工确认预期的生成用例 |
| `requirement` | 关联需求编号（如 `@pytest.mark.requirement("PRD-001")`） |

示例：

```powershell
# 框架与 ai_testgen 单元测试
.\.venv\Scripts\python.exe -m pytest tests\unit -v

# 冒烟
.\.venv\Scripts\python.exe -m pytest test_cases\api -m smoke -v

# 契约
.\.venv\Scripts\python.exe -m pytest test_cases\api -m contract -v

# 排除破坏性用例
.\.venv\Scripts\python.exe -m pytest test_cases\api -m "api and not destructive" -v

# 全部
.\.venv\Scripts\python.exe -m pytest test_cases\api -v
```

### 6.2 并行与超时

```powershell
.\.venv\Scripts\python.exe -m pytest test_cases\api -n auto --timeout=60
```

注意：契约测试会生成大量请求，共享测试环境不要开高并发。

### 6.3 报告

```powershell
.\.venv\Scripts\python.exe -m pytest test_cases\api `
  --html=reports\report.html --self-contained-html `
  --alluredir=reports\allure_results

allure serve reports\allure_results
```

`allure` 命令需要单独安装 Allure Commandline。

---

## 7. 框架设计

### 7.1 测试分层

| 层级 | 来源 | 实现 | 建议频率 |
| --- | --- | --- | --- |
| L1 契约/Schema | OpenAPI | Schemathesis 自动生成 | 每次 PR |
| L2 业务场景 | PRD | pytest + httpx 手写 | 每次 PR 或每日 |
| L3 状态/生命周期 | OpenAPI + PRD | Schemathesis stateful | 每日 |
| L4 异常/权限/并发 | PRD + 经验 | pytest 手写 | 每日/每周 |

### 7.2 fixture

| fixture | 作用域 | 说明 |
| --- | --- | --- |
| `api_settings` | session | 加载配置 |
| `api_token` | session | 直接 token 或登录获取 |
| `auth_headers` | session | 生成 `Authorization` 头 |
| `api_client` | session | 复用 HTTP 连接（携带 token） |
| `unauth_api_client` | session | 无鉴权客户端（不触发登录，用于健康检查与 401 用例） |

### 7.3 客户端

`api/client.py` 的 `ApiClient`：

- `base_url` 统一带末尾 `/`
- 请求路径不以 `/` 开头
- 统一超时、TLS 校验、重定向
- 统一 `Authorization` 头
- 响应日志只记录方法、URL、状态码，不记录 body
- `raise_for_status()` 默认开启，业务断言自行编写

### 7.4 OpenAPI 加载

`api/schemathesis_loader.py`：

- URL 优先，其次本地文件
- 自动把 `API_BASE_URL` 注入 Schemathesis 配置
- 加载失败不抛异常，由测试转为 skip，避免收集阶段中断
- 本地文件不存在时给出明确提示

---

## 8. 编写用例

### 8.1 新增一个业务域

以「订单」为例：

1. 把 OpenAPI 放到 `config/openapi/order.yaml`。
2. 生成模型（可选）：

   ```powershell
   .\.venv\Scripts\python.exe scripts\generate_models.py `
     config\openapi\order.yaml `
     api\schemas\generated.py
   ```

3. 新建 `test_cases/api/test_order_business.py`。
4. 使用 `api_client` 写业务场景。
5. 需要修改数据时加 `@pytest.mark.destructive`，并确保有清理逻辑。

### 8.2 业务用例示例

```python
import pytest

from api.schemas.manual import Order
from api.utils.reporting import attach_response


@pytest.mark.api
def test_create_then_query_order(api_client):
    created = api_client.post(
        "orders",
        json={"symbol": "BTCUSDT", "side": "BUY", "amount": "0.01"},
    )
    order_id = created.json()["orderId"]

    queried = api_client.get(f"orders/{order_id}")
    attach_response(queried, "query order")

    order = Order.model_validate(queried.json())
    assert order.order_id == order_id
    assert order.status == "NEW"
```

业务用例至少覆盖：

- 正常创建、查询、修改、取消
- 必填缺失、类型错误、边界值
- 未登录、无权限、token 过期
- 重复提交、幂等
- 金额精度、状态非法跳转
- 删除后不可查询

### 8.3 契约测试

`test_cases/api/test_contract.py` 默认只测 GET：

```python
@schema.include(method="GET").parametrize()
@hypothesis_settings(max_examples=50, deadline=None)
def test_get_contract(case, auth_headers):
    case.call_and_validate(headers=auth_headers)
```

只测指定 operation：

```python
@schema.include(operation_id="create_order_orders_post").parametrize()
def test_create_order_contract(case, auth_headers):
    case.call_and_validate(headers=auth_headers)
```

生成量：

```python
@hypothesis_settings(max_examples=100, deadline=None)
```

### 8.4 状态流转

```dotenv
API_ENABLE_STATEFUL=true
API_TOKEN=your-token
```

```powershell
.\.venv\Scripts\python.exe -m pytest test_cases\api\test_stateful.py -v
```

状态机当前只读取 `API_TOKEN`，不执行登录，避免收集阶段产生副作用。

### 8.5 Pydantic 模型

手写模型放在 `api/schemas/manual.py`：

```python
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    order_id: int = Field(alias="orderId")
    symbol: str
    amount: Decimal
    status: str
```

生成模型不要手改；业务约束放到 `manual.py`。

---

## 9. CI 集成（GitHub Actions）

仓库内置两条 GitHub Actions 工作流（均配置最小权限 `permissions: contents: read`、`concurrency` 防重复执行及报告 artifact 留存 14 天）：

| 工作流 | 文件 | 触发方式 | 职责 |
| --- | --- | --- | --- |
| **CI** | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | PR / push 到 `main` | 语法检查 + CLI 冒烟 + API 用例收集 + Python `3.11 / 3.13` 矩阵运行 `tests/unit/`，输出 Step Summary 并归档 HTML/JUnit 报告 |
| **API Contract Tests** | [`.github/workflows/api-contract.yml`](.github/workflows/api-contract.yml) | 手动 `workflow_dispatch` / 每日定时（仅在配置 `vars.API_BASE_URL` 时触发） | 强制只读（锁定写操作与 stateful 为 `false`），校验 OpenAPI 并执行契约/冒烟测试，归档 HTML / JUnit / Allure 原始结果 |

### 手动演示契约测试

1. 打开仓库 **Actions → API Contract Tests → Run workflow**。
2. 默认 `mode=demo` 会指向公开缺陷靶场 `https://example.schemathesis.io`（`max_examples=5`），完成后可在 **Summary** 查看统计表并在 **Artifacts** 下载 `api-report.html` 与 `allure-results`。

### 接入私有测试环境

在仓库 **Settings → Secrets and variables → Actions** 中配置：
- **Variables**：`API_BASE_URL`、`API_OPENAPI_URL`
- **Secrets**：`API_TOKEN`（如需鉴权）

本地复现 CI 报告命令：

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit -v `
  --junitxml=reports\unit-junit.xml `
  --html=reports\unit-report.html --self-contained-html
```

---

## 10. 安全约定

- 禁止指向生产环境。
- 写操作必须显式开启，并使用独立测试账号。
- `.env`、token、Cookie 不提交仓库、不贴缺陷单。
- Allure 附件不要包含 Authorization、密码、身份证、手机号。
- 自动生成的契约用例不能替代 PRD 业务用例。
- 测试数据使用唯一前缀，结束时清理。
- 失败先分类：**spec 错 / 后端错 / 环境错 / 鉴权错 / 脚本错**，再决定是否提缺陷。

---

## 11. 常见问题

### Q1：所有用例都 skip？

检查：

1. `.env` 是否存在；
2. `API_BASE_URL` 是否填写；
3. `API_OPENAPI_URL` 或 `API_OPENAPI_PATH` 是否有效；
4. 启动日志里的 `[api]` 行是否显示“未配置”。

未配置时 skip 是预期行为。

### Q2：契约测试 skip，提示 OpenAPI 文件不存在？

```text
OpenAPI 文件不存在：...\config\openapi\api.yaml
```

把文件放到该路径，或改用 `API_OPENAPI_URL`。

### Q3：401 / 403？

- `API_TOKEN` 是否过期；
- 登录账号是否有权限；
- `API_LOGIN_PATH` 和字段名是否正确；
- token 是否在 `API_TOKEN_JSON_PATH` 指定的位置。

### Q4：422 很多？

自动生成的请求违反了业务约束，通常是：

- OpenAPI 没有写清楚枚举、范围、格式；
- 后端校验比 spec 更严格。

先确认 spec，再决定改文档还是加 hook。

### Q5：500 很多？

先看服务日志，区分：

- 后端真实缺陷；
- 测试数据不合法；
- 环境未就绪；
- spec 与实际接口不一致。

### Q6：契约测试把环境写脏了？

默认只测 GET。如果打开了 `API_ALLOW_WRITE_OPERATIONS`，请：

- 使用隔离环境；
- 使用专用测试账号；
- 只对白名单 operation 开启；
- 增加清理逻辑。

### Q7：Windows 控制台中文乱码？

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

### Q8：`allure` 命令不存在？

`allure-pytest` 只是 pytest 插件，`allure serve` 需要单独安装 Allure Commandline。

---

## 12. 常用命令速查

```powershell
# 安装
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 校验 OpenAPI
.\.venv\Scripts\python.exe scripts\validate_spec.py config\openapi\api.yaml

# 生成 Pydantic 模型
.\.venv\Scripts\python.exe scripts\generate_models.py `
  config\openapi\api.yaml api\schemas\generated.py

# 框架与 ai_testgen 单元测试
.\.venv\Scripts\python.exe -m pytest tests\unit -v

# 冒烟
.\.venv\Scripts\python.exe -m pytest test_cases\api -m smoke -v

# 契约
.\.venv\Scripts\python.exe -m pytest test_cases\api -m contract -v

# 全部
.\.venv\Scripts\python.exe -m pytest test_cases\api -v

# 并行 + 超时
.\.venv\Scripts\python.exe -m pytest test_cases\api -n auto --timeout=60

# 报告
.\.venv\Scripts\python.exe -m pytest test_cases\api `
  --html=reports\report.html --self-contained-html `
  --alluredir=reports\allure_results
allure serve reports\allure_results
```

---

## 13. AI 辅助生成（跨 agent）

本框架内置与具体 agent 无关的测试生成流水线，产物按项目隔离在 `work/api-testgen/<project>/<run-id>/`，审批门禁由 `python -m ai_testgen` 代码强制执行（未 `approve` 无法进入下一阶段；`validate` 后修改文件会失效需重跑校验）。

流程概览：

```text
init → spec → (人工 approve) → 测试点 YAML → points → (人工 approve)
  → render → 评审补充断言 → validate → (人工 approve) → publish
  → test_cases/api/generated/<project>/
```

完整规范、命令、阶段产物与 agent 入口见：
- [`AGENTS.md`](AGENTS.md)（统一入口与硬规则；Claude Code 可经由 [`CLAUDE.md`](CLAUDE.md) 跳转）
- [`docs/ai-testgen/WORKFLOW.md`](docs/ai-testgen/WORKFLOW.md)（完整操作手册）

生成用例默认带 `@pytest.mark.generated` 跳过，评审发布后通过 `$env:RUN_GENERATED_TESTS = "true"` 显式运行。

---

## 验证记录

- 依赖安装与 `pip check`：通过。
- Python 文件编译检查：通过。
- 未配置环境时：6 个用例全部 skip（预期）。
- 本地 mock API 自检：健康检查、GET 契约、业务用例、登录获取 token 全部通过（3 passed, 2 skipped）。
- OpenAPI 校验脚本：通过。
- Pydantic 模型生成脚本：通过。
- 写操作契约与 stateful：已验证可启用、可收集，默认关闭。
- 跨 agent AI 流水线自检：`init → spec → approve → points → approve → render → validate → approve → publish` 全流程通过；门禁拦截（未审批执行下游命令、未知 operationId、写操作未标 destructive、未 validate 先 approve）均按预期失败；发布后的生成用例在 mock 服务上 `2 passed, 1 skipped`（skip 为 `needs_human_review` 用例）。

---

## 许可证

本项目采用 **MIT + No Capture License (MITNC-1.1)**（`LicenseRef-MITNC-1.1`，源码可用许可），详见 [`LICENSE`](LICENSE)。

- 普通个人与商业用户可按 MIT 风格自由使用、修改与分发；
- 限制满足 Section 2(a) 不对称限制或 VIP 门控条件的 AI 实验室/排除方进行抓取、训练等使用；
- 依据 Section 2(d)，独立非排除方用户仍可将代码用于自己的本地/第三方 AI 编程工具会话推理（仅限临时推理，不授予训练/留存权利）。
