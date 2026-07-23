# Design: Job Posting Collector

## Goals

- 自动采集北京地区目标公司招聘官网的软件开发岗位
- 还原发布日期（解析/推断/first_seen 多策略 + 来源溯源）
- 数据可查询、可去重、可追溯历史变化
- adapter 足够简单，能批量写、易修复

## Non-Goals

- 不做投递/简历管理
- 不做薪资提取、JD 摘要等 NLP（留待后续）
- 不做反爬绕过 — robots.txt 或 ToS 明确禁止的站点不接入
- 不做 web UI（v1 仅 CLI/SQL）
- 不覆盖北京以外城市（v2 再扩）

## Architecture

```
┌──────────────────────────────────────────────────┐
│  Windows Task Scheduler  →  collector run         │
└────────────────────┬─────────────────────────────┘
                     │
       ┌─────────────▼──────────────┐
       │  CollectionRunner           │
       │  ├─ APScheduler (并发≤4)    │
       │  └─ 重试/超时/告警           │
       └─────────────┬──────────────┘
                     │
   ┌─────────────────▼──────────────────┐
   │  AdapterRegistry                    │
   │  路由 company.adapter_type →         │
   │  ├─ self_built（字节/百度/...）      │
   │  ├─ moka                            │
   │  ├─ beisen                          │
   │  ├─ feishu_recruit                  │
   │  ├─ workday（外企）                 │
   │  └─ custom_<name>                   │
   └─────────────────┬──────────────────┘
                     │
   ┌─────────────────▼──────────────┐
   │  HttpClient 池                  │
   │  ├─ httpx（默认）                │
   │  └─ Playwright（SPA 懒加载）     │
   └─────────────────┬──────────────┘
                     │
   ┌─────────────────▼──────────────┐
   │  Normalizer + SDE Filter         │
   │  字段映射 + 白/黑名单过滤         │
   └─────────────────┬──────────────┘
                     │
   ┌─────────────────▼──────────────┐
   │  DateExtractor（5 层降级）       │
   └─────────────────┬──────────────┘
                     │
   ┌─────────────────▼──────────────┐
   │  Storage                        │
   │  ├─ upsert job_posting           │
   │  ├─ job_snapshot（字段变化）     │
   │  └─ collection_run（运行记录）   │
   └────────────────────────────────┘
```

## Key Decisions

### 1. Adapter pattern over generic scraper
每家公司招聘页结构差异极大（字段、URL 模式、是否 SPA）。统一 JobAdapter 接口让新增公司成本恒定；Moka/北森/飞书/Workday 等通用平台一个 adapter 类覆盖多家公司。

```python
class JobAdapter(Protocol):
    company_id: int
    adapter_config: dict
    
    async def fetch_job_listings(
        self, location_filter: str | None = None
    ) -> AsyncIterator[RawJobPosting]: ...
    
    async def fetch_detail(self, job: RawJobPosting) -> RawJobPosting | None: ...
```

### 2. City filter at fetch + post-filter
- **fetch 层**：若 adapter_config 支持 `city_param`（如 Moka 的 `city=北京`），传给站点 API 减少抓取量
- **post-filter 层**：所有结果入库前再用 Normalizer 校验 location 包含"北京"（应对部分站点不支持过滤）
- company 表的 `cities` 字段决定该公司是否进入北京 v1 启用列表

### 3. SQLite WAL over Postgres for v1
单机运行，写入吞吐够用（每天万条级），WAL 支持并发读。schema 兼容 PG，未来迁移成本 ≤ 1 天。DB 文件路径：`D:\projects\jobSearch\collector\data\jobs.db`。

### 4. httpx first, Playwright lazy
默认 httpx 直拉 HTML/JSON（快、便宜）。检测到以下信号切换 Playwright：
- HTML body 是空壳（`<div id="app"></div>` + `<script>` 引用）
- 响应是 SPA 框架特征（`__NEXT_DATA__`、`window.__INITIAL_STATE__`）
- adapter_config 显式标注 `requires_js=True`

Playwright 单浏览器实例 + 页面池，预热避免冷启动。

### 5. Date extraction: layered, with provenance

| 层 | 策略 | 字段来源 | published_at_source |
|----|------|---------|-----|
| 1 | 列表/详情页显式日期 | "2024-03-15"、"2024/03/15" | `listed` |
| 2 | 相对时间解析 | "3天前"、"1周前"、"2小时前" | `inferred_relative` |
| 3 | ATS API 元数据 | Moka/北森 JSON 的 `createTime` / `publishDate` | `api_metadata` |
| 4 | URL/Job ID 编码 | `job-2024-03-15-12345` 模式 | `url_pattern` |
| 5 | first_seen（兜底） | 当前抓取时间 | `first_seen` |

每层按顺序尝试，命中即停。`published_at_source` 记录哪一层成功，便于后续校准（如发现 `first_seen` 占比过高，说明该站点需要重点优化）。

**降级链**：尝试 1→2→3→4，全失败则用 5（first_seen），`published_at` 字段保持 NULL。

### 6. Software dev filter: whitelist + blacklist

