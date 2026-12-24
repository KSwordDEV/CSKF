# Caldera contact_websocket 接触点（R-C2X-83）
语言/运行时：Python 3.10+（上游固定提交 README 第 59–64 行要求 Python 3.11+，卡内脚本按 3.10+ 语法编写） ｜ 平台与架构：服务端 Linux/Windows（架构不限；`websockets` 为纯 Python 库） ｜ 依赖与版本：Caldera `contact_websocket`（对照库内固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，兼容 Caldera 4.x 系该文件接口）；`websockets==15.0`（`Caldera/requirements.txt` 锁定版本）；离线 `--selftest` 仅用标准库 ｜ 前提与权限：仅本地隔离靶场与本机回环；服务端默认监听 `127.0.0.1:<WS_CONTACT_PORT>`（示例 7012），普通用户权限即可，1024 以下端口需 root/CAP_NET_BIND_SERVICE 或管理员；上游接触点无令牌鉴权、无 TLS，须限制来源 ｜ 动作：对照 `contact_websocket.py` 说明 `Contact.start` 读取 `app.contact.websocket`（`split(':')`）→ `websockets.serve(self.handler.handle, ..., logger=self.log)` 长驻与 `stop` 置 `stop_future` 退出 → `Handler.handle` 以 `path.split('/', 1)[1].startswith(h.tag)` 匹配 `self.handles` 并 `await handle.run(connection, path, self.services)`；指出快照 `self.handles = []` 与 `h_beacon.py` 的 UDP 归属/签名差异，并给出本地复现服务端、模拟握手/路径前缀/JSON 收发客户端与纯内存自检 ｜ 占位符：`<C2_HOST>`、`<WS_CONTACT_PORT>`、`<WS_PATH>`、`<AGENT_PAW>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-83，面向防守方与学习者在已授权隔离靶场理解、复现和观测 Apache Caldera（原 MITRE Caldera）的 WebSocket 接触点。库内源码为 [contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py)（共 43 行，仅含 `Contact` 与 `Handler` 两个类），同属固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的相关文件有 [contact_svc.py](../../Caldera/app/service/contact_svc.py)、[contact_udp.py](../../Caldera/app/contacts/contact_udp.py)、[handles/h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)、[contact_http.py](../../Caldera/app/contacts/contact_http.py)、[default.yml](../../Caldera/conf/default.yml)、[requirements.txt](../../Caldera/requirements.txt) 与 [校验清单.sha256](../../校验清单.sha256)。需求与配套背景见 [部署与contact对照.md](部署与contact对照.md) 第 62、76、89 行与 [HTTP接触点服务.md](HTTP接触点服务.md)。

本卡把「上游静态事实」和「卡内实验模型」严格分开：

- **上游文件自身事实（库内源码可直接核对）**：`contact_websocket.py` 只负责启动/停止 `websockets` 服务、从 `connection.request.path` 取路径并交给匹配的 handler；它**不解析 JSON、不做 Base64、不调用 `handle_heartbeat`、不返回 `paw/sleep/watchdog/instructions`、不校验令牌、不配置 TLS/证书/Origin 白名单**。而且 `Handler.__init__` 第 34 行把 `self.handles = []` 初始化为空列表，文件内外快照均未向它注册任何 WebSocket handler。因此只凭库内快照运行该接触点：任意路径只要通过 WebSocket 握手就返回 HTTP `101`，随后 `Handler.handle` 空循环直接返回，连接被关闭（正常关闭码 `1000`），全程 0 条应用消息帧。
- **上游完整代码未入库的部分（本卡不编造）**：完整上游 `app/contacts/handles/` 下是否有其他 WebSocket beacon handler、handler 的具体帧格式与注册入口，**未包含在本库快照中，本卡未核对其内容，具体格式写卡时按完整上游 `app/contacts/handles/` 核对后补**。卡内提供的 `LabBeaconHandle`（返回 `paw/sleep/watchdog/instructions` JSON 文本帧、校验 `paw` 失败时以 `1008` 关闭）**只是演示 `handle.run(connection, path, self.services)` 契约的教学替身，不是上游实现**，不能当作 Caldera 真实 beacon 帧格式。Sandcat 子模块（锁定提交 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082`）内容未入库，agent 侧 WebSocket 扩展的实际连接节律与编码同样标记为未核实。
- **卡内程序用途**：将 11 段源码按序拼合为单文件 `ws_contact_lab.py`，提供四种模式：默认 `--selftest`（纯标准库、不联网、不开端口，验证路由前缀、参数切分、`stop_future` 一次性、异常吞没与 `h_beacon` 签名不匹配）；`--demo`（在回环启动本卡复现版服务端并注入 `LabBeaconHandle`，再用本地 `websockets` 客户端模拟握手、路径前缀与 JSON 收发，最后停止服务）；`--serve`（本地回环监听指定秒数供外部工具抓包观察，加 `--empty-handles` 可复现快照空列表行为）；`--client`（作为最小 `websockets` 客户端连接本机或靶场私网地址测试，加 `--expect-empty-handles` 可专门断言「101 握手成功后无帧即关闭」的快照行为）。
- **安全边界**：所有示例只用回环地址 `127.0.0.1`、自建进程与虚构测试标识，不写真实域名、公网 IP、密钥、令牌或外部服务地址。`--serve` 与 `--demo` 在代码中强制 `c2_host` 为回环地址，非回环直接退出 1（`E_ARG`）；`--client` 只允许回环或 RFC 1918 私网地址。程序不执行系统命令、不加载 ability、不读写业务文件（仅可选读取配置文件），日志写 `stderr` 且不记录完整载荷与凭据。

配置注入、JSON Lines 日志、退出码与短码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。上游源码许可为 Apache-2.0（[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)，发布者 Apache Software Foundation / 原 MITRE），来源依据见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。

**证据状态为 `文档核对`**：写卡时只静态阅读库内源码、配置与库内检测资料，未安装 `websockets`、未启动 Caldera `server.py`、未启动本卡程序或监听端口、未发送真实 WebSocket 流量，也未在 Suricata/Zeek/Sigma 上实测规则。文中退出码、关闭码与检测字段是依据源码、D02 约定与 RFC 6455 语义推导的预期结果，不是本机实测记录。与 R-C2X-05 一样，Caldera 快照本身也不是完整可启动仓库（缺 `server.py`、`app_svc`、`base_world.py` 等，见 [部署与contact对照.md](部署与contact对照.md) 第 18 行）；要跑**上游原版** `contact_websocket.py`，需按固定提交取得上游完整检出，并在 `conf/local.yml` 把 `app.contact.websocket` 改为 `127.0.0.1:7012` 后注册接触点。

### 调用链关键约定与易错点

1. **配置键格式：裸 `host:port`，无 scheme、无路径、不可直接拆 IPv6**。`Contact.start`（第 18 行）`self.get_config('app.contact.websocket')` 读取 [default.yml](../../Caldera/conf/default.yml) 第 26 行的键 `app.contact.websocket`，上游默认值为 `0.0.0.0:7012`（注意同一文件第 15 行 `app.contact.http` 带 `http://`，而 WebSocket 这个键**不带 scheme**；第 4 节 local.yml 说明见 [部署与contact对照.md](部署与contact对照.md) 第 129 行）。第 20 行 `*web_socket.split(':')` 展开为位置参数传给 `websockets.serve(handler, host, port, ...)`：`'127.0.0.1:7012'` 拆出 `('127.0.0.1', '7012')`（`port` 是十进制字符串，`asyncio` 底层 `create_server` 接受数字字符串）；若误填 `'http://127.0.0.1:7012'` 会拆出 3 段 `'http'`、`'//127.0.0.1'`、`'7012'`，IPv6 `'::1:7012'` 会拆出 3 段，都会让 `serve` 因多余位置参数抛 `TypeError`，而**不是 `OSError`**，因此不被第 23 行 `except OSError` 捕获。隔离靶场必须改为 `127.0.0.1:7012` 而非上游默认 `0.0.0.0:7012`（后者监听全部网卡）。
2. **`Contact.start` / `stop` / `stop_future` 生命周期与竞态**：
   - `__init__`（第 15 行）就创建 `self.stop_future = asyncio.Future()`，而不是在 `start()` 里创建。Python 3.10+ 下若在无运行中事件循环的同步上下文实例化，Future 会绑定到 `get_event_loop()` 得到的循环（并可能有弃用警告）；跨循环再 `await` 会报 Future attached to a different loop。
   - `start()`（第 20–21 行）用 `async with websockets.serve(self.handler.handle, *web_socket.split(':'), logger=self.log): await self.stop_future` 长驻。`start()` 本身不会主动循环读消息，连接由 `websockets` 每连接回调给 `self.handler.handle`。
   - `stop()`（第 27 行）只做 `self.stop_future.set_result('')`。它**不取消任务、不直接操作连接表**，而是靠唤醒 `await self.stop_future`、退出 `async with` 块，触发 `websockets` 服务端关闭监听套接字并向已建立的连接发起关闭（`websockets` 服务端关闭路径默认发送关闭码 `1001` going away，并等待 handler 收尾）。
   - **一次性与重复 stop**：`stop_future` 完成后不会重置为 pending。同一个 `Contact` 实例再次调用 `start()`，进入 `async with` 后 `await self.stop_future` 立即返回，端口短暂绑定后马上关闭；对已完成 future 第二次调用 `set_result` 会抛 `asyncio.InvalidStateError`。结合 `contact_svc.py` 第 42–48 行 `deregister_contacts`：所有 contact 的 `for` 循环包在**同一个** `try` 里，一个 contact 的 `stop()` 抛异常会跳到外层 `except`，记 `Failed to stop %s contact` 并**跳过后续尚未停止的接触点**。
   - **`stop` 先于 `start` 执行**：`contact_svc.py` 第 160–164 行 `_start_c2_channel` 用 `loop.create_task(contact.start())` 异步调度启动、不 `await` 完成；若紧接着注销接触点，`stop()` 先于 `start()` 的循环体执行，随后 `start()` 绑定端口并因 `stop_future` 已有结果立即退出。相反，正常运行下调用 `stop()` 也不会向 agent 推送任何「退出/卸载」指令（见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 62 行），已部署 agent 的行为取决于自身心跳与 watchdog。
3. **任务不 await 与「静默绑定失败」**：`contact_svc.py` 第 35–40 行 `register_contact` 调用 `_start_c2_channel` 后立即输出 `Registered contact: websocket`（DEBUG 级），但此时 `contact.start()` 只是刚被 `create_task` 排入队列，**端口可能尚未监听**。若端口被占用抛 `OSError`（如 `EADDRINUSE`），或低端口绑定被拒抛 `PermissionError`（它是 `OSError` 子类），第 23–24 行 `except OSError` 会捕获并调用 `self.log.error("WebSocket error: {}".format(e))`——但第 13 行已把 `self.log.level = 100`，高于 `logging.CRITICAL`（50），这条 ERROR **被静默丢弃**，`start()` 正常返回，协程任务悄悄结束，`self.contacts` 里却仍留着该对象（第 164 行）。传给 `websockets.serve(..., logger=self.log)` 的同一个 logger 级别也是 100，`websockets` 经此 logger 输出的常规服务日志同样被过滤。因此防守方和实验者都**不能只看 `Registered contact: websocket` 或 absence of `WebSocket error` 就判断 7012 在监听**，必须用 `ss -lntp` / `netstat -ano` 或实际连接核对。非 `OSError`（如配置错误引发的 `TypeError`、配置键缺失引发异常）不被 `start()` 捕获，在 `create_task` 未被 `await` 的情况下会表现为 asyncio 的未取异常警告（`Task exception was never retrieved`）或被静默吞掉。
4. **`Handler.handle` 的路径前缀匹配（第 37–43 行）**：
   - `path = connection.request.path`：`connection` 是 `websockets` 握手完成后传给 handler 的连接对象，`.request.path` 是 HTTP 请求目标（request-target）字符串，**包含查询串**（如 `/beacon?x=1`），不在这里做 percent-decoding，也不是只看纯路径的 API。
   - `path.split('/', 1)[1]`：只按第一个 `/` 切一次并取第 2 段。正常 origin-form 请求目标以 `/` 开头（`/` 或 `/beacon/x`），得到 `'beacon/x'`。若请求目标不含 `/`（例如特制非标准握手），列表长度为 1，取 `[1]` 抛 `IndexError`；被第 42 行 `except Exception as e:` 捕获并交给 `self.log.debug(e)`，handler 随后正常返回。
   - `startswith(h.tag)`：把 `h.tag` 当作**去掉了首斜杠后的裸前缀**匹配，且不要求后接 `/`、区分大小写、不做边界归一化。例如 `h.tag = 'beacon'` 时，`/beacon`、`/beacon/`、`/beacon/abc`、甚至 `/beaconXYZ` 和 `/beacon?paw=...` **全部匹配**；`/Beacon` 不匹配（区分大小写）；`/%62eacon` 也不匹配（未做 URL 解码）。卡内客户端专门测试了 `/beaconXYZ` 这一误命中形态。
   - **不是 elif / 不是首个命中即返回**：第 40 行列表推导先收集所有前缀匹配的 handler，第 41 行逐个 `await handle.run(...)` **串行顺序执行**。若同一连接有多个 tag 匹配（如 `'b'` 与 `'beacon'`），前一个 handler 若一直循环收帧不返回，后续 handler 永远轮不到；若前一个 handler 返回或关闭了连接，后续 handler 继续在同一个 `connection` 上运行，一旦抛异常则跳出整个 `for` 进入 `except`。
   - 传给 `run` 的实参顺序固定为 `(connection, path, self.services)`：第 1 个是**连接对象**而非已读出的消息，第 2 个是带首斜杠的完整 `path`（含查询串），第 3 个是 `Handler` 持有的服务字典。handler 协议（是否有 `tag` 属性、`async def run(connection, path, services)` 签名）由这一行隐式约定，没有接口基类强制检查。
5. **101 握手先于路由发生，快照路由失败无 404**：`websockets.serve` 在内部先完成 RFC 6455 握手（`GET`、`Upgrade: websocket`、`Connection: Upgrade`、`Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key`，校验失败回 `400` 等 HTTP 错误；`contact_websocket.py` 未传 `process_request`、`origins`、`subprotocols` 参数，因此不在这里做路径白名单、Origin 限制或子协议协商），握手成功回 `101 Switching Protocols` 后才调用 `self.handler.handle(connection)`。所以**路径未匹配、路径缺 `/` 抛 `IndexError`、`handles` 为空、handler 内部抛异常**，在网络上看到的都是「先 101、后无应用帧关闭」，不会出现 HTTP `404` 或 `403`。另外未匹配路径不抛异常时 `websocket_handler` 也不写任何日志——`self.log` 的 logger 名是 `websocket_handler`（第 35 行），级别保持默认（没有被设成 100），但它的调用只在第 43 行异常分支 `self.log.debug(e)`：仅当 Caldera 日志级别开到 `DEBUG` 时才可能看到一行异常字符串（如 `list index out of range`），且不含路径与对端地址。
6. **与 `handles/h_beacon.py` 的真实关系：那是 UDP handler，不能塞进 WS `handles`**。库内快照 `app/contacts/handles/` 只归档了 [h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)（18 行）。它被 [contact_udp.py](../../Caldera/app/contacts/contact_udp.py) 第 4 行导入，并在第 34–36 行以 `self.handles = [Handle(tag='beacon')]` 注册进 **UDP** 的 `Handler`；UDP 的 `datagram_received`（第 42–44 行）先 `json.loads(data.decode())` 得到 dict，再按 `message.pop('tag')` **精确相等**匹配，然后调用 `await handle.run(message, self.services, addr[0])`。
   - `h_beacon.Handle.run` 的签名是 `async def run(message, services, caller)`（第 10 行，`@staticmethod`）：第 1 参 `message` 是已解析的 dict，第 11 行立即执行 `message.pop('callback', None)`。
   - 如果把它的实例直接 append 到 WebSocket 的 `handler.handles`：L41 传进来的是 `message=connection`（WebSocket `ServerConnection` 对象，没有 `.pop` 方法）、`services=path`（字符串，错位！）、`caller=self.services`（服务字典而非来源 IP）。第一条 `message.pop` 即抛 `AttributeError`，被 `contact_websocket.py` 第 42–43 行吞掉并只在 DEBUG 记异常字符串，连接随后以 1000 关闭、无任何回包。即便不抛错，它后续也是把 `executors` 按逗号拆列表、硬编码 `contact='udp'`、忽略 `handle_heartbeat` 返回值并在有 `callback` 时另开 UDP socket 向 `(caller, int(callback))` 发 `'roger'`（第 16–18 行），完全不是 WebSocket 帧收发。
   - **正确的注册方式与待核对项**：外部插件或测试代码可通过公开属性 `contact.handler.handles.append(obj)`（或整体替换 `handles` 列表）注入任何带 `.tag` 字符串属性与 `async def run(connection, path, services)` 方法的对象，无需改动 `contact_websocket.py`；本卡 `--demo` 的 `LabBeaconHandle` 就是这样注册进去的。但**上游完整仓库 `app/contacts/handles/` 里是否有配套的 WS `Handle(tag=...)` 实现、tag 值是什么、beacon 帧是裸 JSON 还是 Base64/加密、帧内字段与注册语句在哪里，本库快照未收录，写卡时按完整上游 `app/contacts/handles/` 核对后补**。
7. **`websockets==15.0` API 与传输默认参数**：库内 [requirements.txt](../../Caldera/requirements.txt) 锁定 `websockets==15.0`。`contact_websocket.py` 使用 `handle(self, connection)` 单参数回调与 `connection.request.path`，对应 `websockets` 15.0 新 asyncio 服务端 API（`websockets.serve`）；若错装很旧的 legacy 版本（legacy handler 是 `(ws, path)` 双参数），回调参数数量不匹配会导致握手后处理报错或连接异常关闭。`Contact.start` 未覆盖 `serve` 的可选参数，因此沿用库默认：`max_size` 默认 `2**20`（1 MiB，超限对端以 `1009` 关闭，对应帧/载荷过大）、协议级 `ping_interval` 默认 20 秒、`ping_timeout` 默认 20 秒（空闲连接也会有周期 Ping/Pong 帧，区别于 HTTP 30–60 秒应用心跳）、`compression='deflate'`（客户端若支持会协商 `permessage-deflate`，帧头 `RSV1=1` 且载荷压缩）、`origins=None`（不校验 Origin）、`ssl=None`（明文 `ws://`，无 TLS）。需要 `wss://` 时须在前置反向代理终止 TLS 或在自建服务端另配 `ssl`（上游源码未传 `ssl`）。
8. **与自研 D03/D04 以及 Caldera HTTP 的边界**：Caldera HTTP 接触点固定 `POST /beacon`、双向 `Base64(JSON)` 并直接调 `contact_svc.handle_heartbeat`（见 [HTTP接触点服务.md](HTTP接触点服务.md) 第 50–77 行）；自研 D03/D04 WebSocket（[协议与帧格式约定](../协议与帧格式约定.md)、[API契约](../server/API契约.md) 第 10.2 节与 [WebSocketC2.md](../channel/WebSocketC2.md)）规定 `<URI>/ws`、信封 `v/type/sid/tid`、`Bearer <AUTH_TOKEN>` 等，那是本库自研通道规范。**Caldera `contact_websocket.py` 与这两者都不相同**：它的路径、帧编码、鉴权和是否调用 `handle_heartbeat` 全由 `h.run` 决定。本卡脚本只使用 D02 的占位符注入、JSONL 日志与退出码，不把 D03/D04 信封强加给 Caldera。

## 配置、占位符与日志

