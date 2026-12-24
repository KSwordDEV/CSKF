# 限流、验证码与 OTP 绕过（R-AUDIT-09）

本页面向 API 网关配置、认证开发与检测工程，拆解固定窗口/滑动窗口/令牌桶类限流算法、网关与单进程限流的差异、`RateLimit-*`/`Retry-After` 观测、验证码与 OTP 的重放/枚举/绕过条件，以及 API 配额和失败分支。页面只做防御性机制核对，不针对真实站点或真实用户做绕过。

证据状态：**静态摘录**。内容来自 OWASP CheatSheetSeries、WSTG 与 express-rate-limit、envoyproxy/ratelimit 源码的静态阅读；未安装或启动任一实现、未发送限流/OTP 测试请求。示例只使用回环或私网测试端点（`127.0.0.1`、`10.0.0.0/8`、`192.168.0.0/16`、`192.0.2.0/24`、`lab.test`）与本地模拟账号。

## 1. 范围与占位符

- 覆盖：固定窗口与计数型网关限流、滑动窗口/令牌桶语义、单进程与共享存储差异、代理与 IPv6 键选择、失败开放/限流存储错误、OTP 重放与 TOTP 时间步、验证码与锁定机制缺陷、账户枚举、替代认证通道、API 配额与观测字段。
- 不在范围：真实短信/邮件发送、真实用户账号锁定、真实验证码服务绕过、真实 API 配额耗尽、针对第三方的撞库或暴力破解。
- 占位符：`<TARGET_URL>`、`<API_ENDPOINT>`、`<ACCOUNT>`、`<OTP>`、`<CAPTCHA_ID>`、`<CAPTCHA_ANSWER>`、`<RATE_LIMIT_KEY>`、`<WINDOW_SECONDS>`、`<LIMIT>`、`<GATEWAY_BACKEND>`。示例账号只写 `<ACCOUNT>`，不写真实手机号/邮箱。
- 相关入口：[多因素认证](../多因素认证/README.md)、[登录与恢复](../登录与恢复/README.md)、[Nginx `limit_req` 模块源码](../代理与请求解析/Nginx请求解析与访问控制/上游原文/nginx-1.30.9/src/http/modules/ngx_http_limit_req_module.c)。
- 上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 固定窗口与计数型限流

express-rate-limit `v8.7.6` 的 [memory-store.ts](上游原文/express-rate-limit-v8.7.6/source/memory-store.ts) 第 108-118 行展示固定窗口计数：

```ts
async increment(key: string): Promise<ClientRateLimitInfo> {
    const client = this.getClient(key)
    const now = Date.now()
    if (client.resetTime.getTime() <= now) {
        this.resetClient(client, now)
    }
    client.totalHits++
    return { ...client }
}
```

`resetClient`（第 181-185 行）把 `totalHits` 清零并把 `resetTime` 设为 `now + windowMs`。默认配置在 [rate-limit.ts](上游原文/express-rate-limit-v8.7.6/source/rate-limit.ts) 第 207-210 行：`windowMs: 60 * 1000`、`limit: max ?? 5`、`statusCode: 429`；达到限制时处理器（第 265-285 行附近）用该状态码和默认消息响应。固定窗口的根本局限是**边界突发**：窗口末尾和下一窗口开头各打满一次，最多可在短时间内放行接近 2× 配额；若业务需要平滑限速，应采用滑动窗口或令牌桶（本页未归档其实现，规则配置需按所用网关/库文档核对算法语义）。

键的选择同样属于算法的一部分：`rate-limit.ts` 第 207-262 行默认按 IPv4 地址或 IPv6 `/56` 子网生成键，并在生成前做 `trustProxy`/`X-Forwarded-For`/`Forwarded` 校验。若反向代理层级与 `trust proxy` 配置不一致，攻击者可伪造客户端 IP 轮换键；若只按 IP 限制，共享 NAT 的正常用户会互相挤压，而分布式来源（多 IP）又能绕过。

### 2.2 网关限流配置与共享计数

