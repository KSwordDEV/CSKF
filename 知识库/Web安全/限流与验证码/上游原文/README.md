# 上游原文说明：限流、验证码与 OTP 绕过

本目录归档本专题引用的 OWASP 文档、WSTG、express-rate-limit 与 envoyproxy/ratelimit 原文，取得与归档日期均为 **2026-12-24**。文件按上游原样保存，校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：OWASP CheatSheetSeries

- 仓库：<https://github.com/OWASP/CheatSheetSeries>
- 固定提交：`43afc3e61edbd454d7ac72597a95602bd13d16f0`（`master`，提交日期 2026-12-22）
- 取得方式：`git clone --depth 1 --filter=blob:none --no-checkout` 后按固定提交检出 `cheatsheets/`
- 许可：CC BY-SA 4.0，原文见 [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md)
- 说明：**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [CheatSheetSeries/Authentication_Cheat_Sheet.md](CheatSheetSeries/Authentication_Cheat_Sheet.md) | 登录限速、账户锁定、CAPTCHA、枚举与日志监控 |
| [CheatSheetSeries/Multifactor_Authentication_Cheat_Sheet.md](CheatSheetSeries/Multifactor_Authentication_Cheat_Sheet.md) | OTP 生命周期、单次使用、尝试限制、TOTP 时间步与重放防护 |
| [CheatSheetSeries/Credential_Stuffing_Prevention_Cheat_Sheet.md](CheatSheetSeries/Credential_Stuffing_Prevention_Cheat_Sheet.md) | 撞库/密码喷洒防御、CAPTCHA、按 IP 限速的局限与分散来源 |
| [CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md](CheatSheetSeries/Business_Logic_Security_Cheat_Sheet.md) | 功能级限流、滥用防护、原子计数与幂等（与业务入口配额相关） |
| [CheatSheetSeries/LICENSE.md](CheatSheetSeries/LICENSE.md) | CC BY-SA 4.0 许可原文 |

## 来源 2：OWASP Web Security Testing Guide（WSTG）

- 仓库：<https://github.com/OWASP/wstg>
- 标签：`v4.2`（标签对象 `e7267903759671fa38b478628725d8ef78d07c03`，解引用提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`）
- 取得方式：`git clone --branch v4.2 --depth 1`
- 许可：CC BY-SA 4.0，原文见 [WSTG-v4.2/LICENSE](WSTG-v4.2/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**。

| 文件 | 内容 |
| --- | --- |
| [WSTG-v4.2/03-Testing_for_Weak_Lock_Out_Mechanism.md](WSTG-v4.2/03-Testing_for_Weak_Lock_Out_Mechanism.md) | 锁定阈值/观察窗口/自动解锁测试、CAPTCHA 缺陷与评估项、解锁链接重放 |
| [WSTG-v4.2/10-Testing_for_Weaker_Authentication_in_Alternative_Channel.md](WSTG-v4.2/10-Testing_for_Weaker_Authentication_in_Alternative_Channel.md) | 移动端/客服/合作伙伴等替代认证通道的识别与一致性核对 |
| [WSTG-v4.2/LICENSE](WSTG-v4.2/LICENSE) | CC BY-SA 4.0 许可原文 |

## 来源 3：express-rate-limit

- 仓库：<https://github.com/express-rate-limit/express-rate-limit>
- 标签：`v8.7.6`（标签对象 `2efbd6888e9a645dd8d30df3a0f5c71acbdc2b60`，解引用提交 `571d10ac4423c2f74ff3a97dc16eae21188d8aff`）
- 取得方式：`git clone --branch v8.7.6 --depth 1`
- 许可：MIT License，原文见 [express-rate-limit-v8.7.6/LICENSE](express-rate-limit-v8.7.6/LICENSE)
- 说明：MIT 许可；引用的源码文件保持上游原样，仅作静态说明。

| 文件 | 内容 |
| --- | --- |
| [express-rate-limit-v8.7.6/source/rate-limit.ts](express-rate-limit-v8.7.6/source/rate-limit.ts) | 中间件默认值、`windowMs`/`limit`/`statusCode`、键生成与限流处理流程 |
| [express-rate-limit-v8.7.6/source/memory-store.ts](express-rate-limit-v8.7.6/source/memory-store.ts) | 内存计数器、窗口重置时间、`totalHits` 自增 |
| [express-rate-limit-v8.7.6/source/headers.ts](express-rate-limit-v8.7.6/source/headers.ts) | `X-RateLimit-*`、`RateLimit-*`（draft-6/7/8）与 `Retry-After` 头 |
| [express-rate-limit-v8.7.6/LICENSE](express-rate-limit-v8.7.6/LICENSE) | MIT 许可原文 |

## 来源 4：envoyproxy/ratelimit

- 仓库：<https://github.com/envoyproxy/ratelimit>
- 标签：`v1.4.0`，解引用提交 `0dd5b8bf85d6f9d4976c4b4ae512310a6bf700b1`（提交日期 2020-03-11，提交主题 `CI: Github Actions (#127)`）
- 取得方式：`git clone --branch v1.4.0 --depth 1`
- 许可：Apache License 2.0，原文见 [envoy-ratelimit-v1.4.0/LICENSE](envoy-ratelimit-v1.4.0/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；该版本较旧，字段与行为应以部署时网关/服务端版本文档复核。

| 文件 | 内容 |
| --- | --- |
| [envoy-ratelimit-v1.4.0/config.yaml](envoy-ratelimit-v1.4.0/config.yaml) | `domain`、`descriptors`、`rate_limit.unit`、`requests_per_unit` 示例 |
| [envoy-ratelimit-v1.4.0/ratelimit.go](envoy-ratelimit-v1.4.0/ratelimit.go) | 限流服务接受请求、读取描述符并汇总 `OVER_LIMIT` 状态 |
| [envoy-ratelimit-v1.4.0/cache_impl.go](envoy-ratelimit-v1.4.0/cache_impl.go) | Redis `INCRBY` + `EXPIRE`、本地超限缓存、阈值比较与统计 |
| [envoy-ratelimit-v1.4.0/LICENSE](envoy-ratelimit-v1.4.0/LICENSE) | Apache License 2.0 原文 |

## 校验

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部为 `True` 表示归档文件与清单一致；清单自身不在清单内。
