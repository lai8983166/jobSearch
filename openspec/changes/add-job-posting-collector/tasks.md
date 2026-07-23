# Tasks: Job Posting Collector

> 范围：v1 仅覆盖北京（HQ 或分部含北京的公司）。确定性 adapter + Python + 本地 Windows 任务计划。
> 单任务工时估算：每家自建站 adapter 约 3-5h（含 fixture 测试），每个 ATS 平台 adapter 约 8-12h（覆盖多家公司）。

---

## Phase 0：项目初始化（1 天）

- [ ] 0.1 创建 `D:\projects\jobSearch\collector\` 目录与 pyproject.toml（Python 3.11+）
- [ ] 0.2 配置依赖：httpx[http2], selectolax, playwright, pydantic v2, sqlmodel, alembic, apscheduler, structlog, tenacity, typer, pydantic-settings, pytest, vcrpy, ruff, black
- [ ] 0.3 `playwright install chromium`
- [ ] 0.4 配置 ruff + black + pytest（pyproject.toml 段落）
- [ ] 0.5 创建目录结构（src/collector/{adapters,storage}, tests/, config/, data/）
- [ ] 0.6 alembic init + 初始 migration（company, job_posting, job_snapshot, collection_run 表）
- [ ] 0.7 写 `companies.yaml` schema 文档 + 转换脚本：`scripts\md_to_yaml.py` 把 companies.md 解析为 companies.yaml（含 careers_url 占位、adapter_type 推测、**校招 URL 检测告警**）
- [ ] 0.8 在 `init-companies` 中检测 careers_url 是否含 "campus" / "校招" / "join.qq.com" 等校招特征，命中则 WARN 暂不启用该公司

## Phase 1：核心框架（3-4 天）

- [ ] 1.1 定义 `RawJobPosting`、`JobAdapter` Protocol（src/collector/adapters/base.py）
- [ ] 1.2 实现 `HttpClient`（httpx 封装 + tenacity 重试 + UA 轮换 + 限速）
- [ ] 1.3 实现 `PlaywrightPool`（单 chromium 实例 + 页面池 + SPA 检测）
- [ ] 1.4 实现 `AdapterRegistry`：按 company.adapter_type 路由到对应 adapter 类
- [ ] 1.5 实现 `Normalizer`：RawJobPosting → JobPosting 字段映射；job_category 分类（backend/frontend/algorithm/mobile/...）
- [ ] 1.6 实现 `SdeFilter`（filters.py）：白/黑名单关键字 + **社招 only 过滤**（title 黑名单扩充 + recruitment_type/employment_type 兜底），单测覆盖率 ≥ 90%
- [ ] 1.7 实现 `DateExtractor`（date_extractor.py）：5 层降级 + published_at_source 标记，单测覆盖各种日期格式
- [ ] 1.8 实现 `Storage`（storage/repository.py）：upsert + job_snapshot diff
- [ ] 1.9 实现 `CollectionRunner`：编排 单公司抓取流程（registry → adapter → normalizer → filter → date → storage → collection_run 记录）
- [ ] 1.10 配置 structlog：JSON Lines 输出到 `data\logs\collector-YYYYMMDD.jsonl`
- [ ] 1.11 写一个 `EchoAdapter`（mock 实现）跑通端到端 smoke test

## Phase 2：通用 ATS 平台 Adapter（3-4 天，覆盖约 30 家北京公司）

- [ ] 2.1 **MokaAdapter**（app.mokahr.com / 站点变体）
  - [ ] 2.1.1 抓包分析列表 API（通常 `/api/recruitment/v1/jobs/list`）
  - [ ] 2.1.2 实现 fetch_job_listings（支持 city 参数）
  - [ ] 2.1.3 VCR fixture 录制（至少 2 家公司）
  - [ ] 2.1.4 在 companies.yaml 中标记用 Moka 的北京公司（知乎、理想、旷视等，需逐一确认）
- [ ] 2.2 **BeisenAdapter**（北森，api.beisen.com / iyunjob.com 等域名变体）
  - [ ] 2.2.1 抓包分析列表 API（通常 `/api/Candidate/...` 或 `/Position/...`）
  - [ ] 2.2.2 实现 fetch_job_listings
  - [ ] 2.2.3 VCR fixture
  - [ ] 2.2.4 标记北京用北森的公司（度小满、工行软开、中信银行等）
- [ ] 2.3 **FeishuRecruitAdapter**（jobs.feishu.cn）
  - [ ] 2.3.1 分析飞书招聘开放 API 或前端 API
  - [ ] 2.3.2 实现 + fixture
  - [ ] 2.3.3 标记北京用飞书招聘的公司（部分字节系、小米等）
- [ ] 2.4 **WorkdayAdapter**（外企常用 myworkdayjobs.com）
  - [ ] 2.4.1 分析 Workday 公共 API（`/wday/cxs/<tenant>/<app>/jobs`）
  - [ ] 2.4.2 实现 + fixture
  - [ ] 2.4.3 标记北京用 Workday 的外企（微软、SAP 等，需核验）

## Phase 3：自建站 Top 10（5-7 天，每家约 3-5h）

- [ ] 3.1 **BytedanceAdapter**（jobs.bytedance.com）
- [ ] 3.2 **BaiduAdapter**（talent.baidu.com）
- [ ] 3.3 **MeituanAdapter**（zhaopin.meituan.com）
- [ ] 3.4 **JDAdapter**（zhaopin.jd.com）
- [ ] 3.5 **KuaishouAdapter**（zhaopin.kuaishou.com）
- [ ] 3.6 **WeiboAdapter**（hr.weibo.com）
- [ ] 3.7 **360Adapter**（job.edu.360.cn 或 hr.360.cn）
- [ ] 3.8 **ZhihuAdapter**（如非 Moka，则自建；先确认）
- [ ] 3.9 **58Adapter**（tech.58.com 社招站；校招是 campus.58.com，避免）
- [ ] 3.10 **BOSSAdapter**（zhipin.com/about.html 或 careers 子站）

每家 subtask：抓包 → adapter 类 → VCR fixture 测试 → 在 companies.yaml 启用。

## Phase 4：外企招聘站（3-4 天）

- [ ] 4.1 **MicrosoftJobs**（careers.microsoft.com，Workday 或自建）
- [ ] 4.2 **GoogleJobs**（www.google.com/about/careers/applications，自建 SPA）
- [ ] 4.3 **AmazonJobs**（amazon.jobs，自建）
- [ ] 4.4 **OracleJobs**（oracle.com/corporate/careers）
- [ ] 4.5 **IBMJobs**（ibm.com/careers）
- [ ] 4.6 **IntelJobs**（jobs.intel.com）
- [ ] 4.7 **NvidiaJobs**（nvidia.com/careers，Workday）
- [ ] 4.8 **SamsungJobs**（careers.samsung.com 或中国区 careers.samsung.com.cn）
- [ ] 4.9 **SAPJobs**（jobs.sap.com，SuccessFactors）

> 注意：外企招聘站多为全球性，需在 adapter 内加 location_filter=Beijing 并验证效果。

## Phase 5：AI / 自动驾驶 / 金融（3-4 天）

- [ ] 5.1 **ZhipuAdapter**（智谱 AI careers）
- [ ] 5.2 **MoonshotAdapter**（月之暗面）
- [ ] 5.3 **BaichuanAdapter**（百川智能）
- [ ] 5.4 **01AIAdapter**（零一万物）
- [ ] 5.5 **MegviiAdapter**（旷视，若非 Moka）
- [ ] 5.6 **SenseTimeAdapter**（商汤，若非 Moka）
- [ ] 5.7 **LiAutoAdapter**（理想汽车 careers）
- [ ] 5.8 **PonyAiAdapter**（小马智行）
- [ ] 5.9 **DuXiaoManAdapter**（度小满）

## Phase 6：调度与运维（1-2 天）

- [ ] 6.1 实现 `collector run [--company X | --all]` CLI 入口（typer）
- [ ] 6.2 APScheduler 单进程内并发（同公司串行，跨公司并发 ≤ 4）
- [ ] 6.3 失败重试：tenacity 指数退避，连续 7 次失败 → company.enabled=0
- [ ] 6.4 编写 `scripts\windows_task.xml`（导出 Task Scheduler 配置）：
  - 每日 02:00 触发 `collector run --all --city 北京`
  - 每 4 小时触发增量 `collector run --type platform`（平台更新频繁）
- [ ] 6.5 编写 `docs\setup_windows_task.md`：手动导入任务计划步骤
- [ ] 6.6 健康检查脚本 `collector health`：输出各公司最近一次 collection_run 状态

## Phase 7：查询与导出（1-2 天）

- [ ] 7.1 `collector query` CLI：
  - `--company <name>`、`--city 北京`、`--category backend|frontend|...`
  - `--since 7d`、`--include-removed`、`--recruitment-type social`（默认仅社招）
  - `--format table|json|csv`
- [ ] 7.2 `collector stats` CLI：各公司岗位数、published_at_source 分布、近 7 天新增趋势
- [ ] 7.3 `collector diff --company X --since 7d`：列出该公司新增/下线岗位
- [ ] 7.4 `collector export --format csv --output jobs.csv`：导出全量
- [ ] 7.5 简单 SQL recipes 文档（docs\sql_recipes.md）：常用查询模板

## Phase 8：长尾补充（按需）

- [ ] 8.1 剩余北京公司（~10-20 家）按价值排序接入
- [ ] 8.2 通用 adapter 抽象：把相似的自建站合并成模板（如基于 SaaS 模板的招聘站）
- [ ] 8.3 adapter 自动健康监测仪表板（CLI）

---

## 验收标准

- v1 完成（Phase 0-7）后：
  - 北京 50+ 家公司在 company 表 enabled=1
  - 每日自动运行，DB 内软件开发岗位 ≥ 1000 条
  - `published_at_source` 中 `listed` + `api_metadata` + `inferred_relative` 占比 ≥ 70%
  - CLI 能按公司/城市/日期查询，响应 < 1s
  - 任一 adapter 失败不影响其他公司抓取
