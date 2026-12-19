# 业务场景独立实测 / Independent business evaluation

**旧故障两轮均为 9/9。** 冻结代码后，36 个新场景两轮分别通过 29 项（80.6%）和 28 项（77.8%）。按两轮都通过计算为 **28/36（77.8%）**。没有已升级版本在四项外部检查中出错。

**All nine previous misses passed twice.** Of 36 new scenarios, 29 passed run A and 28 passed run B. **28/36 (77.8%)** passed both times. No promoted version failed the four external checks.

| 模型 deepseek-chat / Run | 通过 / Passed | Calls | Input tokens | Output tokens | 平均秒 / Mean seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| [recovery-final-A](recovery-final-A.json) | 9/9 | 18 | 8130 | 3327 | 3.79 |
| [recovery-final-B](recovery-final-B.json) | 9/9 | 18 | 8130 | 3239 | 3.73 |
| [independent-A](independent-A.json) | 29/36 | 80 | 38019 | 14239 | 3.49 |
| [independent-B](independent-B.json) | 28/36 | 79 | 37359 | 13896 | 3.44 |

| 未稳定通过 / Unresolved | A | B |
| --- | --- | --- |
| `freight_discount` | sandbox | sandbox |
| `ledger_balance` | sandbox | sandbox |
| `pos_reserved` | sandbox | sandbox |
| `order_floor` | sandbox | sandbox |
| `bundle_request` | sandbox | sandbox |
| `vanity_number` | sandbox | sandbox |
| `editor_newlines` | sandbox | sandbox |
| `relative_hours` | pass | promotion |

`sandbox` 表示候选未通过沙箱自测，`promotion` 表示在升级校验环节被拦截。仅凭阶段无法确认具体原因。The recorded stages identify where validation stopped, without establishing the underlying causes.

## 修复范围 / Recovery scope

上次两轮失败的 9 项来自 [原始报告](transfer-report.md)。本次调试先重放旧实现，队列排序偶尔自行通过。第一版改动两轮通过 [7/9](recovery-A.json) 和 [6/9](recovery-B.json)。以下是最终改动。

| 旧场景 / Previous cases | 改动 / Change |
| --- | --- |
| `report_grouping` | 单个大浮点数的千位分组场景改用保留符号的合成小数。保留原采集上限。 / Substitute a smaller signed decimal for oversized single-value grouping inputs. |
| `minor_digits`, `meter_total`, `cli_limit`, `temperature_delta` | 只保留描述中明确出现的白名单单位或币种，减少无效输入。 / Preserve declared allowlisted units and currency codes. |
| `retention_days`, `import_day` | 保留简单 ISO 周或日格式，合法紧凑日期替换为另一个合法日期。 / Preserve simple ISO duration markers and synthesize valid compact dates. |
| `news_count` | 明确整数字符串按整体数值匹配范围，防止错误的逐位替换。 / Treat integer ranges as whole-value matches. |
| `job_order` | 引导模型按有效排序键稳定排序，并生成更小、易核对的自测。 / Request stable keys and smaller self-tests. |

修复请求复用原有参数定义，减少重复生成嵌套 JSON。校验失败时，事件增加 `stage`，仍保留异常类别。模型无法确定期望时继续拒绝升级。已脱敏并丢失语义的历史记录没有迁移。常量代码和单位可能原样发给模型。

Repairs reuse the original parameter schema. Events now distinguish failure stages without storing model replies. Unknown expectations still block promotion. Old masked samples are unchanged. Declared codes and units can reach the model verbatim.

## 独立性和限制 / Independence and limits

1. 先冻结修复器与评分函数，再从下列公开项目测试选题。36 个场景使用简化业务规则、手工指定的输入输出和自建缺陷函数。没有生产日志或真实客户请求。不同场景可能共享业务模式。
2. 在 Windows 临时目录中，每项先两次正常调用，再连续三次真实抛错。自动修复后，在独立执行器调用中检查故障输入、正常输入和两个未提供给模型的额外输入。任一错误、未采集或未升级均计失败。
3. 首次并发批次在 `company_locale` 的旧版调用阶段触发 256 MB 内存限制，未形成完整报告。改用串行调度并逐项保存，未调高限额或修改评分。用量仅统计表中完整批次，排除诊断、调优与中断调用。
4. 两次实测复用同一批题，分别新建技能，测的是重复性。没有在本轮新题上测旧版，不能与上轮 70% 直接作差。

The repair code and scorer were frozen before selecting 36 new cases. The tests adapt public business rules using manually specified examples and incomplete Python functions. They do not replay customer incidents. Each fresh skill receives two healthy calls and three runtime failures. A promotion must pass the original failure, a known success and two additional withheld checks. Missed captures and blocked promotions count as failures.