占位符采用清单 R-C2X-83 指定的四项，并附带本卡日志与配置文件入口用到的两个 D02 原表项 `<CONFIG_FILE>`、`<LOG_LEVEL>`。`<C2_HOST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 在 D02 第 2 节已有同名定义；`<WS_CONTACT_PORT>`、`<WS_PATH>`、`<AGENT_PAW>` 是清单行专用占位符（未登记在 D02 第 2 节表内，本任务只写本卡、不修改 D02 表），它们的 JSON 字段、环境变量与编译期默认值宏严格按 D02 第 2.1 节派生规则命名（环境变量 = `CSKF_` + 字段名大写；宏 = 环境变量 + `_DEFAULT`）。卡头与正文写尖括号 `<NAME>`，源码内不写尖括号常量、不写真实地址，只读合并后的配置。

四层注入优先级统一为：**命令行参数 > `CSKF_*` 环境变量 > JSON 配置字段 > 编译期默认常量（宏对应层）**。默认配置文件 `./cskf.json` 不存在时跳过文件层并记一条 WARN（`config.load`）；通过 `--config` 或 `CSKF_CONFIG` 显式指定但文件不存在时退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；配置文件超过 1 MiB、带 UTF-8 BOM、非 UTF-8、JSON 语法错误、重复键、顶层非对象退出 3（`E_JSON`）。字段类型不符（如 JSON 中 `ws_contact_port` 写成字符串、`log_level` 写成数字）退出 3（`E_VERIFY`）；端口越界、URI 格式不符、`paw` 含 `_sanitize_paw` 会删掉的字符或 `log_level` 非枚举退出 1（`E_ARG`）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏/常量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | `host`，默认 `127.0.0.1`（D02 §2.2） | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | 对应 `app.contact.websocket` 的 `host` 部分；1–253 字符，不含 `://`、`/`、空格或端口冒号。`serve`/`demo` 强制回环（`127.0.0.1`/`localhost`），非回环退出 1；`client` 仅允许回环或 RFC 1918 私网。上游 `split(':')` 不支持 IPv6 字面量或自带端口的 host，程序对此记 WARN 后退出 1 |
| `<WS_CONTACT_PORT>` | `uint16`，默认 `7012`（上游默认端口；清单专用占位符） | `ws_contact_port` | `CSKF_WS_CONTACT_PORT` | `CSKF_WS_CONTACT_PORT_DEFAULT` | `--ws-contact-port` | 对应 `app.contact.websocket` 的 `port` 部分；十进制整数 1–65535，越界退出 1。上游 `0.0.0.0:7012` 中的端口即 7012；D02 `<C2_PORT>` 默认 8443 属于自研通道，本卡不混用。低于 1024 需特权，程序另记 WARN |
| `<WS_PATH>` | `string`，默认 `/beacon`（清单专用占位符） | `ws_path` | `CSKF_WS_PATH` | `CSKF_WS_PATH_DEFAULT` | `--ws-path` | 客户端请求的 WebSocket 路径与实验 handler 前缀来源；须以单个 `/` 开头、第二字符非 `/`，总长 1–256，字符集 `[A-Za-z0-9._~/-]`，不含 `?`、`#`、空格与连续 `//`。实验 handler 的 `tag` 取 `<WS_PATH>` 去掉首 `/` 后的第一段 |
| `<AGENT_PAW>` | `string`，默认 `labpaw`（清单专用占位符） | `agent_paw` | `CSKF_AGENT_PAW` | `CSKF_AGENT_PAW_DEFAULT` | `--agent-paw` | 测试用 agent 标识（`paw`），非凭据、非密钥；1–64 字符且限于 `[A-Za-z0-9_.-]`，属于 `contact_svc._sanitize_paw` 保留集 `\w.-` 的子集，清洗后不变。默认 `labpaw` 为 6 位小写字母，与上游默认 paw 长度形态一致 |
| `<CONFIG_FILE>` | `path`，默认 `./cskf.json`（D02 §2.4） | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 UTF-8 JSON 对象路径；≤1 MiB；路径解析顺序 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` |
| `<LOG_LEVEL>` | `enum`，默认 `INFO`（D02 §2.4） | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | D02 日志阈值：`DEBUG`/`INFO`/`WARN`/`ERROR`；低于该级别的 D02 日志不写 |

本卡自有命令行专有选项（不扩展占位符）：`--selftest`（默认模式，纯内存离线自检，不开套接字、不需要 `websockets` 包）、`--demo`（回环服务端 + 本地客户端联机演示）、`--serve`（仅起本地服务端，配合外部客户端或抓包）、`--client`（仅运行客户端探测序列）、`--serve-seconds <0..86400>`（`--serve` 自动停止秒数，默认 30，0 表示一直运行到 Ctrl+C）、`--empty-handles`（`serve`/`demo` 时不注入 `LabBeaconHandle`，保持快照 `self.handles = []` 的真实行为；`--demo --empty-handles` 自动改按「空列表无回帧即关闭」断言）、`--expect-empty-handles`（`client` 模式只断言目标在任意路径上 101 后无帧关闭，用于验证未注入 handler 的上游快照）、`--help`（打印用法退出 0，不读配置、不联网）。所有模式都不写注册表、不建服务、不改防火墙。

隔离靶场 `cskf.json` 示例（只含本卡用到的 5 个 JSON 字段，合法 RFC 8259 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "c2_host": "127.0.0.1",
  "ws_contact_port": 7012,
  "ws_path": "/beacon",
  "agent_paw": "labpaw",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录或一次性虚拟机中使用；文件内不含真实凭据、令牌与主机名；测试结束后连同日志文件一起删除，不提交入库。
检测/噪声：读取本地配置文件不触网、不产生目标侧改动；本程序只记 `config.loaded` 摘要与未知字段名的 WARN（不打印字段值），文件本身的创建/读取可能在 Windows 产生 Sysmon 11 或 Linux auditd 文件事件（仅指保存配置文件这一动作）。

D02 JSON Lines 日志输出到 `stderr`（UTF-8 无 BOM，每行一个对象，可用 `jq -c .` 逐行校验）。`component` 固定为 `"wscontact"`；固定字段为 `ts`（RFC 3339 UTC 毫秒时间戳带 `Z`）、`level`、`event`、`session_id`（恒 `""`，Caldera `paw` 不冒充 16 位十六进制 session_id）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行、去换行、≤256 字符）；可选字段仅在实际取值时输出 `err`、`remote_addr`（`IP:端口`）、`bytes`（本次载荷实际字节数）、`duration_ms`（非负毫秒数），不新增扩展字段。本卡 `event` 取值集合：`config.load`、`config.loaded`、`upstream.debug`、`upstream.error`、`selftest.begin`、`selftest.ok`、`ws.serve_ready`、`ws.serve_stop`、`ws.msg_recv`、`ws.msg_send`、`ws.close`、`ws.handshake`、`ws.send`、`ws.recv`、`ws.closed`、`demo.ok`、`shutdown.signal`、`fatal`。

脱敏规则：不打印完整帧载荷、Cookie、`Authorization` 头或 URL 查询串原值（`path` 若带查询串也只记录路由段标签，不把查询串写进日志）；JSON 消息只记字节数、必要标识（测试 `paw`）与解析结论；需要区分载荷时只记长度。上游 `LoggerFacade` 复现了 `contact_websocket` 级别 100 的静默效果：`level=100` 时 `error()` 调用不会发出日志，`logger.emitted` 计数器保持 0；`websocket_handler` 的 `debug()` 通过 `LoggerFacade` 转到 D02 `upstream.debug` 事件，是否写入 `stderr` 再受 `<LOG_LEVEL>` 阈值过滤。

一条虚构的正常 `--demo` 日志片段（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"wscontact","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"merged config host=127.0.0.1 port=7012 path=/beacon level=INFO"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"wscontact","event":"ws.handshake","session_id":"","task_id":"","rc":0,"msg":"base: handshake 101 established","remote_addr":"127.0.0.1:7012","bytes":0}
{"ts":"2026-12-23T08:00:00.182Z","level":"INFO","component":"wscontact","event":"ws.send","session_id":"","task_id":"","rc":0,"msg":"base: sent json text frame","bytes":88}
{"ts":"2026-12-23T08:00:00.185Z","level":"INFO","component":"wscontact","event":"ws.recv","session_id":"","task_id":"","rc":0,"msg":"base: received json object reply","bytes":66,"duration_ms":5}
{"ts":"2026-12-23T08:00:00.310Z","level":"INFO","component":"wscontact","event":"ws.closed","session_id":"","task_id":"","rc":0,"msg":"unmatched: closed by peer code=1000 without reply frame","remote_addr":"127.0.0.1:7012","bytes":0,"duration_ms":4}
{"ts":"2026-12-23T08:00:00.350Z","level":"INFO","component":"wscontact","event":"ws.serve_stop","session_id":"","task_id":"","rc":0,"msg":"contact server stopped and listener closed"}
```
条件：仅在已授权隔离靶场运行后由程序自身写到 `stderr`；调用方若用 `2> cskf.jsonl` 重定向，应放在一次性目录、限制权限并在实验后删除；上面各行可用 `jq -c .` 校验为合法 JSON。
检测/噪声：这些 JSONL 是本卡自产教学日志，**不是**上游 Caldera 原生日志，也不是操作系统或 IDS 遥测。上游原生 Python `logging` 文本日志的名字是 `contact_websocket`（级别被设为 100）与 `websocket_handler`（仅 `DEBUG` 异常行，格式形如 `list index out of range`）。评估上游自身可观测性时不能依赖本卡日志；真实检测观测见「对应检测观测」一节。

| 退出码 | 短码 | 本卡程序实际触发场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--demo` 所有探针符合预期且服务已停止；`--client` 探测序列符合预期；`--serve` 到期或 Ctrl+C 后正常清理退出 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知命令行参数、缺参数值、多个互斥模式同时指定；`--ws-contact-port` 非 1–65535 或 CLI 端口非整数；`<WS_PATH>` 不以单个 `/` 开头、超长或含非法字符；`<AGENT_PAW>` 不匹配 `[A-Za-z0-9_.-]{1,64}`；`log_level` 非四个枚举之一；`--serve`/`--demo` 指定非回环监听地址、`--client` 指定公网地址；显式 `--config` 或 `CSKF_CONFIG` 文件不存在；`--serve` 因 `app.contact.websocket` 拼接串 `split(':')` 段数错误导致 `websockets.serve` 抛 `TypeError`（归类配置参数错误） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 目标端口连接被拒、TCP 重置、本机网络不可达（`E_NET`）；握手或 `recv` 等待超时（`E_TIMEOUT`）；对端在期待回复前以 `1000`/`1001`/`1002` 以外的一般连接中断关闭、`1011` 内部错误或 `ConnectionClosedError`（`E_NET`）；本地监听任务在就绪前静默结束（复现上游 `OSError` 被吞 + logger level 100 行为，含 `EADDRINUSE` 与 `PermissionError` 被 `except OSError` 捕获的情形，`E_NET`）；等待监听就绪超时（`E_TIMEOUT`）；未安装 `websockets` 包就运行联机模式或运行期未预期内部异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_TYPE` | 配置文件或收到的帧存在 JSON 语法错误、重复键、BOM、非 UTF-8 或顶层非对象（配置文件 `E_JSON`；线上收到非法 JSON 若被实验 handler 回错误 JSON 则属探针预期行为，若直接收到非法 JSON 文本或 UTF-8 解码失败归 `E_JSON`/`E_VERIFY`）；JSON 字段类型不符（如 `ws_contact_port` 非整数、`log_level` 非字符串）；回复缺必需字段或 `paw` 与请求不一致（`E_VERIFY`）；`--demo`/`--client` 负向断言不成立（例如预期收到回复却收到意外消息、或空 handles 探针收到消息帧，`E_VERIFY`）；消息超过 1 MiB 或收到关闭码 `1009`（`E_FRAME`）；收到非对象 JSON 且预期对象回复或关闭码 `1003`/`1007`（`E_TYPE`/`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 配置文件读取 `PermissionError`（`E_PERM`）；握手被 HTTP `401`/`403` 拒绝（分别 `E_AUTH`/`E_PERM`）；WebSocket 握手后被对端以策略违规关闭码 `1008` 主动关闭（客户端单发预期外 `1008` 时归 `E_AUTH`；`--demo` 中验证「缺 `paw` 关闭 1008」的负向探针已在函数内捕获核对，不计为程序失败，程序最终返回 0） |

构建：无需编译，将下方「代码单元」第 1–11 段按源码顺序拼合（去掉各块首行 `# ws_contact_lab.py 第 n/11 段：...` 段标注注释，保留亦为合法 Python 注释）保存为 UTF-8 无 BOM 的 `ws_contact_lab.py`；用 `python3 -m py_compile ws_contact_lab.py` 做语法编译检查（Python 3.10+，输出 `.pyc` 到 `__pycache__/` 不提交）。联机模式依赖 `websockets`：按 D02 第 8 节外部包须在卡内说明来源与校验，本卡固定 `websockets==15.0`（与库内 `Caldera/requirements.txt` 一致），离线环境用 `pip install --no-index --find-links <本地wheel目录> "websockets==15.0"` 或内网 PyPI 镜像安装，并用 `pip hash` 或内部制品库 SHA-256 清单核对 wheel（具体 wheel SHA-256 随平台/Python 标签不同，写卡时未下载核对，故不编造哈希值；只用标准库的 `--selftest` 不需要安装它）。

校验：拼合后先执行 `python3 -m py_compile ws_contact_lab.py`（Python 3.10+），再执行纯内存自检 `python3 ws_contact_lab.py --selftest`（仅用标准库，不开监听端口、不发网络流量；期望 stdout 输出 1 行以 `self-check ok` 开头的内容且退出码 0）；联机自检执行 `python3 ws_contact_lab.py --demo`（需 `websockets==15.0`，监听 `127.0.0.1:7012` 并在结束时关闭；期望退出码 0、stdout 末行 `demo ok`，结束后 `ss -lntp | grep ':7012 '` 或 Windows `netstat -ano | findstr :7012` 无 LISTENING 残留）。写卡时未运行以上命令（证据状态：`文档核对`），未生成 `.pyc` 或二进制产物。

## 代码单元

源码文件统一命名为 `ws_contact_lab.py`，按职责分为 11 段（每段 40–150 行）。每段依次给出解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；块首行是段标注注释，按 1→11 顺序拼合后即为完整可运行单文件（全部标准库导入集中在第 1 段，后续段不重复标准库导入）。程序只在第 7 段 `ensure_websockets()` 内按需延迟导入第三方库 `websockets`，保证 `--selftest` 和 `--help` 在没有第三方包的离线机器上也能运行。

### 1. 文件头、标准库导入、常量与错误类型

本段定义文件编码/入口说明 docstring、全部标准库导入（后续各段不再导入标准库，仅第 7 段按需延迟导入第三方 `websockets`）、D02 退出码与日志级别映射、编译期默认常量（宏对应层）以及正则与大小上限常量，最后定义携带退出码、短码与可读原因的 `CardError` 异常。默认值只用回环地址与上游默认 WebSocket 端口 7012，不含真实凭据。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ws_contact_lab.py 第 1/11 段：文件头、标准库导入、常量与错误类型
"""Caldera contact_websocket 接触点本地复现、路径前缀路由与最小客户端（R-C2X-83）。

上游对照：Apache Caldera 固定提交 c6de8f6ae31e4913e7fe7903cf04e6923bb0296b 的
  app/contacts/contact_websocket.py（L7-27 Contact，L30-43 Handler）、
  app/contacts/contact_udp.py（L34-45 UDP 版 Handler）与 handles/h_beacon.py（UDP 专用）。

关键事实（均已在库内源码静态核对）：
  1. 快照 Handler.handles 初始化为 []，文件内没有任何 WebSocket beacon handler 注册；
     此时任意路径都是「101 握手成功 -> handle 立即返回 -> 关闭（默认 1000）-> 0 条应用帧」。
  2. h_beacon.Handle 是 UDP handler，签名 run(message, services, caller) 与 WS 的
     run(connection, path, services) 不兼容；不能直接把它的实例塞进 WS handles。
  3. Contact.log.level = 100 使 contact_websocket 的 OSError 日志也被静默丢弃。

本卡 LabBeaconHandle 只是演示 handler 契约的教学替身，不是上游 beacon 帧格式。
模式：默认 --selftest（纯标准库离线自检）；--demo（本地回环服务端 + 客户端联机演示）；
      --serve（本地服务端）；--client（最小 websockets 客户端探测序列）。
安全边界：仅已授权隔离靶场与本机回环；--serve/--demo 强制只绑回环地址。
日志：D02 JSON Lines 写 stderr；退出码 0-4 按 D02 第 5.1 节。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from typing import Any

# D02 第 5.1 节退出码分类：0 成功、1 参数、2 网络/远端不可用、3 校验失败、4 权限/鉴权。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_NET = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# 日志级别阈值映射，供 set_log_level 与 emit_log 过滤使用。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}

# 编译期默认常量层（对应 D02 编译期宏 CSKF_*_DEFAULT 在 Python 中的常量写法）。
CSKF_C2_HOST_DEFAULT = "127.0.0.1"
CSKF_WS_CONTACT_PORT_DEFAULT = 7012
CSKF_WS_PATH_DEFAULT = "/beacon"
CSKF_AGENT_PAW_DEFAULT = "labpaw"
CSKF_LOG_LEVEL_DEFAULT = "INFO"
CSKF_CONFIG_DEFAULT = "./cskf.json"

# 上限常量：D02 配置文件上限 1 MiB；websockets 默认 max_size=2**20（1 MiB）用于对齐 1009 边界。
MAX_CFG_BYTES = 1 << 20
MAX_FRAME_BYTES = 1 << 20
# 单次 recv 最长等待秒数与教学 handler 单连接最多处理的消息条数，避免连接无限悬挂。
WS_RECV_TIMEOUT_S = 5.0
MAX_HANDLE_MSGS = 8

# paw 限定在 _sanitize_paw（保留 \w.-）的安全子集内；路径首段首字符限定为非斜杠的安全字符。
PAW_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
WS_PATH_RE = re.compile(r"^/[A-Za-z0-9._~-][A-Za-z0-9._~/-]{0,254}$")
HOST_CHARS_RE = re.compile(r"^[A-Za-z0-9.\-:]{1,253}$")


class CardError(Exception):
    """携带 D02 退出码与错误短码的受控异常。

    输入：code 取 0-4，short 为 E_* 短码，detail 为单行简短原因（不写入凭据与完整载荷）。
    输出：无返回值，抛出后由 main 捕获写 fatal 日志并按 code 退出。
    失败分支：本身只在构造后抛出，不在构造器内做额外校验。
    """

    def __init__(self, code: int, short: str, detail: str) -> None:
        # 保存三项字段供 main 的异常出口读取；同时调用父类构造器设置 args。
        super().__init__(detail)
        self.code = int(code)
        self.short = short
        self.detail = clean_line(detail)
```

条件：见卡头前提；第 1 段只使用 Python 标准库，拼合时须位于文件最前，保证后续 10 段都引用本段定义的常量与类型。
检测/噪声：纯声明段，无独立进程外行为；导入模块与初始化常量不会打开套接字或读写文件（Python 解释器自身可能写 `__pycache__`，可用 `-B` 关闭字节码缓存）。

### 2. D02 JSON Lines 日志、`LoggerFacade` 与脱敏辅助

本段实现 `stderr` 上的 D02 第 4 节 JSON Lines 日志（固定字段 + 按需可选字段）、级别过滤、`clean_line` 去换行截断，以及复现上游 Python `logging.Logger` 行为的 `LoggerFacade`。`LoggerFacade` 直接继承标准库 `logging.Logger`（因此 `websockets` 内部调用 `debug/info/warning/exception/isEnabledFor` 或包装 `LoggerAdapter` 都完全兼容，不会出现缺方法的 `AttributeError`），经 `_D02BridgeHandler` 统一输出为 JSON Lines；上游把级别设为 100 后 `isEnabledFor` 返回假，任何级别日志都不会进入 `_log`，`emitted` 计数器保持 0。

```python
# ws_contact_lab.py 第 2/11 段：D02 JSON Lines 日志与兼容 stdlib 的 LoggerFacade
# 模块级日志阈值：默认 INFO(1)，由 load_config 合并校验后通过 set_log_level 更新。
g_log_level = LOG_LEVELS["INFO"]


def set_log_level(name: str) -> None:
    """更新全局 D02 日志阈值；输入级别名（LOG_LEVELS 键），非法时抛 CardError(1, 'E_ARG')。"""
    global g_log_level
    # 不在枚举内直接判参数错误，避免静默回退导致日志量预期外变化。
    if name not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", f"unsupported log level: {name}")
    g_log_level = LOG_LEVELS[name]


def clean_line(text: Any, limit: int = 256) -> str:
    """把任意对象转单行字符串并截断到 limit；str() 异常时兜底为 '<unprintable>'，不向外抛。"""
    try:
        s = str(text).replace("\r", " ").replace("\n", " ")
    except Exception:
        # 极端自定义对象 __str__ 失败时只写占位说明，不影响主流程。
        s = "<unprintable>"
    return s[:limit]


def json_compact(obj: Any) -> str:
    """输出紧凑 JSON（无多余空格、保留非 ASCII UTF-8）；不可序列化时抛标准 TypeError 由调用方归类。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def utc_now() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳（形如 2026-12-23T08:00:00.123Z），无失败分支。"""
    # 取 UTC 时间并把微秒整除 1000 得到三位毫秒，避免浮点舍入错位。
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def emit_log(level: str, event: str, rc: int = 0, msg: str = "",
             err: str | None = None, remote_addr: str | None = None,
             bytes_n: int | None = None, duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一行 JSON Lines；可选字段为 None 时省略不写 null。

    失败分支：低于 g_log_level 直接返回；stderr 写入 OSError 被吞掉，不改变程序退出码。
    """
    # 先按阈值过滤，避免低于配置级别的日志付出序列化开销。
    if LOG_LEVELS.get(level, 1) < g_log_level:
        return
    rec: dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": "wscontact",
        "event": event, "session_id": "", "task_id": "", "rc": int(rc),
        "msg": clean_line(msg, 256),
    }
    # 可选字段逐个判空；err 与 remote_addr 限长，bytes/duration_ms 保证非负整数。
    if err is not None:
        rec["err"] = clean_line(err, 256)
    if remote_addr is not None:
        rec["remote_addr"] = clean_line(remote_addr, 128)
    if bytes_n is not None:
        rec["bytes"] = max(0, int(bytes_n))
    if duration_ms is not None:
        rec["duration_ms"] = max(0, int(duration_ms))
    # 写 stderr 并立即 flush；日志失败不应把正常流程变成失败。
    try:
        sys.stderr.write(json_compact(rec) + "\n")
        sys.stderr.flush()
    except OSError:
        pass


