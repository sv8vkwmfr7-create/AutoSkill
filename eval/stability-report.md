# 8 项未稳定场景修复报告 / Eight unstable cases

## 当前可验证结果 / Verified results

本轮开始时，DeepSeek 余额不足，接口返回 HTTP 402。此前本轮代码调整前的真实调用记录为

- 8 项串行重测第一轮通过 7/8。失败项是 `freight_discount`，候选在沙箱自测阶段被拒绝。
- 第二轮仅前 3 项取得完整结果，随后接口余额不足。已取得的 `freight_discount`、`ledger_balance`、`pos_reserved` 均通过。
- 其余第二轮没有可用模型响应，不能计为通过或失败。
- 付费调用停止后，使用脚本化模型答案进行 8 项离线流程回放，8/8 均通过故障输入、正常输入和两项外部检查。这验证的是修复流程和门禁，不是模型成功率。

The configured DeepSeek endpoint returned HTTP 402 for insufficient balance. Before the balance failure, serial live run A passed 7/8. Run B completed only its first three cases, all passing, before the endpoint became unavailable. The remaining B cases are unmeasured. Scripted offline replay passed all eight through failure capture, candidate tests, shadow execution and withheld checks. This is plumbing evidence, not a live-model rate.

## 修复内容 / Changes

- 依据稳定版本的历史输出类型，将回归预期类型传给生成提示。候选输出为标量时，沙箱错误会明确要求移除多余对象包装。
- 对含有“字母按键盘转换、其余字符保留”的字符串，预期推导要求逐字符数组并检查长度和非字母保留字符，最后再合并成字符串。
- 对描述明确含正负方向的整数字符串，加入稳定版 `-1` 与 `1` 对照输入。
- 事件日志继续记录失败阶段。模型无法确定预期时不升级。

The repair prompt now carries prior output types. Generated scalar results are kept scalar. Character mapping oracles check one result per character and preserve non-letter separators. Signed integer strings receive stable-version -1 and +1 probes. Unknown expectations still block promotion.

## 回放明细 / Offline replay

`tests/test_stability_replay.py` uses one scripted oracle and one scripted candidate per case. It does not call a network model. The complete local suite passed **174 tests**.

## 待完成的真实实测 / Pending live evaluation

账户恢复额度后，运行

```sh
python scripts/bench_repairs.py --live --env .env --suite stability --serial --out eval/stability-live-A.json
python scripts/bench_repairs.py --live --env .env --suite stability --serial --out eval/stability-live-B.json
python scripts/bench_repairs.py --live --env .env --suite external --serial --out eval/external-live-A.json
python scripts/bench_repairs.py --live --env .env --suite external --serial --out eval/external-live-B.json
```

新组固定为 40 个公开项目规则改编场景，指纹为 `aa016cd757e1bda1223b9e4cacfbfcbbc1e8fabc6cf509b2b8070b2e3d0a1a51`。不能把预检结果或脚本化回放结果当成这 40 项的 DeepSeek 成功率。

## 公开规则来源 / Public rule sources

本组来源覆盖 Saleor、ERPNext、HRMS、Wagtail、Scrapy 和 Airflow 的固定测试文件。每个场景是简化规则与自建旧实现，未使用客户数据。
