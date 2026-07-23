# Proposal: Job Posting Collector

## Why

`companies.md` 已列出 100+ 家目标公司，但每家招聘官网结构各异、岗位更新快、发布日期常被隐藏。手动巡检不现实，需要一套自动化系统：定期抓取 → 过滤出软件开发岗 → 持久化存储 → 还原发布日期。

发布日期是核心难点：约 60% 的招聘站不在列表页展示日期，约 30% 完全不展示（只在 ATS API 响应里有），需要分层降级策略 + first_seen 作为长期下界。

## What Changes

新建 `job-posting-collector` 项目（位于 `D:\projects\jobSearch\collector\`），核心能力：

1. **公司注册表**：从 `companies.md` 初始化，标注每家 HQ/分部城市、careers_url、adapter 类型与配置
2. **城市过滤**：v1 仅启用 HQ 或分部包含 **北京** 的公司（约 60-70 家）
3. **Adapter 抓取层**：统一 JobAdapter 接口，确定性解析；按来源分三类 — 自建站、通用 ATS 平台（Moka/北森/飞书招聘/Workday）、外企招聘站
4. **软件开发岗过滤器**：白名单关键字（角色 + 技术栈）+ 黑名单关键字（销售/市场/HR/财务/法务/客服/行政/设计等）
5. **招聘类型过滤**：**仅社招** — fetch 层优先指向社招 careers 子站；post-filter 按 title/employment_type 兜底剔除实习/校招/应届岗
6. **发布日期提取**：5 层降级策略，每条记录 `published_at_source` 标记来源
7. **存储**：SQLite WAL，按 `(company_id, job_id_on_site)` 去重，job_snapshot 记录字段变化
8. **调度**：Windows 任务计划程序定时调用 `collector run`，APScheduler 管理单进程内并发
9. **查询 CLI**：按公司/城市/日期/类别筛选；支持导出 JSON/CSV

## Impact

- 新建 Python 项目（pyproject.toml + src/collector + tests/）
- v1 覆盖北京约 60-70 家公司：按 Phase 推进，平台 adapter 先行（覆盖广）、自建站随后（覆盖深）
- 不影响现有 `companies.md` 与 `openspec/` 目录
- `companies.md` 增补字段：careers_url、adapter_type（初始化脚本读取时如缺失则要求人工补全）

## Phasing

| Phase | 内容 | 覆盖公司数（北京） |
|-------|------|-----|
| 0 | 项目骨架 + DB schema + company 表初始化 | — |
| 1 | 核心框架：Adapter 接口、Normalizer、DateExtractor、Storage | — |
| 2 | 通用 ATS 平台 adapter（Moka/北森/飞书招聘） | ~30 |
| 3 | 自建站 Top 10（字节/百度/美团/京东/快手/微博/360/知乎/58/BOSS直聘） | ~10 |
| 4 | 外企招聘站（微软/谷歌/亚马逊/Oracle/IBM/Intel/英伟达/三星/SAP） | ~10 |
| 5 | AI/自动驾驶/金融（智谱/月之暗面/百川/旷视/商汤/理想/小马智行/度小满） | ~10 |
| 6 | 调度与运维 + Windows 任务计划配置 | — |
| 7 | 查询 CLI + 导出 | — |
| 8 | 长尾补充（剩余北京公司） | 视情况 |

## Decisions（已确认）

| 决策点 | 选择 |
|--------|------|
| **城市过滤粒度** | `company.cities` 数组包含 "北京" 即启用（不限于 HQ） |
| **招聘类型** | **仅社招**。实习岗、校招岗、应届岗一律剔除（fetch 层尽量用社招 URL + post-filter 兜底） |
| **岗位详情页抓取** | 列表抓取时若详情含 description+date 则一并抓；否则后台懒刷新 |
| **数据保留期** | 永久保留历史（含下线岗位） |