class _D02BridgeHandler(logging.Handler):
    """把 stdlib logging 记录桥接为 D02 JSON Lines，避免同时输出两套文本格式。"""

    def emit(self, record: logging.LogRecord) -> None:
        """把一条 LogRecord 映射为 D02 级别、事件名与 rc 后调用 emit_log（异常不向外抛）。"""
        try:
            # >=40 归 ERROR/upstream.error(rc=2)；其余按 30/20/<20 映射 WARN/INFO/DEBUG 与 upstream.debug。
            if record.levelno >= 40:
                level, event, rc = "ERROR", "upstream.error", 2
            elif record.levelno >= 30:
                level, event, rc = "WARN", "upstream.debug", 0
            elif record.levelno >= 20:
                level, event, rc = "INFO", "upstream.debug", 0
            else:
                level, event, rc = "DEBUG", "upstream.debug", 0
            emit_log(level, event, rc, f"{record.name}: {record.getMessage()}")
        except Exception:
            # 日志桥接自身失败（如格式化参数异常或 stderr 关闭）不影响业务与关闭流程。
            pass


class LoggerFacade(logging.Logger):
    """标准库 logging.Logger 子类：原生支持 level=100 静默语义，并统计放行次数 emitted。

    level 默认 20（INFO）；上游把 logger.level 设为 100 后，isEnabledFor 对 DEBUG/ERROR
    均返回 False，_log 不会被调用。emitted 统计通过 logger 自身阈值的次数（写 stderr
    还受全局 g_log_level 过滤），供自检验证 level=100 静默效果。
    """

    def __init__(self, name: str, level: int = 20) -> None:
        # 初始化标准 logger 名称与级别，并把传播关闭、挂接 D02 handler，防止向 root 重复打印。
        super().__init__(name, level=level)
        self.emitted = 0
        self.propagate = False
        self.addHandler(_D02BridgeHandler())

    def _log(self, level: int, msg: Any, args: Any, **kwargs: Any) -> None:
        """logging 仅在 isEnabledFor(level) 为真时调用本方法；在此累计 emitted 后走标准处理流程。"""
        self.emitted += 1
        super()._log(level, msg, args, **kwargs)
```

条件：见卡头前提；本段只依赖第 1 段的 `logging`、`LOG_LEVELS`、`CardError` 与常量，`stderr` 可写时输出日志。
检测/噪声：仅产生本进程 `stderr` JSON Lines 输出与内存计数变化；不写文件、不建网络连接。

### 3. 命令行解析、严格整数与 JSON、配置文件读取

本段实现 `Options` 容器、手工参数扫描 `parse_args`（避开 `argparse` 默认退出码 2 与 D02 冲突）、参数化错误码的十进制整数解析 `parse_int`、拒绝重复键/BOM/非对象的严格 JSON 入口 `loads_json_strict`，以及带大小、权限、编码与显式缺失分支处理的 `read_config_file`。

```python
# ws_contact_lab.py 第 3/11 段：命令行解析、严格整数与 JSON、配置文件读取
class Options:
    """命令行结果容器：cli 存显式覆盖项，mode_explicit 检测互斥模式重复指定。"""

    def __init__(self) -> None:
        # 默认模式为纯内存 selftest；serve_seconds=0 表示一直运行到 Ctrl+C。
        self.mode = "selftest"
        self.mode_explicit = False
        self.cli: dict[str, Any] = {}
        self.explicit_config = False
        self.serve_seconds = 30
        self.empty_handles = False
        self.expect_empty = False
        self.help = False


def usage_text() -> str:
    """返回 --help 多行帮助文本（纯字符串常量，不读文件、不抛业务异常）。"""
    return (
        "usage: ws_contact_lab.py [--selftest | --demo | --serve | --client] [options]\n"
        "  --config <file>            JSON config (CLI > CSKF_* env > JSON > default)\n"
        "  --log-level <LEVEL>        DEBUG|INFO|WARN|ERROR\n"
        "  --c2-host <host>           <C2_HOST> default 127.0.0.1 (serve/demo loopback only)\n"
        "  --ws-contact-port <port>   <WS_CONTACT_PORT> default 7012 (1..65535)\n"
        "  --ws-path <path>           <WS_PATH> default /beacon (starts with '/')\n"
        "  --agent-paw <paw>          <AGENT_PAW> default labpaw ([A-Za-z0-9_.-]{1,64})\n"
        "  --serve-seconds <sec>      --serve auto stop after sec (default 30, 0 = until Ctrl+C)\n"
        "  --empty-handles            serve/demo without LabBeaconHandle (snapshot handles=[])\n"
        "  --expect-empty-handles     client asserts 101 then close without reply frames\n"
        "  --help                     print this text and exit 0\n"
    )


def parse_int(raw: Any, label: str, code: int, short: str) -> int:
    """严格解析十进制整数（拒绝 bool/浮点）；失败按给定 code 与 short 抛 CardError。"""
    # bool 是 int 子类，必须先排除，防止 True 被当作端口 1。
    if isinstance(raw, bool):
        raise CardError(code, short, f"{label} must be integer")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str) and re.fullmatch(r"-?[0-9]+", raw.strip()):
        return int(raw.strip(), 10)
    raise CardError(code, short, f"{label} must be decimal integer")


def _set_mode(o: Options, mode: str) -> None:
    """记录运行模式到 Options；已显式指定另一种模式时抛 CardError(1, 'E_ARG')。"""
    if o.mode_explicit and o.mode != mode:
        raise CardError(EXIT_ARG, "E_ARG", f"conflicting modes: {o.mode} and {mode}")
    o.mode = mode
    o.mode_explicit = True


def parse_args(argv: list[str]) -> Options:
    """手工扫描命令行（避开 argparse 默认 exit(2)）；缺值/未知参数抛 CardError(1, 'E_ARG')。"""
    o = Options()
    i = 0

    def need(name: str) -> str:
        """取下一个参数值并推进游标 i；缺值时抛 E_ARG(1)。"""
        nonlocal i
        if i + 1 >= len(argv):
            raise CardError(EXIT_ARG, "E_ARG", f"{name} requires a value")
        i += 1
        return argv[i]

    while i < len(argv):
        arg = argv[i]
        # 帮助与互斥运行模式开关分支。
        if arg in ("--help", "-h"):
            o.help = True
        elif arg in ("--selftest", "--demo", "--serve", "--client"):
            _set_mode(o, arg[2:])
        # 占位符参数分支：去掉前导 '--' 并把 '-' 换成 '_' 后统一存入 cli 字典待合并。
        elif arg in ("--config", "--log-level", "--c2-host", "--ws-contact-port", "--ws-path", "--agent-paw"):
            field = arg[2:].replace("-", "_")
            o.cli[field] = need(arg)
            if field == "config":
                o.explicit_config = True
        elif arg == "--serve-seconds":
            o.serve_seconds = parse_int(need(arg), "--serve-seconds", EXIT_ARG, "E_ARG")
            if not 0 <= o.serve_seconds <= 86400:
                raise CardError(EXIT_ARG, "E_ARG", "--serve-seconds must be in 0..86400")
        elif arg == "--empty-handles":
            o.empty_handles = True
        elif arg == "--expect-empty-handles":
            o.expect_empty = True
        else:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
        i += 1
    return o


def loads_json_strict(text: str) -> Any:
    """按 RFC 8259 解析 JSON 并拒绝重复键；语法错误或重复键统一抛 CardError(3, 'E_JSON')。"""
    def no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        """object_pairs_hook：逐对建 dict，发现重复键抛 ValueError 交给外层归类。"""
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"duplicate key: {k}")
            out[k] = v
        return out

    try:
        return json.loads(text, object_pairs_hook=no_dup_pairs)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid json: {exc}") from exc


def read_config_file(path: str, explicit: bool) -> dict[str, Any]:
    """读取并校验 JSON 配置文件（≤1 MiB）返回顶层 dict。

    文件不存在且非显式时记 WARN 返回 {}；显式缺失 E_ARG(1)，权限拒绝 E_PERM(4)，
    其他读取错误 E_INTERNAL(2)，超限/BOM/非 UTF-8/重复键/非对象 E_JSON(3)。
    """
    if not os.path.exists(path):
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", f"explicit config not found: {path}")
        emit_log("WARN", "config.load", 1, f"default config missing, skipped: {path}")
        return {}
    try:
        # 多读 1 字节以判定是否超过 1 MiB 上限，避免一次性读入超大文件。
        with open(path, "rb") as fh:
            raw = fh.read(MAX_CFG_BYTES + 1)
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", f"config open failed: {type(exc).__name__}") from exc
    if len(raw) > MAX_CFG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB limit")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config must not contain UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "config is not valid UTF-8") from exc
    obj = loads_json_strict(text)
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be JSON object")
    return obj
```

条件：见卡头前提；`read_config_file` 只读取 `os.path.exists` 为真的路径，默认配置文件缺失只记 WARN 并继续，不创建任何文件。
检测/噪声：`--selftest` 默认配置不存在时不产生文件读取之外的持久状态；只有调用方显式放置了配置文件才会打开该文件，读取行为可能被主机文件审计记录。未知命令行参数一律在联网前退出 1。

### 4. D02 四层配置合并、字段校验与回环安全边界

本段实现「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认常量」的合并，并按 D02 区分类型错误（`E_VERIFY` 退出 3）与取值越界/格式错误（`E_ARG` 退出 1）。此外落实本卡安全边界：`serve`/`demo` 模式只允许绑定回环地址，`client` 模式只允许连接回环或 RFC 1918 私网地址，避免误连公网或对外暴露未鉴权服务。

```python
# ws_contact_lab.py 第 4/11 段：D02 四层配置合并、字段校验与回环安全边界
def merge_config_value(opts: Options, json_cfg: dict[str, Any], field: str,
                       env_name: str, default: Any) -> tuple[Any, str]:
    """按 D02 优先级取单个字段的最终候选值。

    输入：opts 命令行结果、json_cfg 文件层字典、字段名、环境变量名与默认值。
    输出：(候选值, 来源标签 'cli'|'env'|'json'|'default')；无异常分支。
    """
    # 第 1 层：命令行显式值（非 None 才覆盖下层）。
    if field in opts.cli and opts.cli[field] is not None:
        return opts.cli[field], "cli"
    # 第 2 层：环境变量（空字符串按未设置处理）。
    env_val = os.environ.get(env_name)
    if env_val is not None and env_val != "":
        return env_val, "env"
    # 第 3 层：JSON 字段（None 视为未提供；空字符串留给后续格式校验报错而非静默忽略）。
    if field in json_cfg and json_cfg[field] is not None:
        return json_cfg[field], "json"
    # 第 4 层：编译期默认常量。
    return default, "default"


