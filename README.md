# AutoSkill

[简体中文](#中文) · [English](#english)

## 中文

**让 Agent 复用已有工具，并为新需求生成可测试的 Python 函数。**　Python 3.12+ · [版本 1.1.0](pyproject.toml) · [MIT](LICENSE)

[演示](docs/DEMO.md) · [架构](docs/ARCHITECTURE.md) · [评测报告](eval/report.md) · [在线作品集](https://sv8vkwmfr7-create.github.io/AutoSkill/)

例如，让 Agent 计算字符串的 UTF-8 字节数。AutoSkill 先查找相近技能，找不到合适的函数时再生成候选。候选通过静态检查与自测后加入注册表，下一次请求就能复用。

![技能隔离、修复与热替换 / Skill isolation, repair and hot reload](docs/assets/demo.gif)

### 第一次运行

在新克隆的仓库根目录打开 PowerShell。已有 `.env` 时跳过复制。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

在 `.env` 配置 `AUTOSKILL_LLM_API_KEY`、模型和服务地址。模型调用可能产生费用。本地执行器仅供开发，请在隔离环境中试用生成的代码。

```powershell
.\.venv\Scripts\python.exe -m autoskill ensure "Count the UTF-8 bytes in the string 'hello'"
.\.venv\Scripts\python.exe -m autoskill skills
```

查看返回的 `path` 与技能列表，再换个问法测试复用。仓库中的 [2026-11-19 评测](eval/report.md) 记录了 15/15 次池内路由正确、14/15 次新技能生成通过校验。样本与运行环境见报告。

### 升级前如何检查旧功能

假设字符串重复技能已经能把 `xy` 重复两次得到 `xyxy`。候选版本虽然答对了当前请求 `ab × 3`，却把旧输入算错了。只要稳定版的 `tests.json` 收录了这条用例，AutoSkill 就会拦下这次升级，保留原版本和原有隔离状态。

1. **判定稳定**　默认连续成功 2 次才标为稳定版。一次失败会清零连续成功次数。可通过 `AUTOSKILL_ROLLBACK_MIN_SUCCESSES` 调整门槛。
2. **回放旧用例**　同名纯计算技能升级时，先运行最近稳定版保存的测试，再执行当前请求。测试文件缺失、损坏或用例失败都会阻止切换。没有稳定版或旧用例为空时，仅保留候选自测和当前请求检查。
3. **查看结果**　`detail.regression_cases` 是基线用例总数，`detail.regression_failed_case` 是首个失败用例的下标，从 0 开始。声明网络访问的技能跳过历史回放，避免重复请求。

[回归测试](tests/test_production.py) · [稳定版判定测试](tests/test_circuit_breaker.py) · [升级逻辑](autoskill/service.py)

## English

**Reuse an existing tool or generate a tested Python function for a new request.** Python 3.12+ · [MIT](LICENSE)

AutoSkill retrieves candidate skills, asks a model to select a match and generates a function when needed. New candidates pass static checks and self-tests before registration. Repeated failures isolate a skill and trigger a repair path with shadow testing.

### How upgrades preserve existing behavior

A candidate could correctly repeat `ab` three times yet silently return the wrong answer for `xy` twice. If the stable version includes the second case, replay catches the regression before the candidate goes live.

- A version becomes stable after two consecutive successes by default. A failure resets the streak. Set `AUTOSKILL_ROLLBACK_MIN_SUCCESSES` to change the threshold.
- For a same-name upgrade without network access, AutoSkill replays the most recent stable version’s saved tests before trying the current request. Missing or malformed test files and failing cases block promotion. Skills with outbound access skip replay to avoid duplicate requests.
- `detail.regression_cases` gives the baseline size. `detail.regression_failed_case` identifies the first failing case by zero-based index. Without a stable version or with an empty baseline, candidate self-tests and the current request still apply.

See the [regression tests](tests/test_production.py) and [stability tests](tests/test_circuit_breaker.py). Replay covers saved cases only.

### Try it on Windows

Run the first PowerShell block above in a fresh checkout. Skip the copy step if you have a local `.env`. Set `AUTOSKILL_LLM_API_KEY`, `AUTOSKILL_LLM_BASE_URL` and `AUTOSKILL_LLM_MODEL`. Model calls may incur charges. Run the second block, inspect `path` and rephrase the request to check reuse.

Use the local executor for development only. Review the [deployment guide](docs/DEPLOY.md) before running generated code. Docker execution is selectable with `AUTOSKILL_EXECUTOR=docker`.

| Command after `python -m autoskill` | Purpose |
| --- | --- |
| `ensure` | Find or generate a skill and run it |
| `skills` / `call` | Inspect the registry or invoke a named skill |
| `agent` / `serve` | Run a conversation turn or start the API and web interface at `/ui` |
| `selfcheck` / `eval` | Check the pipeline or run the frozen evaluation |
| `rebuild` | Reconcile the registry and vector index |

The [November 19 evaluation](eval/report.md) recorded 15/15 correct routing decisions and 14/15 validated generations. These results apply to that run. See the [architecture](docs/ARCHITECTURE.md), [demo](docs/DEMO.md) and [readiness review](docs/PRODUCTION-READINESS.md).

---

## 命令行

| 命令 | 说明 |
|------|------|
| `python -m autoskill serve --port 8000` | 启动 FastAPI 服务（启动时自动重建注册表） |
| `python -m autoskill ensure "<需求>"` | 全链路：召回/生成 → 校验 → 入库 → 调用 |
| `python -m autoskill call <name> --params '{"k":1}'` | 直接调用已注册技能 |
| `python -m autoskill skills` | 查看技能注册表（版本/状态/熔断计数） |
| `python -m autoskill agent "<消息>"` | 单轮 Agent 对话（展示工具调用过程） |
| `python -m autoskill rebuild` | 手动重建注册表 + 向量库对账 |
| `python -m autoskill eval` | 批量评测（45 条人工期望值），输出 `eval/report.md` |
| `python -m autoskill selfcheck` | 一键功能自检（六项核心链路，独立临时池、幂等） |

HTTP API：`POST /ensure`、`POST /skills/{name}/call`、`GET /skills`、`GET /skills/{name}`、`GET /events`、`POST /agent/chat`、`GET /health`。

## 评测

```bash
python -m autoskill eval          # 评测集见 eval/evalset.json
```

- 判分全部使用 `eval/evalset.json` 中**人工预写的期望值**（冻结），与 LLM 自生成的单测相互独立——这是对"单测同源"问题的制度化防御
- 最新实测结果见 [eval/report.md](eval/report.md)；四个验收指标：池外生成成功率 ≥85%、池内路由正确率 ≥90%、静默失败 =0、白名单拦截 100%
- 验收标准全文见[《最终目标与达标要求》](最终目标与达标要求.md)

## 架构与工程化

- 架构与设计取舍：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)；面试高频问题：[docs/qa.md](docs/qa.md)；现场演示：[docs/DEMO.md](docs/DEMO.md)
- **部署运维手册**（直跑 / Docker 沙箱两种拓扑、systemd、备份恢复）：[docs/DEPLOY.md](docs/DEPLOY.md)
- **工程级落地自评报告**（八维度实测证据与边界声明）：[docs/PRODUCTION-READINESS.md](docs/PRODUCTION-READINESS.md)
- 工程化能力：并发安全（生成锁 + 双检路由）、**影子灰度 + 自动回滚**（升级候选先影子执行，未通过不热替换）、**Token 成本统计**（逐操作用量进事件日志）、**路由缓存**（池变更自动失效）、事件审计轨迹（`/events`）、启动配置校验（快速失败）、全局异常结构化、`pyproject.toml` 打包（`autoskill` 命令）、Dockerfile（构建期跑测试）、GitHub Actions CI（ruff 门禁 + 覆盖率）、一键自检 `selfcheck`（独立临时池、幂等）
- 执行器对比基准：`python scripts/bench_executors.py`（local vs docker 同需求复跑，输出 `eval/bench_executors.md`）

## 目录结构

```
autoskill/            核心包
  config.py           配置（.env / 环境变量）
  service.py          全链路编排（ensure / call / rebuild）
  generator.py        生成引擎（四层校验 + ≤3 轮自修正）
  ast_guard.py        AST import 白名单 + builtin 黑名单
  registry.py         技能注册表 + 熔断状态机（磁盘为准，重启重建）
  router.py           向量召回 + LLM 终审裁决
  executor/           可插拔执行器（local 五层沙箱 / docker 容器隔离）
  runner.py           子进程 runner（stdin/stdout JSON 协议）
  vectorstore.py      向量技能池（Chroma 优先，numpy 兜底）
  embeddings.py       向量化（provider / 本地 bigram-hash）
  agent.py            Agent loop（动态工具注入）
  api.py              FastAPI 接入层
  evaluation.py       批量评测器
eval/evalset.json     评测集（人工期望值，冻结）
skills/               技能库（运行时生成：<name>/v{n}/impl.py + skill.json）
docs/                 架构文档 / 面试 Q&A
tests/                pytest（含可选的真实 HTTP 检查）
scripts/              执行器对比基准（local vs docker）
```

## 已知限制（MVP 边界）

- 本地执行器仅供开发。Docker 模式需安装 Docker 并配置 `AUTOSKILL_EXECUTOR=docker`，仍需审查运行权限和资源限制。
- HTTP 类技能走 **egress 白名单**：操作员配置 `AUTOSKILL_EGRESS_HOSTS=api.github.com,...`，生成器声明的域名必须是部署白名单子集，运行时四点校验（DNS/连接/发送/URL）只放行白名单域名；未配置 = 全禁网（默认）
- 运行 `python -m autoskill serve --port 8000` 后，打开 http://127.0.0.1:8000/ui 体验内置界面。当前项目面向单实例使用。
