# Job Collection Specification

## ADDED Requirements

### Requirement: Company Registry

系统 SHALL 维护目标公司清单。每家记录：name、category、hq_city、cities（数组）、careers_url、adapter_type、adapter_config、enabled。

#### Scenario: 从 companies.md 初始化

- GIVEN `companies.md` 存在且每家至少标注 HQ 与分部城市
- WHEN 执行 `collector init-companies --source ../../companies.md`
- THEN `company` 表按 `companies.md` 填充
- AND 每家 `enabled` 默认为 1
- AND `cities` 字段以 JSON 数组存储 HQ + 分部
- AND `careers_url` 与 `adapter_type` 若 companies.md 未提供，则置 NULL 并写入 `data\pending_companies.txt` 待人工补全

#### Scenario: 仅启用北京公司

- WHEN 执行 `collector init-companies --city 北京`
- THEN 仅 `cities` 数组包含 "北京" 的公司 `enabled=1`
- AND 其余公司入库但 `enabled=0`
- AND 输出统计：北京启用 N 家、其他 M 家待后续 phase

#### Scenario: 禁用长期失败的公司

- GIVEN 公司 A 连续 7 次 `collection_run.status='failed'`
- WHEN 第 7 次失败发生
- THEN 系统 SHALL 将 `company.enabled` 置 0
- AND 记录 WARN 级别日志（含公司名、最后一次 error）
- AND 不再调度该公司，直至人工干预（`collector enable --company A`）

---

### Requirement: Adapter Interface

系统 SHALL 通过统一 `JobAdapter` 接口接入不同招聘站点；每个 adapter 输出 `RawJobPosting` 流。所有 adapter 必须无状态、可独立测试、可并行运行。

#### Scenario: 自建站 adapter 调用

- GIVEN 公司 A 的 `adapter_type='self_built'`，`adapter_config={'list_url': ..., 'requires_js': false}`
- WHEN CollectionRunner 调用 `BytedanceAdapter(company_id=A).fetch_job_listings(location_filter='北京')`
- THEN adapter 通过 httpx 请求 `list_url`
- AND yield 一系列 `RawJobPosting`（每条至少含 `job_id_on_site`、`title`、`url`）

#### Scenario: SPA 站点切换 Playwright

- GIVEN 公司 B 的 `adapter_config.requires_js=true` 或 httpx 响应识别为 SPA（含 `__NEXT_DATA__` 或空 `<div id="app">`）
- WHEN adapter 发起请求
- THEN 系统 SHALL 通过 `PlaywrightPool` 渲染页面后再提取数据
- AND 同一 Playwright 浏览器实例被多个 adapter 复用

#### Scenario: 平台 adapter 复用

- GIVEN 公司 C 与公司 D 都用 Moka 平台，但子域名不同（`app.mokahr.com/c` vs `app.mokahr.com/d`）
- WHEN CollectionRunner 调度 C 与 D
- THEN 同一 `MokaAdapter` 类通过不同 `adapter_config.tenant` 服务两家公司
- AND 两家的抓取相互隔离、互不干扰

---

### Requirement: City Filtering

系统 SHALL 支持按城市过滤抓取结果。v1 仅启用北京的公司，且抓取时优先在北京岗位范围内。

#### Scenario: Fetch 层城市过滤

- GIVEN 公司 A 的 adapter_config 含 `city_param='city_code_0'`，adapter 支持
- WHEN 抓取北京岗位
- THEN adapter 在请求中携带北京对应的参数（如 `city=北京` 或城市代码）
- AND 仅返回该公司北京分部的岗位

#### Scenario: Post-filter 兜底

- GIVEN 公司 B 的 adapter 不支持 fetch 层城市过滤
- WHEN 抓取完成后 Normalizer 处理每条结果
- THEN 系统 SHALL 检查 `location` 字段是否包含 "北京"
- AND 不包含的岗位被剔除（不入库）
- AND 记录 INFO 日志：被剔除岗位数

#### Scenario: 远程岗位保留