def check_str_type(value: Any, source: str, label: str) -> str:
    """检查字符串字段类型；JSON 层非字符串按 D02 归 E_VERIFY(3)。"""
    if not isinstance(value, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{label} must be string (source={source})")
    return value


def is_loopback_host(host: str) -> bool:
    """判断监听地址是否为回环（允许 127.0.0.0/8 与 localhost；IPv6 ::1 单独标注不支持拆包）。"""
    h = host.lower()
    return h == "localhost" or h.startswith("127.")


def is_private_or_loopback(host: str) -> bool:
    """判断客户端目标是否为回环或 RFC 1918 IPv4 私网地址，阻断公网外连。"""
    if is_loopback_host(host):
        return True
    # 依次检查 10.0.0.0/8、192.168.0.0/16 与 172.16.0.0/12 的前缀范围。
    if host.startswith("10.") or host.startswith("192.168."):
        return True
    if host.startswith("172."):
        parts = host.split(".")
        if len(parts) >= 2 and parts[1].isdigit() and 16 <= int(parts[1]) <= 31:
            return True
    return False


def load_config(opts: Options) -> dict[str, Any]:
    """合并并校验全部配置，设置日志级别并返回运行参数字典。

    输入：parse_args 得到的 Options；输出：含 c2_host/ws_contact_port/ws_path/tag/
          agent_paw/log_level/listen_addr 等键的 dict。
    失败分支：E_JSON(3)、E_VERIFY(3)、E_ARG(1)、E_PERM(4)，见各校验分支。
    """
    # 配置文件路径优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT；任一显式来源视为显式配置。
    cfg_path = (opts.cli.get("config") or os.environ.get("CSKF_CONFIG") or CSKF_CONFIG_DEFAULT)
    explicit = bool(opts.explicit_config or os.environ.get("CSKF_CONFIG"))
    json_cfg = read_config_file(cfg_path, explicit)

    # 未知 JSON 字段忽略但按 D02 记一次 WARN，只列键名、不打印字段值。
    known_keys = {"c2_host", "ws_contact_port", "ws_path", "agent_paw", "log_level"}
    unknown = sorted(set(json_cfg) - known_keys)
    if unknown:
        emit_log("WARN", "config.load", 1, "unknown json keys ignored: " + ",".join(unknown))

    # 合并 c2_host 并校验字符集（禁止 scheme 与斜杠，避免把 URL 写进 host:port 切分串）。
    host_v, host_s = merge_config_value(opts, json_cfg, "c2_host", "CSKF_C2_HOST", CSKF_C2_HOST_DEFAULT)
    host = check_str_type(host_v, host_s, "c2_host").strip()
    # 先对「合法字符集但带冒号（IPv6 或误带端口）」记 WARN，再统一拒绝，避免生成多段 listen_addr。
    if ":" in host and HOST_CHARS_RE.fullmatch(host):
        emit_log("WARN", "config.load", 1, "colon in c2_host breaks upstream split(':')")
    if not HOST_CHARS_RE.fullmatch(host) or ":" in host:
        raise CardError(EXIT_ARG, "E_ARG", "c2_host must be bare host without port or colon")

    # 合并 ws_contact_port：JSON 层必须是原生整数（字符串归 E_VERIFY(3)）；env 数字串可解析、失败 E_VERIFY(3)；CLI 失败 E_ARG(1)。
    port_v, port_s = merge_config_value(opts, json_cfg, "ws_contact_port", "CSKF_WS_CONTACT_PORT", CSKF_WS_CONTACT_PORT_DEFAULT)
    if port_s == "json" and (not isinstance(port_v, int) or isinstance(port_v, bool)):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "ws_contact_port in json must be integer")
    port = parse_int(port_v, "ws_contact_port",
                     EXIT_ARG if port_s == "cli" else EXIT_VERIFY,
                     "E_ARG" if port_s == "cli" else "E_VERIFY")
    if not 1 <= port <= 65535:
        raise CardError(EXIT_ARG, "E_ARG", f"ws_contact_port out of range 1..65535: {port}")
    if port < 1024:
        emit_log("WARN", "config.load", 1, f"port {port} < 1024 may require root or CAP_NET_BIND_SERVICE")

    # 合并 ws_path 与 agent_paw，并按正则约束保证 split('/',1)[1] 与 _sanitize_paw 语义明确。
    path_v, path_s = merge_config_value(opts, json_cfg, "ws_path", "CSKF_WS_PATH", CSKF_WS_PATH_DEFAULT)
    ws_path = check_str_type(path_v, path_s, "ws_path")
    if not WS_PATH_RE.fullmatch(ws_path) or "//" in ws_path or len(ws_path) > 256:
        raise CardError(EXIT_ARG, "E_ARG", f"ws_path invalid: {ws_path}")
    paw_v, paw_s = merge_config_value(opts, json_cfg, "agent_paw", "CSKF_AGENT_PAW", CSKF_AGENT_PAW_DEFAULT)
    paw = check_str_type(paw_v, paw_s, "agent_paw")
    if not PAW_RE.fullmatch(paw):
        raise CardError(EXIT_ARG, "E_ARG", "agent_paw must match [A-Za-z0-9_.-]{1,64}")

    # 合并 log_level：非字符串 E_VERIFY(3)，不在四个枚举内 E_ARG(1)，随后立即生效。
    lvl_v, lvl_s = merge_config_value(opts, json_cfg, "log_level", "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT)
    level = check_str_type(lvl_v, lvl_s, "log_level")
    if level not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", f"log_level not in {sorted(LOG_LEVELS)}")
    set_log_level(level)

    # 安全边界：服务端只绑回环，客户端只连回环或私网。
    if opts.mode in ("serve", "demo") and not is_loopback_host(host):
        raise CardError(EXIT_ARG, "E_ARG", "serve/demo only bind loopback 127.x or localhost")
    if opts.mode == "client" and not is_private_or_loopback(host):
        raise CardError(EXIT_ARG, "E_ARG", "client target must be loopback or RFC1918 private")

    # tag 取首段前缀（与 LabBeaconHandle 注册 tag 对齐）；listen_addr 复现上游 host:port 拼接格式。
    tag = ws_path.split("/", 1)[1].split("/", 1)[0]
    cfg = {
        "c2_host": host, "ws_contact_port": port, "ws_path": ws_path, "tag": tag,
        "agent_paw": paw, "log_level": level, "config_path": cfg_path,
        "listen_addr": f"{host}:{port}",
    }
    emit_log("INFO", "config.loaded", 0, f"merged config {cfg['listen_addr']} path={ws_path} level={level}")
    return cfg
```

条件：见卡头前提；`load_config` 在 `main` 中于联网前调用一次，之后所有网络地址与 `tag` 都来自其返回值，运行期不再读环境变量。
检测/噪声：`config.loaded` 记录合并后的主机、端口、路径与日志级别（不含查询串和凭据）；非回环绑定请求在创建任何套接字之前退出 1。

### 5. 上游 `Contact`/`Handler` 语义复现、路径路由与 UDP `Handle` 对照

本段给出与 [contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py) 第 7–43 行逐行对应的 `Contact` 与 `Handler` 复现类：第 20 行 `split(':')` 展开、`stop_future` 在 `__init__` 创建、`logger.level = 100` 吞掉 `OSError` 日志、第 40 行列表推导前缀匹配、第 43 行 `except Exception` 只写 debug 等行为全部保留。`preview_route` 与 `split_socket_addr` 把纯字符串逻辑单独抽出来，供不开端口的 `--selftest` 直接断言。

```python
# ws_contact_lab.py 第 5/11 段：上游 Contact/Handler 语义复现、路径路由与 UDP Handle 对照
def split_socket_addr(raw: str) -> list[str]:
    """复现上游 web_socket.split(':') 的纯字符串切分。

    输入：host:port 形态字符串；输出：按冒号切分的字符串列表（长度不固定，可 != 2）。
    失败分支：raw 为 None 时自然抛 AttributeError（上游在 try 外同样如此）。
    """
    return raw.split(":")


def preview_route(path: str, handles: list) -> list:
    """纯内存复现第 40 行列表推导，返回所有 tag 前缀匹配的 handler。

    输入：请求路径 path 与 handler 列表 handles；输出：匹配的 handler 列表（保持原顺序）。
    失败分支：path 中不含 '/' 时 path.split('/', 1) 长度为 1，取 [1] 抛 IndexError，
              在真实 Handler.handle 中会被外层 except Exception 捕获。
    """
    return [h for h in handles if path.split("/", 1)[1].startswith(h.tag)]


class Contact:
    """复现上游 contact_websocket.Contact（去掉 BaseWorld 继承与 Caldera 导入依赖）。

    输入：services 服务字典（透传给 handler.run 的第 3 参）与 config 键值字典
          （须含 'app.contact.websocket'，值形如 '127.0.0.1:7012'）。
    生命周期：start() 在 websockets.serve 上下文内等待 stop_future；stop() 只置结果一次。
    """

    def __init__(self, services: dict[str, Any], config: dict[str, Any]) -> None:
        # 与上游 __init__ L10-L15 对应：名称、描述、contact_websocket logger 且级别设为 100。
        self.name = "websocket"
        self.description = "Accept data through web sockets"
        self.log = LoggerFacade("contact_websocket", level=20)
        self.log.level = 100  # 上游 L13：高于 CRITICAL，导致 L24 的 error 日志被过滤。
        self.handler = Handler(services)
        self.stop_future = asyncio.Future()  # 上游 L15：必须在有运行中事件循环时实例化才安全。
        # config 提供 get_config 所需键；listen_addr 严格取自配置，不写死。
        self.config = config

    def get_config(self, key: str) -> Any:
        """模拟 BaseWorld.get_config 读取单个键；缺键返回 None（后续 .split 会报错）。"""
        return self.config.get(key)

    async def start(self) -> None:
        """启动 websockets 服务并阻塞在 stop_future 上。

        输入：self.config 的 'app.contact.websocket' 字符串；输出：正常退出返回 None。
        失败分支：OSError（含 EADDRINUSE、PermissionError）被捕获后调用 level=100 的 log.error，
                  因此日志被吞掉、方法正常返回；TypeError/AttributeError 不被捕获向外抛。
        """
        ws_mod = ensure_websockets()
        # 上游 L18 在 try 之外读取配置；None.split 会抛 AttributeError 且不进入 OSError 分支。
        web_socket = self.get_config("app.contact.websocket")
        try:
            # 上游 L20：*web_socket.split(':') 位置展开为 host、port，logger 传入 level=100 的 logger。
            async with ws_mod.serve(self.handler.handle, *web_socket.split(":"), logger=self.log):
                # 上游 L21：仅等待 stop_future；handler 由库为每个连接单独调度。
                await self.stop_future
        except OSError as e:
            # 上游 L23-L24：试图记 ERROR，但 self.log.level == 100，LoggerFacade 会抑制输出。
            self.log.error("WebSocket error: {}".format(e))

    async def stop(self) -> None:
        """复现上游 stop：向 stop_future 置空字符串结果。

        失败分支：若 stop_future 已完成（重复 stop 或先被异常置结果），抛 asyncio.InvalidStateError。
        """
        self.stop_future.set_result("")


class Handler:
    """复现上游 contact_websocket.Handler：按 path 首段前缀在 self.handles 中匹配并串行 await。"""

    def __init__(self, services: dict[str, Any]) -> None:
        # 上游 L33-L35：保存 services，self.handles 初始为空列表（快照中没有追加代码），logger 名独立。
        self.services = services
        self.handles = []
        # LoggerFacade level=10 表示放行 DEBUG；是否写到 stderr 再由 D02 g_log_level 阈值决定。
        self.log = LoggerFacade("websocket_handler", level=10)

    async def handle(self, connection) -> None:
        """处理单个 WebSocket 连接。

        输入：connection（须具有 .request.path 属性；websockets 15 在握手成功后传入）。
        输出：无返回值；所有匹配 handler 跑完或异常被捕获后正常返回，库随后关闭连接。
        失败分支：任何 Exception（含缺 '/' 的 IndexError、run 内的 JSON/关闭异常）都被捕获，
                  只调用 self.log.debug(e)，不向外抛、不写任何错误响应帧。
        """
        try:
            # 上游 L39-L41：取 request.path（含查询串），按首斜杠后的字符串做 startswith(h.tag) 并串行 await。
            path = connection.request.path
            for handle in [h for h in self.handles if path.split("/", 1)[1].startswith(h.tag)]:
                await handle.run(connection, path, self.services)
        except Exception as e:
            # 上游 L42-L43：吞掉一切 Exception，仅 debug 记异常文本（不含路径与对端地址）。
            self.log.debug(e)


class UdpBeaconHandleShape:
    """按库内 handles/h_beacon.py L6-L14 形状构造的离线对照模型（绝不发网络包）。

    用途：证明若把 UDP 的 Handle(tag='beacon') 塞进 WS 的 handler.handles，
    run(connection, path, services) 的第一个实参 connection 没有 .pop 方法而抛 AttributeError。
    """

    def __init__(self, tag: str = "beacon") -> None:
        # 对应 h_beacon.py __init__ L6-L7：只保存 tag。
        self.tag = tag

    @staticmethod
    async def run(message, services, caller) -> dict[str, Any]:
        """复现 h_beacon.Handle.run 的前 4 行纯内存逻辑（省略外部心跳与 UDP 'roger' 发包）。

        输入：message 期望为 dict（WS 下会误传成 connection 对象）、services、caller。
        输出：当 message 是 dict 时返回改写了 executors 与 contact='udp' 的字典。
        失败分支：message 为 WS 连接对象时第一行 message.pop 抛 AttributeError；若 executors
                  不是字符串，.split 也会抛 AttributeError。本模型不执行原文件 L14 的
                  contact_svc.handle_heartbeat 与 L17-L18 的 UDP socket.sendto('roger')。
        """
        callback = message.pop("callback", None)
        # 与上游一致地按逗号拆 executors（若传 list 会在此处暴露类型假设），并硬编码 contact='udp'。
        message["executors"] = [e for e in message.get("executors", "").split(",") if e]
        message["contact"] = "udp"
        # 把 callback 写入返回副本的说明由调用方按需读取，这里仅返回修改后的 message 本体。
        _ = callback
        return message
```

条件：见卡头前提；实例化 `Contact` 须在运行中的 `asyncio` 事件循环内（`asyncio.run(...)` 的协程里），否则 `asyncio.Future()` 绑定循环行为依赖 Python 版本；本段的 `Handler.handle` 自身不调用 `ensure_websockets`，可配 `FakeConnection` 离线执行。
检测/噪声：离线实例化 `Contact` 不绑定端口；只有 `Contact.start` 被调度才打开 TCP 监听。上游语义下，未匹配路径与空 `handles` 均不产生 `websocket_handler` 日志，只有异常分支产生 `self.log.debug(e)`（本卡经 `LoggerFacade` 映射为 `upstream.debug` D02 日志，受 `--log-level` 控制）。

### 6. 实验教学 `LabBeaconHandle` 与纯内存假连接模型

本段定义两个**非上游实现、仅用于演示契约**的组件：`LabBeaconHandle`（`.tag` + `async def run(connection, path, services)`，演示 JSON 文本帧解析、`paw` 校验失败关闭 `1008`、非法 JSON 回错误帧、`results` 分支与最小 beacon 回复），以及供 `--selftest` 使用的 `FakeRequest`/`FakeConnection`（模拟 `recv`/`send`/`close` 与 `.request.path`，完全不碰套接字）。若 `LabBeaconHandle` 收到二进制帧但内容不是合法 UTF-8，以 `1007` 关闭，贴合 RFC 6455 文本帧编码要求。

```python
# ws_contact_lab.py 第 6/11 段：实验教学 LabBeaconHandle 与纯内存假连接模型
def is_connection_closed_exc(exc: BaseException) -> bool:
    """判断异常是否为 WS 关闭/断连异常（兼容 websockets 新旧属性命名与 FakeClosedError）。"""
    name = type(exc).__name__
    if name in ("ConnectionClosed", "ConnectionClosedOK", "ConnectionClosedError", "FakeClosedError"):
        return True
    # 新 asyncio API 的 ConnectionClosed 带 .rcvd；legacy 或假连接带整型 .code。
    if getattr(exc, "rcvd", None) is not None:
        return True
    return isinstance(getattr(exc, "code", None), int) and not isinstance(exc, CardError)


class FakeClosedError(Exception):
    """假连接在消息耗尽或已被关闭时抛出的异常，携带 .code 供关闭码读取。"""

    def __init__(self, code: int = 1000) -> None:
        super().__init__(f"fake connection closed code={code}")
        self.code = int(code)


class LabBeaconHandle:
    """教学替身（非上游实现）：演示 run(connection, path, services) 契约的 JSON 帧交互。

    paw 非法/缺失：close(1008) 无回帧；非法 JSON/非对象：回错误帧继续读；含 results 列表：
    回 results_ack 后返回；普通 beacon：回 paw/sleep/watchdog/instructions('[]')/contact 文本帧。
    """

    def __init__(self, tag: str) -> None:
        # .tag 是 contact_websocket.py 第 40 行列表推导唯一读取的属性。
        self.tag = tag

    async def send_json(self, connection, obj: dict[str, Any], label: str) -> None:
        """序列化 obj 并发送一条 JSON 文本帧，记 ws.msg_send 日志；连接关闭异常交调用方处理。"""
        wire = json_compact(obj)
        nbytes = len(wire.encode("utf-8"))
        await connection.send(wire)
        emit_log("INFO", "ws.msg_send", 0, f"{label} sent bytes={nbytes}", bytes_n=nbytes)

    async def run(self, connection, path, services) -> None:
        """单连接最多处理 MAX_HANDLE_MSGS 条消息后返回。

        超时或对端关闭（ConnectionClosed 等）跳出循环；非关闭类异常向外抛给 Handler.handle 兜底。
        """
        for _ in range(MAX_HANDLE_MSGS):
            try:
                # 每次读消息带超时，避免对端不发帧时实验 handler 永久占住连接协程。
                raw = await asyncio.wait_for(connection.recv(), timeout=WS_RECV_TIMEOUT_S)
            except asyncio.TimeoutError:
                emit_log("WARN", "ws.close", 2, f"handle tag={self.tag} recv timed out, returning")
                break
            except Exception as exc:
                # 对端正常/异常关闭都结束本轮读取；非连接关闭异常继续上抛以测试 Handler 兜底。
                if is_connection_closed_exc(exc):
                    break
                raise

            # 区分文本帧与二进制帧字节数；二进制非 UTF-8 按 RFC 6455 关闭码 1007 处理。
            if isinstance(raw, (bytes, bytearray)):
                nbytes = len(raw)
                try:
                    text = bytes(raw).decode("utf-8")
                except UnicodeDecodeError:
                    emit_log("WARN", "ws.close", 3, f"handle tag={self.tag} close 1007 invalid utf-8")
                    await connection.close(code=1007, reason="invalid utf-8")
                    return
            else:
                text = str(raw)
                nbytes = len(text.encode("utf-8"))
            emit_log("DEBUG", "ws.msg_recv", 0, f"handle tag={self.tag} frame bytes={nbytes}",
                     bytes_n=nbytes)

            # 严格 JSON 解析失败：回 E_JSON 说明帧并继续等待下一条消息。
            try:
                msg = loads_json_strict(text)
            except CardError:
                await self.send_json(connection, {"rc": 3, "err": "E_JSON", "data": "invalid json"}, "bad-json")
                continue
            if not isinstance(msg, dict):
                await self.send_json(connection, {"rc": 1, "err": "E_ARG", "data": "object required"}, "non-object")
                continue

            # 提取 paw 并做形状校验；失败以 1008 关闭且不发送任何应用帧（便于客户端测关闭码）。
            paw = msg.get("paw")
            if not isinstance(paw, str) or not PAW_RE.fullmatch(paw):
                emit_log("WARN", "ws.close", 4, f"handle tag={self.tag} close 1008 paw invalid")
                await connection.close(code=1008, reason="paw required")
                return

            # results 分支：教学 ACK 后返回，不回新指令（呼应 contact_svc 回传结果时不取新指令的思路）。
            results = msg.get("results")
            if results is not None:
                if not isinstance(results, list):
                    await self.send_json(connection, {"rc": 1, "err": "E_ARG", "data": "results must be list"}, "bad-results")
                    continue
                await self.send_json(connection, {
                    "paw": paw, "results_ack": len(results), "contact": "websocket-lab",
                }, "results-ack")
                return

            # 普通 beacon 分支：sleep 固定取 services 的 sleep_min（默认 30），不随机以免演示断言不稳定。
            sleep_min = services.get("sleep_min", 30) if isinstance(services, dict) else 30
            sleep_s = sleep_min if isinstance(sleep_min, int) and not isinstance(sleep_min, bool) else 30
            reply = {
                "paw": paw, "sleep": sleep_s, "watchdog": 0,
                "instructions": "[]", "contact": "websocket-lab",
            }
            await self.send_json(connection, reply, f"beacon paw={paw}")


class FakeRequest:
    """最小假 HTTP Request：只提供 .path，对应 connection.request.path 的读取位置。"""

    def __init__(self, path: str) -> None:
        self.path = path


class FakeConnection:
    """纯内存假连接：inbox 待读消息、sent 已发帧列表、close_info 记录 close(code, reason)。"""

    def __init__(self, path: str, inbox: list) -> None:
        # 构造与真实连接同名的 .request.path，并提供接收游标、发送缓存和关闭记录。
        self.request = FakeRequest(path)
        self.inbox = list(inbox)
        self.pos = 0
        self.sent: list[Any] = []
        self.close_info: tuple[int, str] | None = None

    async def recv(self) -> Any:
        """按序弹出 inbox 消息；已关闭或消息耗尽时立即抛 FakeClosedError（不阻塞等待）。"""
        if self.close_info is not None:
            raise FakeClosedError(self.close_info[0])
        if self.pos >= len(self.inbox):
            raise FakeClosedError(1000)
        # 先取出当前位置元素再推进游标，保证同一实例多次读取按序进行。
        item = self.inbox[self.pos]
        self.pos += 1
        return item

    async def send(self, data: Any) -> None:
        """把帧追加到 sent；连接已关闭时抛 FakeClosedError。"""
        if self.close_info is not None:
            raise FakeClosedError(self.close_info[0])
        self.sent.append(data)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """记录首次关闭码与原因（重复 close 不覆盖首个关闭语义）。"""
        if self.close_info is None:
            self.close_info = (int(code), str(reason))
```

条件：见卡头前提；`LabBeaconHandle.run` 不会调用 `contact_svc.handle_heartbeat`，不会执行命令或读写结果文件；`FakeConnection` 完全在内存中运行，`close()` 不触发任何真实网络关闭帧。
检测/噪声：联机运行时 `LabBeaconHandle` 才会产生真实的 WebSocket 文本帧收发（客户端帧带掩码）与 `ws.msg_send`/`ws.close` 日志；`FakeConnection` 在 `--selftest` 下只写 `stderr` 内存日志，不打开任何套接字。

### 7. 延迟导入 `websockets` 与 `--selftest` 纯内存自检

本段提供按需导入 `websockets` 的入口 `ensure_websockets`、统一抛 `CardError(3, 'E_VERIFY')` 的断言辅助 `require`（不用裸 `assert`，防止 `python -O` 把断言优化掉），以及异步自检 `run_selftest`。自检覆盖：`startswith` 大小写/查询串/无斜杠边界、多 tag 同时命中、`split(':')` 段数与字符串端口、`stop_future` 一次性与重复 `stop` 抛 `InvalidStateError`、level=100 静默、`self.handles = []` 零回帧、`LabBeaconHandle` 正常/结果/非法 JSON/1008 分支，以及 UDP `Handle` 误放进 WS 后 `.pop` 抛 `AttributeError` 被吞的全过程。

```python
# ws_contact_lab.py 第 7/11 段：延迟导入 websockets 与 --selftest 纯内存自检
def ensure_websockets():
    """按需导入第三方 websockets 包并返回模块对象。

    输入：无；输出：已导入的 websockets 模块。
    失败分支：未安装时抛 CardError(2, 'E_INTERNAL')，提示按 requirements.txt 安装 15.0。
    """
    try:
        import websockets  # 延迟导入：保证 --selftest 与 --help 只需标准库
        return websockets
    except ImportError as exc:
        raise CardError(EXIT_NET, "E_INTERNAL", "websockets not installed; run pip install websockets==15.0") from exc


def require(cond: bool, msg: str) -> None:
    """自检断言：条件不成立时抛 CardError(3, 'E_VERIFY')。

    输入：布尔条件 cond 与失败说明 msg；输出：通过时返回 None，绝不抛裸 AssertionError。
    """
    if not cond:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"self-check failed: {msg}")


async def run_selftest(cfg: dict[str, Any]) -> None:
    """执行纯内存离线自检（不调用 websockets、不打开套接字、不读写配置文件）。

    输入：load_config 合并后的 cfg；输出：全部通过返回 None 并打印 self-check ok。
    失败分支：任一断言失败抛 CardError(3, 'E_VERIFY')，由 main 记 fatal 并以 3 退出。
    """
    t0 = time.monotonic()
    emit_log("INFO", "selftest.begin", 0, "offline self-test started")
    tag = cfg["tag"]

    # 1) 路径前缀纯函数测试：固定 tag 便于断言大小写与多匹配，不受用户自定义 ws_path 影响。
    handles = [LabBeaconHandle("beacon"), LabBeaconHandle("beacon2")]
    tags_of = lambda items: [h.tag for h in items]  # 辅助提取 tag 列表以便比较
    require(tags_of(preview_route("/beacon", handles)) == ["beacon"], "/beacon should match beacon")
    require(tags_of(preview_route("/beacon/sub", handles)) == ["beacon"], "/beacon/sub prefix")
    require(tags_of(preview_route("/beaconXYZ", handles)) == ["beacon"], "/beaconXYZ startswith quirk")
    require(tags_of(preview_route("/beacon?x=1", handles)) == ["beacon"], "query string stays in path")
    # 两个 handler 的 tag 都能匹配 /beacon2/x 时，列表推导按列表顺序全部保留。
    require(tags_of(preview_route("/beacon2/x", handles)) == ["beacon", "beacon2"], "multi-match order")
    require(preview_route("/Beacon", handles) == [], "tag match must be case-sensitive")
    no_slash_err = None
    try:
        preview_route("beacon", handles)
    except IndexError as exc:
        no_slash_err = exc
    require(isinstance(no_slash_err, IndexError), "path without '/' must raise IndexError in split[1]")

    # 2) split(':') 参数展开：合法 IPv4:port 给出字符串端口；scheme 或 IPv6 产生多余位置参数 TypeError。
    parts = split_socket_addr("127.0.0.1:7012")
    def _serve_stub(handler, host, port):  # 模拟 serve(ws_handler, host, port) 三个位置形参
        return (host, port, handler)
    got = _serve_stub("h", *parts)
    require(got[0] == "127.0.0.1" and got[1] == "7012" and isinstance(got[1], str), "port stays str after split")
    type_errors = 0
    for bad_addr in ("http://127.0.0.1:7012", "::1:7012"):
        try:
            _serve_stub("h", *split_socket_addr(bad_addr))
        except TypeError:
            type_errors += 1
    require(type_errors == 2, "scheme/IPv6 colon split must cause TypeError on 3-positional serve")

    # 3) Contact 的 logger level=100 与 stop_future 一次性语义。
    contact = Contact({"sleep_min": 30}, {"app.contact.websocket": cfg["listen_addr"]})
    require(contact.log.level == 100 and not contact.log.isEnabledFor(40), "logger level must be 100")
    contact.log.error("simulated bind failure")
    require(contact.log.emitted == 0, "level=100 must suppress contact_websocket error log")
    await contact.stop()
    require(contact.stop_future.done() and await contact.stop_future == "", "stop must resolve stop_future")
    invalid_state = None
    try:
        await contact.stop()
    except asyncio.InvalidStateError as exc:
        invalid_state = exc
    require(invalid_state is not None, "second stop on done future must raise InvalidStateError")

    # 4) 快照空 handles：握手已建立的前提下（这里直接调 handle），handle 返回且无回帧、无异常日志。
    h_empty = contact.handler
    fc_empty = FakeConnection(cfg["ws_path"], [json_compact({"paw": cfg["agent_paw"]})])
    await h_empty.handle(fc_empty)
    require(fc_empty.sent == [] and h_empty.log.emitted == 0, "snapshot handles=[] must produce 0 replies")

    # 5) 外部注入 LabBeaconHandle 后：正常路径、子路径、无斜杠连接、无匹配、1008、E_JSON 与 results 分支。
    c2 = Contact({"sleep_min": 30}, {"app.contact.websocket": cfg["listen_addr"]})
    c2.handler.handles.append(LabBeaconHandle(tag))
    h2 = c2.handler
    good_paw_msg = json_compact({"paw": cfg["agent_paw"], "platform": "linux", "executors": ["sh"]})
    for p in (cfg["ws_path"], f"/{tag}/sub"):
        fc = FakeConnection(p, [good_paw_msg])
        await h2.handle(fc)
        require(len(fc.sent) == 1, f"expected one reply on {p}")
        reply = loads_json_strict(fc.sent[0])
        require(reply.get("paw") == cfg["agent_paw"] and reply.get("instructions") == "[]", "beacon reply shape")

    # 不匹配路径返回空且不增加 handler 日志计数（动态避让自定义 tag）；无 '/' 路径触发 IndexError 被吞并记 debug。
    fc_miss = FakeConnection(pick_unmatched_path(tag), [good_paw_msg])
    before_logs = h2.log.emitted
    await h2.handle(fc_miss)
    require(fc_miss.sent == [] and h2.log.emitted == before_logs, "unmatched path must be silent in Handler")
    fc_noslash = FakeConnection(f"{tag}noslash", [good_paw_msg])
    await h2.handle(fc_noslash)
    require(fc_noslash.sent == [] and h2.log.emitted == before_logs + 1, "IndexError swallowed and debug counted")

    # 缺 paw 触发 close(1008) 且无消息帧；坏 JSON 先回 E_JSON 再处理同连接的下一帧合法 beacon。
    fc_auth = FakeConnection(cfg["ws_path"], [json_compact({"platform": "linux"})])
    await h2.handle(fc_auth)
    require(fc_auth.sent == [] and fc_auth.close_info is not None and fc_auth.close_info[0] == 1008,
            "missing paw must close with 1008 without frames")
    fc_json = FakeConnection(cfg["ws_path"], ['{"paw":', good_paw_msg])
    await h2.handle(fc_json)
    require(len(fc_json.sent) == 2 and loads_json_strict(fc_json.sent[0]).get("err") == "E_JSON",
            "bad json must reply E_JSON then keep reading")
    fc_res = FakeConnection(cfg["ws_path"], [json_compact({"paw": cfg["agent_paw"], "results": [{"id": "l1"}]})])
    await h2.handle(fc_res)
    require(len(fc_res.sent) == 1 and loads_json_strict(fc_res.sent[0]).get("results_ack") == 1,
            "results branch must ack without instructions")

    # 6) UDP Handle 形状对照：直接传 dict 可拆 executors；传给 WS handle 后因连接无 .pop 抛 AttributeError 被吞。
    udp_dict = await UdpBeaconHandleShape.run({"executors": "sh,psh"}, {}, "127.0.0.1")
    require(udp_dict["executors"] == ["sh", "psh"] and udp_dict["contact"] == "udp", "udp handle dict semantics")
    c_udp = Contact({}, {"app.contact.websocket": cfg["listen_addr"]})
    c_udp.handler.handles.append(UdpBeaconHandleShape("beacon"))
    fc_u = FakeConnection("/beacon", [good_paw_msg])
    before_u = c_udp.handler.log.emitted
    await c_udp.handler.handle(fc_u)
    require(fc_u.sent == [] and c_udp.handler.log.emitted == before_u + 1,
            "udp handle inside ws must fail on .pop and be swallowed by debug")

    # 7) 严格 JSON 拒绝重复键；确认拼合后的监听地址不含 scheme 或 0.0.0.0 全网卡地址。
    dup_err = None
    try:
        loads_json_strict('{"a":1,"a":2}')
    except CardError as exc:
        dup_err = exc
    require(dup_err is not None and dup_err.short == "E_JSON", "duplicate json key must be E_JSON")
    require("://" not in cfg["listen_addr"] and not cfg["listen_addr"].startswith("0.0.0.0"), "safe listen_addr")

    elapsed = int((time.monotonic() - t0) * 1000)
    emit_log("INFO", "selftest.ok", 0, "all offline assertions passed", duration_ms=elapsed)
    print("self-check ok: route-prefix, split(':'), stop_future, empty-handles, udp-handle-mismatch, json")
