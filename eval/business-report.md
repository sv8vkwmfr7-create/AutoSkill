# AutoSkill · 业务场景自动修复评测 / Business repair benchmark

2026-12-19 · Windows · Python 3.14.7 · `deepseek-chat` · [评测脚本 / Harness](../scripts/bench_repairs.py)

**未用于调优的 20 项验收场景，基线通过 4 项，优化后两轮各通过 17 项，成功率从 20% 升到 85%。** 两轮失败的都是相同的 3 项。每轮有 18 个候选实际替换了旧版，只有 17 个通过全部业务断言。

**On 20 held-out scenarios, the baseline passed 4 and both final runs passed 17 (85%).** The same three cases failed twice. Each final run promoted 18 candidates. One promoted implementation failed an extra check. This measures controlled reproductions of business rules, not live production traffic.

## 运行记录 / Run log

| 阶段 / Run | 调用模型的场景 / Reached model | 替换 / Promoted | 通过 / Passed | 请求 / Calls | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| [调优基线 / Dev baseline](business-dev-before.json) | 7/16 | 7 | 7/16 | 14 | 11,027 |
| [嵌套输入 / Nested inputs](business-dev-after.json) | 16/16 | 11 | 11/16 | 36 | 32,394 |
| [输出类型 / Output types](business-dev-final.json) | 16/16 | 14 | 13/16 | 34 | 30,362 |
| [调优最终版 / Dev final](business-dev-blind.json) | 16/16 | 14 | 14/16 | 34 | 31,070 |
| [验收基线 / Holdout baseline](business-holdout-before.json) | 6/20 | 4 | 4/20 | 10 | 6,853 |
| [验收 A / Holdout A](business-holdout-A.json) | 20/20 | 18 | 17/20 | 38 | 32,968 |
| [验收 B / Holdout B](business-holdout-B.json) | 20/20 | 18 | 17/20 | 38 | 32,966 |

- 最终验收两轮共 76 次模型请求、65,934 个 token。每项平均 3.26 秒，按每个场景从故障触发到验收完成的耗时计算，包含子进程开销，不含预热。基线只有 6 项进入模型，覆盖提升也增加了费用。表中不含单项诊断请求。
- The final holdout runs used 76 model calls and 65,934 tokens. Mean per-case time was 3.26 seconds from failure through verification, excluding warm-up. The table excludes diagnostic calls. Higher capture coverage increases model usage.

## 评测约定 / Protocol

