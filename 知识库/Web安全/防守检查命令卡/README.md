# Web 安全防守检查命令卡

本目录存放 [BLUE-HANDOFF.md](../../../BLUE-HANDOFF.md)「2026-12-23 全库审查补充（防守侧缺口）」中 Web 攻击检测与防守规则相关的静态检查卡。每张卡给出只读、可复制的检查命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、检测规则方向与误报调优、来源与许可及证据状态；占位符统一用尖括号，示例仅用占位值或 RFC 5737 文档网段，不含真实凭据、主机或生产日志敏感数据。

本批卡片证据状态均为 `文档核对`：命令、字段与判据对照官方文档与常见日志格式整理，未在真实源站、CDN、浏览器或应用执行验证；上线前需按目标版本、日志格式与部署拓扑复核。

## 卡片索引

| 编号 | 检查卡 | 一句话用途 | 证据状态 |
| --- | --- | --- | --- |
| B-AUDIT-08 | [源站暴露与WAF绕过观测.md](源站暴露与WAF绕过观测.md) | 源站访问日志与 CDN 日志差异、回源头与真实 IP 字段、WAF 命中/未命中基线与观测规则 | 文档核对 |
| B-AUDIT-09 | [postMessage配置.md](postMessage配置.md) | `postMessage` 的 origin 校验、消息类型白名单、敏感数据处理与 Electron 配置基线 | 文档核对 |
| B-AUDIT-10 | [Nextjs与SSR检测.md](Nextjs与SSR检测.md) | Next.js/SSR 路由与中间件、环境变量与构建产物暴露、缓存与响应头、日志字段与回归检查项 | 文档核对 |
| B-AUDIT-01 | [Host头与开放重定向检测.md](Host头与开放重定向检测.md) | 按 Host/X-Forwarded-Host 允许基线与 301–308 `Location` 外部域识别 Host 投毒与开放重定向（含 `B-WEB-15` 配置对照） | 文档核对 |
| B-AUDIT-02 | [竞态与HTTP2异常观测.md](竞态与HTTP2异常观测.md) | 按账户、时间窗与 HTTP/2 流 ID 观测同连接多流/多连接突发并发，并关联应用审计区分尝试与真实副作用 | 文档核对 |
| B-AUDIT-03 | [业务逻辑与支付幂等.md](业务逻辑与支付幂等.md) | 核对幂等键缺失/同键异载荷、重放时间窗、状态机非法迁移与退款/扣款累计不变量 | 文档核对 |
| B-AUDIT-05 | [限流验证码OTP绕过检测.md](限流验证码OTP绕过检测.md) | 观测 429/限流键伪造、验证码未校验却成功、OTP 跨挑战重试与密码喷洒关联 | 文档核对 |
| B-AUDIT-06 | [登录重置与ATO检测链.md](登录重置与ATO检测链.md) | 串联登录失败突发、新环境登录、无 step-up 的 MFA/邮箱/密码变更与令牌复用时间线 | 文档核对 |
| B-AUDIT-07 | [NoSQL注入检测.md](NoSQL注入检测.md) | 检测 query/JSON 操作符键与标量类型混淆、重复键、MongoDB 错误指纹与 `COLLSCAN` 慢查询特征 | 文档核对 |

补充入口：`B-AUDIT-04` ModSecurity/SecRule 与 CRS 规则工程卡放在规则工程目录 [ModSecurity与CRS.md](../../检测响应/检测工程与证据/规则工程/ModSecurity与CRS.md)。

## 使用约定

- 所有命令为只读检查；不主动扫描或探测未授权资产，不修改源站防火墙、CDN 回源、WAF 规则、应用代码、CSP 或构建配置。
- 占位符（如 `<ORIGIN_LOG_PATH>`、`<CDN_LOG_PATH>`、`<DOMAIN>`、`<SRC_DIR>`、`<BUILD_DIR>`、`<APP_LOG_PATH>`、`<ROUTE>`）按现场替换；日志与响应头输出中的真实 IP、Cookie、令牌与请求体不写入正式文档。
- 相关入口：[Web安全/README.md](../README.md)、[字段与事件](../../检测响应/检测工程与证据/字段与事件/README.md)、[BLUE-HANDOFF.md](../../../BLUE-HANDOFF.md)。