```

条件：见卡头前提；无需安装 `websockets`，由 `python3 ws_contact_lab.py --selftest`（或不带模式参数直接运行）触发；进程内只创建 asyncio Future 与内存假连接。
检测/噪声：不打开监听端口、不建立出站连接；`stderr` 输出 D02 JSONL（其中 `upstream.debug` 事件为 DEBUG 级，默认 `INFO` 阈值下只计入 `LoggerFacade.emitted` 而不打印到 `stderr`），`stdout` 仅一行 `self-check ok...`。

### 8. 本地服务端生命周期、就绪探测与停止清理

本段负责在本地回环把复现版 `Contact` 跑起来并可靠收束：`start_contact_server` 对应 `contact_svc.py` 第 160–164 行的 `loop.create_task(contact.start())` 与 `self.contacts.append(contact)`，但通过主动探测端口避免上游「`create_task` 后立即记 `Registered contact`、实际端口未监听」的假象；`wait_contact_listening` 能识别 `OSError` 被吞后任务提前结束的情况；`stop_contact_server` 幂等地处理 `stop_future` 状态并等待 `async with` 退出关闭监听。

```python
# ws_contact_lab.py 第 8/11 段：本地服务端生命周期、就绪探测与停止清理
async def wait_contact_listening(task: asyncio.Task, cfg: dict[str, Any], timeout_s: float = 3.0) -> None:
    """等待本地监听端口可建立 TCP 连接，并识别 Contact.start 提前静默退出。

    输入：start 任务 task、配置 cfg 与超时秒数；输出：就绪返回 None。
    失败分支：任务带异常结束（如 split(':') 参数错误 TypeError）抛 E_ARG(1)；任务无异常提前结束
              （OSError 被上游 except 吞掉且 level=100 隐藏日志）抛 E_NET(2)；超时抛 E_TIMEOUT(2)。
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        # 每次轮询先看任务是否已结束，区分「抛异常退出」与「OSError 被吞后正常返回」两种失败。
        if task.done():
            if task.cancelled():
                raise CardError(EXIT_NET, "E_INTERNAL", "ws serve task was cancelled during startup")
            exc = task.exception()
            if exc is not None:
                raise CardError(EXIT_ARG, "E_ARG",
                                f"serve task failed early: {type(exc).__name__} (check host:port split)")
            raise CardError(EXIT_NET, "E_NET",
                            "serve task exited before listening (OSError swallowed; logger level=100 hid log)")
        # 尝试裸 TCP 连接验证端口确实在听；websockets 会拒绝非 Upgrade 连接并关闭，logger level=100 抑制其日志。
        try:
            reader, writer = await asyncio.open_connection(cfg["c2_host"], cfg["ws_contact_port"])
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
            _ = reader
            emit_log("INFO", "ws.serve_ready", 0, f"listener confirmed on {cfg['listen_addr']}")
            return
        except OSError:
            # 尚未监听时短暂睡眠后重试，单次连接失败不立即判死。
            await asyncio.sleep(0.05)
    raise CardError(EXIT_NET, "E_TIMEOUT", "timed out waiting for local ws listener")


async def start_contact_server(cfg: dict[str, Any], empty_handles: bool = False) -> tuple[Contact, asyncio.Task]:
    """在本机回环创建并启动复现版 Contact，等待端口就绪后返回 (contact, task)。

    输入：cfg 合并配置、empty_handles 为 True 时不注入 LabBeaconHandle（保持快照空列表）。
    输出：(Contact 实例, start 对应的 asyncio.Task)。
    失败分支：就绪探测失败时先取消 start 任务并清理已绑定资源，再原样抛出 CardError。
    """
    services = {"sleep_min": 30}
    contact = Contact(services, {"app.contact.websocket": cfg["listen_addr"]})
    # 模拟外部插件通过公开属性 handler.handles 注册 handler；snapshot 原生就是 []。
    if not empty_handles:
        contact.handler.handles.append(LabBeaconHandle(cfg["tag"]))
    # 对应 contact_svc.py L163：loop.create_task(contact.start())，调用方不直接 await start()。
    task = asyncio.create_task(contact.start(), name="ws-contact-start")
    try:
        await wait_contact_listening(task, cfg)
    except BaseException:
        # 启动失败兜底：取消尚未结束的 start 任务并吞掉取消传播，保证端口不残留后重抛原错误。
        if not task.done():
            task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=3.0)
        except (asyncio.CancelledError, Exception):
            pass
        raise
    return contact, task


async def stop_contact_server(contact: Contact, task: asyncio.Task) -> None:
    """停止服务端并等待 start 协程退出 async with（从而关闭监听套接字与连接）。

    输入：start_contact_server 返回的 contact 与 task；输出：无返回值。
    失败分支：stop() 遇已完成 future 的 InvalidStateError 忽略；等待超时则取消任务并做最后回收；
              若 task 因未预期异常结束，写 WARN 日志而不覆盖主流程错误。
    """
    # 只在 future 未完成时置结果，规避上游重复 stop 抛 InvalidStateError 的问题。
    if not contact.stop_future.done():
        try:
            await contact.stop()
        except asyncio.InvalidStateError:
            pass

    # 优先让 async with websockets.serve 自然退出；shield 防止外层等待超时时连带取消原任务。
    if not task.done():
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=10.0)
        except asyncio.TimeoutError:
            task.cancel()
        except (asyncio.CancelledError, Exception):
            pass
    # 给取消后的任务一个短暂收尾窗口并消化 CancelledError；退出原因统一在下方检查。
    if not task.done():
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=3.0)
        except (asyncio.CancelledError, Exception):
            pass
    if task.done() and not task.cancelled() and task.exception() is not None:
        emit_log("WARN", "ws.serve_stop", 2, f"serve task ended with {type(task.exception()).__name__}")
    emit_log("INFO", "ws.serve_stop", 0, "contact server stopped and listener closed")
```

条件：见卡头前提；仅由 `--demo` 与 `--serve` 调用，监听地址在 `load_config` 已强制为回环；`wait_contact_listening` 发出的裸 TCP 就绪探测会立即断开，不是合法 WebSocket 握手。
检测/噪声：启动时 `serve` 绑定回环 TCP 端口（Linux/Windows 套接字监听事件；上游因 `logger=self.log` 级别 100 通常不写 `websockets` 启动日志）；就绪探测产生一次极短、0 应用字节的入站 TCP 连接（在 `conn.log` 或 netstat TIME_WAIT 中可见）；停止时监听套接字关闭。

### 9. 本地 `websockets` 客户端：URI 构造、JSON 收发与关闭码/HTTP 状态映射

本段实现客户端核心：`build_ws_uri` 把 `<C2_HOST>`、`<WS_CONTACT_PORT>` 与路径拼成 `ws://` URI（不含查询串，测试路径单独传入）；`ws_close_code` 兼容 websockets 新 API 的 `exc.rcvd.code` 与 legacy 的 `exc.code`；`map_ws_exception` 把 HTTP 401/403、关闭码 1008/1009/1002/1007/1003 与网络/超时异常映射到 D02 退出码与短码；`client_session` 每次新建一条 `ws://` 连接、发送一条 JSON（或原始字符串）并验证回复或「无回复关闭」。

```python
# ws_contact_lab.py 第 9/11 段：本地 websockets 客户端：URI 构造、JSON 收发与关闭码映射
def format_host_for_uri(host: str) -> str:
    """把主机名格式化为 URI 主机部分：IPv6 字面量补方括号，IPv4/域名原样返回。"""
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def build_ws_uri(cfg: dict[str, Any], path: str | None = None) -> str:
    """按合并配置生成明文 ws:// URI（默认取 cfg['ws_path']，纯拼接不抛异常，格式由 load_config 保证）。"""
    p = cfg["ws_path"] if path is None else path
    return f"ws://{format_host_for_uri(cfg['c2_host'])}:{cfg['ws_contact_port']}{p}"


def ws_close_code(exc: BaseException) -> int | None:
    """从 WebSocket 关闭异常提取关闭码；非关闭异常返回 None。"""
    rcvd = getattr(exc, "rcvd", None)
    if rcvd is not None and isinstance(getattr(rcvd, "code", None), int):
        return int(rcvd.code)
    code = getattr(exc, "code", None)
    if isinstance(code, int) and not isinstance(code, bool) and not isinstance(exc, CardError):
        return code
    return None


def map_ws_exception(exc: BaseException, label: str) -> CardError:
    """把网络/握手 HTTP 状态/WS 关闭异常映射为 CardError（返回不抛出，由调用方 raise）。

    401->E_AUTH(4)、403->E_PERM(4)；1008->E_AUTH(4)、1009/1002->E_FRAME(3)、1007->E_VERIFY(3)、
    1003->E_TYPE(3)；超时 E_TIMEOUT(2)；其余断连、关闭码与非 101 状态统一 E_NET(2)。
    """
    if isinstance(exc, asyncio.TimeoutError):
        return CardError(EXIT_NET, "E_TIMEOUT", f"{label}: websocket operation timed out")
    code = ws_close_code(exc)
    if code is not None:
        if code == 1008:
            return CardError(EXIT_PERM, "E_AUTH", f"{label}: closed with policy violation 1008")
        if code == 1009:
            return CardError(EXIT_VERIFY, "E_FRAME", f"{label}: closed with message too big 1009")
        if code == 1002:
            return CardError(EXIT_VERIFY, "E_FRAME", f"{label}: closed with protocol error 1002")
        if code == 1007:
            return CardError(EXIT_VERIFY, "E_VERIFY", f"{label}: closed with invalid utf-8 1007")
        if code == 1003:
            return CardError(EXIT_VERIFY, "E_TYPE", f"{label}: closed with unsupported data 1003")
        # 1000/1001/1011/None 等发生在本不该关闭的时候：统一按通道中断归退出码 2。
        return CardError(EXIT_NET, "E_NET", f"{label}: connection closed before expected flow (code={code})")
    # 握手阶段 HTTP 非 101：websockets 15 InvalidStatus 带 .response.status_code；兼容旧版 .status_code。
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None) or getattr(exc, "status_code", None)
    if isinstance(status, int):
        if status == 401:
            return CardError(EXIT_PERM, "E_AUTH", f"{label}: handshake rejected HTTP 401")
        if status == 403:
            return CardError(EXIT_PERM, "E_PERM", f"{label}: handshake rejected HTTP 403")
        return CardError(EXIT_NET, "E_NET", f"{label}: handshake rejected HTTP {status}")
    if isinstance(exc, OSError):
        # ConnectionRefusedError / ConnectionResetError / DNS socket.gaierror 都属于 OSError 分支。
        return CardError(EXIT_NET, "E_NET", f"{label}: network error {type(exc).__name__}")
    return CardError(EXIT_NET, "E_NET", f"{label}: websocket handshake/transport error {type(exc).__name__}")


async def ws_send_text(ws, text: str, label: str, peer: str) -> int:
    """发送一条文本帧、记 ws.send 并返回 UTF-8 字节数；超 1 MiB 发送前抛 E_FRAME(3)。"""
    data = text.encode("utf-8")
    if len(data) > MAX_FRAME_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", f"{label}: message exceeds {MAX_FRAME_BYTES} bytes")
    await ws.send(text)
    emit_log("INFO", "ws.send", 0, f"{label}: sent text frame", remote_addr=peer, bytes_n=len(data))
    return len(data)


async def ws_recv_obj(ws, label: str, peer: str, t0: float) -> tuple[dict[str, Any], int]:
    """接收一条消息并解析为 JSON 对象，返回 (dict, 字节数) 并记 ws.recv。

    超时 E_TIMEOUT(2)，非 UTF-8 E_VERIFY(3)，非法 JSON E_JSON(3)，顶层非对象 E_TYPE(3)；关闭异常外抛。
    """
    raw = await asyncio.wait_for(ws.recv(), timeout=WS_RECV_TIMEOUT_S)
    if isinstance(raw, bytes):
        nbytes = len(raw)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{label}: binary frame not utf-8") from exc
    else:
        text = str(raw)
        nbytes = len(text.encode("utf-8"))
    obj = loads_json_strict(text)
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_TYPE", f"{label}: expected JSON object frame")
    elapsed = int((time.monotonic() - t0) * 1000)
    emit_log("INFO", "ws.recv", 0, f"{label}: received json object", remote_addr=peer,
             bytes_n=nbytes, duration_ms=elapsed)
    return obj, nbytes


async def client_session(cfg: dict[str, Any], path: str, label: str,
                         payload: dict[str, Any] | None = None,
                         raw_text: str | None = None,
                         expect_reply: bool = True) -> dict[str, Any]:
    """最小客户端：新建连接握手 -> 发一条 JSON/文本 -> 收回复（或验证无帧关闭）。

    返回 {'label','reply','bytes','closed_code','duration_ms'}；网络/握手错误经 map_ws_exception 抛出。
    expect_reply=False 时收到消息帧抛 E_VERIFY(3)、超时未见关闭抛 E_TIMEOUT(2)，绝不把编程错误当关闭。
    """
    ws_mod = ensure_websockets()
    uri = build_ws_uri(cfg, path)
    peer = f"{cfg['c2_host']}:{cfg['ws_contact_port']}"
    t0 = time.monotonic()
    try:
        # 客户端 ping_interval=None 关闭自动保活帧，让演示只观察业务文本帧；服务端默认 ping 参数不受影响。
        async with ws_mod.connect(uri, open_timeout=5.0, close_timeout=3.0, ping_interval=None) as ws:
            emit_log("INFO", "ws.handshake", 0, f"{label}: handshake 101 established",
                     remote_addr=peer, bytes_n=0)
            sent = 0
            if raw_text is not None:
                sent = await ws_send_text(ws, raw_text, label, peer)
            elif payload is not None:
                sent = await ws_send_text(ws, json_compact(payload), label, peer)

            if expect_reply:
                obj, nbytes = await ws_recv_obj(ws, label, peer, t0)
                return {"label": label, "reply": obj, "bytes": sent + nbytes,
                        "closed_code": None, "duration_ms": int((time.monotonic() - t0) * 1000)}

            # expect_reply=False：用于快照空 handles、不匹配路径或预期 close(1008) 的探针。
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                raise CardError(EXIT_VERIFY, "E_VERIFY",
                                f"{label}: expected close without frames, got frame len={len(raw)}")
            except CardError:
                raise
            except asyncio.TimeoutError as exc:
                raise CardError(EXIT_NET, "E_TIMEOUT", f"{label}: timed out waiting for close") from exc
            except Exception as close_exc:
                # 仅放行 WS 关闭或底层 TCP 断连（如未读载荷被 RST 导致的无 Close 帧断开），其余异常重抛。
                if not is_connection_closed_exc(close_exc) and not isinstance(close_exc, OSError):
                    raise
                code = ws_close_code(close_exc)
                elapsed = int((time.monotonic() - t0) * 1000)
                emit_log("INFO", "ws.closed", 0, f"{label}: closed by peer code={code} without reply frame",
                         remote_addr=peer, bytes_n=0, duration_ms=elapsed)
                return {"label": label, "reply": None, "bytes": 0,
                        "closed_code": code, "duration_ms": elapsed}
    except CardError:
        raise
    except Exception as exc:
        raise map_ws_exception(exc, label) from exc
```

条件：见卡头前提；调用前 `ensure_websockets()` 成功（环境已安装 `websockets==15.0`），目标地址已在 `load_config` 限制为回环/私网；`ws` 为 URI 请求路径（含 `<tag>` 或测试前缀，不带敏感查询串）。
检测/噪声：每次 `client_session` 都产生一次独立 TCP 连接与一次完整 HTTP/1.1 `GET` Upgrade 握手（回 `101` 后升级），随后是客户端带掩码的帧与服务器不带掩码的帧；连接短促、单连接通常只发一条消息是**本卡客户端示例**的特征，不能推广为上游 agent 行为（上游 agent 行为取决于未入库的 handle/Sandcat 实现）。

### 10. 探针序列与 `--demo`/`--client` 场景编排

本段把服务端与客户端串成可直接运行的实验流程：`run_live_probes` 依次执行 6 个基础探针（或 2 个空 `handles` 探针）并把每条结果以一行摘要写到 `stdout`；`run_demo` 用 `try/finally` 保证无论探针成功还是失败都执行 `stop_contact_server`；`run_client` 只作为客户端连已有目标。`pick_unmatched_path` 被第 7 段自检与本段探针共同复用，动态避让自定义 `tag`。

```python
# ws_contact_lab.py 第 10/11 段：探针序列构造与 --demo/--client 场景编排
def beacon_profile(cfg: dict[str, Any]) -> dict[str, Any]:
    """构造测试用 beacon JSON dict（取 cfg 的 agent_paw，字段均为虚构测试值，无凭据与真实命令）。"""
    return {
        "paw": cfg["agent_paw"], "platform": "linux", "arch": "x64",
        "executors": ["sh"], "host": "lab-target", "contact": "websocket",
    }


def pick_unmatched_path(tag: str) -> str:
    """从候选路径中选出确定不以 tag 开头的路径，避免固定名字恰好撞上用户自定义 tag。"""
    for candidate in ("/z-none", "/a-none", "/m-none", "/_extra_unmatched"):
        if not candidate.split("/", 1)[1].startswith(tag):
            return candidate
    # 候选首字母 z/a/m/_ 互不相同，任意非空 tag 最多命中其中一个前缀，此行实际不可达。
    return "/_extra_unmatched"


def check_beacon_reply(obj: dict[str, Any], cfg: dict[str, Any], label: str) -> None:
    """核对 LabBeaconHandle 回复的字段名、类型与 paw 一致性，不符抛 E_VERIFY(3)。"""
    paw_ok = obj.get("paw") == cfg["agent_paw"]
    sleep_val = obj.get("sleep")
    sleep_ok = isinstance(sleep_val, int) and not isinstance(sleep_val, bool) and sleep_val >= 0
    wd_val = obj.get("watchdog")
    wd_ok = isinstance(wd_val, int) and not isinstance(wd_val, bool) and wd_val >= 0
    instr = obj.get("instructions")
    if not (paw_ok and sleep_ok and wd_ok and isinstance(instr, str)):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{label}: reply missing paw/sleep/watchdog/instructions")
    # instructions 是字符串形式的 JSON 数组，再解一层验证确为数组（仿 HTTP 响应双层 JSON 形态）。
    parsed_instr = loads_json_strict(instr)
    if not isinstance(parsed_instr, list):
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{label}: instructions inner json not a list")


async def run_live_probes(cfg: dict[str, Any], expect_empty: bool = False) -> list[dict[str, Any]]:
    """执行客户端探针序列并核对预期结果，返回摘要列表；偏离预期抛 CardError（退出码 2/3/4）。"""
    results: list[dict[str, Any]] = []
    # closed_code=None 表示对端未读载荷即关闭导致无 Close 帧的 TCP 断开（同样满足 0 回复帧前提）。
    ok_close_codes = (1000, 1001, None)
    if expect_empty:
        # 快照行为断言：业务路径与无关路径都在握手完成后关闭且不携带应用帧。
        for label, path in (("snapshot-base", cfg["ws_path"]), ("snapshot-other", pick_unmatched_path(cfg["tag"]))):
            r = await client_session(cfg, path, label, payload=beacon_profile(cfg), expect_reply=False)
            if r["closed_code"] not in ok_close_codes or r["reply"] is not None:
                raise CardError(EXIT_VERIFY, "E_VERIFY",
                                f"{label}: expected close without frames, got {r['closed_code']}")
            results.append(r)
    else:
        # 1) 基础路径与 /tag/... 子路径均应命中 tag 前缀并拿到教学 beacon 回复。
        nested = cfg["ws_path"].rstrip("/") + "/sub1"
        for label, path in (("base", cfg["ws_path"]), ("nested-prefix", nested)):
            r = await client_session(cfg, path, label, payload=beacon_profile(cfg), expect_reply=True)
            check_beacon_reply(r["reply"], cfg, label)
            results.append(r)

        # 2) startswith 边界误命中：路径去掉首斜杠后是 tag+'XYZ' 而非 tag+'/...'，同样被上游条件接受。
        lookalike = cfg["ws_path"].rstrip("/") + "XYZ"
        r_like = await client_session(cfg, lookalike, "prefix-lookalike", payload=beacon_profile(cfg))
        check_beacon_reply(r_like["reply"], cfg, "prefix-lookalike")
        results.append(r_like)

        # 3) 不匹配路径：服务端仍回 101，然后 Handler 空循环返回、无应用帧关闭。
        other_path = pick_unmatched_path(cfg["tag"])
        r_miss = await client_session(cfg, other_path, "unmatched-path",
                                      payload=beacon_profile(cfg), expect_reply=False)
        if r_miss["closed_code"] not in ok_close_codes:
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"unmatched-path: expected close 1000/1001, got {r_miss['closed_code']}")
        results.append(r_miss)

        # 4) 非法 JSON：教学 handler 回 E_JSON 文本帧而不关闭连接；客户端核对 err 字段。
        r_json = await client_session(cfg, cfg["ws_path"], "invalid-json",
                                      raw_text='{"paw":', expect_reply=True)
        if r_json["reply"].get("err") != "E_JSON":
            raise CardError(EXIT_VERIFY, "E_VERIFY", "invalid-json probe expected E_JSON error object")
        results.append(r_json)

        # 5) 缺 paw 负向测试：教学 handler 关闭 1008 且不发帧；这里已核对 1008，属于通过项而非进程失败。
        r_auth = await client_session(cfg, cfg["ws_path"], "missing-paw-close",
                                      payload={"platform": "linux"}, expect_reply=False)
        if r_auth["closed_code"] != 1008:
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"missing-paw-close: expected close 1008, got {r_auth['closed_code']}")
        results.append(r_auth)

    # 每个探针向 stdout 打一行摘要，便于 shell 脚本无需解析 JSON 即可确认各分支结果。
    for r in results:
        print(f"probe {r['label']}: ok (closed_code={r['closed_code']}, bytes={r['bytes']})")
    return results


