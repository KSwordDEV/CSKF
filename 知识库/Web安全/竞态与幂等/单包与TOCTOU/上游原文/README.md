# 上游原文说明：单包攻击与 TOCTOU 竞态测试

本目录归档本专题引用的 OWASP 文档、OWASP WSTG 与 RFC 9113 原文，取得与归档日期均为 **2026-12-24**。文件按上游原样保存，校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：OWASP CheatSheetSeries

- 仓库：<https://github.com/OWASP/CheatSheetSeries>
- 固定提交：`43afc3e61edbd454d7ac72597a95602bd13d16f0`（`master`，提交日期 2026-12-22）
- 取得方式：`git clone --depth 1 --filter=blob:none --no-checkout` 后按固定提交检出 `cheatsheets/`
- 许可：CC BY-SA 4.0，原文见 [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md)
- 说明：**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md](CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md) | 服务端状态机、竞态条件、数据库事务与条件更新、幂等键 |
| [CheatSheetSeries/Path_Traversal_Prevention_Cheat_Sheet.md](CheatSheetSeries/Path_Traversal_Prevention_Cheat_Sheet.md) | 符号链接与 TOCTOU 路径/文件竞态、`openat2` 与目录限制 |
| [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md) | CC BY-SA 4.0 许可原文 |

## 来源 2：OWASP Web Security Testing Guide（WSTG）

- 仓库：<https://github.com/OWASP/wstg>
- 标签：`v4.2`（标签对象 `e7267903759671fa38b478628725d8ef78d07c03`，解引用提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`）
- 取得方式：`git clone --branch v4.2 --depth 1`
- 许可：CC BY-SA 4.0，原文见 [WSTG-v4.2/LICENSE](WSTG-v4.2/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [WSTG-v4.2/04-Test_for_Process_Timing.md](WSTG-v4.2/04-Test_for_Process_Timing.md) | WSTG-BUSL-04：流程时序、预订占位、报价延迟等时间窗口测试 |
| [WSTG-v4.2/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md](WSTG-v4.2/05-Test_Number_of_Times_a_Function_Can_Be_Used_Limits.md) | WSTG-BUSL-05：功能调用次数上限与滥用用例 |
| [WSTG-v4.2/LICENSE](WSTG-v4.2/LICENSE) | CC BY-SA 4.0 许可原文 |

## 来源 3：RFC 9113（HTTP/2）

- 文档：RFC 9113, *HTTP/2*, IETF, 2022 年 6 月
- 原始地址：<https://www.rfc-editor.org/rfc/rfc9113.txt>
- 取得方式：PowerShell `Invoke-WebRequest` 抓取纯文本；取得日期 2026-12-24
- 文件：[RFC9113/rfc9113.txt](RFC9113/rfc9113.txt)
- 说明：RFC 文本版权归 IETF Trust 与文档作者；**独立归档，不并入自写 MIT 内容**。

## 校验

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部为 `True` 表示归档文件与清单一致；清单自身不在清单内。
