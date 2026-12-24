# 登录与账户接管：上游原文清单

本目录保存 OWASP Web Security Testing Guide（WSTG）中与登录枚举、邮箱绑定、密码重置、MFA/手机号、OIDC 回调与账号关联、会话固定直接相关的 6 篇英文原文及上游许可证。文件通过 `git archive HEAD <选定路径>` 原样导出，未改写文字、换行或内链；摘要见 [SHA256SUMS.txt](SHA256SUMS.txt)。自写分析与补写仅在 [主题 README](../README.md)，不改动上游原件。

## 来源与版本

| 项目 | 来源 URL | 固定版本 | 提交时间 | 取得时间 | 许可 |
| --- | --- | --- | --- | --- | --- |
| OWASP WSTG | `https://github.com/OWASP/wstg`（浅克隆 `--depth 1`） | commit `9416755578669d3ba84bfcd95b88f32581debaa3`（分支 `master`） | `2026-12-23T17:51:44-05:00` | 2026-12-24 | CC BY-SA 4.0（Creative Commons Attribution-ShareAlike 4.0 International，见 [LICENSE](wstg/LICENSE)） |

- 上游仓库地址：`https://github.com/OWASP/wstg`；许可全文来自同一 commit 根目录 `LICENSE`（20,561 字节）。
- 许可适用说明：WSTG 原文采用 CC BY-SA 4.0（非 MIT），**独立归档，不并入自写 MIT 内容**。上游原文中的署名、许可与相同方式共享条件随原文保留；本库自写的中文拆解与核对清单为独立创作，不复制上游段落的大段译文，仅作短句摘录与行号引用。
- 适用条件：WSTG 是测试方法指南，描述的是测试目标、观察信号与修复方向；它不是某个具体应用框架的实现契约，落地到具体语言/框架时仍需核对该框架版本行为。原文内部跨章相对链接指向未归档的 WSTG 其他章节或外部站点，离线点击若不存在属于预期的选章归档边界。

## 文件说明与角色

| 库内文件（相对本目录） | 上游原始路径 | 角色与覆盖问题 |
| --- | --- | --- |
| [wstg/LICENSE](wstg/LICENSE) | `LICENSE` | CC BY-SA 4.0 许可证原文 |
| [04-Account_Enumeration_and_Guessable_User_Account.md](wstg/document/07-Identity_Management/04-Account_Enumeration_and_Guessable_User_Account.md) | `document/07-Identity_Management/04-Account_Enumeration_and_Guessable_User_Account.md` | 登录成功/密码错/用户不存在响应对比、找回密码接口枚举、Soft 404/SPA fallback/WAF 200 挑战页、三组校准探针、标识符规范化与唯一约束（`document/...` 内行号 29–155、218–255） |
| [05-Email_Address_Verification.md](wstg/document/07-Identity_Management/05-Email_Address_Verification.md) | `document/07-Identity_Management/05-Email_Address_Verification.md` | 邮箱信任面清单、未验证先用、验证令牌与地址绑定、换邮箱重认证与旧地址通知、四类 Pre-Account Hijacking、邮件地址解析器差异（quoted local part、注释、RFC 2047 encoded-word、source route、Unicode/Punycode） |
| [08-Weak_Password_Change_or_Reset_Functionalities.md](wstg/document/08-Authentication/08-Weak_Password_Change_or_Reset_Functionalities.md) | `document/08-Authentication/08-Weak_Password_Change_or_Reset_Functionalities.md` | 重置强度不低于正常登录、不绕过 MFA、令牌 128 bit/CSPRNG/哈希存储/单次/时限、userid 篡改、Host 头污染、Referer 泄露与 Referrer-Policy、SMS/语音令牌 6 位熵与重发成本、换邮箱绕过改密重认证 |
| [10-Multi-Factor_Authentication.md](wstg/document/08-Authentication/10-Multi-Factor_Authentication.md) | `document/08-Authentication/10-Multi-Factor_Authentication.md` | 多入口 MFA 一致性、第二步跳过、强制浏览与 header/IP 绕过、OTP 锁定/窗口/多码并存/跨账号绑定、TOTP 窗口暴力破解概率表、SMS/语音受限认证器（NIST SP 800-63B-4、SIM swap/携号转网）与手机号变更视同绑定新认证器 |
| [13-OpenID_Connect_Relying_Party.md](wstg/document/08-Authentication/13-OpenID_Connect_Relying_Party.md) | `document/08-Authentication/13-OpenID_Connect_Relying_Party.md` | OIDC 面测绘（登录/关联/找回三分）、discovery `issuer` 精确绑定与 RFC 9207/RFC 9700 mix-up 防护、ID Token `iss/aud/azp/exp/nonce` 矩阵、UserInfo `sub` 与 ID Token `sub` 相关、`(iss, sub)` 主键、登录 CSRF/混淆代理账号关联、`state`/`nonce`/PKCE 与发起浏览器会话绑定、身份切换后旧令牌失效 |
| [03-Session_Fixation.md](wstg/document/10-Session_Management/03-Session_Fixation.md) | `document/10-Session_Management/03-Session_Fixation.md` | 登录前后 `JSESSIONID` 是否换发、旧会话 ID 重放是否失效、强制 Cookie（排除 `__Host-`/`__Secure-`）双账号测试法、登录后先失效旧会话再签发新会话 |

## 归档边界与核验

- 只归档上述 6 个正文文件与 `LICENSE`，未复制 WSTG 的图片、checklist、模板或网站构建文件；单文件均远小于 5 MB。
- 复制方式：对 `git clone --depth 1 https://github.com/OWASP/wstg.git` 的本地仓库执行 `git archive --format=tar HEAD <files> LICENSE`，解包后逐文件计算 SHA-256。
- 复核命令（在本 `上游原文` 目录内用 PowerShell 执行）：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  if ($_ -match '^([0-9a-f]{64})  (.+)$') {
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $Matches[2]).Hash.ToLowerInvariant()
    [pscustomobject]@{ File = $Matches[2]; Match = ($actual -eq $Matches[1]) }
  }
}
```

证据状态：`静态摘录`。全部哈希与行号均基于 2026-12-24 本地固定归档文件静态读取核对，未运行任何被测登录系统或 WSTG 脚本。