async def run_demo(cfg: dict[str, Any], opts: Options) -> None:
    """启动本地复现服务端并跑探针，finally 中保证停止监听；全通过打印 demo ok 并记 demo.ok。"""
    t0 = time.monotonic()
    contact, task = await start_contact_server(cfg, empty_handles=opts.empty_handles)
    try:
        await run_live_probes(cfg, expect_empty=opts.empty_handles)
    finally:
        await stop_contact_server(contact, task)
    emit_log("INFO", "demo.ok", 0, "demo probes passed and local listener closed",
             duration_ms=int((time.monotonic() - t0) * 1000))
    print("demo ok")


async def run_client(cfg: dict[str, Any], opts: Options) -> None:
    """客户端独立模式：连接 cfg 指定地址运行探针序列（不在本地起监听），通过后打印 client ok。"""
    await run_live_probes(cfg, expect_empty=opts.expect_empty)
    print("client ok")
```

条件：见卡头前提；`--demo` 要求 `c2_host` 为回环且已安装 `websockets==15.0`；`--client` 要求目标为回环或 RFC 1918 私网且目标服务正在运行；`--client` 只有加 `--expect-empty-handles` 才按空列表断言，否则默认探针序列需要目标注入了本卡 `LabBeaconHandle`（或对回复格式一致的实验服务）。
检测/噪声：每个探针各新建一条短 TCP 连接与一次完整 Upgrade 握手（6 个探针约 6 次握手），产生短时 101 + 少量文本帧或立即关闭的流量序列；`--demo` 结束后关闭本地监听并输出 `demo.ok`。

### 11. `--serve` 常驻循环、`main` 入口与退出码收敛

本段提供 `--serve` 常驻循环与程序入口：`run_serve` 轮询 `stop_future` 与任务存活状态而不直接用 `asyncio.wait_for(stop_future)` 包裹 future（避免超时把 `stop_future` 本身 cancel 掉、导致随后 `stop()` 抛 `InvalidStateError`）；`main` 分层捕获 `CardError`、`KeyboardInterrupt` 与未知异常，统一写 `fatal`/`shutdown.signal` JSONL 并返回 D02 退出码（0–4）。

```python
# ws_contact_lab.py 第 11/11 段：--serve 常驻循环、main 入口与退出码映射
async def run_serve(cfg: dict[str, Any], opts: Options) -> None:
    """仅启动本地服务端并按 serve_seconds 自动停止（0 表示直到 Ctrl+C 或任务自行结束）。"""
    contact, task = await start_contact_server(cfg, empty_handles=opts.empty_handles)
    uri = build_ws_uri(cfg)
    print(f"serving {uri} handlers={len(contact.handler.handles)} empty_handles={int(opts.empty_handles)}")
    deadline = (time.monotonic() + opts.serve_seconds) if opts.serve_seconds > 0 else None
    try:
        # 同时检查 task.done()：若后台 serve 协程意外退出，不在死循环中空转到超时。
        while not contact.stop_future.done() and not task.done():
            if deadline is not None and time.monotonic() >= deadline:
                break
            await asyncio.sleep(0.2)
    finally:
        await stop_contact_server(contact, task)