envoyproxy/ratelimit `v1.4.0` 的 [config.yaml](上游原文/envoy-ratelimit-v1.4.0/config.yaml) 使用 `domain` 与 `descriptors`（`key`/`value`）绑定 `rate_limit.unit`（README 第 152 行列出 `second`/`minute`/`hour`/`day`）与 `requests_per_unit`。服务端 [ratelimit.go](上游原文/envoy-ratelimit-v1.4.0/ratelimit.go) 第 103-132 行收集每个描述符的状态，只要存在 `OVER_LIMIT` 就把整体状态设为超限；[cache_impl.go](上游原文/envoy-ratelimit-v1.4.0/cache_impl.go) 第 108-110 行用 Redis 管道执行 `INCRBY key hitsAddend` 与 `EXPIRE key expirationSeconds`，第 214-245 行比较 `limitAfterIncrease > overLimitThreshold` 决定 `OVER_LIMIT`，并维护 `OverLimit`/`OverLimitWithLocalCache` 统计。其语义是**按单位时间重置的计数窗口**（固定窗口类），而不是请求间隔队列；本地超限缓存（`isOverLimitWithLocalCache`）会在命中后直接返回超限，减少 Redis 压力，但也意味着解除限流存在缓存失效延迟。

核对网关配置时要明确：限流维度（IP、API Key、账户、租户、路由、方法）、窗口单位、每个 descriptor 的优先级与默认值、`requests_per_unit: 0` 等边界值语义、是否按请求权重 `HitsAddend` 计数、共享存储不可用时是 fail-open 还是 fail-closed。nginx 的 `limit_req` 则属于漏桶/速率排队模型（见本地归档的 [ngx_http_limit_req_module.c](../代理与请求解析/Nginx请求解析与访问控制/上游原文/nginx-1.30.9/src/http/modules/ngx_http_limit_req_module.c)），与固定窗口 API 限流不可混为一谈。

`rate-limit.ts` 第 447-455 行还给出失败分支：存储抛错时若 `passOnStoreError` 为真，记录日志后直接 `next()` 放行；默认配置为 `false`（第 292 行附近）会抛出错误。Availability 与安全性的取舍必须显式配置并监控，否则 Redis/内存存储故障会静默变成无限制或用 500 拒绝全部流量。

### 2.3 响应头与观测契约

[headers.ts](上游原文/express-rate-limit-v8.7.6/source/headers.ts) 支持三类标准头：`X-RateLimit-Limit/Remaining/Reset`（第 53-73 行）；IETF draft-6 的 `RateLimit-Policy`/`RateLimit-Limit`/`RateLimit-Remaining`/`RateLimit-Reset`（第 79-102 行）；draft-7/8 的 `RateLimit-Policy` 与 `RateLimit` 组合字段（第 106-160 行）；`Retry-After` 由第 161-177 行按重置秒数写出。服务端返回 429 时应保证头、状态码与重试语义一致；`standardHeaders` 默认 `false`，`true` 映射为 `draft-6`，`draft-7`/`draft-8` 需显式指定（`rate-limit.ts` 第 198-202 行）。检测侧可用这些头与网关日志核对计数器是否按预期增长/重置，但不要把“有 `RateLimit-*` 头”当作限流必然生效。

### 2.4 OTP、TOTP 与验证码绕过条件

OWASP MFA 速查表（[Multifactor_Authentication_Cheat_Sheet.md](上游原文/CheatSheetSeries/Multifactor_Authentication_Cheat_Sheet.md) 第 63-85 行）要求 OTP 至少做到：短 TTL、单次使用、严格尝试次数限制、验证成功后立即失效、不记录 OTP 明文、不以长期明文存储；建议使用密码学安全随机数、必要时 8 位以上、重发时生成新 OTP 覆盖旧记录。第 87-95 行说明 6 位 OTP 只有约百万级空间，哈希不能提供强离线抗暴力，因此**在线尝试限制与一次性消费**是关键。第 99-105 行针对 TOTP：种子加密保存、只接受当前及至多一个前序时间步、记录每 token 最后接受时间步并原子更新，拒绝已接受时间步及更早时间步；同文第 105 行也提醒这不阻止实时钓鱼代理转交 OTP。

常见绕过/失败条件：