An initial concurrent attempt stopped on a 256 MB memory limit during a legacy call for `company_locale`. The complete independent runs used serial scheduling with the same limit and scorer. Usage excludes diagnostics, tuning and interrupted calls. Both runs reuse the same rule families and measure repeatability. No baseline was measured on the new set.

## 固定来源 / Pinned source tests

| 上游项目 / Upstream | 改编场景 / Adaptations |
| --- | --- |
| [frappe/erpnext · test_payment_terms_template.py](https://github.com/frappe/erpnext/blob/73a7fd8c41d78115e0ba01d8cbe740ae012635dd/erpnext/accounts/doctype/payment_terms_template/test_payment_terms_template.py) | credit_window, unique_terms, discount_deadline |
| [frappe/erpnext · test_bom.py](https://github.com/frappe/erpnext/blob/5353c1cedf52fd0fa45c0e2c8423cf6a610f8468/erpnext/manufacturing/doctype/bom/test_bom.py) | operation_cost, kit_components, material_lines |
| [frappe/erpnext · test_shipping_rule.py](https://github.com/frappe/erpnext/blob/f1dbcda913ce0fb818c2b7796ffa6c93d99fa86b/erpnext/accounts/doctype/shipping_rule/test_shipping_rule.py) | shipping_overlap, freight_discount, replace_freight |
| [frappe/erpnext · test_payment_entry.py](https://github.com/frappe/erpnext/blob/9af067e04c0070a1e503e10cf6468fc19f1ac084/erpnext/accounts/doctype/payment_entry/test_payment_entry.py) | purchase_advance, ledger_balance |
| [frappe/erpnext · test_sales_invoice.py](https://github.com/frappe/erpnext/blob/b89da0b914e014ddea47930a2bf3712e5a382b1d/erpnext/accounts/doctype/sales_invoice/test_sales_invoice.py) | gross_split, net_rebate |
| [frappe/erpnext · test_batch.py](https://github.com/frappe/erpnext/blob/d14ac0d0da3f0733085fde2135fe9a8631c6b9aa/erpnext/stock/doctype/batch/test_batch.py) | pos_reserved, batch_release |
| [frappe/erpnext · test_sales_order.py](https://github.com/frappe/erpnext/blob/9af067e04c0070a1e503e10cf6468fc19f1ac084/erpnext/selling/doctype/sales_order/test_sales_order.py) | delivery_note, order_floor, bundle_request |
| [odoo/odoo · test_res_partner.py](https://github.com/odoo/odoo/blob/60f7afe05dbb57f9701381b433db9cbc98016499/odoo/addons/base/tests/test_res_partner.py) | company_locale |
| [Shopify/liquid · standard_filter_test.rb](https://github.com/Shopify/liquid/blob/9f4d7e78b880f2e72d01cbe610ea5b99d7dd6db8/test/integration/standard_filter_test.rb) | card_title, catalog_position, collection_price, collection_unique, product_blurb, excerpt_words |
| [pallets/jinja · test_filters.py](https://github.com/pallets/jinja/blob/a3dce7bb64c90adf3d5acd83c7a6b21f2d29a0b0/tests/test_filters.py) | grid_rows, grid_columns, region_roster, author_line, tag_identity |
| [django/django · test_text.py](https://github.com/django/django/blob/454f44fc8f52d0b925a7661b9809061f257eeac9/tests/utils_tests/test_text.py) | vanity_number, editor_newlines |
| [python-babel/babel · test_lists.py](https://github.com/python-babel/babel/blob/6f1a287ff5cf7e7ac9af186c70ff0a2b7ac175dc/tests/test_lists.py) | english_list |
| [python-babel/babel · test_dates.py](https://github.com/python-babel/babel/blob/42fd84e5a5c58cec061c45b7fea4b3551ab4b727/tests/test_dates.py) | relative_hours |
| [pallets/werkzeug · test_http.py](https://github.com/pallets/werkzeug/blob/6950811f03f188b5815420870c336de9bf36e272/tests/test_http.py) | language_choice, header_fields |

## 复核 / Reproduction

[Runner](../scripts/bench_repairs.py) · [Independent fixtures](../scripts/business_independent.py) · [Previous fixtures](../scripts/business_transfer.py)

Frozen Git blobs for generator, learning, service and runner are `6600eb8`, `d5dadca`, `24113c8` and `3498cd3`. Each report includes the fixture SHA-256. Use fresh paths for each paid run. For serial scheduling, set the runner's pool size to one in a local copy before running the independent suite.

```sh
python scripts/bench_repairs.py --live --env .env --suite recovery --out local-recovery.json
python scripts/bench_repairs.py --live --env .env --suite independent --out local-independent.json
```
