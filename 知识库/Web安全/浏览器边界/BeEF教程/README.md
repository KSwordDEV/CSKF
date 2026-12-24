# BeEF 浏览器利用框架中文教程（R-AUDIT-19）

## 1. 标题与范围

本文补 RED-HANDOFF 的 R-AUDIT-19 行：BeEF（Browser Exploitation Framework）的安装与模块、挂钩与会话管理、客户端攻击场景、授权边界与日志观测。证据状态为 `静态摘录`：结论取自 [上游原文](上游原文/README.md) 的 beefproject/beef 固定提交 `3edbaec9f14e3a951cf7ca971292e494fa6d9991`（`VERSION` 与 `config.yaml` 均为 `0.6.0.0`），未安装依赖、未启动服务、未在浏览器中加载挂钩、未执行任何模块。校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

适用范围：完全隔离的授权靶场与自有测试浏览器。占位符 `<BEEF_HOST>`、`<BEEF_PORT>`、`<HOOK_URL>`、`<BEEFHOOK>`、`<ADMIN_SUBNET>`；示例地址仅 `127.0.0.1`、`10.0.0.0/8`、`192.0.2.10`；不写真实口令、真实挂钩域名、真实第三方目标或对第三方部署的攻击步骤。

## 2. 机制与材料拆解

### 2.1 安装与模块结构

上游 `beef` 仓库根目录含 `config.yaml`、`Gemfile`、`Gemfile.lock`、`package.json`、`beef`、`install`、`INSTALL.txt` 与 `Dockerfile`；目录分为 `core/`（服务端与客户端核心）、`modules/`（浏览器命令模块）、`extensions/`（扩展）、`doc/`（许可与文档）。安装前按锁定文件核对 Ruby/Node 依赖版本，文中不复制安装命令全集，版本与运行前提写「写卡时核对」（当前提交未在本机运行 `install`）。

模块面按 `modules/` 与 `core/` 的职责划分：`core/main/handlers/` 处理挂钩浏览器、命令结果与浏览器详情；`core/main/client/` 提供注入浏览器的 JS 组件；`modules/` 是按浏览器/平台分类的命令模块。模块能否生效取决于浏览器版本、安全策略（CSP、混合内容、SameSite）与会话是否活跃，具体模块清单与参数以现场版本目录为准。

### 2.2 挂钩生成与会话管理

上游 [config.yaml](上游原文/beef/config.yaml) 给出挂钩与传输的默认配置：

- `http.host: "0.0.0.0"`、`http.port: "3000"`、`hook_file: "/hook.js"`、`hook_session_name: "BEEFHOOK"`。
- `xhr_poll_timeout: 1000`（毫秒），注释说明低于 5000 ms 在挂钩 50+ 浏览器时可能影响性能；`websocket.enable: false`，`websocket.port: 61985`、`secure_port: 61986`、`ws_poll_timeout: 5000`。
- `web_server_imitation.enable: true`，`type: "apache"`，`hook_404: false`、`hook_root: false`；`https.enable: false`。
- `api_attempt_delay: "0.05"`，限制 API 调用频率；`restful_api.allow_cors: false`。
- `allow_reverse_proxy: false`，注释明确写出风险："this causes the BeEF server to trust the `X-Forwarded-For` HTTP header. If the BeEF server is directly accessible, clients can spoof their connecting IP address using this header to bypass the IP address permissions/exclusions."

上游 [core/main/handlers/hookedbrowsers.rb](上游原文/beef/core/main/handlers/hookedbrowsers.rb) 的 `HookedBrowsers` 类负责挂钩请求：

- `configure { disable :protection }` 关闭默认响应保护，注释写明不希望挂钩文件响应带 anti-XSS/anti-framing 头。
- `get '/' do` 读取 `beef.restrictions.permitted_hooking_subnet`，按 `IPAddr.new(subnet).include?(request.ip)` 校验来源；不在允许子网内时记录 `Attempted hook from outside of permitted hooking subnet` 并返回 `error 404`；随后检查 `excluded_hooking_subnet`。
- `confirm_browser_user_agent(user_agent)` 通过 `user_agent.split(' ').last` 与 `LegacyBrowserUserAgents` 比对，决定生成哪一版挂钩 JS。