- **重放**：同一 OTP 在 TTL 内二次验证成功；并行验证两个请求都看到“未使用”状态（需原子更新/唯一约束）。
- **枚举/暴力**：按账号而非仅按 IP 记录失败次数（Authentication 速查表第 267-269 行明确计数应绑定账号而非源 IP，防止多 IP 绕过）；OTP 验证接口缺少严格尝试上限、未在多次失败后作废当前 OTP 或重启流程。
- **重发滥用**：重发不轮换旧码、旧码仍有效；通过频繁重发探测账号存在或刷接口配额。
- **时间窗过宽**：TOTP 允许过多前后步；客户端/服务器时钟漂移处理不当导致长期接受旧码。
- **验证码失效/绕过**：WSTG 弱锁定页（[03-Testing_for_Weak_Lock_Out_Mechanism.md](上游原文/WSTG-v4.2/03-Testing_for_Weak_Lock_Out_Mechanism.md) 第 41-47 行）列出仅检查 HTTP 响应码、服务端逻辑默认成功、挑战结果从未在服务端验证、可被自动化/简单题库破解、输入字段未正确校验等缺陷；第 60-71 行进一步提示重放已用正确响应、清除 Cookie 跳验证码、直接调用跳过前一步骤、以及 API/移动端替代端点未强制验证码。
- **通道不一致与枚举**：WSTG 替代通道页（[10-Testing_for_Weaker_Authentication_in_Alternative_Channel.md](上游原文/WSTG-v4.2/10-Testing_for_Weaker_Authentication_in_Alternative_Channel.md) 第 63-79 行）指出移动端、客服、合作伙伴等通道可能缺少主站的锁定/MFA/重置保护，或共用会话域导致旁路；登录错误响应与耗时不一致会泄露账号存在性（Authentication 速查表第 146-158 行）。
- **锁定 DoS**：Authentication 第 279-281 行提醒账户锁定可能被用来拒绝服务他人账号，需要平衡锁定策略与恢复流程。

## 3. 检测观测与核对清单

### 3.1 日志与事件字段

| 日志源 | 关键字段 | 用途 |
| --- | --- | --- |
| API 网关/代理访问日志 | `ts`、`request_id`、`client_ip`、`route`、`method`、`status`、`rate_limit_key`、`rate_limit_policy`、`remaining`、`reset`、`retry_after`、`upstream_status`、`store_error` | 判断 429/限流头是否与计数一致、是否由不同实例分别计数 |
| 限流服务指标/日志 | descriptor/domain、计数器值、`over_limit`、本地缓存命中、Redis 错误、统计采样 | 发现存储故障 fail-open、单位窗口配置错误、键维度遗漏 |
| 认证/OTP 日志 | 伪匿名 `account_id`、认证方式（密码/OTP/TOTP/CAPTCHA）、结果、失败原因分类、失败计数、OTP 重发次数、TOTP 时间步、验证码校验结果、`request_id` | 识别重放、枚举、单账号高频失败、验证码复用；不得记录 `<OTP>`、验证码答案、种子或会话令牌原文 |
| 账户/风控日志 | 账号锁定/解锁事件、失败计数维度、来源 IP/ASN 汇总、设备指纹摘要、替代通道登录事件 | 判断计数是否绑定账号、锁定是否被滥用、移动端/客服通道是否漏保护 |
| 会话/令牌日志 | 会话创建/撤销、刷新令牌轮换、同一 OTP 对应会话数 | 交叉验证 OTP 重放是否真的建立多个会话 |

### 3.2 判据与误报边界