**白名单关键字**（title 或 department 命中即收入；大小写不敏感）：
- 角色：后端、前端、全栈、算法、机器学习、深度学习、NLP、CV、推荐、数据、搜索、iOS、Android、客户端、测试、QA、运维、DevOps、SRE、安全、DBA、大数据、嵌入式、固件、驱动、中间件、架构师、技术经理、技术研发、CTO
- 技术栈：Java、Python、Go、Golang、C++、C#、Rust、JavaScript、TypeScript、Kotlin、Swift、Scala、Ruby、PHP、Node.js、React、Vue、Angular、Spring、Django、Flask

**黑名单关键字**（title 命中即排除，即使白名单命中；除非另配）：
- 销售、市场、商务、BD、运营、产品（但允许"技术产品经理"、"AI 产品经理"）、UI、UX、交互、视觉、设计（但允许"研发设计"、"系统设计"）、HR、招聘、行政、财务、审计、税务、法务、合规、客服、咨询、讲师、教授、医生、医药、医生、运营、内容审核、品牌、公关、政府关系、GR、PR

### 7. Recruitment type filter: social-only

**仅保留社招岗位**，剔除实习岗、校招岗、应届岗。两层防护：

**Fetch 层（首选）**：每家公司配置 careers_url 时优先指向**社招子站**。常见模式：
| 公司类型 | 社招 URL 模式 | 校招 URL（避免） |
|---------|-------------|----------------|
| 字节 | `jobs.bytedance.com` | `campus.bytedance.com` |
| 腾讯 | `careers.tencent.com` | `join.qq.com` |
| 阿里 | `talent.alibaba.com` | `campus.alibaba.com` |
| 百度 | `talent.baidu.com` | `campus.baidu.com` |
| 京东 | `zhaopin.jd.com` | `campus.jd.com` |
| 美团 | `zhaopin.meituan.com` | `campus.meituan.com` |

Moka/北森/飞书等平台通常在 API 中带 `recruit_type` 参数（如 `recruit_type=social`）；adapter_config 携带该参数即可。

**Post-filter 层（兜底）**：基于 title + recruitment_type + employment_type 关键字：
- **title 黑名单扩充**：实习、Intern、校招、校园、Campus、应届、Fresh、Graduate、校招生、校园招聘、毕业生、Trainee、培训生
- **employment_type 排除**：`实习` / `Intern`
- **recruitment_type 排除**：`校招` / `Campus` / `campus_recruit`
- 默认行为：未识别（NULL）的岗位视为社招保留（避免误杀；fetch 层已尽量锁定社招站，残留校招概率低）

### 8. Dedup strategy
- **去重键**：`(company_id, job_id_on_site)`，job_id_on_site 从 URL 路径或 API 响应 ID 提取
- 同 key 多次抓到 → 更新 `last_seen_at`，字段变化（title/location/description 变）写入 `job_snapshot`
- 不同公司不去重（即使同名岗）
- 检测下线：本次列表不含的 active job → 标记 `removed_at`

## Data Model

```sql
CREATE TABLE company (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT,                  -- 大厂/中型/外企/游戏/AI/金融/硬件/电商
  hq_city TEXT,
  cities TEXT,                    -- JSON array：["北京","上海",...]
  careers_url TEXT NOT NULL,
  adapter_type TEXT NOT NULL,     -- self_built / moka / beisen / feishu_recruit / workday / custom_*
  adapter_config JSON,            -- {city_param, requires_js, list_selector, ...}
  enabled BOOLEAN DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE job_posting (
  id INTEGER PRIMARY KEY,
  company_id INTEGER NOT NULL REFERENCES company(id),
  job_id_on_site TEXT NOT NULL,
  title TEXT NOT NULL,
  department TEXT,
  location TEXT,
  job_category TEXT,              -- backend/frontend/algorithm/mobile/qa/devops/...
  recruitment_type TEXT,          -- social/campus/internship；默认 social
  employment_type TEXT,           -- 全职/兼职
  experience TEXT,                -- "3-5年" / "应届"
  education TEXT,
  description TEXT,
  url TEXT NOT NULL,
  published_at DATE,
  published_at_source TEXT,       -- listed/inferred_relative/api_metadata/url_pattern/first_seen
  first_seen_at DATETIME NOT NULL,
  last_seen_at DATETIME NOT NULL,
  removed_at DATETIME,
  raw JSON,                       -- 原始响应（debug）
  UNIQUE(company_id, job_id_on_site)
);

CREATE INDEX idx_jobs_company ON job_posting(company_id, last_seen_at);
CREATE INDEX idx_jobs_published ON job_posting(published_at DESC);
CREATE INDEX idx_jobs_location ON job_posting(location);

CREATE TABLE job_snapshot (
  id INTEGER PRIMARY KEY,
  job_posting_id INTEGER NOT NULL REFERENCES job_posting(id),
  captured_at DATETIME NOT NULL,
  field_changes JSON              -- {"title": {"old": "...", "new": "..."}}
);

CREATE TABLE collection_run (
  id INTEGER PRIMARY KEY,
  company_id INTEGER NOT NULL REFERENCES company(id),
  started_at DATETIME NOT NULL,
  finished_at DATETIME,
  status TEXT,                    -- success/partial/failed
  jobs_added INTEGER DEFAULT 0,
  jobs_updated INTEGER DEFAULT 0,
  jobs_removed INTEGER DEFAULT 0,
  error TEXT,
  adapter_version TEXT            -- adapter 代码版本，便于回溯
);
```