上游 [core/main/client/session.js](上游原文/beef/core/main/client/session.js) 定义 `beef.session`：`hook_session_id_length: 80`、`hook_session_id_chars` 为大小写字母与数字、`ec: new evercookie()`、`beefhook: "<%= @hook_session_name %>"`。`get_hook_session_id()` 依次从 `evercookie_cookie`、`evercookie_userdata`、`evercookie_window` 读取；不存在则 `gen_hook_session_id()` 并 `set_hook_session_id(id)`。这说明会话标识**持久化在浏览器多类存储中**，清理单个 cookie 不一定解除挂钩。

上游 [core/main/client/init.js](上游原文/beef/core/main/client/init.js) 在加载时调用 `beef.session.get_hook_session_id()`，若 `beef.pageIsLoaded` 为真则调用 `beef.net.browser_details()`，并设置 `window.onload = beef_init()`，同时覆盖 `window.onpopstate` 与 `window.onclose`。上游 [core/main/client/beef.js](上游原文/beef/core/main/client/beef.js) 注册 `BeefJS` 命名空间，含 `version`、`pageIsLoaded`、`onpopstate`、`onclose`、`commands`、`components` 字段。

上游 [core/main/handlers/commands.rb](上游原文/beef/core/main/handlers/commands.rb) 的 `Commands#setup` 从请求参数取 `cid`（命令 ID）、`beefhook`（会话 ID，须通过 `BeEF::Filters.is_valid_hook_session_id?`）与 `results`，把命令执行结果写入数据存储。这三字段构成客户端回传的主要请求形态。

### 2.3 客户端攻击场景（授权靶场内的分类说明）

BeEF 的客户端能力建立在"已挂钩浏览器会话"之上，靶场教学按目标类型分类核对，不展开具体利用参数：

1. **浏览器信息采集**：`browser_details()` 与 `beef.net` 通道回传浏览器、插件与页面上下文信息，用于讲解客户端指纹与会话可见范围。
2. **页面与 DOM 交互**：`core/main/client/dom.js`、`mitb.js`（Man-in-the-Browser）展示同源页面内的 DOM 改写与表单观察面，用于讲解 CSP 与同源策略边界。
3. **本地网络可达性演示**：在隔离靶段内通过挂钩浏览器访问 `<ORIGIN_IP>` 等私网地址，说明浏览器作为跳板的请求来源与日志盲区；仅限自有靶机，不指向第三方内网。
4. **模块投递与结果回收**：`cid`/`beefhook`/`results` 的请求-响应循环，用于讲解命令队列、结果落库与 CORS/混合内容导致的模块失败分支。

### 2.4 授权边界与最小暴露配置

`config.yaml` 的 `restrictions.permitted_hooking_subnet` 与 `permitted_ui_subnet` 默认为 `["0.0.0.0/0", "::/0"]`，`credentials` 段含预置示例账号。这意味着**默认配置不是安全基线**：部署到隔离靶场前必须把 `permitted_hooking_subnet` 收敛到靶机网段、`permitted_ui_subnet` 收敛到 `<ADMIN_SUBNET>`（如 `127.0.0.1/32`），更换示例凭据，保持 `allow_reverse_proxy: false` 或仅在可信反向代理后显式启用并禁用客户端直连，且不要把管理界面暴露到公网。挂钩注入涉及浏览器执行外部脚本，只能用于自有测试页面或获得明确书面授权的靶场页面；不挂钩第三方站点，不复用真实用户会话。

失败分支与清理口径：

- 越界挂钩请求由 `HookedBrowsers` 记日志并返回 404；这不等于模块失败，需同时核对 `excluded_hooking_subnet` 与反向代理 `X-Forwarded-For` 来源是否可信。
- 模块无回传常见于 CSP 阻断、混合内容、页面跳转后会话标识变化或 `BeEF::Filters.is_valid_hook_session_id?` 校验失败；按 `commands.rb` 的错误日志定位，不通过放宽网络限制绕过。
- 靶场结束后须清除测试浏览器中的 `BEEFHOOK` 相关 cookie/userData/window 存储、删除 `beef.db` 中的测试会话记录、停止 `<BEEF_HOST>:<BEEF_PORT>` 监听并还原 `config.yaml`；带令牌或会话值的日志不归档到正式目录。

## 3. 检测观测与核对清单