| 可疑信号 | 判读要点 | 常见误报 |
| --- | --- | --- |
| 单账号短时大量 401/403/验证码失败后成功 | 检查失败计数是否账号绑定、是否触发锁定/延迟/验证码；排除用户忘记密码 | 用户多次输错、自动化测试账号、共享账号 |
| 单 IP 多账号失败或单账号多 IP 失败 | 前者像撞库/喷洒，后者像分布式猜解；结合 ASN、设备与时间分布 | 企业 NAT/代理、校园网、移动网络切换 |
| 同一 `<OTP>` 验证两次均成功或同一时间步重复接受 | 需含原子消费与最后接受时间步日志；理想应第二次失败 | 客户端重试导致第一请求超时但服务端已成功的重放探测 |
| 429 响应少但 401 高，或 `store_error=true` 时大量放行 | 检查是否 fail-open、限流存储/本地缓存异常、规则只匹配某路径 | 健康检查、静态资源、已豁免的监控探针 |
| 验证码/OTP 接口缺少 CAPTCHA 结果字段或被清 Cookie 跳过 | 对齐网关与认证日志，查看是否所有替代通道都执行同一策略 | 无头 API 客户端、内部管理入口（应有单独策略） |
| `RateLimit-Remaining` 不下降、窗口不重置或按实例跳变 | 核对窗口单位、时间源、共享存储、键是否含端口/会话导致碎片化 | 多副本独立配额设计、采样统计延迟 |

ATT&CK 映射：暴力尝试/OTP 猜解可标注 **T1110（Brute Force）**，具体子技术（口令猜测、喷洒、撞库）**写卡时核对**；其他限流配置与验证码缺陷不凭猜测填 ID，**写卡时核对**。

### 3.3 核对清单

- [ ] 写出每个入口的限流对象（IP/账号/API Key/租户/路由）、窗口算法与阈值；明确固定窗口边界突发是否可接受，敏感入口是否改用滑动窗口或令牌桶。
- [ ] 多实例共享计数存储，计数操作原子；确认代理信任配置与真实客户端 IP 获取方式，IPv6 前缀键策略不误伤也不被随意轮换。
- [ ] 网关配置与引擎版本核对：descriptor 默认/边界值（含 0 值）、单位、权重、本地缓存、失败开放/关闭策略；监控存储错误与本地缓存延迟。
- [ ] 429 响应包含一致的状态码、`Retry-After` 与厂商/标准限流头；日志与指标能量化超限与误伤。
- [ ] OTP：TTL 短、单次原子消费、按账号严格尝试上限、成功后失效、重发轮换旧码、不记录明文、TOTP 只接受有限时间步并原子记录最后时间步。
- [ ] 验证码在服务端绑定挑战 ID/动作/会话并校验成功结果，一次性且有过期；移动端/API/替代通道与主站策略一致；锁定机制避免被用于 DoS；错误消息与响应耗时不泄露账号存在性。
- [ ] 拒绝/失败分支（超时、存储故障、重复提交、旧 OTP、重发）有测试用例与日志证据；测试只在自建回环服务与 `<ACCOUNT>` 测试账号进行。
- [ ] 日志脱敏：不记录 `<OTP>`、验证码答案、令牌、完整凭据或明文手机号/邮箱。

## 4. 来源与许可

- 上游原文：OWASP CheatSheetSeries（<https://github.com/OWASP/CheatSheetSeries>，固定提交 `43afc3e61edbd454d7ac72597a95602bd13d16f0`，取得日期 2026-12-24，CC BY-SA 4.0，见 [LICENSE.md](上游原文/CheatSheetSeries/LICENSE.md)）；OWASP WSTG（<https://github.com/OWASP/wstg>，标签 `v4.2`，提交 `dd33419e10edb22b78d89325a6c2aad9f184e3a2`，取得日期 2026-12-24，CC BY-SA 4.0，见 [LICENSE](上游原文/WSTG-v4.2/LICENSE)）；express-rate-limit（<https://github.com/express-rate-limit/express-rate-limit>，标签 `v8.7.6`，提交 `571d10ac4423c2f74ff3a97dc16eae21188d8aff`，取得日期 2026-12-24，MIT，见 [LICENSE](上游原文/express-rate-limit-v8.7.6/LICENSE)）；envoyproxy/ratelimit（<https://github.com/envoyproxy/ratelimit>，标签 `v1.4.0`，提交 `0dd5b8bf85d6f9d4976c4b4ae512310a6bf700b1`，取得日期 2026-12-24，Apache-2.0，见 [LICENSE](上游原文/envoy-ratelimit-v1.4.0/LICENSE)）。OWASP/Envoy 为非 MIT 许可，**独立归档，不并入自写 MIT 内容**；详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，MIT 许可；证据状态为**静态摘录**，未执行验证。适用条件：仅用于授权隔离靶场、代码审计和防御性配置核对。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