def main(argv: list[str]) -> int:
    """程序入口：解析参数、加载配置、按模式运行 asyncio 主协程并返回 0-4 退出码。

    CardError 透传 code 与短码；KeyboardInterrupt 在完成 finally 清理后返回 0；
    未知异常只记异常类型名（不打印可能含敏感值的字符串）并返回 2（E_INTERNAL）。
    """
    mode = "unknown"
    try:
        opts = parse_args(argv)
        mode = opts.mode
        # --help 在读取配置文件与初始化网络之前返回，便于离线查看用法。
        if opts.help:
            print(usage_text())
            return EXIT_OK
        cfg = load_config(opts)
        # selftest 与 demo/serve/client 分开调度；asyncio.run 内部会在退出时回收未完成任务。
        if opts.mode == "selftest":
            asyncio.run(run_selftest(cfg))
        elif opts.mode == "demo":
            asyncio.run(run_demo(cfg, opts))
        elif opts.mode == "client":
            asyncio.run(run_client(cfg, opts))
        else:
            asyncio.run(run_serve(cfg, opts))
        return EXIT_OK
    except CardError as exc:
        # 受控错误：把 code 写进日志 rc 并作为进程退出码，短码与原因写入 err 字段。
        emit_log("ERROR", "fatal", exc.code, f"mode={mode} aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except KeyboardInterrupt:
        # 用户 Ctrl+C：asyncio.run 已取消主协程触发各 finally 清理；这里返回 0 并记关闭事件。
        emit_log("WARN", "shutdown.signal", 0, "interrupted by user (Ctrl+C); cleanup completed")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常兜底归退出码 2（E_INTERNAL）；err 只含异常类名，防敏感字符串外泄。
        emit_log("ERROR", "fatal", EXIT_NET, "unexpected internal error", err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    # 标准脚本入口：把 main 返回值交给操作系统退出码。
    sys.exit(main(sys.argv[1:]))
```

条件：见卡头前提；`--serve` 需要已安装 `websockets==15.0` 且 `c2_host` 为回环；`--selftest` 不需要第三方包。Windows 下 `Ctrl+C` 若被快速按两次，第二次可能强制中断解释器，跳过部分优雅关闭，但进程退出时内核仍会回收其监听套接字。
检测/噪声：`--serve` 在指定秒数内维持回环监听并在到期或 Ctrl+C 时关闭端口；服务端关闭监听不会向任何 agent 下发退出指令。本段其余部分仅做进程内控制流与 `stderr`/`stdout` 输出。

## 预期行为与失败分支

### 正常路径的预期网络形态

分三种情况，务必区分，不要把本卡教学 handler 的回复当成上游自带行为：

1. **快照 `self.handles = []`（上游固定提交原样行为，对应 `--serve --empty-handles` 或 `--demo --empty-handles`）**
   - TCP 三次握手到 `<C2_HOST>:<WS_CONTACT_PORT>` 成功。
   - 客户端发送合规 WebSocket 握手（`GET <WS_PATH> HTTP/1.1` 等），服务端返回 `101 Switching Protocols`，带 `Sec-WebSocket-Accept`；**无论路径是 `/beacon` 还是 `/zzz`，都是 `101`**。
   - 升级后 `Handler.handle` 进入空列表循环并立即正常返回；`websockets` 关闭连接（正常关闭帧，关闭码通常为 `1000`）。客户端若在服务端 Close 帧到达前已发 JSON，服务端可能在读到消息前就已关闭连接，因此客户端应预期**0 条回复帧、通常以关闭码 1000（偶见 1001）结束**，而不是收到 JSON；若内核因未读载荷发出 TCP RST，也可能出现无 Close 帧断开（本卡记 `closed_code=None`，对应 websockets 内部 `1006`），探针对此已一并兼容。
   - `--selftest` 与 `--demo --empty-handles` 断言这个行为并退出 0；`--client --expect-empty-handles` 用于对真实上游 `contact_websocket.py` 服务做同样断言。
2. **本卡教学替身 `LabBeaconHandle`（对应 `--demo` 默认或 `--serve` 默认）**
   - 路径匹配 `tag` 前缀（默认 `tag` 为 `/beacon` 的首段 `'beacon'`）时，`LabBeaconHandle.run` 读文本帧 JSON：带合法 `paw` 且不带 `results` 的帧收到回复文本帧（opcode `0x1`，载荷为 JSON 文本，`paw` 回显、`sleep` 30、`watchdog` 0、`instructions` 为字符串 `"[]"`、`contact` 为 `"websocket-lab"`）。
   - `--demo` 中的 6 个探针预期依次全部通过：基础路径、`/beacon/sub1` 子路径、`/beaconXYZ` 前缀误命中 3 个收到回复；`/z-none`（或避让后的备选）不匹配路径在 101 后以 `1000` 关闭且无回复；坏 JSON 收到含 `"err":"E_JSON"` 的回复帧；缺 `paw` 收到 `1008` 关闭帧。全部满足时 `--demo` 输出末行 `demo ok` 并以 0 退出，`stderr` 最后一组事件为 `ws.serve_stop` 和 `demo.ok`。
3. **上游完整 `app/contacts/handles/` 的 WS handler（库内未归档，写卡时未核对）**
   - 若完整上游确有 WS beacon `Handle(tag=...)`，其 `.tag` 值、`connection` 读写循环、单条/批量帧格式、是否 `json.dumps`/`base64`、是否调用 `contact_svc.handle_heartbeat` 以及注册进 `self.handles` 的代码位置，**都必须按完整上游源码核对后补入**。在它补入之前，不能用本卡 `LabBeaconHandle` 的字段格式推断真实 Sandcat WS 扩展行为；若真实 handler 是长驻循环收帧，注意上游 `for handle in [...]: await handle.run(...)` 会被第一个 handler 长期占用，直到它返回才轮到后续匹配 handler。

### 失败与异常分支汇总表

| 场景 | 网络 / 线上可观测结果 | 上游原生日志与行为（静态推导） | 本卡程序退出码 / 短码 / 事件 |
| --- | --- | --- | --- |
| `--selftest` 正常执行 | 无网络包、无监听端口 | 不涉及上游进程 | 0 / `E_OK`；`selftest.begin`、`selftest.ok` |
| `--help` | 无网络包 | 不涉及 | 0 / `E_OK`（stdout 打印帮助，不记 `config.loaded`） |
| 路径不匹配或 `self.handles` 为空 | 握手 `101` 成功，随后无应用帧收到 Close（通常 `1000`） | `Handler` 无日志（循环空转正常返回） | `--demo --empty-handles` / `--client --expect-empty-handles` 断言通过退出 0；未加预期参数的客户端探针收到关闭归 2（`E_NET`） |
| 特制请求目标不含 `/`（如裸 `foo` 的 request-target） | 若已通过 WS 握手则 `101`，随后立即 Close（`1000`） | `path.split('/', 1)[1]` 抛 `IndexError`，第 43 行 `self.log.debug(e)` 输出含 `list index out of range` 的 DEBUG 文本（需日志级别开 DEBUG），`websocket_handler` logger 名 | `Handler.handle` 吞掉不退出进程；离线自检断言 `log.emitted` 加 1；线上客户端探针在 `expect_reply=False` 下记录 `ws.closed` 并通过 |
| `h_beacon.Handle` 误注入 WS `handles` | `101` 后收到 `1000` 关闭、0 回复帧 | `FakeConnection`/`ServerConnection` 无 `.pop` -> `AttributeError` 被第 42 行吞掉，仅 DEBUG `websocket_handler` | 自检断言 `sent == []` 且 `emitted + 1`，自检退出 0 |
| `app.contact.websocket` 端口已被占用或 <1024 无权限（`EADDRINUSE`/`EACCES`） | 目标端口无新监听（若被其他进程占用，连到的是别的服务）；`websockets` 日志被 level=100 抑制 | `except OSError` 捕获，`self.log.error("WebSocket error: ...")` 被 `level=100` 丢弃；`create_task` 启动时 `contact_svc` 仍可能已记 `Registered contact: websocket`；`contact` 留在 `self.contacts` | 本卡 `start_contact_server` 检测任务提前正常退出，取消清理后退出 2 / `E_NET`（无法靠上游日志区分端口占用与权限拒绝，需查 `ss`/`netstat`） |
| `app.contact.websocket` 写成 `http://host:port`、`::1:7012` 等多冒号串 | 端口未监听 | `split(':')` 产生 ≥3 段，`serve` 位置参数过多抛 `TypeError`；不被 `except OSError` 捕获；`create_task` 不 await 时 asyncio 报 `Task exception was never retrieved` | `wait_contact_listening` 捕获任务异常，退出 1 / `E_ARG`（本卡按参数配置错误归类） |
| `app.contact.websocket` 只有 1 段（无冒号，如 `'7012'` 或 `'127.0.0.1'`） | 端口可能未按预期监听或抛网络错误 | `websockets.serve(handler, '7012')` 形参 `port=None` 时底层行为依 `asyncio.create_server` 而定（可能把字符串当 host 解析失败或绑临时端口），属配置错误 | 本卡 `load_config` 要求 `c2_host` 不含端口且 `ws_contact_port` 为整数，`split(':')` 输入恒为规范 `host:port`；错误字符串在 `--selftest` 中单独说明 |
| 重复调用 `stop()` | 第一次触发服务端关闭；第二次不新增网络变化但抛错 | 第二次 `set_result` 抛 `asyncio.InvalidStateError`；若由 `deregister_contacts` 调用，外层 `try` 捕获并中断**后续所有** contact 的停止循环（`contact_svc.py` L42–48） | 本卡 `stop_contact_server` 先检查 `done()` 并捕 `InvalidStateError`，幂等清理；自检断言原生 `stop()` 二次抛错 |
| `stop()` 先于 `start()` 运行（启动竞态） | 端口短暂绑定后立即关闭 | `stop_future` 已是 done 状态，`await` 立即返回，退出 `async with`；`stop_future` 不复位，同一实例后续 `start()` 也是秒退 | 本卡启动器在任务提前退出时报 `E_NET` 或按正常停止处理 |
| 握手头不合规（缺 `Upgrade`、非 `Sec-WebSocket-Version: 13`、重复/畸形 Key） | 不进入 `Handler.handle`；服务端回 HTTP `400`（或库默认拒绝状态码），TCP 随后关闭 | `websockets` 内部握手校验拒绝；日志是否可见受 `logger=self.log` level 100 抑制 | 客户端 `client_session` 非 101 抛错，`map_ws_exception` 非 401/403 归退出 2 / `E_NET`（`err` 中带 HTTP 状态码） |
| 客户端→服务端帧未掩码、控制帧分片或 >125 字节、保留 opcode/RSV 位非法 | 协议错误关闭码 `1002`（或读循环报错后关闭） | `Handler` 内若阻塞 `recv` 会收到 `ConnectionClosedError`；若未写 `recv`（快照空 handles 立即返回）根本读不到这些违规帧 | `map_ws_exception` 收到 `1002` 映射退出 3 / `E_FRAME`（若服务端根本没读直接关闭，则表现为 `1000`/`1001`） |
| 单条 WS 消息超过 `websockets` 默认 `max_size=2**20`（1 MiB） | 对端收到 Close 码 `1009`（或连接中断） | `Handler.handle` 本身不读消息，只有 handler 内 `recv()` 才触发；若异常在 `run` 内未被自身捕获，由 `Handler` 第 42 行吞掉 | 本卡客户端发送前自检 >1 MiB 直接退出 3 / `E_FRAME`；收到对端 `1009` 也映射为 3 / `E_FRAME` |
| 客户端 `ping_interval=None` 但服务端默认 20 秒 Ping/Pong | 空闲连接约每 20 秒可见协议级 Ping/Pong 帧；若 `ping_timeout` 超时未回 Pong，服务端关闭连接 | `websockets` 协议层自动回 Pong/发 Ping，不经过 `Handler.handle` | 本卡探针都在 1 秒内完成，默认不触发 20 秒保活；抓包长时间观察可见 Ping/Pong |
| 配置文件非法（缺显式文件、超 1 MiB、BOM、非 UTF-8、重复键、非对象） | 未联网即退出 | 不涉及上游 | 显式缺失退出 1 / `E_ARG`；权限拒绝退出 4 / `E_PERM`；其余 JSON 层非法退出 3 / `E_JSON` |
| JSON 字段类型不符 / 数值或枚举越界 / 非回环监听 / 公网 client 目标 | 未联网即退出 | 不涉及上游 | 类型不符 3 / `E_VERIFY`；越界、枚举或安全边界违规退出 1 / `E_ARG` |
| `--client` 缺 `paw` 或目标策略拒绝返回 `401`/`403`/`1008` | 握手被拒（`401`/`403`）或升级后 `1008` 关闭 | 取决于外部 handle / 反代配置 | `401` -> 4 / `E_AUTH`；`403` -> 4 / `E_PERM`；`1008` -> 4 / `E_AUTH`（`--demo` 内预期的 1008 探针已在 `run_live_probes` 核对为通过） |
| 目标不可达、端口未监听、TLS/代理握手失败 | 连接被拒/超时或握手非 101 | 不涉及上游 | 连接失败退出 2 / `E_NET`；超时退出 2 / `E_TIMEOUT`；非预期关闭/其他握手失败退出 2 / `E_NET` |
| 未安装 `websockets` 包却运行 `--demo`/`--serve`/`--client` | 未发起连接即退出 | 不涉及上游 | 退出 2 / `E_INTERNAL`（`err` 提示安装 `websockets==15.0`） |
| 未预期内部异常 | 服务端 `finally` 关闭本地监听 | 不涉及上游 | 退出 2 / `E_INTERNAL`（`fatal` 日志 `err` 仅含异常类名） |

补充说明：

- **停止服务端 ≠ 终止 agent**：上游 `stop()` 只关闭 WS 监听与连接（见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 62 行）；如果某个 agent 配置了 watchdog 或重连循环，它仍会继续尝试重连到该端口（表现为连接被拒或 SYN 重传），或在其他可用接触点上继续心跳。本卡不启动真实 agent，不产生残余外连。
- **多次 `start` / `stop` 与配置重载**：上游修改 `conf/local.yml` 的 `app.contact.websocket` 不能在运行中热生效（见 [部署与contact对照.md](部署与contact对照.md) 第 129 行）；重新创建 `Contact` 实例才会读取新配置。

## 对应检测观测

以下观测点按库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 第 1、4 节（其第 4 节明确列出「握手后的 WebSocket 帧」盲区）、[机制与源码拆解.md](../../C2流量与协议特征/机制与源码拆解.md) 第 8.2 节与 [WebSocket连接与消息/检测映射.md](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 1–4 节整理。本卡证据状态为 `文档核对`，**未**在真实 Zeek、Suricata、nginx 或 Windows/Linux 主机上采集事件或跑通规则；具体规则名、阈值与在特定产品版本上的字段名**写卡时回填，实测后再上线**。

### 1. HTTP Upgrade 握手与 101 路由特征

- **请求行与方法**：仅 HTTP/1.1 `Upgrade` 路径（`websockets.serve` 不走 RFC 8441 的 HTTP/2 Extended CONNECT，本地归档 RFC 8441 原文仅作协议对照）。请求行为 `GET <REQUEST_TARGET> HTTP/1.1`，`request-target` 同时是 `connection.request.path` 的值（含查询串）。
- **必带握手头**：`Upgrade: websocket`（头值不区分大小写）、`Connection` 包含 `Upgrade` token、`Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key`（16 字节 nonce 的 Base64，24 字符、尾部常为 `==`）；响应头有 `Sec-WebSocket-Accept = base64(SHA1(Key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"))`（RFC 6455 §4.2，见本地 [rfc6455.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc6455.txt) 第 1187–1340 行与 [握手拆解](../../../../Web安全/WebSocket连接与消息/拆解注释/握手与Origin校验-accept与dial拆解.md)）。`Sec-WebSocket-Key` 在 HTTP 访问日志默认格式里通常**不记录**，需要网关自定义 `log_format` 显式包含。
- **客户端指纹细节**：`websockets` Python 库默认握手头集合（`Upgrade`、`Connection`、`Sec-WebSocket-Version`、`Sec-WebSocket-Key`、可选 `Sec-WebSocket-Extensions: permessage-deflate; client_max_window_bits`、以及非浏览器风格的 `User-Agent: Python/3.x websockets/15.0`）与浏览器有差异，但没有上游 agent 源码就不能断定 Sandcat WS 扩展是否沿用 Python 客户端库（Sandcat 本体是 Go，若另有 Go WS 客户端其头顺序/UA 会不同，**未核实**）。检测上以「HTTP Upgrade 行为 + 端口 + 路径前缀 + 连接生命周期」组合为主，UA 只作弱信号。
- **Origin 与鉴权缺失**：上游未传 `origins` 与 `process_request`，`origins=None` 意味着服务端不校验 `Origin`；非浏览器脚本通常不发 `Origin`。RFC 6455 §10.2 建议校验 Origin 防浏览器跨站伪造（`rfc6455.txt:2787-2809`），而 RFC §10.5 明确 WS 协议本身不规定认证（`rfc6455.txt:2919-2923`）。因此：
  - 对来自浏览器且 `Origin` 不属于本业务域名的 `101` 连接值得告警（参考 [WebSocket连接与消息/检测映射.md](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 3 节）；
  - 但 `Origin` 缺失**不能单独判恶意**（Python/Go 客户端默认都无 `Origin`，误报来自监控探针、SDK 与自动化脚本）。
- **路径前缀路由与 101 不等于授权/匹配**：
  - 匹配表达式是 `path.split('/', 1)[1].startswith(h.tag)`，即观测 `uri` 首段前缀（形如 `/<tag>/...` 或 `/<tag>...`）。由于前缀匹配不带分隔符边界，`/<tag>XYZ` 也会命中；反向思考，防守方在边界设备做精确 ACL（例如只允许 `/<tag>` 和 `/<tag>/`）时，攻击者发 `/<tag>XYZ` 会被上游 `startswith` 接受，却绕过按「以 `/` 结尾边界」写的代理放行规则——写反代 ACL 与 IDS 规则时要意识到这种「代理边界口径」与「应用 startswith 口径」的差异。
  - 大小写敏感：`/beacon` 命中 tag `'beacon'`，`/Beacon` 不命中；percent-encoded 字符（如 `/%62eacon`）未解码也不命中，因此代理若做归一化而应用不（或反过来），会产生可见口径差。
  - 查询串保留在 `path` 里：若客户端把标识或令牌放进 `/<tag>?...`，它不仅进入 `startswith` 匹配的字符串，还会**明文落进反向代理访问日志的 `uri` 字段**（[WebSocket连接与消息/检测映射.md](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 28–29 行「令牌入地址」）。正式卡不含令牌；排查企业代理日志时应注意 `uri` 可能包含敏感参数，归档脱敏先去除查询串。
  - **任何合法握手路径都回 `101`**（包括扫描器访问 `/`、`/admin`、随机路径）：不能把 `status_code=101` 当成「握手目标有效」的信号；区分有效路由只能靠升级后是否有应用帧往来、连接持续时间或后端 handler 行为（而快照空 `handles` 恰恰连所有路径都是 101 后立刻 `1000` 关闭）。

### 2. WebSocket 帧头、掩码位、消息长度与控制帧

协议字节布局依据本地归档 [rfc6455.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc6455.txt) §5.2（第 1523–1560 行）、§5.3（第 1785–1816 行）、§5.5（第 1967–2082 行）以及 [帧收发与掩码拆解](../../../../Web安全/WebSocket连接与消息/拆解注释/帧收发与掩码-frame_read_write_mask拆解.md)（第 8 节掩码算法）：

- **帧头长度与字段偏移（0-based，TCP 载荷内）**：
  - 字节 `0`：`FIN`（bit7，`0x80`）、`RSV1`（bit6，`0x40`）、`RSV2`（`0x20`）、`RSV3`（`0x10`）、`opcode`（低 4 位，`0x0F`）。
  - 字节 `1`：`MASK`（bit7，`0x80`）+ 7 位基础载荷长度。基础长度 `0..125` 时帧头为 2 字节（服务端未掩码帧）；`126`（`0x7E`）表示后跟 **2 字节大端 uint16** 扩展长度；`127`（`0x7F`）表示后跟 **8 字节大端 uint64** 扩展长度（最高位须为 0）。
  - 扩展长度之后：若 `MASK=1` 还有 **4 字节 masking key**（32 位随机值），随后才是载荷。掩码只作用于载荷第 `i` 字节：`decoded[i] = wire[i] ^ maskKey[i % 4]`；**Payload len 字段只计未掩码载荷长度，不含 4 字节 mask key**。因此含掩码的帧总帧头长为 6 字节（≤125）、10 字节（16 位扩展长度）或 **14 字节**（64 位扩展长度），不含掩码的服务端帧头则是 2、4 或 10 字节。
- **opcode 取值与观测意义**：`0x1` 文本帧（载荷必须整体为合法 UTF-8，非法 UTF-8 协议上以 `1007` 失败）、`0x2` 二进制帧、`0x0` 续帧（配合 `FIN` 做多帧分片重组，单条 WebSocket 消息可跨多帧）、`0x8` Close（载荷前 2 字节大端关闭码 + UTF-8 原因串，原因码总长 ≤125 字节）、`0x9` Ping、`0xA` Pong。控制帧（`0x8`–`0xA`）**必须 `FIN=1` 且载荷 ≤125 字节**，违反即协议错误（典型关闭码 `1002`）；`0x3–0x7` 与 `0xB–0xF` 为保留 opcode。
- **掩码方向性（判违规与写检测规则的关键）**：
  - RFC 6455 §5.1/§5.3 强制**客户端→服务端每一帧 `MASK=1`**，且每帧使用新的不可预测 4 字节 key；**服务端→客户端帧必须 `MASK=0`**。服务端收到 `MASK=0` 的客户端帧属于协议违规（按规范应失败连接，典型 `1002`；具体实现有的直接断而不发 Close 帧，见 [检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 22 行）。
  - **掩码不是加密**（§10.3，`rfc6455.txt:2813-2856`），但**对被动流量匹配的影响极大**：抓包原始字节里客户端发往服务端的 `"paw"`、`"instructions"` 等字符串都是异或后的密文形态，4 字节 masking key 就在帧头里，普通基于固定明文 content 的网络 IDS 规则若不先按 key 解掩码（或解 TCP 流重组后再解掩码）**根本匹配不到 `"paw"`**。Wireshark/tshark 的 WebSocket dissector 会自动解掩码并在详情里显示还原后的文本，但 pcap 原始 `data` 字段仍是掩码后的字节。
- **压缩扩展与 RSV1**：`websockets` 服务端默认 `compression='deflate'`，若客户端握手带 `Sec-WebSocket-Extensions: permessage-deflate`，101 响应也会回 `Sec-WebSocket-Extensions` 并启用压缩（RFC 7692，本地 [rfc7692.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc7692.txt)）。此后数据帧 `RSV1=1` 且载荷为 deflate 压缩流——此时不仅掩码挡明文，压缩进一步改变字节分布与载荷长度（文本 JSON 压缩后往往更小、更均匀）。规则若按「固定字节熵或明文关键词」写，遇到开启 `permessage-deflate` 的连接会失效；未协商压缩时看到 `RSV1=1` 则属协议异常（`1002`）。参见 [检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 12、31 行。
- **消息长度与 `max_size` 边界**：默认 `websockets` `max_size` 为 1 MiB（2^20 字节）。`contact_websocket.py` 没有传 `max_size`，因此按库默认执行；超过上限触发 `1009` 关闭（仅当 handler 真的在 `recv()` 读取消息时才触发；空 `handles` 服务端在收消息前就返回了，不会等到 `max_size`）。防守方在代理/流元数据侧能稳定看到的是**帧长度分布、双向字节比、控制帧频率与单消息长度长尾**，而不是固定帧头 magic（WebSocket 帧没有固定 4 字节 magic）。
- **关闭码对照表（观测与处置含义）**：

| 关闭码 | 名称 / 含义 | 在本接触点出现的典型情形（静态推导） |
| --- | --- | --- |
| `1000` | Normal Closure 正常关闭 | handler 正常返回（包括快照空 `handles`、未匹配路径、`Handler.handle` 第 43 行吞掉异常后返回）后 `websockets` 关闭连接；客户端主动正常结束 |
| `1001` | Going Away 对端离开/服务关闭 | 服务端调用 `Contact.stop()` 置 `stop_future` 后退出 `async with`、或进程关闭服务端监听时由 `websockets` 向活动连接发出 |
| `1002` | Protocol Error 协议错误 | 未掩码客户端帧、保留 opcode/RSV 位、控制帧分片或超长、非法关闭码载荷等协议违规（以 handler 正在读连接为前提） |
| `1003` | Unsupported Data 类型不支持 | 若某个自定义 handler 只接受文本帧而收到二进制帧并主动以此码拒绝（上游未定义，属潜在 handler 行为，本卡未实测） |
| `1005` / `1006` / `1015` | 保留的伪关闭码（不在 Close 帧线路上发送） | `1005` 表示收到无状态码 Close 帧；`1006` 表示未收到 Close 帧的异常 TCP 断开（代理超时 RST/超时掉线常见）；`1015` 表示 TLS 握手失败（ws 层报告用）。`1006` 在线路字节里看不到，只能在端侧状态或代理断开日志推断 |
| `1007` | Invalid frame payload data | 文本帧载荷不是合法 UTF-8（教学 handler 主动 close(1007)，或 `websockets` 文本解码报错） |
| `1008` | Policy Violation 策略违规 | 上游代码未固定 `1008`；本卡教学 handler 用于缺 `paw` 拒绝；自定义 WS handle 若做鉴权/策略检查常用此码（待按完整上游核对） |
| `1009` | Message Too Big 消息过大 | 消息超过 `max_size`（默认 1 MiB）或代理/IDS 读缓冲限制 |
| `1011` | Internal Error 内部错误 | 若 handler 异常向外逃逸由服务端捕获（注意上游 `Handler.handle` 自己 `except Exception` 吞掉了大多数 handler 异常，使连接走正常返回路径，反而呈现 `1000` 而非 `1011`） |

### 3. 反向代理与流量日志字段（Zeek / Suricata / 代理 / PCAP）

- **反向代理（nginx / HAProxy / Caddy）**：上游 `contact_websocket` 只开明文 `ws://`，生产若走 `wss://` 一般由前置反代终止 TLS。nginx 反代 WS 需要 `proxy_http_version 1.1; proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade";`（若 `$http_upgrade` 为空时固定 `Connection "upgrade"` 也可用 `map $http_upgrade $connection_upgrade` 切换），并调大 `proxy_read_timeout`（例如 `3600s`）避免空闲被切断；`proxy_buffering off` 减少流式延迟。检测配置与访问日志要点：
  - 默认 nginx `combined` 格式只记 `request` 行与 `status`、`body_bytes_sent`，**不记录 `Upgrade`/`Origin`/`Sec-WebSocket-*` 头**；要识别握手需在 `log_format` JSON 中加入 `$http_upgrade`、`$http_connection`、`$http_sec_websocket_protocol`、`$http_origin`、`$http_user_agent`、`$http_x_forwarded_for` 以及 `$upstream_response_time`（关闭超时/长连接 `request_time` 持续秒级到小时级，`status=101`）。
  - 握手后的帧不会再产生新的访问日志条目；一次持续 30 分钟的 WebSocket 会话在访问日志里可能直到断开才写一行（取决于代理是否在升级阶段写日志），统计时要用连接开始时间与 `request_time` 而不是按固定周期期待多条日志。
  - `wss://` 经反代终结后，后端 `127.0.0.1:7012` 看到的是明文 `ws://`，而外部探针只能看到 TLS 握手与加密应用数据——此时网络侧明文 `http.log`/`Upgrade` 观测点转移到了反代主机本身（反代 access log、反代 `debug`/error log 与反代前后流量镜像位置）。
  - 代理空闲超时或负载均衡无会话保持（多后端下 `Handler.handles` 仅在单进程内存，注册状态不跨进程共享）会导致周期性重连：连接在固定秒数（如恰好 60s/300s/3600s）批量断开并以 `1006`/重连形式复现，是反代策略伪影，需先排除（参考 [WebSocket连接与消息/检测映射.md](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 36 行误报治理）。
- **Zeek**：
  - `http.log`：Upgrade 握手阶段会产生一条 HTTP 记录。关注 `method`（`GET`）、`uri`（路径前缀与查询串，默认 `http.log` 记录完整 `uri`）、`host`、`user_agent`、`origin`（若开启记录）、`status_code`（`101`）与 `status_msg`（`Switching Protocols`）、`request_body_len`/`response_body_len`（升级握手阶段通常为 0）。字段定义参考库内 [ZeekHTTP请求响应字段说明](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)（从其 `id` 字段关联同一连接）。如 [机制与源码拆解.md](../../C2流量与协议特征/机制与源码拆解.md) 第 8.2 节所指出：**101 之后该连接上的 WebSocket 帧对默认 `http` 分析器不再可见**，后续没有新的 `POST`/`GET` 请求体记录，不能因 `http.log` 只有一条 `101` 就判断通道没有传输数据。
  - `conn.log`：长连接兜底。关注同一 `id.orig_h` 到 `<C2_HOST>:<WS_CONTACT_PORT>` 的 `proto=tcp` 记录的 `duration`、`service`（升级连接上是否被标为 `http` 取决于 Zeek 版本对 101 的服务识别，具体值按部署版本核对）、`orig_bytes`、`resp_bytes`、`orig_pkts`、`resp_pkts` 与 `conn_state`（`SF` 正常关闭、`S1` 半关闭、`RSTO`/`RSTR` 重置等；字段读法见 [Zeek连接方向与计数说明](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)）。`1006` 对应的异常断开在 `conn.log` 中常表现为 `conn_state` 非 `SF` 或结束原因异常。长时间存在且 `orig_bytes`/`resp_bytes` 双向持续增长但 `http.log` 无后续请求的 101 连接是核心关联特征；若底层传输用 TLS（`wss`）且未终结，则看 `ssl.log` 的 `server_name`（IP 直连常无 SNI）、`issuer`/`subject`（自签测试证书）与 JA3/JA4，不展开 TLS 细节。
  - `websocket.log`：部分 Zeek 版本/包提供 WebSocket 帧级分析器与 `websocket.log`，但库内未归档其脚本源码，精确字段名（如 opcode/length 字段命名）与默认启用状态**按部署 Zeek 版本核对后再写采集配置，本卡写卡时回填**。可参考 [transport/WebSocket服务端与子协议.md](../transport/WebSocket服务端与子协议.md) 中对 `websocket.log` 的同样保留口径。
- **Suricata**：默认 `http` 解析器主要覆盖 HTTP 握手阶段。候选规则方向应放在 `alert http` 并用 HTTP sticky buffers 匹配**升级请求本身**：如 `flow:established,to_server` + `http.method` `content:"GET"` + `http.uri` `content:"<WS_PATH 首段>"`（或使用 `startswith` 修饰符；对精确边界需求可用 `pcre` 限定首段边界并说明它与上游 `startswith` 的差异）+ `http.protocol` `content:"HTTP/1.1"` + `http.header` 匹配 `Upgrade` 头存在，再加 `classtype` 与内网源/目的地址限定。Suricata 对升级后帧的解析/`websocket` sticky buffer 支持取决于部署的 Suricata 主版本与配置，**本卡未核对具体 sticky buffer 名称与版本**，不编造规则关键字；升级后帧的观测先用 `alert tcp` 对已知固定明文长度/异常帧头做**辅助**测试（注意上面说的掩码使客户端载荷 `content` 匹配不可靠，只有解掩码或元数据判据才稳）。本地规则写法与回环验证流程参考 [用一条 Suricata 规则识别本地 HTTP 实验标记](../../../../检测响应/Suricata流量检测/用一条%20Suricata%20规则识别本地%20HTTP%20实验标记.md) 与 [Suricata流量检测 README](../../../../检测响应/Suricata流量检测/README.md)；Suricata 规则语法导读见 [HTTP接触点服务.md](HTTP接触点服务.md) 第 964 行引用的资料。Suricata `eve.json` 的 `alert`/`http`/`flow` 字段配合 `flow_id` 能把 101 握手告警与同一条长 TCP 流的总字节/包数关联起来。
- **TShark / Wireshark 离线 PCAP 复核**：先在隔离靶场采 pcap，查看握手与关闭帧：`tshark -r sample.pcap -Y 'http.request or http.status_code==101 or websocket.close'`（字段显示过滤器 `websocket.opcode`、`websocket.fin`、`websocket.flags.rsv1`、`websocket.mask`、`websocket.len` 与 `websocket.close.code` 以本机 Wireshark 版本的 dissector 字段名为准，可用 `tshark -G fields | grep -i websocket` 本地核对，**写卡时未执行该命令**）。做明文内容取证时优先用 `websocket` 层级字段（Wireshark 已代为解掩码）而不是原始 TCP `tcp.payload`；pcap 若含敏感载荷须按 D17/来源规范脱敏，不入库。
- **SIGMA / 主机侧规则现状**：库内没有针对 Caldera `contact_websocket` 的专用 Sigma 规则；专用规则与阈值**写卡时回填**，目录入口见 [Sigma规则 README](../../../../检测响应/Sigma规则/README.md)。[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 第 3.3–3.4 节与第 4 节可作为 Suricata/Zeek 方向与盲区治理的库内落点。

### 4. 主机与进程、应用日志观测

- **监听与连接五元组归因**：
  - 服务端监听确认：Linux `ss -lntp | grep ':<WS_CONTACT_PORT> '`（观察 `127.0.0.1:7012` 与上游默认 `0.0.0.0:7012` 的区别）；Windows `netstat -ano | findstr :7012` 查 LISTENING 及 PID，再用 `Get-CimInstance Win32_Process -Filter "ProcessId=<PID>"` 查 `Name` 与 `CommandLine`。
  - 客户端/植入体侧：Windows Sysmon **Event ID 3（NetworkConnect）** 记录 `Image`（发起进程路径）、`SourceIp`/`SourcePort`、`DestinationIp`/`DestinationPort` 与 `Protocol`（`tcp`）；Sysmon 3 默认配置常被过滤规则排除常见浏览器，Python/脚本宿主或非预期二进制外连 7012 更易被规则捕捉。Sysmon **22**（DNS Query）只在用域名而非 IP 直连时才产生；本卡用 `127.0.0.1` 不产生 DNS 查询，因此**不要用「无 Sysmon 22」判断没有 WS 连接**。Linux 侧用 `auditd`（`connect`/`bind` 相关 syscall 审计开销较大，按需短时开启）、eBPF/Cilium Tetragon 连接事件或 NetFlow/IPFIX 记录五元组与连接时长。Sysmon 采集与字段前提见 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
  - 进程启动：直接运行本卡脚本时可见进程创建事件（Windows Sysmon 1 `ProcessCreate` / 安全日志 4688、Linux `execve` 审计），命令行含 `--demo`、`--serve` 或 `--ws-contact-port 7012` 等参数——这是**本卡脚本**的特征，不是 Caldera `server.py` 生产启动方式的特征（上游通过配置文件注册接触点，命令行不暴露 `ws_path`）。
  - 非浏览器进程持有长连接：服务端或客户端主机上，连接发起/监听进程是 Python 解释器、非标准 Go 二进制而非浏览器/常用协作软件，且同一条 TCP 连接持续时间远超普通 HTTP 请求（分钟级），同时伴随 20 秒级 Ping/Pong 小包（协议层）——这是行为归因，不是协议指纹。
- **上游应用日志：少且容易被误读**（Python `logging` 文本，非 JSON）：
  - `contact_websocket` logger：`Contact.__init__` 第 12 行 `create_logger('contact_websocket')`、第 13 行 `level = 100`。后果：第 24 行绑定失败 `self.log.error("WebSocket error: ...")` **不会出现**；`logger=self.log` 传给 `websockets.serve` 后，库内通过这个 logger 发的常规连接/异常日志同样被级别 100 挡掉。防守方排查时不要把 `contact_websocket` 日志为空当成「没有异常或没有连接」。
  - `websocket_handler` logger：第 35 行 `BaseWorld.create_logger('websocket_handler')`（未设 level 100）。但 `Handler.handle` 只在第 43 行 `self.log.debug(e)` 写日志，事件是 `websocket_handler` 下的 `DEBUG` 行，内容仅为异常字符串（如 `list index out of range`、某些自定义 handle 内的 `Expecting value` 或 socket 错误文本），**不含 URL 路径、不含来源 IP、不含 paw**。必须开启全局 DEBUG 才可见，且单独一行 `list index out of range` 特异性很低（大量 Python 程序都会打），只能作旁证。而且未匹配路径、空 `handles`、正常处理完成都**没有任何** `websocket_handler` 日志。
  - `contact_svc` logger 不可想当然推断：上游 `contact_svc.py` 第 65、67、85 行确实有 `Incoming %s beacon from %s` 等 DEBUG 文本，但 `contact_websocket.py` 自己**从不调用 `handle_heartbeat`**；只有注入的 WS `handle.run` 显式调用了 `handle_heartbeat` 才会出现这些行，且 `%s` 里的 `agent.contact` 取决于 handler 塞进 profile 的 `contact` 值（HTTP handler 是 `'http'`、UDP `h_beacon.py` 硬编码 `'udp'`）。快照未提供 WS `Handle`，所以 `Incoming websocket beacon from ...` 是否出现及其字面字符串**写卡时未核实**，不能当作必有 IOC 写死规则。
  - `contact_svc.report`（`contact_svc.py` 第 16–24、33 行内存 `defaultdict(list)`）只有在 `handle_heartbeat` 被调用时才会由 `@report` 追加记录，且只存内存、进程重启即失；WS 接触点是否走它完全取决于未入库的 handler。
- **上游注册误导日志**：`contact_svc` 在启动后可能很快输出 DEBUG `Registered contact: websocket`（`contact_svc.py` 第 38 行），而端口实际绑定失败已被吞掉。防御侧资产核查应以 OS 实际监听套接字为准，不以该日志行确认暴露面；治理建议参考 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 58 行（Caldera 管理网含大量多协议监听入口，应按框架主机不应对互联网或横向随意监听的原则限制）。

### 5. ATT&CK 回填与库内检测映射链接

- **主 ATT&CK 技术（回填确认）**：`T1071.001` — **Application Layer Protocol: Web Protocols**，战术 **Command and Control**。判断依据：该接触点把控制通道建立在标准 WebSocket（基于 HTTP/1.1 Upgrade）之上，符合 ATT&CK 对 Web Protocols 子技术（涵盖 HTTP/HTTPS 及其升级建立的 WebSocket 等 Web 协议通道）的归类；库内同目录 [HTTP接触点服务.md](HTTP接触点服务.md) 第 965 行已于 2026-12-22 核对官方页面 `https://attack.mitre.org/techniques/T1071/001/` 确认编号、名称与战术归属，本卡撰写会话离线未重新抓取该页面。
- **补充条件性技术（仅在满足对应条件时并列标注，不强行叠加）**：默认上游监听端口为 `7012`（非标准 80/443 端口），在观察端口用途异常时可补充参考 `T1571`（Non-Standard Port，<https://attack.mitre.org/techniques/T1571/>；仅 ID 与名称标注）；若部署方在反向代理上配置了 TLS `wss://` 以加密通道内容，可再参考 `T1573`（Encrypted Channel）/`T1573.002`（Asymmetric Cryptography）语境，但上游 `contact_websocket.py` 源码本身未实现 TLS 加密，不应把源码直写成加密通道。
- **库内检测映射与参考链接汇总**：
  - 流量层总映射与盲区：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)（第 1 节观测层次、第 3.3/3.4 节 Suricata/Zeek 方向、第 4 节明确写出「握手后的 WebSocket 帧」在只看 `http.log` 时完全不可见）；
  - WebSocket 专项映射与机制：[WebSocket连接与消息/检测映射.md](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 1–4 节、[机制与源码拆解.md](../../../../Web安全/WebSocket连接与消息/机制与源码拆解.md) 与 [帧收发与掩码拆解](../../../../Web安全/WebSocket连接与消息/拆解注释/帧收发与掩码-frame_read_write_mask拆解.md)；
  - C2 控制通道对比：[机制与源码拆解.md §8.2](../../C2流量与协议特征/机制与源码拆解.md)（握手后无 HTTP 文本、双向字节稳定增长的描述）与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 58、62 行；
  - 本库自研 WS 通道对照（用于区分「自研信封 C2」与「Caldera contact_websocket」，不要把两套指标混用）：[WebSocketC2.md](../channel/WebSocketC2.md)（客户端 `wss://.../ws`、D04 信封与关闭码映射）与 [transport/WebSocket服务端与子协议.md](../transport/WebSocket服务端与子协议.md)（Go gorilla 子协议与二进制帧头示例）；
  - **候选落地与误报基线（写卡时回填、未实测）**：在隔离靶场先分别采三种基线——①正常办公 Web 应用的真实 WS 长连接（路径多样、常有 Cookie/Origin、帧大小分布广）；②Caldera 快照空 `handles` 的 `contact_websocket`（101 后毫秒级无帧 `1000` 关闭——若大量外部来源反复探测并产生 101 后瞬时 0 帧关闭，偏向扫描/路由探测而非持续控制会话）；③外部扩展了 WS `Handle` 后的真实通信（需在完整上游核对后补采）。候选关联规则是「源 IP 对同一目的 `IP:端口` 在 `status=101` 的 `http.log` 记录之后，存在 `conn.log` 中长持续（如 >10 分钟）且双向有字节增长、或呈现固定间隔小包/重连的连接」，阈值须结合业务长连接基线标定，写卡时回填具体数值。

## 清理与回滚

本卡写卡过程只读取文件并写了这一个 Markdown，未创建进程、套接字、配置文件、证书、注册表项、服务或防火墙规则。以下步骤供在隔离虚拟机/一次性目录实际运行本卡脚本或部署上游 Caldera 后清理与复验。

### 1. 程序自身的正常清理路径

- `--demo`：无论探针成功还是抛错，`run_demo` 的 `finally` 都会调用 `stop_contact_server`；后者调用 `Contact.stop()` 置 `stop_future` 结果，`Contact.start` 从 `await self.stop_future` 醒来并退出 `async with websockets.serve(...)`，由 `websockets` 关闭监听套接字并向剩余连接发 Close，随后 `main` 才返回退出码。
- `--serve`：到达 `--serve-seconds`（默认 30 秒）后跳出循环并在 `finally` 中执行同一停止函数；`serve-seconds 0` 时按 `Ctrl+C` 触发清理，完成清理后返回退出码 0。
- `--client` 与每次 `client_session`：`async with websockets.connect(...)` 退出时客户端主动完成正常关闭握手（默认发 Close `1000`），不留孤儿客户端连接。
- `--selftest`：不创建任何套接字，进程退出后仅内存 Future/假连接被 GC 回收。

### 2. 停止残留进程并核对端口（只处理自己启动的进程）

先在一次性虚拟机内确认监听与进程，不要在没有确认 PID 的情况下对共享主机执行宽泛 `pkill -f python`：

- **Linux（bash）**：
  1. `ss -lntp | grep -E ':7012\b'`（若改过 `<WS_CONTACT_PORT>` 则替换端口号），确认没有监听或记下自有监听 PID；
  2. `pgrep -af 'ws_contact_lab.py'` 列出命令行含本卡文件名的进程，核对是自己的测试进程；
  3. 对确认属于本次测试的 PID 执行 `kill <PID>`，2 秒后仍存活且确认无未保存数据才 `kill -KILL <PID>`；再次执行 `ss -lntp | grep -E ':7012\b'`，应无 LISTEN 输出。
- **Windows（PowerShell）**：
  1. `Get-NetTCPConnection -LocalPort 7012 -State Listen -ErrorAction SilentlyContinue | Select-Object LocalAddress,LocalPort,OwningProcess`（或用 `netstat -ano | findstr :7012`）；
  2. `Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like '*ws_contact_lab.py*' } | Select-Object ProcessId,CommandLine` 核对命令行；
  3. 只对本测试的 `ProcessId` 执行 `Stop-Process -Id <PID>`；复验 `Get-NetTCPConnection -LocalPort 7012 -State Listen -ErrorAction SilentlyContinue` 无输出。若仅因异常断开出现 `TIME_WAIT`，它是内核短暂状态，不占监听端口，数十秒至数分钟内自行消失，无需也不应靠杀系统进程清除。

### 3. 删除临时文件、缓存与虚拟环境、恢复环境变量

在存放测试文件的临时目录（不要用仓库根目录当临时目录）执行：

- 删除测试脚本与缓存：`rm -rf __pycache__ ws_contact_lab.py`（Windows：`Remove-Item -Recurse -Force __pycache__, .\ws_contact_lab.py -ErrorAction SilentlyContinue`）；删除临时配置与日志：`rm -f cskf.json cskf.jsonl`（Windows 对应 `Remove-Item .\cskf.json, .\cskf.jsonl`）。如果测试后保留脚本作为实验记录，也要确认其中不含真实内网地址、令牌或抓包片段。
- 删除联机用的临时虚拟环境 `.venv-ws/`：`rm -rf .venv-ws`（Windows `Remove-Item -Recurse -Force .venv-ws`）；不要用全局 `pip uninstall websockets` 去动宿主机或上游 Caldera 共用环境里的 `websockets`（上游服务端本身依赖 `websockets==15.0`）。
- 恢复当前 shell 临时设置的环境变量（不影响其他已开终端）：
  - bash：`unset CSKF_C2_HOST CSKF_WS_CONTACT_PORT CSKF_WS_PATH CSKF_AGENT_PAW CSKF_CONFIG CSKF_LOG_LEVEL`；
  - PowerShell：`Remove-Item Env:CSKF_C2_HOST, Env:CSKF_WS_CONTACT_PORT, Env:CSKF_WS_PATH, Env:CSKF_AGENT_PAW, Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`。
  - 复验：bash `env | grep '^CSKF_'` 无本次测试残留（其他测试有意保留的除外）；PowerShell `Get-ChildItem Env:CSKF_*` 确认对应项已消失。
- 若用 `python3 -m py_compile ws_contact_lab.py` 或运行脚本产生过 `__pycache__`，确认已删除；正式仓库里只保留本卡 Markdown，不提交 `.pyc`、虚拟环境、日志或 pcap。

### 4. 若实验在完整上游 Caldera 中测试了 `contact_websocket.py`

以下是对上游完整部署的清理建议（写卡时未执行上游部署）：

- **备份先行**：修改前备份 `conf/local.yml`（或运行所用的实际 YAML 配置）到测试机临时目录之外，并记录临时添加的接触点注册代码位置。注意 [部署与contact对照.md](部署与contact对照.md) 第 129 行的说明：配置文件须在停服状态下修改，运行中改会被覆盖。
- **停止顺序**：先在前台运行 `server.py` 的终端按 `Ctrl+C`（触发服务层停机与 `deregister_contacts`）；若通过外部脚本调用了 `contact.stop()`，警惕前面提到的「重复 `stop` 抛 `InvalidStateError` 导致 `deregister_contacts` 中断后续 contact 停止」问题——停服后必须用 `ss -lntup` / `netstat` 复验 7012 以及 TCP/DNS/FTP 等其他接触点端口（例如 8888/7010/7011/8853）**全部**不再监听，不能只凭进程退出前的最后几行日志判断。
- **回滚配置与代码**：用备份覆盖恢复 `conf/local.yml`（把 `app.contact.websocket` 还原为非测试值或删掉测试覆盖行，确保不是指向公网的配置）；若为了测试向 `app/contacts/handles/` 添加过自写的教学 handle 文件或在别处写过 `handler.handles.append(...)` 注入代码，删除该自写文件与注入片段，恢复 `self.handles` 原状；清理源码树中的 `__pycache__` 与本测试产生的结果文件/日志（结果文件路径由未入库的 `file_svc` 决定，应在测试前记录 `data_svc`/`file_svc` 目录位置再定点清理）。若测试使用过一次性虚拟机，直接回滚到实验前快照是最彻底且可复验的回滚方式。
- **agent 与网络残留**：上游 `stop()` 不会向 agent 发送终止指令（[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 62 行）；如果靶场里曾跑过测试 agent（如 Sandcat），须按该 agent 的部署方式在测试目标机上单独停止进程、删除测试二进制与落盘文件（或回滚测试目标 VM 快照）。若为抓包临时添加过防火墙放行规则、端口转发或反向代理站点配置，按创建时的名称/编号精确删除并复验 `iptables -S`/`nft list ruleset` 或 Windows 防火墙规则列表与实验前一致；本卡示例不需要防火墙放行规则，建议不做这类改动。

### 5. 最终复验清单

1. 端口：`ss -lntup`（或 `netstat -ano`）中无本次测试端口（默认 7012）以及未计划开启的其他接触点端口处于 LISTEN；
2. 进程：`pgrep -af 'ws_contact_lab.py|server.py'`（Linux）或 PowerShell 对应命令行筛选只命中你自己的正在运行的服务端（理想状态为空），无残留后台任务；
3. 文件与仓库：临时目录中的 `cskf.json`、日志、pcap、`__pycache__`、`.venv-ws` 已清除；`git status --short` 在本卡交付范围内只出现目标文件 `知识库/网络流量/控制通道与远程任务/代码卡/caldera/WebSocket接触点.md`（实际部署实验在仓库外目录进行时不影响仓库状态）；
4. 配置与环境：`conf/local.yml` 与系统环境变量已恢复备份/初值，shell `CSKF_*` 测试变量已清理；恢复快照的机器与实验前快照一致。

## 来源与许可

### 库内文件

- 上游 Caldera 源码与配置（固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，Apache License 2.0，库内取得日期 2026-12-20）：
  - [contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py)（L1–5 导入、L7–15 `Contact.__init__`、L13 `log.level = 100`、L15 `stop_future`、L17–24 `start` 的 `get_config`/`split(':')`/`websockets.serve(..., logger=self.log)`/`OSError` 分支、L26–27 `stop`、L30–35 `Handler.__init__` 的 `self.handles = []` 与 `websocket_handler` logger、L37–43 `handle` 的 `connection.request.path`、前缀列表推导与 `except Exception` debug）；
  - [handles/h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)（L6–7 `tag`、L9–18 `run(message, services, caller)`、L11 `callback`、L12 `executors` 逗号拆分、L13 `contact='udp'`、L14 `handle_heartbeat`、L16–18 UDP `'roger'`）；
  - [contact_udp.py](../../Caldera/app/contacts/contact_udp.py)（L4 导入 `Handle`、L34–36 `self.handles = [Handle(tag='beacon')]`、L42–44 `json.loads`、`message.pop('tag')` 精确匹配与 `run(message, self.services, addr[0])`）；
  - [contact_http.py](../../Caldera/app/contacts/contact_http.py)（L17–18 `POST /beacon`、L22–36 Base64 JSON 与 `paw`/`sleep`/`watchdog`/`instructions` 双层编码对照）；
  - [contact_svc.py](../../Caldera/app/service/contact_svc.py)（L16–24 `@report`、L35–40 `register_contact`、L42–48 `deregister_contacts` 单一 `try` 包住循环、L57–93 `handle_heartbeat` 日志、L160–164 `_start_c2_channel` 的 `loop.create_task(contact.start())` 与 `self.contacts.append`、L171–173 `_stop_c2_channel` 的 `hasattr(contact, 'stop')` 判断）；
  - [c_agent.py](../../Caldera/app/objects/c_agent.py)（L115–121 默认 `paw` 6 位小写字母、L175–176 `calculate_sleep` 的 30–60 区间随机 sleep）、[agents.yml](../../Caldera/conf/agents.yml)（L5–8 `sleep_min: 30`/`sleep_max: 60`/`untrusted_timer: 90`/`watchdog: 0`）；
  - [default.yml](../../Caldera/conf/default.yml)（L15 `app.contact.http: http://0.0.0.0:8888` 对照 L26 `app.contact.websocket: 0.0.0.0:7012` 无 scheme）、[requirements.txt](../../Caldera/requirements.txt)（`websockets==15.0` 与 `aiohttp==3.14.4`）、[README.md](../../Caldera/README.md)（L57–62 Requirements：Linux/macOS 与 Python 3.11+，解释了卡头「脚本按 3.10+ 编写但上游固定提交要求 3.11+」的口径差异）、[LICENSE](../../Caldera/LICENSE) 与 [NOTICE](../../Caldera/NOTICE)、[校验清单.sha256](../../校验清单.sha256)。
- 来源与库内导读/检测资料：
  - [来源说明：控制通道与远程任务](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)（第 18–30 行：仓库归属 `mitre/caldera` 到 `apache/caldera`、提交 `c6de8f6...`、Sparse 归档范围 43 个文件、`plugins/sandcat` 锁定 `ec3e2db425eb6333b9e1fa4fd03e9b94ef05c082` 但未归档内容、Apache-2.0 许可要点与未执行声明）；
  - [部署与contact对照.md](部署与contact对照.md)（第 18 行快照不可直接启动说明、第 62/76/89 行 WebSocket 空 handles/level 100 结论、第 129 行 `conf/local.yml` 与停服改配置说明）、[HTTP接触点服务.md](HTTP接触点服务.md)（第 50–77 行 HTTP 对照、第 965 行 T1071.001 于 2026-12-22 在线核对的记录）；
  - [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[机制与源码拆解.md](../../C2流量与协议特征/机制与源码拆解.md)（§8.2 WebSocket 观测面）、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)（L58 多协议监听治理、L62 停止接触点不终止 agent）；
  - [WebSocket连接与消息/检测映射.md](../../../../Web安全/WebSocket连接与消息/检测映射.md)（§1–4 握手/反代/掩码/关闭码/误报判据）、[机制与源码拆解.md](../../../../Web安全/WebSocket连接与消息/机制与源码拆解.md)、[帧收发与掩码拆解](../../../../Web安全/WebSocket连接与消息/拆解注释/帧收发与掩码-frame_read_write_mask拆解.md)、[握手与Origin校验拆解](../../../../Web安全/WebSocket连接与消息/拆解注释/握手与Origin校验-accept与dial拆解.md)，以及本地 RFC 归档 [rfc6455.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc6455.txt)、[rfc7692.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc7692.txt)、[rfc8441.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc8441.txt)；
  - [ZeekHTTP请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Zeek连接方向与计数说明](../../../Zeek日志/Zeek连接方向与计数/说明.md)、[Suricata流量检测 README](../../../../检测响应/Suricata流量检测/README.md)、[用一条 Suricata 规则识别本地 HTTP 实验标记](../../../../检测响应/Suricata流量检测/用一条%20Suricata%20规则识别本地%20HTTP%20实验标记.md)、[Sigma规则 README](../../../../检测响应/Sigma规则/README.md)、[Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；
  - [协议与帧格式约定.md](../协议与帧格式约定.md)（D03，其中说明 `contact_websocket.py` 没有统一信封）、[server/API契约.md](../server/API契约.md)（D04 第 10.2 节自研 WS 语义）、[WebSocketC2.md](../channel/WebSocketC2.md)、[transport/WebSocket服务端与子协议.md](../transport/WebSocket服务端与子协议.md)（自研 WS 对照）；
  - [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02 占位符四层注入、JSONL 字段、退出码 0–4 与短码、第 7 节分段/注释与第 8 节依赖基线）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（第 268 行 R-C2X-83 需求原文）。本次按任务限制只写目标文件，未改目录 `README.md` 或清单行。

### 官方文档、标准与外部出处（离线说明）

| 来源 | 发布者 / 原始地址 | 版本与核对说明 | 许可 / 使用说明 |
| --- | --- | --- | --- |
| RFC 6455 *The WebSocket Protocol*（2011-12） | IETF，<https://www.rfc-editor.org/rfc/rfc6455>；本地归档 [rfc6455.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc6455.txt) | 核对本地归档全文与《机制与源码拆解》所引行号（§4 握手、§5.2–5.5 帧/掩码/控制帧、§7/§10 关闭与鉴权）；本卡写卡会话未重新联网下载 | IETF Trust 条款（标准文本出处标注，仅引用编号与事实） |
| RFC 7692 *Compression Extensions for WebSocket*（2015-12） | IETF，<https://www.rfc-editor.org/rfc/rfc7692>；本地归档 [rfc7692.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc7692.txt) | 核对 `permessage-deflate` 扩展与 RSV1 压缩帧语义（据库内机制拆解与本地原文文件名核对，具体参数细节未逐行重读） | IETF Trust 条款（出处标注） |
| RFC 8441 *Bootstrapping WebSockets with HTTP/2*（2018-09） | IETF，<https://www.rfc-editor.org/rfc/rfc8441>；本地归档 [rfc8441.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc8441.txt) | 用于说明 HTTP/2 Extended CONNECT 与本卡 `websockets.serve` 的 HTTP/1.1 Upgrade 不同 | IETF Trust 条款（出处标注） |
| Python `websockets` 文档与 15.0 发行包 | Aymeric Augustin，`https://websockets.readthedocs.io/`；PyPI 包 `websockets==15.0` | 依据库内 `requirements.txt` 锁定版本 `15.0` 与 `contact_websocket.py` 使用的 `handler(connection)`、`connection.request.path` 单参 API 静态核对；默认参数（`max_size=2**20`、`ping_interval=20`、`ping_timeout=20`、`compression='deflate'`）按 `websockets` 该系列公开默认说明引用，**本卡写卡会话未联网打开 15.0 文档页，未在本地安装运行 15.0 验证** | 开源许可（BSD 系，具体以发行包内 LICENSE 文件为准；本卡未复制其源码） |
| Caldera How to Build Agents / Server configuration | Caldera 文档站 `https://caldera.readthedocs.io/`（完整 `en/latest/` 或固定发布分支） | 库内 [部署与contact对照.md](部署与contact对照.md) 第 363 行记录过 5.2.0 官方文档 How to Build Agents 列出 `http`、`tcp`、`udp`、`websocket`、`gist`、`dns` 接触点及 `POST /beacon` profile 字段的在线核对结果；本卡未重新打开外部页面，具体 handler 细节仍以源码为准 | 文档版权归原作者/Apache Software Foundation |
| MITRE ATT&CK：`T1071.001` Application Layer Protocol: Web Protocols；`T1571` Non-Standard Port | The MITRE Corporation，<https://attack.mitre.org/techniques/T1071/001/>；<https://attack.mitre.org/techniques/T1571/> | `T1071.001` 沿用库内 `HTTP接触点服务.md` 第 965 行于 2026-12-22 对官方页面的核对结果并应用于 WebSocket；`T1571` 仅作非标准端口条件性补充标注；本会话未联网复核页面 | ATT&CK 编号、名称与商标归 MITRE 所有，仅作出处标注，许可/商标条款以站点声明为准 |

### 许可

本卡文字与 `ws_contact_lab.py` 的自写实验部分（配置合并、`LoggerFacade`、D02 日志、自检、客户端、`LabBeaconHandle` 与假连接模型）为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。第 5 段 `Contact` 与 `Handler` 类的控制流与上游 [contact_websocket.py](../../Caldera/app/contacts/contact_websocket.py)（版权归 The Apache Software Foundation，Apache License 2.0）对应行保持一致，并**显著修改**为不依赖 `BaseWorld`/`websockets` 顶层导入的复现版本（替换 logger 为 `LoggerFacade`、配置读取为 `get_config` 字典封装），引用与复现部分按上游 Apache-2.0 要求标注修改与保留许可链接（[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)）；未修改库内上游原文文件。示例中的 `127.0.0.1`、`7012`、`/beacon`、`labpaw`、`lab-target`、时间戳与字节数均为隔离靶场默认值或虚构示意值，不含真实 C2 地址、公网 IP、令牌、凭据、密钥或恶意载荷；`LabBeaconHandle` 是教学替身而非上游攻击载荷或真实 beacon 协议实现。

取得日期：上游源码库内取得 2026-12-20；库内文档与本地 RFC 原文核对于 2026-12-23；外部官方网页在本次写卡会话未重新抓取（沿用文中注明的 2026-12-22 库内既有核对记录）。