- GIVEN 某岗位 `location` 含 "远程" 或 "Remote" 且无具体城市
- WHEN post-filter 执行
- THEN 该岗位被保留（视为可在北京远程办公）
- AND `location` 字段保留原值

---

### Requirement: Software Development Job Filtering

系统 SHALL 过滤出软件开发相关岗位，剔除明显非技术岗。过滤基于 title 与 department 字段，使用白名单 + 黑名单关键字。

#### Scenario: 命中白名单

- WHEN 一条岗位的 `title` 或 `department` 命中白名单关键字（如 "后端"、"Java"、"算法"、"iOS"、"DevOps"、"架构师"）
- THEN 该岗位通过过滤、进入存储
- AND `job_category` 字段被推断（backend/frontend/algorithm/mobile/devops/...）

#### Scenario: 命中黑名单优先

- GIVEN 一条岗位 title="技术销售经理"，"技术"在白名单、"销售"在黑名单
- WHEN SdeFilter 处理
- THEN 该岗位被剔除（黑名单优先于白名单）

#### Scenario: 实习岗剔除（社招 only）

- GIVEN 系统默认配置（仅社招）
- WHEN title 含 "实习"、"Intern"、"校招"、"校园"、"Campus"、"应届"、"Fresh"、"Graduate"、"毕业生"、"培训生"、"Trainee"
- THEN 该岗位被剔除
- AND 不进入存储

#### Scenario: 校招 careers 子站不接入

- GIVEN 公司 A 的 careers_url 配置阶段
- WHEN careers_url 含 "campus" / "校招" / "join.qq.com" / "campus.{domain}" 等校招特征
- THEN init 脚本 SHALL 输出 WARN，要求人工确认是否为社招站
- AND 若确认为校招站，需修改为对应的社招 URL 才能启用该公司

#### Scenario: recruitment_type 字段推断

- WHEN adapter 从 API 拿到 `recruitType` / `recruitment_type` 字段
- THEN 系统 SHALL 映射到标准值：`social` / `campus` / `internship`
- AND 仅 `social` 或 NULL 的岗位通过过滤
- AND `campus` 与 `internship` 的岗位被剔除

#### Scenario: 未识别类型默认保留

- GIVEN 一条岗位 recruitment_type 为 NULL、title 也不含校招/实习关键字
- WHEN 过滤执行
- THEN 该岗位被保留（fetch 层已尽量锁定社招站，残留校招概率低）
- AND 记录 INFO 日志便于后续校准

#### Scenario: 产品经理特例

- GIVEN title="产品经理"
- WHEN SdeFilter 处理（默认配置）
- THEN 被剔除（"产品"在黑名单）
- WHEN title="AI 产品经理" 或 "技术产品经理"
- THEN 被保留（特例规则覆盖黑名单）

#### Scenario: 大小写与中英文

- WHEN title="Java 后端工程师" 或 "JAVA BACKEND ENGINEER" 或 "Java 后端"
- THEN 三者均通过过滤（大小写不敏感、中英文等价处理）

---

### Requirement: Publish Date Extraction

系统 SHALL 尽力还原岗位发布日期。采用 5 层降级策略，按顺序尝试，命中即停。每条记录的 `published_at_source` 字段标记来源以供后续校准。

#### Scenario: 列表页直接显示日期

- WHEN RawJobPosting 的 `raw_published_at` 字段或 `raw` 中包含 ISO 日期（`2024-03-15`、`2024/03/15`、`2024年3月15日`）
- THEN `published_at = 2024-03-15`
- AND `published_at_source = 'listed'`

#### Scenario: 相对时间格式

- WHEN `raw_published_at` 含 "3天前"、"1周前"、"2小时前"、"刚刚"
- THEN `published_at = today - 相应时长`
- AND `published_at_source = 'inferred_relative'`
- AND 若相对时间导致日期早于公司成立日，则降级到 first_seen

#### Scenario: ATS API 元数据

- WHEN adapter 从 JSON API 拿到 `createTime` / `publishDate` / `create_time` 等字段
- THEN `published_at` 直接取该字段（按 ISO 8601 解析）
- AND `published_at_source = 'api_metadata'`

