# SQL Recipes

> 常用 SQLite 查询模板，可直接喂给 `sqlite3 data/jobs.db` 或任何 DB 客户端。
> 同等查询也能用 `collector query/stats/diff` CLI 完成，这里给出原始 SQL 供自定义。

## 0. 打开 DB

```bash
cd D:/projects/jobSearch/collector
sqlite3 data/jobs.db
# 中文显示
.headers on
.mode column
.encoding UTF-8
```

或用 DB Browser for SQLite / DBeaver 等 GUI 打开 `data/jobs.db`。

## 1. 基础查询

### 1.1 所有未下线岗位
```sql
SELECT c.name AS company, j.title, j.location, j.job_category, j.published_at
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE j.removed_at IS NULL
ORDER BY j.published_at DESC NULLS LAST;
```

### 1.2 按公司+城市筛选
```sql
SELECT title, location, published_at, url
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE c.name = '腾讯'
  AND j.location LIKE '%北京%'
  AND j.removed_at IS NULL;
```

### 1.3 关键字搜索（标题 + 部门）
```sql
SELECT c.name, j.title, j.department, j.published_at
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE (j.title LIKE '%推荐%' OR j.department LIKE '%推荐%')
  AND j.removed_at IS NULL;
```

## 2. 统计

### 2.1 各公司岗位数
```sql
SELECT c.name, COUNT(*) AS active_jobs
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE j.removed_at IS NULL
GROUP BY c.name
ORDER BY active_jobs DESC;
```

### 2.2 各 job_category 分布
```sql
SELECT job_category, COUNT(*) AS n
FROM job_posting
WHERE removed_at IS NULL
GROUP BY job_category
ORDER BY n DESC;
```

### 2.3 published_at_source 分布（数据质量检查）
```sql
SELECT published_at_source, COUNT(*) AS n
FROM job_posting
WHERE removed_at IS NULL
GROUP BY published_at_source;
```

`first_seen` 占比高说明很多岗位抓不到真实发布日期，需要优化对应 adapter 的日期解析。

## 3. 时间趋势

### 3.1 近 7 天新增（按公司）
```sql
SELECT c.name, COUNT(*) AS new_jobs
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE j.first_seen_at >= datetime('now', '-7 days')
GROUP BY c.name
ORDER BY new_jobs DESC;
```

### 3.2 近 7 天下线岗位
```sql
SELECT c.name, j.title, j.removed_at
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE j.removed_at >= datetime('now', '-7 days')
ORDER BY j.removed_at DESC;
```

### 3.3 按日新增曲线
```sql
SELECT DATE(first_seen_at) AS day, COUNT(*) AS added
FROM job_posting
GROUP BY day
ORDER BY day DESC
LIMIT 30;
```

## 4. 数据质量

### 4.1 缺发布日期的岗位
```sql
SELECT c.name, COUNT(*) AS no_date
FROM job_posting j
JOIN company c ON c.id = j.company_id
WHERE j.published_at IS NULL
  AND j.removed_at IS NULL
GROUP BY c.name
ORDER BY no_date DESC;
```

### 4.2 连续失败的公司
```sql
SELECT c.name, c.enabled,
       (SELECT status FROM collection_run r
        WHERE r.company_id = c.id
        ORDER BY r.id DESC LIMIT 1) AS last_status,
       (SELECT COUNT(*) FROM collection_run r
        WHERE r.company_id = c.id
        AND r.status = 'failed'
        AND r.id > COALESCE(
          (SELECT MAX(r2.id) FROM collection_run r2
           WHERE r2.company_id = c.id AND r2.status != 'failed'), 0
        )) AS consecutive_failures
FROM company c
WHERE c.enabled = 1
ORDER BY consecutive_failures DESC;
```

### 4.3 最近一次运行情况
```sql
SELECT c.name,
       r.status, r.jobs_added, r.jobs_updated, r.jobs_removed,
       r.started_at, r.error
FROM collection_run r
JOIN company c ON c.id = r.company_id
WHERE r.id IN (SELECT MAX(id) FROM collection_run GROUP BY company_id)
ORDER BY r.started_at DESC;
```

## 5. 字段变化追踪

### 5.1 某 job 的所有变化
```sql
SELECT captured_at, field_changes
FROM job_snapshot
WHERE job_posting_id = ?
ORDER BY captured_at;
```

### 5.2 标题改过的岗位
```sql
SELECT j.id, c.name, j.title, COUNT(*) AS changes
FROM job_snapshot s
JOIN job_posting j ON j.id = s.job_posting_id
JOIN company c ON c.id = j.company_id
WHERE s.field_changes LIKE '%"title"%'
GROUP BY j.id
ORDER BY changes DESC;
```

## 6. 索引提示

常用查询都走这些索引：
- `(company_id, last_seen_at)` — 单公司时间扫描
- `(published_at DESC)` — 按发布日期排序
- `(location)` — 城市筛选
- `job_snapshot(job_posting_id)` — 变化追踪

如果某个查询很慢，先 `EXPLAIN QUERY PLAN <sql>` 看是否命中索引。
