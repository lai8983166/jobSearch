# Windows 任务计划配置

> 目的：让 `job-posting-collector` 在 Windows 上按计划自动跑，无需手动 `collector run`。

## 0. 前置条件

- Python 已装（`python --version` ≥ 3.11）
- 项目依赖已装：`pip install -e ".[dev]"`
- DB 已初始化：`python -m collector.cli db upgrade && python -m collector.cli init-companies`
- 已能跑：`python -m collector.cli run --company 腾讯测试` 应该返回 `success`

## 1. 找到 python.exe 与项目目录的绝对路径

```bash
where python
# 例如：C:\Users\ljy12\AppData\Local\Python\pythoncore-3.14-64\python.exe

# 项目目录就是 collector 所在：
echo $PWD  # 在 D:\projects\jobSearch\collector 下运行
```

记下：
- `PYTHON_PATH`：python.exe 绝对路径
- `WORKING_DIR`：`D:\projects\jobSearch\collector`
- `USER`：你的 Windows 用户名（`echo $USERNAME`）

## 2. 替换 XML 模板里的占位符

打开 `scripts/windows_task_daily.xml` 与 `scripts/windows_task_incremental.xml`，
把 `{{PYTHON_PATH}}` / `{{WORKING_DIR}}` / `{{USER}}` 替换成上面的真实值。

任选一种方式：

### 方式 A：图形界面导入
1. Win+R → `taskschd.msc` → 回车
2. 右栏 → "导入任务..."
3. 选 `scripts/windows_task_daily.xml` → 确定
4. 重复，导入 `windows_task_incremental.xml`
5. 任务名分别为 `JobCollectorDaily` / `JobCollectorMokaIncremental`

### 方式 B：PowerShell（推荐，可脚本化）
```powershell
$taskDir = "D:\projects\jobSearch\collector\scripts"
Register-ScheduledTask `
  -Xml (Get-Content "$taskDir\windows_task_daily.xml" -Raw) `
  -TaskName "JobCollectorDaily" `
  -User "ljy12"

Register-ScheduledTask `
  -Xml (Get-Content "$taskDir\windows_task_incremental.xml" -Raw) `
  -TaskName "JobCollectorMokaIncremental" `
  -User "ljy12"
```

## 3. 验证

### 立刻触发一次（不等 02:00）
```powershell
Start-ScheduledTask -TaskName "JobCollectorDaily"
```

或直接调用同样的命令：
```bash
cd D:/projects/jobSearch/collector
python -m collector.cli run --all --city 北京
```

### 查看运行历史
Task Scheduler → 选中任务 → "历史" 标签页。

### 看日志
```bash
ls data/logs/                  # 按 JSON Lines 存储
tail -50 data/logs/collector-$(date +%Y%m%d).jsonl
```

### 看健康度
```bash
python -m collector.cli health
```

期望输出：
```
OK     腾讯测试   adapter=tencent   last_status=success   added=88   cf=0
NEW    字节跳动   adapter=bytedance ...                  added=0    cf=0
```

## 4. 故障排查

| 现象 | 排查 |
|------|------|
| 任务状态 "Could not start" | 检查 `PYTHON_PATH` 是否正确；测试 `python --version` |
| 任务跑了但没数据 | `collector health` 看是否 enabled=0 / 连续失败；手动 `collector run --company X` 看错误 |
| 任务卡住不结束 | `ExecutionTimeLimit` 默认 2h，超过会被强杀；调整 XML 里的 `PT2H` |
| 日志没写入 | 确认任务工作目录是 `WORKING_DIR`；structlog 会写到 `data/logs/` |
| 想停止任务 | Task Scheduler → 右键 → Disable；或 `Disable-ScheduledTask -TaskName "JobCollectorDaily"` |

## 5. 调度策略

| 任务 | 频率 | 目标 | 原因 |
|------|------|------|------|
| `JobCollectorDaily` | 每日 02:00 | 所有 enabled 公司（北京） | 全量基础 |
| `JobCollectorMokaIncremental` | 每 4 小时 | 仅 moka adapter | Moka 租户更新频繁 |
| （可选）`JobCollectorWorkdayIncremental` | 每 6 小时 | workday | 外企更新慢，可放更稀 |
| （可选）`JobCollectorTencentIncremental` | 每 2 小时 | tencent | 腾讯日更频繁 |

要加新任务，复制 `windows_task_incremental.xml` 改 `<Arguments>` 里的 `--adapter-type X` 即可。

## 6. 维护

### 手动禁用某公司
```bash
python -m collector.cli disable --company 字节跳动
```

### 手动启用（被自动禁用后）
连续 7 次 `failed` 后公司会被自动 `enabled=0`。修好 adapter 后：
```bash
python -m collector.cli enable --company 字节跳动
```

### 看哪些公司被自动禁用
```bash
python -m collector.cli health --show-disabled
```
