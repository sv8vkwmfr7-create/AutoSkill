# AutoSkill · 真实模型自动修复评测 / Live repair benchmark

2026-12-19 · Windows · Python 3.14.7 · [评测脚本 / Harness](../scripts/bench_repairs.py)

**同一组 12 个合成故障，基线修复 6 个，最终版连续两轮各修复 12 个。** 提升主要来自文本故障能进入修复流程。基线中只有 6 个场景触发模型，这 6 个全部通过。最终版两轮共用 48 次模型调用和 37,111 个 token，单个场景平均耗时约 4.08 秒。

**The baseline repaired 6 of 12 injected faults. Both final runs repaired 12 of 12.** The largest gain was in capturing text failures. All six cases that reached the model at baseline already passed. The two final runs used 48 model calls and 37,111 tokens, averaging 4.08 seconds per scenario.

| 版本 / Run | 触发模型 / Reached model | 通过 / Passed | 调用 / Calls | Tokens | 未通过 / Misses |
| --- | ---: | ---: | ---: | ---: | --- |
| [基线 / Baseline](repair-baseline.json) | 6 | 6/12 | 12 | 8757 | `utf8_size`, `emoji_count`, `split_lines`, `count_tabs`, `leap_year`, `first_unique` |
| [文本结构 / Text structure](repair-optimized.json) | 12 | 10/12 | 28 | 22503 | `utf8_size`, `leap_year` |
| [字节宽度 / Byte widths](repair-recheck.json) | 12 | 10/12 | 26 | 20641 | `leap_year`, `first_unique` |
| [简化自测 A / Short tests A](repair-prompt-1.json) | 12 | 11/12 | 25 | 19725 | `emoji_count` |
| [简化自测 B / Short tests B](repair-prompt-2.json) | 12 | 11/12 | 26 | 20986 | `emoji_count` |
| [最终 A / Final A](repair-final-1.json) | 12 | 12/12 | 24 | 18491 | — |
| [最终 B / Final B](repair-final-2.json) | 12 | 12/12 | 24 | 18620 | — |

## 如何判定修复成功

1. [基线代码](https://github.com/sv8vkwmfr7-create/AutoSkill/commit/ae9daf8c1a484643ecfc982321b9d94353ec6f38) 与各轮使用相同脚本。6 个场景处理数值或列表，6 个处理文本。每项在临时目录创建一个纯计算技能，先用已知输入成功调用两次，再用同一输入连续触发 3 次预设异常。
2. 只有自动切换到新版本，且**原故障输入、旧版正常输入、两个未传给模型的额外输入**都与预先写好的期望值一致，才算通过。额外输入未作为验收样例传给模型，但模型可能自行生成相同样例。未采集、未晋升和输出错误均计入分母。
3. 配置名为 `deepseek-chat`，连通性探测返回 `deepseek-flash`。各轮记录的是请求配置名。温度 0，单个场景最多一次预期值推导和两次代码生成，3 个场景并行。技能由真实本地子进程执行。耗时从触发故障开始，含修复和验收，不含预热。表中只统计完整评测轮次，不含连接探测和单项排查。

## 哪些改动有效

- 基线把不同字符替换成同一个字符，还丢失了控制字符与 UTF-8 宽度。6 个文本故障全部无法复现。保留字符重复关系、零位、换行、制表符和编码宽度后，12 个场景都能进入修复流程。
- 首轮文本优化后，模型曾把两个汉字和一个 ASCII 字符算成 5 字节，并错误判断合成年份的闰年属性。现在为非 ASCII 输入提供逐字符字节宽度，非零数字按首次出现顺序从 1 开始映射。期望值仍先于候选实现确定。
- 后续两轮中，补充平面字符计数未能晋升。单独复跑有成功也有失败，无法确认唯一原因。最终提示要求短小自测和合法 JSON 转义，同时避免合成标识符与原文完全相同。两个最终轮次都通过，不能据此断定某条提示单独解决了问题。

## Method and limits

Each isolated skill passes a known example twice, then raises an injected exception three times. Success requires a promoted version and correct outputs on the original failure, the known example and two extra inputs withheld from the prompt. Missed captures, blocked promotions and incorrect outputs count as failures.

All runs requested `deepseek-chat`. A connectivity probe returned `deepseek-flash`. Temperature was zero, with one prediction and up to two generation attempts per case, three workers and a local subprocess executor. Timing excludes warm-up. The table excludes diagnostic calls. Character structure helped reproduce the six missed failures. The later changes added byte-width metadata, simpler synthetic digits and clearer JSON guidance.

**范围 / Scope**　这 12 个案例用于调优，重复两轮仍是 12 个不同故障。结果只反映这组直接调用的纯计算技能，不能外推为生产成功率。未测真实用户日志、网络技能、路由选择或无异常的静默错误。保留字符结构会暴露长度、重复关系和分隔符。不要把这种替换当作完整匿名化。

These are 12 distinct tuning scenarios repeated across runs. The results do not estimate production reliability. The suite excludes private traffic, network skills, routing and silent wrong answers without an exception. Synthetic text still reveals length, repetition and separators.

## 复跑 / Reproduce

在仓库根目录配置模型后运行。命令会产生模型费用，请使用新的输出路径。脚本只写汇总和分项指标。基线复跑需将同一脚本放进基线版本的 `scripts/` 目录。

Configure the provider in the repository root and choose a fresh output path. This command incurs provider charges. For a baseline comparison, copy this same script into the baseline checkout.

```bash
python scripts/bench_repairs.py --live --out eval/repair-local.json
```