## Adapter Interface (详细)

```python
from typing import AsyncIterator, Protocol
from pydantic import BaseModel

class RawJobPosting(BaseModel):
    job_id_on_site: str
    title: str
    department: str | None = None
    location: str | None = None
    description: str | None = None
    url: str
    raw_published_at: str | None = None   # 原始字符串，由 DateExtractor 解析
    employment_type: str | None = None
    experience: str | None = None
    education: str | None = None
    recruitment_type: str | None = None    # social/campus/internship
    raw: dict                              # 原始响应

class JobAdapter(Protocol):
    company_id: int
    adapter_config: dict
    
    async def fetch_job_listings(
        self, location_filter: str | None = "北京"
    ) -> AsyncIterator[RawJobPosting]: ...
    
    async def fetch_detail(
        self, job: RawJobPosting
    ) -> RawJobPosting | None: ...   # 可选；不实现则返回 None
```

## Adapter 实现模式（以自建站为例）

```python
class BytedanceAdapter(JobAdapter):
    company_id = ...
    adapter_config = {
        "list_url": "https://jobs.bytedance.com/api/v1/search/job/posts",
        "requires_js": False,
        "page_size": 20,
        "city_param": "city_code_0",   # 北京的城市代码
    }
    
    async def fetch_job_listings(self, location_filter=None):
        # 1. 构造请求（POST JSON body）
        # 2. 翻页直到无新数据
        # 3. yield RawJobPosting
```

## Tech Stack

- **Python**：3.11+
- **HTTP**：httpx[http2]
- **HTML 解析**：selectolax（比 BeautifulSoup 快 5x）
- **SPA**：Playwright（chromium）
- **Schema/校验**：pydantic v2
- **ORM**：sqlmodel（SQLAlchemy 封装）
- **DB**：SQLite + WAL，迁移用 alembic
- **调度**：APScheduler（进程内）+ Windows Task Scheduler（外层触发）
- **日志**：structlog → JSON Lines 文件
- **重试**：tenacity（指数退避）
- **测试**：pytest + VCR.py（录制 HTTP fixture）
- **格式化**：ruff + black
- **配置**：pydantic-settings + YAML

## 项目结构

```
D:\projects\jobSearch\collector\
├── pyproject.toml
├── alembic.ini
├── data\
│   ├── jobs.db
│   └── logs\collector-YYYYMMDD.jsonl
├── config\
│   ├── companies.yaml           # 从 companies.md 转换
│   └── settings.yaml
├── src\collector\
│   ├── __init__.py
│   ├── cli.py                   # typer/click CLI 入口
│   ├── models.py                # sqlmodel 表定义
│   ├── runner.py                # CollectionRunner
│   ├── normalizer.py
│   ├── date_extractor.py
│   ├── filters.py               # SDE 白/黑名单
│   ├── adapters\
│   │   ├── base.py              # JobAdapter Protocol
│   │   ├── registry.py
│   │   ├── http_client.py
│   │   ├── playwright_pool.py
│   │   ├── self_built\
│   │   │   ├── bytedance.py
│   │   │   ├── baidu.py
│   │   │   ├── meituan.py
│   │   │   └── ...
│   │   ├── platforms\
│   │   │   ├── moka.py
│   │   │   ├── beisen.py
│   │   │   ├── feishu_recruit.py
│   │   │   └── workday.py
│   │   └── ...
│   ├── storage\
│   │   ├── repository.py
│   │   └── snapshots.py
│   └── query.py                 # 查询接口
└── tests\
    ├── fixtures\vcr\            # 录制的 HTTP fixture
    ├── adapters\test_bytedance.py
    └── ...
```

## Risks

| 风险 | 缓解 |
|------|------|
| 站点改版导致 adapter 失效 | adapter smoke test（CI 跑）+ collection_run.status 监控，连续失败告警 |
| 反爬封锁 IP | 单域名并发 ≤ 2、间隔 ≥ 1s、UA 轮换；不接入 robots.txt 禁止的站点 |
| 发布日期缺失致排序失真 | first_seen 作为下界，published_at_source 暴露数据质量，长期运行后误差收敛 |
| Playwright 资源占用 | 单浏览器池化、SPA 检测后懒加载、超时 30s |
| 北京公司列表动态变化 | company 表 enabled 字段 + `collector init-companies` 可重跑 |
| 公司 careers_url 失效 | 配置时人工核验；adapter 启动时 HEAD 检查 |
| 法律/ToS | 只采公开页面、不登录、不做账号后内容；数据仅个人使用不分发 |
| Windows 任务计划权限 | 用当前用户账户运行，避免 SYSTEM 权限导致 Playwright 路径问题 |
