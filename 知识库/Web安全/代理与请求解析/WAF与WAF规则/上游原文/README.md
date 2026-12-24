# 上游原文说明：WAF 与 OWASP CRS 规则

本目录归档 OWASP Core Rule Set（CRS）固定标签下的配置与规则原文，取得与归档日期均为 **2026-12-24**；文件按上游原样保存，校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源：OWASP Core Rule Set（coreruleset）

- 仓库：<https://github.com/coreruleset/coreruleset>
- 标签：`v4.32.0`（标签对象 `4d4b4a7a2d28c0157c3d4bd23d050d4d7440e95c`，解引用提交 `8721d76b6a308862871bf9ce7f00f4886a49da10`，提交日期 2026-12-22，提交主题 `chore: release v4.32.0 (#5056)`）
- 取得方式：`git clone --branch v4.32.0 --depth 1`
- 许可：Apache License 2.0，原文见 [coreruleset-v4.32.0/LICENSE](coreruleset-v4.32.0/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；规则文件保留上游 `tag`、`ver:'OWASP_CRS/4.32.0'` 与许可声明。

| 文件 | 内容 |
| --- | --- |
| [coreruleset-v4.32.0/crs-setup.conf.example](coreruleset-v4.32.0/crs-setup.conf.example) | 异常评分/自包含模式、Paranoia Level 1-4 说明、阈值与设置模板 |
| [coreruleset-v4.32.0/rules/REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf.example](coreruleset-v4.32.0/rules/REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf.example) | 排除规则放置顺序、`ctl:ruleRemove*` 与 `SecRuleRemoveById` 阶段差异、规则 ID 范围在 ModSecurity v2/v3/Coraza 的差异 |
| [coreruleset-v4.32.0/rules/REQUEST-901-INITIALIZATION.conf](coreruleset-v4.32.0/rules/REQUEST-901-INITIALIZATION.conf) | `SecComponentSignature`、缺少设置时 `id:901001` 拒绝、默认阈值补齐 |
| [coreruleset-v4.32.0/rules/REQUEST-920-PROTOCOL-ENFORCEMENT.conf](coreruleset-v4.32.0/rules/REQUEST-920-PROTOCOL-ENFORCEMENT.conf) | 请求行/头部校验、`Content-Length` 数值、`Transfer-Encoding` 与 `Content-Length` 并存、GET/HEAD 携带请求体等规则 |
| [coreruleset-v4.32.0/rules/REQUEST-921-PROTOCOL-ATTACK.conf](coreruleset-v4.32.0/rules/REQUEST-921-PROTOCOL-ATTACK.conf) | HTTP 响应拆分/头注入、请求走私正则、危险 `Content-Type` 等规则 |
| [coreruleset-v4.32.0/rules/REQUEST-949-BLOCKING-EVALUATION.conf](coreruleset-v4.32.0/rules/REQUEST-949-BLOCKING-EVALUATION.conf) | 阻断/检测异常评分汇总、`id:949110` 阈值 deny、`id:949111` 提前阻断链 |
| [coreruleset-v4.32.0/LICENSE](coreruleset-v4.32.0/LICENSE) | Apache License 2.0 原文 |

## 说明

- 本专题引用 CRS 的 `SecRule` 规则作为 ModSecurity/Coraza 规则语法与阶段示例；未归档 ModSecurity 引擎源码、二进制、构建脚本或 CRS `tests/` 回归语料，未在本地启动引擎或加载规则。
- ModSecurity 规则参考手册（<https://github.com/owasp-modsecurity/ModSecurity/wiki>）仅作为外部查阅入口，不在本目录归档。

## 校验

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部为 `True` 表示归档文件与清单一致；清单自身不在清单内。