| 观测面 | 信号与日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| Web/代理访问日志 | `uri` 命中 `/hook.js`；`status=404`（越界子网拒绝）；`request_time`、`body_bytes_sent` 与 `xhr_poll_timeout` 对应的周期请求；`cid`/`beefhook`/`results` 参数名（仅脱敏记录参数是否存在，不落盘会话值） | 合法 JS 文件与定时轮询 API 也会命中结构特征；需结合资产白名单与回连周期 | 写卡时核对 |
| 浏览器与端点遥测 | 页面加载 `BeefJS` 命名空间、`BEEFHOOK` 存储键（cookie / userData / window 属性）、`evercookie` 读写；DNS/代理日志中 `<HOOK_URL>` 查询 | 合法 analytics 脚本也写 cookie 并长轮询；须结合 `BEEFHOOK` 键名与会话长度 80 字符特征核对 | 写卡时核对 |
| 服务端日志 | `Attempted hook from outside of permitted hooking subnet` 记录、`HookedBrowsers` 与 `Commands` 模块的 `Command ID is invalid`、`BeEF hook session ID is invalid` 错误 | 靶场外无关扫描也会触发越界拒绝日志；需在授权靶场范围内统计 | 写卡时核对 |
| 网络侧（Zeek/Suricata） | `http.log` 的 `uri`、`user_agent`、`status_code`、`duration`；`conn.log` 周期连接；WebSocket 启用后 101 升级与 `ws_poll_timeout` 节律 | WebSocket 与周期轮询在合法实时应用中普遍存在；无进程/页面归因时不单独告警 | 写卡时核对 |
| 代理信任配置 | `allow_reverse_proxy` 是否为 `false`；`X-Forwarded-For` 是否仅由可信代理注入 | 多层代理链中部分 hops 会追加而非覆盖 XFF，需按实际拓扑核对 | 写卡时核对 |

核对清单（逐项确认后再写检测规则或代码卡）：

1. [ ] 核对 `config.yaml` 的 `permitted_hooking_subnet`、`permitted_ui_subnet` 已收敛到授权靶段与运维回环，示例凭据已更换。
2. [ ] 核对 `allow_reverse_proxy`、TLS、`web_server_imitation`、`hook_404`/`hook_root` 与 `public` 回连地址设置，避免误把管理面暴露到公网。
3. [ ] 核对 `BEEFHOOK` 会话标识在 cookie/userData/window 多处的持久化与清理方式，靶场结束须清除测试浏览器存储。
4. [ ] 核对 `xhr_poll_timeout`/`websocket` 轮换与日志脱敏策略，禁止把 `BEEFHOOK` 会话值与 `results` 明文归档。
5. [ ] 所有模块使用限隔离靶场与自有浏览器；ATT&CK ID 未核对前写「写卡时核对」。

## 4. 来源与许可

- 来源：beefproject/beef，[config.yaml](上游原文/beef/config.yaml)、[beef.js](上游原文/beef/core/main/client/beef.js)、[session.js](上游原文/beef/core/main/client/session.js)、[init.js](上游原文/beef/core/main/client/init.js)、[hookedbrowsers.rb](上游原文/beef/core/main/handlers/hookedbrowsers.rb)、[commands.rb](上游原文/beef/core/main/handlers/commands.rb)（后两者原件见同目录上游归档清单）；原始地址 https://github.com/beefproject/beef；固定提交 `3edbaec9f14e3a951cf7ca971292e494fa6d9991`；版本 `0.6.0.0`；取得时间 2026-12-24；许可 GNU GPL v2 with clarifications and exceptions（[doc/COPYING](上游原文/beef/doc/COPYING)），**独立归档，不并入自写 MIT 内容**。
- 说明：归档清单与校验值见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；模块清单与参数以现场版本目录为准，具体行号写「写卡时核对」。
- 证据状态：`静态摘录`。未安装依赖、未启动 BeEF、未加载 `/hook.js`、未执行模块、未采集日志或抓包。
- 适用条件：仅用于隔离授权靶场与自有测试浏览器的教学与防御观测；默认配置中的宽网段与示例凭据不得用于生产或第三方环境。本文为项目原创补写，采用 MIT 许可（[本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)）；第三方原文遵守 GPL-2.0 及其例外条款。