#### Scenario: URL 编码日期

- WHEN job URL 形如 `/job/2024-03-15/12345` 或 job_id 含 `240315` 类前缀
- THEN 尝试解析为日期
- AND `published_at_source = 'url_pattern'`
- AND 若解析出的日期早于 2000-01-01 或晚于 today，跳过此层降级到下层

#### Scenario: 完全无日期信息

- WHEN 上述 4 层全部失败
- THEN `published_at` 保持 NULL
- AND `first_seen_at` 记录当前抓取时间
- AND `published_at_source = 'first_seen'`

#### Scenario: 后续抓取补全

- GIVEN 一条岗位首次抓取时 `published_at_source='first_seen'`、`published_at=NULL`
- WHEN 后续抓取中 adapter 在详情页解析出了真实发布日期
- THEN 系统 SHALL 用真实日期回填 `published_at`
- AND `published_at_source` 更新为对应层（如 'listed'）
- AND `job_snapshot` 记录此变化

---

### Requirement: Storage and Deduplication

系统 SHALL 持久化岗位数据，按 `(company_id, job_id_on_site)` 唯一键去重。

#### Scenario: 首次见到岗位

- WHEN Storage.upsert 收到不存在的 `(company_id=X, job_id_on_site=Y)`
- THEN 插入新 `job_posting` 记录
- AND `first_seen_at = last_seen_at = now()`
- AND `removed_at = NULL`

#### Scenario: 字段变化触发快照

- GIVEN 已存在岗位 Z（title="Java 工程师"）
- WHEN 本次抓取 Z 的 title 变为 "高级 Java 工程师"
- THEN 系统 SHALL 更新 Z 的 `title` 字段
- AND `last_seen_at = now()`
- AND 插入一条 `job_snapshot` 记录：`{"title": {"old": "Java 工程师", "new": "高级 Java 工程师"}}`
- AND 若多个字段变化，全部记录在同一个 snapshot 的 `field_changes` 中

#### Scenario: 字段未变化

- WHEN 本次抓取的岗位与上次完全相同
- THEN 仅更新 `last_seen_at`
- AND 不创建 snapshot

#### Scenario: 岗位下线检测

- GIVEN 公司 A 上次抓取有 100 条 active 岗位
- WHEN 本次抓取列表只有 95 条
- THEN 缺失的 5 条岗位被设置 `removed_at = now()`
- AND `last_seen_at` 不变（保留上次值）
- AND 不删除记录（保留历史）
- AND `collection_run.jobs_removed = 5`

#### Scenario: 跨公司不去重

- WHEN 公司 A 与公司 B 各有一条 title="Java 工程师" 的岗位（不同 job_id_on_site）
- THEN 两条记录分别存储，互不影响

---

### Requirement: Scheduling

系统 SHALL 支持定时增量抓取。本地 Windows 任务计划程序作为外层触发器，APScheduler 管理进程内并发。

#### Scenario: 每日全量

- WHEN Windows 任务计划在 02:00 本地时间触发 `collector run --all --city 北京`
- THEN CollectionRunner 遍历所有 `enabled=1` 且 cities 含北京的公司
- AND 跨公司并发度 ≤ 4
- AND 同一公司内请求间隔 ≥ 1 秒
- AND 单公司超时 30 分钟则取消并标记 status='failed'

#### Scenario: 增量刷新

- WHEN 任务计划每 4 小时触发 `collector run --type platform`（仅 ATS 平台公司）
- THEN 仅运行 adapter_type 为 moka/beisen/feishu_recruit/workday 的公司
- AND 这些公司更新频繁，更密的刷新更可能捕获新岗位

#### Scenario: 详情页懒刷新

- GIVEN 一条 job_posting 的 `description` 为 NULL 且 `first_seen_at` 距今 > 24 小时
- WHEN 该公司下次被调度
- THEN CollectionRunner SHALL 优先调用 `adapter.fetch_detail(job)` 补全详情
- AND 单次 detail 刷新批量上限 50 条（避免拖慢列表抓取）

