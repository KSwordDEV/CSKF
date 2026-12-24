# CORS 与跨域消息：同源边界、响应头矩阵与 postMessage 校验

## 标题与范围

本目录整理浏览器跨源边界下的两类机制：CORS 预检与响应头如何决定跨源读取，以及 `postMessage`/`window.open`/`iframe` 之间消息通道的源校验。内容用于自有前端与授权测试环境，不提供对第三方站点的利用步骤。

本文件为专题导览，正文拆解以库内既有材料与公开标准/文档名称为依据，不伪造未取得的上游原文；证据状态为 **文档核对**。

## 机制与材料拆解

### 同源与 CORS 响应头

- 同源由 scheme、host、port 三元组决定；跨源读取响应需要服务端返回匹配的 `Access-Control-Allow-Origin`，带 Cookie/凭据的请求还要求 `Access-Control-Allow-Credentials: true` 且 ACAO 不能为 `*`。
- 非简单请求先发 `OPTIONS` 预检，服务端需正确响应 `Access-Control-Allow-Methods` 与 `Access-Control-Allow-Headers`；预检失败时浏览器阻止实际请求。
- `Access-Control-Max-Age` 影响预检缓存；按请求动态反射 `Origin` 或允许 `null` origin 会扩大可读取范围，应使用固定白名单并设置 `Vary: Origin` 避免缓存串用。

### 跨窗口消息与嵌入边界

- `window.postMessage(message, targetOrigin)` 中 `targetOrigin` 应写成精确源；接收端必须校验 `event.origin`（精确比较或严格白名单）与 `event.source`，不能只检查 `event.data` 字段。
- 嵌套 iframe、弹窗与 OAuth 回调常通过消息传递令牌或状态，需同时核对父窗口与子窗口的源校验，以及 `document.domain` 遗留用法。
- `iframe sandbox`、CSP `frame-ancestors`、COOP/COEP/CORP 影响窗口引用与资源嵌入能力，与 CORS 属于不同控制层，不能互相替代。

### 测试与修复核对

- 授权测试时使用回环或自建两个端口作为「不同源」，观察请求是否带 `Origin`、服务器是否返回 ACAO、浏览器是否把响应暴露给脚本；仅记录响应头不发送真实凭据。
- 修复优先级：服务端固定允许源、禁用 credentials 与通配组合、敏感接口改为同源或使用 CSRF/会话令牌防护；接收消息端增加 origin 白名单与消息 schema 校验。

## 相关库内材料

- [CORS 配置错误载荷边界](../漏洞机制与输入边界/Web漏洞载荷与边界示例/CORS%20Misconfiguration/README.md)
- [CORS 测试命令卡](../操作命令卡/CORS测试.md)
- [浏览器边界](../浏览器边界/README.md)
- [CSRF 防护](../CSRF防护/README.md)

## 检测观测与核对清单

| 观测源 | 字段/信号 | 误报边界 |
| --- | --- | --- |
| 代理/应用访问日志 | `Origin`、`Referer`、`Access-Control-Request-*`、响应 `Access-Control-Allow-Origin/Credentials`、状态码与预检频率 | 多前端域名、测试环境与灰度域名会正常跨源，需按环境与注册域名过滤 |
| 浏览器 CSP/CORS 上报 | 拦截原因、document-uri、blocked-uri（去敏感 query） | 扩展插件与本地开发端口会触发大量预期拦截 |
| 前端消息日志（可观测时） | `postMessage` 的 `event.origin`、接收页面路径、消息类型 | 第三方嵌入组件与支付/登录弹窗会合法传消息，需绑定来源白名单 |

核对清单：

- [ ] 枚举服务端 ACAO/ACAC 配置，确认不存在动态反射任意 Origin 或 `*` + credentials 组合。
- [ ] 对写操作接口检查预检方法/头白名单是否过宽，并确认 `Vary: Origin` 已设置。
- [ ] 前端 `postMessage` 发送端检查 `targetOrigin` 是否精确，接收端检查 `event.origin` 与 schema。
- [ ] 核对 `document.domain`、`iframe sandbox`、COOP/COEP 配置与嵌入需求一致。
- [ ] 在自建双端口环境用无凭据请求验证跨源读取边界，不向真实第三方发起探测。

## 判定顺序与常见误判

- 认为设置 ACAO 就能阻止其他站点发起请求；CORS 限制的是读取响应，不代表请求未到达服务器。
- 看到 `Access-Control-Allow-Origin: *` 就判高危，未检查接口是否需要凭据或返回是否敏感。
- 只校验 `postMessage` 的数据字段，忽略 `event.origin` 为 `null`（sandbox/本地文件）场景。
- 把 CSP `frame-ancestors` 与 CORS 混为同一机制，修复时漏掉嵌入或读取侧边界。

## 证据与记录建议

- 记录目标版本、操作系统/浏览器/引擎版本、配置来源与取得日期；版本差异标注「写卡时核对」。
- 观测结论区分「文档核对 / 静态摘录 / 来源报告 / 靶场实测」，未实际执行不写实测输出。
- 示例只使用 `<TARGET_IP>`、`<DOMAIN>`、`<PORT>`、`<USER>` 等尖括号占位符与回环/文档网段。
- 外部链接仅作来源定位，不自动抓取；失效来源注明「原文未取得」。
- 同一问题优先链接已有机制正文，避免在多个目录重复同一结论。
- 涉及检测规则时写清日志前提、字段名来源、覆盖范围与误报条件。
- ATT&CK ID 无把握处写「写卡时核对」，不猜编号。
- 本目录若与相邻专题重叠，优先更新机制正文并在审查记录登记，不静默删除唯一原件。
- 上游原文与自写导览分开保存；非 MIT 上游保留原许可并注明「独立归档，不并入自写 MIT 内容」。
- 本导览列出的字段、事件 ID 与默认取值按目标产品版本核对，未实测处以文档说明为准。
- 示例命令/配置只在隔离环境执行，先备份原配置并记录恢复方法。

## 目录状态与维护

目录状态：保留为 Web 跨源与消息边界入口。与 [CORS Misconfiguration](../漏洞机制与输入边界/Web漏洞载荷与边界示例/CORS%20Misconfiguration/README.md) 及浏览器边界材料互补，不删除目录。

## 来源与许可

- 来源：本项目专题导览与方法核对，引用库内既有材料及公开规范/产品文档名称；未附新增上游原文，离线上游证据以所链既有目录为准。
- 取得时间：2026-12-24（本轮整理）。
- 许可：自写中文导览采用 MIT；所链库内文档与第三方上游原文各自沿用其原许可，非 MIT 上游独立归档、不并入自写 MIT 内容。
- 适用条件：面向离线检索与自有/授权环境核对；示例与占位符只使用回环、私网或文档网段，不写真实凭据、C2 地址或第三方目标。
- 证据状态：`文档核对`。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [跨源通信与跨站请求](跨源通信与跨站请求/README.md)：CORS、postMessage、嵌入页面、Cookie和CSRF控制分别限制什么；浏览器是否发送与脚本能否读取分开说明。

<!-- red-candidate-topics:end -->
