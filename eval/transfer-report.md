# 自动修复独立实测 / Live repair evaluation

历史失败项 `contract_term`、`parcel_mass`、`campaign_ctr` 从上轮两次均失败，到本轮两次均通过。新组两轮逐项结果一致，**21/30 (70%)** 通过，未发现已升级版本在额外检查中算错。

All three historical failures passed twice. The same 21 of 30 fresh cases passed both runs. No promoted version failed the external checks.

| 明细 / Results | 通过 / Passed | 模型调用 / Calls | Input tokens | Output tokens | 平均秒 / Mean s per case |
| --- | ---: | ---: | ---: | ---: | ---: |
| [regression-A](regression-A.json) | 3/3 | 6 | 4477 | 1078 | 4.27 |
| [regression-B](regression-B.json) | 3/3 | 6 | 4477 | 1092 | 4.36 |
| [transfer-A](transfer-A.json) | 21/30 | 59 | 44520 | 11352 | 3.38 |
| [transfer-B](transfer-B.json) | 21/30 | 58 | 43274 | 10892 | 3.43 |

## 未通过 / Misses in both runs

| 阶段 / Last observed stage | 场景 / Cases |
| --- | --- |
| 超过采集上限 / Input 1234567.25 exceeds 1,000,000 | `report_grouping` |
| 仅调用一次模型，未升级 / One call, no promotion | `retention_days`, `minor_digits`, `temperature_delta`, `meter_total`, `cli_limit` |
| 调用三次仍未升级 / Three calls, no promotion | `news_count`, `import_day`, `job_order` |

八项未升级均记录为 `ValueError`。日志未保存模型原始回答，具体原因仍待验证。All eight blocked upgrades recorded `ValueError`. The reports omit raw replies, so exact causes remain unverified.

## 方法与限制 / Method and limits

- 旧故障单列。合同期限与包裹重量保留描述中明确出现且在白名单内的单位，数字部分沿用字符替换。零和单位可能原样保留。已有脱敏记录中丢失的单位不会自动恢复。对明确限制在 0 到 1 的双数值输入，用稳定旧版试算 1:4 和 4:1，只保留成功且范围内的数值作回归对照。旧版也可能出错。
- 新组取自下列开源测试的业务规则，简化了输入与边界，并自行构造有缺陷的旧函数。每项先通过两次正常调用，再连续三次实际抛错。升级后独立核对触发输入、正常输入和两个额外输入。任一错误、未采集、未升级都算失败。没有使用客户流量，部分场景属于同一业务家族，不能将比率外推至生产。
- 三个历史故障各查 7 个输入，包含原 4 个和新增 3 个。每个场景每轮新建临时目录。所有评测使用 Windows 本地执行，模型名为 `deepseek-chat`，温度 0，最多重试生成一次。两轮使用同一批题，仅测重复性。修复器和评分器先冻结，选题后未再修改。没有在新组上测旧版，不能用上轮的 85% 计算提升。
- 首次与本地全套测试并行时，`stock_break` 在正常调用阶段失败，未产出完整报告。原因未确认。下表只计随后单独运行的完整批次，调用统计不含中断批次。

The three previously seen failures are regression checks. Declared allowlisted quantity suffixes survive masking. Stable bounded two-number skills supply additional reference outputs for reciprocal inputs. The old behavior can still be wrong.

The new contracts reduce public application tests to small Python skills with deliberately incomplete legacy functions. They exercise real exceptions and model calls in fresh directories, without production traffic. After two healthy calls and three failures, a promoted version must pass the trigger, the healthy case and two withheld checks. The regression suite adds three more checks per skill. Cases share rule families. Repeated runs measure consistency on the same set. No baseline was measured on this new set. An initial batch running alongside pytest stopped during a healthy call for `stock_break`. Its cause is unknown and incomplete usage is excluded.

## 可复核来源 / Public test sources

| 固定版本 / Pinned tests | 改编场景 / Adapted cases |
| --- | --- |
| [django/django · tests.py](https://github.com/django/django/blob/ef0196228539ed15c84f3d84c0ce902839c83d33/tests/humanize_tests/tests.py) | rank_display, report_grouping, news_count |
| [django/django · test_filesizeformat.py](https://github.com/django/django/blob/9c19aff7c7561e3a82978a272ecdaad40dda5c00/tests/template_tests/filter_tests/test_filesizeformat.py) | upload_label |
| [django/django · test_dateparse.py](https://github.com/django/django/blob/0d8548e5831bc610102d5e4b8a2366f26818a28a/tests/utils_tests/test_dateparse.py) | import_day, clock_import, media_seconds, retention_days |
| [frappe/hrms · test_leave_application.py](https://github.com/frappe/hrms/blob/57abcd27e35b58d5020542d845c9932d179d5b1a/hrms/hr/doctype/leave_application/test_leave_application.py) | leave_units |
| [frappe/hrms · test_salary_slip.py](https://github.com/frappe/hrms/blob/bf105a2f1d800bbd0fcc04b4a06c27f65c80dbc9/hrms/payroll/doctype/salary_slip/test_salary_slip.py) | attendance_credit, join_window |
| [Homebrew/brew · version_spec.rb](https://github.com/Homebrew/brew/blob/5a7a1ccbe3959bd728ec5713d02468b84bdb97fc/Library/Homebrew/test/version_spec.rb) | release_patch, catalog_minor |
| [python-babel/babel · test_numbers.py](https://github.com/python-babel/babel/blob/351b14508b0bdeeeb7b0feea92d768a753e1487d/tests/test_numbers.py) | currency_import, minor_digits, dashboard_percent, german_amount |
| [home-assistant/core · test_unit_conversion.py](https://github.com/home-assistant/core/blob/d4cd2ae5f66d3344b0890ae1cc0afbe4b90e53a0/tests/util/test_unit_conversion.py) | temperature_delta, meter_total, sensor_current |
| [aws/aws-cli · test_utils.py](https://github.com/aws/aws-cli/blob/f59e7fe0b0b78d88a7e5e2f99148522a870de037/tests/unit/customizations/s3/test_utils.py) | cli_limit, object_location, transfer_progress, job_order |
| [frappe/erpnext · test_loyalty_program.py](https://github.com/frappe/erpnext/blob/974f3f01fb9203d87940d15d2054d705db700fd4/erpnext/accounts/doctype/loyalty_program/test_loyalty_program.py) | loyalty_upgrade, points_valid, return_ledger |
| [frappe/erpnext · test_pricing_rule.py](https://github.com/frappe/erpnext/blob/ec618457d6c963a6a1969447d51be59762cd52d3/erpnext/accounts/doctype/pricing_rule/test_pricing_rule.py) | stock_break, quote_net, fixed_rebate |

## 复跑 / Reproduction

[Runner](../scripts/bench_repairs.py) · [Contracts and scoring pairs](../scripts/business_transfer.py) · [Previous suite](business-report.md)

Frozen Git blobs before selecting new cases, in order for generator, learning, service and runner: `b695dc1`, `fd59a2a`, `4c6cd83`, `f0ed49a`. Each JSON includes the full fixture SHA-256. Use fresh output paths. Live runs incur charges.

```sh
python scripts/bench_repairs.py --live --env .env --suite regression --out regression-local.json
python scripts/bench_repairs.py --live --env .env --suite transfer --out transfer-local.json
```