#### Scenario: 失败重试

- WHEN 单次抓取失败（网络/解析异常）
- THEN tenacity 指数退避重试，最多 3 次（间隔 5s/30s/120s）
- AND 全部失败后 status='failed'、记录 error 摘要到 collection_run

---

### Requirement: Polite Crawling

系统 SHALL 遵守 robots.txt 与站点 ToS，限制抓取频率，避免对目标站点造成压力。

#### Scenario: robots.txt 禁止

- WHEN 配置公司 A 时启动检查发现 `careers_url` 的 robots.txt 禁止抓取路径
- THEN 系统 SHALL 拒绝启用该公司
- AND 输出 WARN：建议人工核验或放弃
- AND 不影响其他公司

#### Scenario: 速率限制

- WHEN adapter 向域名 `careers.companyX.com` 发起请求
- THEN 同域名并发请求数 ≤ 2
- AND 连续两次请求间隔 ≥ 1 秒（可按 adapter_config 覆盖）
- AND 失败响应 429 时退避至少 60 秒

#### Scenario: User-Agent 标识

- WHEN adapter 发起任何 HTTP 请求
- THEN User-Agent 头 SHALL 包含 "JobPostingCollector/0.1 (personal; +contact@example.com)" 字样
- AND 不伪装为浏览器（除非目标站点强制要求）

---

### Requirement: Collection Run Observability

系统 SHALL 记录每次抓取的元数据，便于排查与监控。

#### Scenario: 成功运行

- WHEN 公司 A 的 adapter 在 5 分钟内完成、抓到 50 条岗位（其中 10 条新增、5 条更新、2 条下线）
- THEN 插入 `collection_run`：`status='success'`, `jobs_added=10`, `jobs_updated=5`, `jobs_removed=2`, `finished_at=now()`, `adapter_version='0.1.0'`

#### Scenario: 部分失败

- WHEN 公司 B 的 adapter 抓到 30 条后抛出解析异常
- THEN `collection_run.status='partial'`, `jobs_added` 等填实际值
- AND `error` 字段记录异常类型 + 消息摘要（前 500 字符）

#### Scenario: 连续失败告警

- GIVEN 公司 C 连续 3 次 collection_run 失败
- WHEN 第 3 次失败发生
- THEN 输出 WARN 日志：建议检查该公司 careers_url 是否改版
- AND 当连续失败达 7 次，触发 Company Registry 的禁用逻辑

---

### Requirement: Query Interface

系统 SHALL 提供 CLI 查询接口，支持按公司、城市、日期、类别筛选。

#### Scenario: 按公司+城市查询

- WHEN 执行 `collector query --company 字节跳动 --city 北京`
- THEN 返回该公司 location 含 "北京" 的所有未下线岗位
- AND 按 `published_at DESC, first_seen_at DESC` 排序（NULL published_at 排在最后）
- AND 默认输出 table 格式（id、title、location、published_at、url）

#### Scenario: 按时间筛选

- WHEN 执行 `collector query --since 7d`
- THEN 返回最近 7 天内（`published_at` 或 `first_seen_at` ≥ today-7）的岗位

#### Scenario: 按类别筛选

- WHEN 执行 `collector query --category backend`
- THEN 仅返回 `job_category='backend'` 的岗位

#### Scenario: 导出格式

- WHEN 执行 `collector query --format csv --output bytedance_beijing.csv`
- THEN 文件写入 `data\exports\bytedance_beijing.csv`
- AND CSV 含所有可见字段
- AND 同样支持 `--format json`

#### Scenario: 统计

- WHEN 执行 `collector stats`
- THEN 输出每家公司岗位数、`published_at_source` 分布、近 7/30 天新增趋势
- AND 输出健康摘要：哪些公司连续失败、哪些 adapter 失效

#### Scenario: 增量 diff

- WHEN 执行 `collector diff --company 字节跳动 --since 7d`
- THEN 输出该公司近 7 天新增岗位列表 + 下线岗位列表
- AND 新增按 `first_seen_at DESC` 排序
