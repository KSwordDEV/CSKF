# 上游原文说明：Web 缓存投毒与缓存欺骗

本目录归档本专题引用的官方规范与 OWASP 速查表原文，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：OWASP CheatSheetSeries

- 仓库：<https://github.com/OWASP/CheatSheetSeries>
- 固定提交：`43afc3e61edbd454d7ac72597a95602bd13d16f0`（`master`，提交日期 2026-12-22）
- 取得方式：`git clone --depth 1 --filter=blob:none --no-checkout` 后按固定提交检出 `cheatsheets/` 目录
- 许可：Creative Commons Attribution-ShareAlike 4.0 International（CC BY-SA 4.0），原文见 [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md)
- 说明：**独立归档，不并入自写 MIT 内容**；引用时保留署名与相同方式共享要求。

| 文件 | 内容 |
| --- | --- |
| [CheatSheetSeries/Web_Cache_Security_Cheat_Sheet.md](CheatSheetSeries/Web_Cache_Security_Cheat_Sheet.md) | 响应分级、缓存键设计、缓存投毒/欺骗防护、CDN 与源站策略协调、应用级缓存、完整缓存路径测试 |
| [CheatSheetSeries/HTTP_Headers_Cheat_Sheet.md](CheatSheetSeries/HTTP_Headers_Cheat_Sheet.md) | `Cache-Control`、`Vary`、`Set-Cookie`、`Host`/转发头相关安全响应头说明（节选引用） |
| [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md) | CC BY-SA 4.0 许可原文 |

## 来源 2：RFC 9111（HTTP Caching）

- 文档：RFC 9111, *HTTP Caching*, IETF, 2022 年 6 月
- 原始地址：<https://www.rfc-editor.org/rfc/rfc9111.txt>
- 取得方式：PowerShell `Invoke-WebRequest` 抓取纯文本后原样保存；取得日期 2026-12-24
- 文件：[RFC9111/rfc9111.txt](RFC9111/rfc9111.txt)
- 许可与使用：RFC 文本版权归 IETF Trust 与文档作者，按 RFC 发布条款引用；本目录仅作独立归档，**独立归档，不并入自写 MIT 内容**。

## 来源 3：RFC 9110（HTTP Semantics）

- 文档：RFC 9110, *HTTP Semantics*, IETF, 2022 年 6 月
- 原始地址：<https://www.rfc-editor.org/rfc/rfc9110.txt>
- 取得方式：PowerShell `Invoke-WebRequest` 抓取纯文本后原样保存；取得日期 2026-12-24
- 文件：[RFC9110/rfc9110.txt](RFC9110/rfc9110.txt)
- 许可与使用：RFC 文本版权归 IETF Trust 与文档作者，按 RFC 发布条款引用；本目录仅作独立归档，**独立归档，不并入自写 MIT 内容**。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致。SHA-256 清单自身未列入清单，需与提交记录或分发记录核对。
