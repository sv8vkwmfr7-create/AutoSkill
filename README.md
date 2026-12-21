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
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
Copy-Item .env.example .env
```

在 `.env` 配置 `AUTOSKILL_LLM_API_KEY`、模型和服务地址。模型调用可能产生费用。本地执行器仅供开发，请在隔离环境中试用生成的代码。

```powershell
.\.venv\Scripts\python.exe -m autoskill ensure "Count the UTF-8 bytes in the string 'hello'"
.\.venv\Scripts\python.exe -m autoskill skills
```

查看返回的 `path` 与技能列表，再换个问法测试复用。仓库中的 [2026-11-19 评测](eval/report.md) 记录了 15/15 次池内路由正确、14/15 次新技能生成通过校验。样本与运行环境见报告。

### 从真实调用失败中学习

**[8 项未稳定场景修复报告](eval/stability-report.md)**　已增加输出类型约束、逐字符回归预期和正负边界探针。DeepSeek 余额不足前，串行实测第一轮 7/8，第二轮仅前三项取得结果。停止付费调用后，8 项脚本化离线回放全部通过。40 个新业务场景已固定，等待模型额度后实测。

**[最新 DeepSeek 实测](eval/independent-report.md)**　上轮 9 个失败场景在修复后连续两轮全部通过。冻结代码后另选 36 个公开项目业务场景，两轮通过 29 项和 28 项，**28/36（77.8%）两轮都通过**。新组使用改编规则和自建故障函数，未测生产流量。修复事件的 `stage` 字段记录失败阶段。

**[上一轮独立实测](eval/transfer-report.md)**　合同期限、包裹重量、广告点击率三个旧故障两轮均通过，每项核对 7 个输入。冻结代码后，另选 30 个公开项目业务场景，用 DeepSeek 实测两轮，同样的 **21/30（70%）** 通过。每轮 1 项未采集，8 项未升级。新旧题目不同，不能直接比较百分比。

描述中明确声明且在白名单内的数量单位可随样例发送给模型，零值可能保留。旧记录丢失的单位无法自动还原。对明确限定在 0 到 1 的双数值输入，修复时还会用稳定旧版校验两组互换输入，防止丢失已有上限。

**[DeepSeek 业务场景评测](eval/business-report.md)**　36 个新场景中，16 个用于调优，另 20 个用于独立验收。验收组基线通过 4/20，优化后两轮均通过 17/20（85%）。每轮有一个版本虽已替换，却在额外检查中算错，已计为失败。场景来自公开业务规则和自建故障实现，尚未测量生产流量中的成功率。

[早期 12 项合成故障实验](eval/repair-report.md) · [业务用例](scripts/business_cases.py) · [验收用例](scripts/business_holdout.py)

例如，加法技能在输入 `7, 5` 时抛出异常。AutoSkill 先用旧版本复现，再把预期结果 `12` 固定为回归测试。即使候选代码通过了自己的测试，返回 `99` 也会触发重试。通过验证后，用例会随新版本写入 `skills/<name>/vN/tests.json`，后续升级继续回放。

| 入口 | 何时修复 | 调用方看到什么 |
| --- | --- | --- |
| `ensure` | 召回或首次生成的纯计算技能发生可学习的运行异常时 | 在同一次请求中尝试修复，成功后返回影子执行结果 |
| `call` | 连续失败触发隔离时，默认 3 次。存在可回退的稳定版时优先回退 | 保留当次失败。同步修复成功后，下次调用使用新版本 |

**预期值从哪里来？** 优先使用当前版本同输入的测试。缺少答案时，模型先按技能描述与参数定义推导预期，再单独生成代码。来源记录为 `existing` 或 `model`。模型也可能推断错误，重要规则请用人工测试覆盖。无法确定预期、复现失败或验证不通过时不会发布候选。可在 `/events` 查看 `repair` 记录。

**数据和费用**　默认开启，设 `AUTOSKILL_FAILURE_LEARNING=0` 后重启可关闭。每个技能最多保留 5 个待处理样例，存于本地 `skill.json` 的 `pending_failures`。只采集部分运行异常，跳过网络技能和公开演示模式。对象和列表最多嵌套 4 层，未声明字段和疑似敏感字段会使整条样例跳过。文本替换后仍保留字符宽度、重复关系和部分分隔符。嵌套数据中的数值和布尔值可能原样保存并发送给模型。字段筛选无法识别所有隐私数据。修复会增加延迟和模型费用，原有调用日志独立于此功能。

**离线复现**　安装开发依赖后执行 `python -m pytest tests/test_failure_learning.py -q`。[专项测试](tests/test_failure_learning.py) 使用真实子进程执行技能，模型回复由脚本提供。

### 升级前如何检查旧功能

假设字符串重复技能已经能把 `xy` 重复两次得到 `xyxy`。候选版本虽然答对了当前请求 `ab × 3`，却把旧输入算错了。只要稳定版的 `tests.json` 收录了这条用例，AutoSkill 就会拦下这次升级，保留原版本和原有隔离状态。

1. **判定稳定**　默认连续成功 2 次才标为稳定版。一次失败会清零连续成功次数。可通过 `AUTOSKILL_ROLLBACK_MIN_SUCCESSES` 调整门槛。
2. **回放旧用例**　同名纯计算技能升级时，先运行最近稳定版保存的测试和当前版本已学到的回归用例，再执行当前请求。测试文件缺失、损坏或用例失败都会阻止切换。
3. **查看结果**　`detail.regression_cases` 是基线用例总数，`detail.regression_failed_case` 是首个失败用例的下标，从 0 开始。声明网络访问的技能跳过历史回放，避免重复请求。

[回归测试](tests/test_production.py) · [稳定版判定测试](tests/test_circuit_breaker.py) · [升级逻辑](autoskill/service.py)

## English

**Reuse an existing tool or generate a tested Python function for a new request.** Python 3.12+ · [MIT](LICENSE)

AutoSkill retrieves candidate skills, asks a model to select a match and generates a function when needed. New candidates pass static checks and self-tests before registration. Repeated failures isolate a skill and trigger a repair path with shadow testing.

### Learning from failed calls

**[Eight unstable cases](eval/stability-report.md)** · Added output-type constraints, per-character oracle validation and signed boundary probes. Before the DeepSeek balance failure, serial run A passed 7/8. Run B completed only three cases. All eight scripted offline replays passed. Forty fresh business cases are frozen for a later live run.

**[Latest DeepSeek evaluation](eval/independent-report.md)** · All nine previous misses passed twice after repair. With code frozen, 29 and 28 of 36 new cases passed respectively. **28/36 (77.8%) passed both runs.** The suite adapts public project rules with constructed faulty functions. Production performance remains unmeasured. Repair events now report the failure `stage`.

**[Previous independent evaluation](eval/transfer-report.md)** · Both runs passed seven checks each for contract duration, parcel weight and capped click-through rate. After freezing the code, we selected 30 new scenarios from public projects. DeepSeek repaired the same **21/30 (70%)** twice. Each run missed one capture and blocked eight upgrades. Different suites preclude a direct comparison with earlier rates.

Declared, allowlisted quantity suffixes and zeros can reach the model unchanged. Previously discarded units cannot be recovered from stored samples. For two-number inputs with an explicit 0–1 bound, repairs also check swapped values against the stable version to preserve existing caps.

**[Live DeepSeek business benchmark](eval/business-report.md)** · Of 36 new scenarios, 16 were used for tuning and 20 for acceptance. The baseline passed 4/20. Both final runs passed 17/20 (85%). One promoted version failed an extra check in each run and counted as a miss. The suite uses public business rules and constructed legacy functions. Production reliability remains unmeasured.

[Earlier 12-case experiment](eval/repair-report.md) · [Development cases](scripts/business_cases.py) · [Acceptance cases](scripts/business_holdout.py)

Suppose an addition skill raises an exception on `7, 5`. AutoSkill reproduces the failure on the old version and freezes `12` as the expected result before generating code. A patch returning `99` fails the new test even if its own tests pass. Successful upgrades keep these cases in `skills/<name>/vN/tests.json`.

- **Ensure** can repair a failed recall or first execution within the same request and return the shadow result.
- **Call** attempts synchronous repair when the circuit breaker isolates a skill, by default after three consecutive failures. Rollback to an available stable version takes priority. The original call still reports its failure. The next call uses the repaired version if promotion succeeded.
- **Expected results** come from matching tests first, otherwise from a separate model request before code generation. The saved source is `existing` or `model`. Model predictions can be wrong. Supply reviewed tests for critical rules. Unresolved expectations or failed checks block promotion. Inspect `repair` events at `/events`.

Set `AUTOSKILL_FAILURE_LEARNING=0` and restart to disable learning. Each skill stores up to five pending examples under `pending_failures` in its local `skill.json`. Only selected runtime exceptions qualify. Network skills and showcase mode are excluded. Objects and lists support up to four levels of nesting. Undeclared or suspected sensitive fields exclude the entire sample. Synthetic text retains character widths, repetition and some separators. Nested numbers and booleans may be stored and sent to the configured model unchanged. Filtering cannot identify every private value. Existing call logs are separate. Repairs add latency and may incur model charges.

Run `python -m pytest tests/test_failure_learning.py -q` with development dependencies installed. The [offline tests](tests/test_failure_learning.py) execute real skill subprocesses with scripted model replies.

### How upgrades preserve existing behavior

A candidate could correctly repeat `ab` three times yet silently return the wrong answer for `xy` twice. If the stable version includes the second case, replay catches the regression before the candidate goes live.

- A version becomes stable after two consecutive successes by default. A failure resets the streak. Set `AUTOSKILL_ROLLBACK_MIN_SUCCESSES` to change the threshold.
- For a same-name upgrade without network access, AutoSkill replays the most recent stable version’s saved tests before trying the current request. Missing or malformed test files and failing cases block promotion. Skills with outbound access skip replay to avoid duplicate requests.
- `detail.regression_cases` gives the baseline size. `detail.regression_failed_case` identifies the first failing case by zero-based index. Learned cases remain active even before the current version is marked stable.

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
