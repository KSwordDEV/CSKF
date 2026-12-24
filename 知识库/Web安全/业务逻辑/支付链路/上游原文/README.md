# 上游原文说明：业务逻辑与支付链路

本目录归档本专题引用的 OWASP CheatSheetSeries 与 OWASP WSTG 原文，取得与归档日期均为 **2026-12-24**。文件按上游原样保存，校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：OWASP CheatSheetSeries

- 仓库：<https://github.com/OWASP/CheatSheetSeries>
- 固定提交：`43afc3e61edbd454d7ac72597a95602bd13d16f0`（`master`，提交日期 2026-12-22）
- 取得方式：`git clone --depth 1 --filter=blob:none --no-checkout` 后按固定提交检出 `cheatsheets/`
- 许可：CC BY-SA 4.0，原文见 [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md)
- 说明：**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md](CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md) | 服务端重算价格、显式状态机、拒绝步骤重放、竞态与幂等键、业务不变量与威胁建模 |
| [CheatSheetSeries/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.md](CheatSheetSeries/Third_Party_Payment_Gateway_Integration_Cheat_Sheet.md) | 第三方支付五步流程、订单数据校验、回调伪造/重放/竞态风险与缓解、日志监控 |
| [CheatSheetSeries/Transaction_Authorization_Cheat_Sheet.md](CheatSheetSeries/Transaction_Authorization_Cheat_Sheet.md) | 交易授权顺序、状态转换控制、授权凭据唯一性/有效期/防暴力尝试 |
| [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md) | CC BY-SA 4.0 许可原文 |

## 来源 2：OWASP Web Security Testing Guide（WSTG）

- 仓库：<https://github.com/OWASP/wstg>
- 标签：`v4.2`（标签对象 `e7267903759671fa38b478628725d8ef78d07c03`，解引用提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`）
- 取得方式：`git clone --branch v4.2 --depth 1`
- 许可：CC BY-SA 4.0，原文见 [WSTG-v4.2/LICENSE](WSTG-v4.2/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [WSTG-v4.2/01-Test_Business_Logic_Data_Validation.md](WSTG-v4.2/01-Test_Business_Logic_Data_Validation.md) | WSTG-BUSL-01：业务数据逻辑校验、按日批量余额/额度示例、DDo$ 案例 |
| [WSTG-v4.2/04-Test_for_Process_Timing.md](WSTG-v4.2/04-Test_for_Process_Timing.md) | WSTG-BUSL-04：流程时序、占位不释放、延迟确认报价窗口 |
| [WSTG-v4.2/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md](WSTG-v4.2/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md) | WSTG-BUSL-05：优惠/折扣重复使用与调用次数限制 |
| [WSTG-v4.2/LICENSE](WSTG-v4.2/LICENSE) | CC BY-SA 4.0 许可原文 |

## 校验

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部为 `True` 表示归档文件与清单一致；清单自身不在清单内。