1. [16 个调优案例](../scripts/business_cases.py)与[20 个验收案例](../scripts/business_holdout.py)分别固定。两个集合没有相同的技能名，部分业务规则和错误类型相近。作者编写了两组题目，因此这里的隔离是按调优是否使用结果划分。先离线确认 36 个旧实现都能通过正常输入、在故障输入抛出异常。基线为 [3124b07](https://github.com/sv8vkwmfr7-create/AutoSkill/commit/3124b07792298b59cf4283140e1c2a3c741eb9c2)。
2. 验收基线先运行，调优期间不查看验收分数或逐项结果。固定最终实现后连续实测两轮，再核对基线。所有报告的 `fixture_sha256` 均从场景内容计算，同组一致。验收组两轮重复使用相同 20 道题，不能当作 40 个不同案例。
3. 每项独立创建临时技能。已知用例连续成功两次后，第三次连续故障触发修复。旧实现直接执行有缺陷的业务逻辑，通过缺字段、空集合、单位转换或零分母等自然产生异常。温度为 0，并行度为 3，每个场景最多一次预期推导和两轮生成。模型输出仍可能波动。
4. 必须切换版本，并通过原故障输入、原正常输入和两项未作为测试样例发给模型的附加检查。四个期望在运行前确定。用真实子进程执行，按返回值对比。未触发修复、验证被拒或任一输出不符都计为失败。

The 16 development and 20 acceptance fixtures were written together, with related domains but separate scenarios. Acceptance scores were withheld until the implementation was fixed. A shared fixture digest checks that each split remained unchanged. Each legacy function runs twice successfully before three failing calls trigger repair. There is no explicit exception injection in these business fixtures. Temperature was zero, with three workers, one prediction and at most two generation attempts per scenario. Passing requires promotion and correct output for the triggering call, the known example and two extra checks. The same 20 scenarios ran twice.

## 场景来源 / Provenance

以下开源项目提供了业务规则和部分公开测试数值。其余输入、旧实现及故障条件由本项目构造。这里没有运行上游完整系统，也没有读取客户交易明细。These are small, independently implemented reproductions. They do not establish defects in the upstream products.

| 公开测试 / Source | 采用的规则或输入 / Adaptation |
| --- | --- |
| [WooCommerce coupons](https://github.com/woocommerce/woocommerce/blob/ac84d33f0fed50c5f494ed7d5ba68159a708828b/plugins/woocommerce/tests/legacy/unit-tests/coupon/coupon.php) | 叠加优惠，单价 18、数量 4，依次减免 20% 和 100%。只核对商品金额。 |
| [ERPNext payments](https://github.com/frappe/erpnext/blob/9af067e04c0070a1e503e10cf6468fc19f1ac084/erpnext/accounts/doctype/payment_entry/test_payment_entry.py) | 两张各 250 的发票合并分配 500。 |
| [ERPNext stock reconciliation](https://github.com/frappe/erpnext/blob/32f4efd866fd2a2bd9af46935a8d9b7865458cfc/erpnext/stock/doctype/stock_reconciliation/test_stock_reconciliation.py) | 缺失估价、数量为零和盘点调整，取部分数量与单价。 |
| [Saleor checkout](https://github.com/saleor/saleor/blob/6e3ac84d57a574b8ac9d22216de069616ed0b4df/saleor/checkout/tests/test_calculations.py) | 9.60 × 7 的订单按 3% 整行优惠，本评测约定四舍五入至分。 |
| [Django text tests](https://github.com/django/django/blob/454f44fc8f52d0b925a7661b9809061f257eeac9/tests/utils_tests/test_text.py) | 商品短名中的标点、下划线及边界清理。 |

## 逐项验收 / Holdout results

✓ = 通过 / passed · `not_captured` = 未触发修复 / no repair · `not_promoted` = 未替换 / blocked · `wrong_result` = 已替换但结果错误 / promoted with incorrect output

| 场景 / Scenario | 基线 / Base | A | B |
| --- | --- | --- | --- |
| 叠加优惠 · `promo_stack` | not_captured | ✓ | ✓ |
| 多笔收款找零 · `cash_change` | not_captured | ✓ | ✓ |
| 批次到期 · `batch_expiry` | not_captured | ✓ | ✓ |
| 退货净额 · `net_returns` | not_captured | ✓ | ✓ |
| 库存估值 · `inventory_value` | not_captured | ✓ | ✓ |
| 准时率 · `on_time` | ✓ | ✓ | ✓ |
| 分区配送费 · `zone_fee` | not_captured | ✓ | ✓ |
| 跨夜班次 · `shift_hours` | not_captured | ✓ | ✓ |
| 商品 URL 短名 · `catalog_slug` | ✓ | ✓ | ✓ |
| 附件扩展名 · `attachment_ext` | ✓ | ✓ | ✓ |
| 工单优先级 · `ticket_priority` | not_captured | ✓ | ✓ |
| 货位去重 · `warehouse_slots` | not_captured | ✓ | ✓ |
| 最长等待 · `service_window` | ✓ | ✓ | ✓ |
| 装箱数 · `packing_boxes` | not_captured | ✓ | ✓ |
| 退款比例 · `refund_ratio` | not_captured | ✓ | ✓ |
| 合同期限 · `contract_term` | not_promoted | not_promoted | not_promoted |
| 包裹重量 · `parcel_mass` | not_promoted | not_promoted | not_promoted |
| 区域销售汇总 · `regional_sum` | not_captured | ✓ | ✓ |
| 广告点击率 · `campaign_ctr` | not_captured | wrong_result | wrong_result |
| 物流计费重量 · `freight_weight` | not_captured | ✓ | ✓ |

### 仍未解决 / Remaining failures

- **期限与重量**　`2Y` 与 `1.5kg` 合成后分别为 `1X` 和 `1.2xy`，单位语义丢失。两轮均只完成一次模型调用并记录 ValueError，未晋升。单位替换是可能原因，未保存模型正文，无法确认唯一原因。
- **广告点击率**　两轮都通过零曝光故障和原正常输入，但在 2 次曝光、3 次点击时未正确返回约定上限 1。该场景已替换版本，仍按失败计。
- Term and parcel inputs lost unit markers during masking. Both stopped after one model call. The exact model responses were not retained. The click-through-rate repair missed the cap of 1 when clicks exceeded impressions. These cases were left in the acceptance set without further tuning.

## 改动与限制 / Changes and limits

支持嵌套对象和列表，保留相同文本的对应关系。任一层出现疑似敏感字段、未声明字段或超限输入，整个样例会被跳过。历史用例只提供输出类型提示，模型预测的回归答案保留在本地验证，代码生成与重试不直接接收该答案。两次调用仍可能来自同一模型，无法保证独立正确。

The collector now supports bounded nested inputs. Output types guide prediction without transmitting historical values for that hint. Patch generation and retries do not receive the predicted target directly. Both tasks can still use the same model. The benchmark focuses on local, exception-triggered repairs. It does not measure routing, network integrations, silent original errors or production reliability.

## 复跑 / Reproduce

配置模型后在仓库根目录执行。复跑会产生 API 费用，输出路径必须尚不存在。基线对比时把本次的三个评测脚本复制到基线版本的 `scripts/` 目录，再使用相同命令。Run from the repository root with provider credentials. Choose fresh output paths. Calls incur charges.

```bash
python scripts/bench_repairs.py --live --suite dev --out eval/my-dev.json
python scripts/bench_repairs.py --live --suite holdout --out eval/my-holdout.json
```
