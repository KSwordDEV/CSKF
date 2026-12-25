# AdaptixC2 拆解注释索引

本目录共 5 篇逐段源码注释，全部基于固定提交 `e99535c9ef4642190f7ea125c2983d1611f1a3f3`（上游 v1.2，PR #379 合并点）。每篇开头给出「上游原文件 + 固定提交 + 引用行范围 + 库内原文链接」对照表，正文按「上游原文逐字节代码块 + 紧随的中文补写注释」排布；代码块原样保留上游拼写、缩进、注释乃至个别 mojibake 字符，补写部分与原文严格分开。所有文件仅静态阅读，未编译、未加载、未运行。

## 五篇注释对应表

| 序号与文件 | 主要覆盖的上游文件（相对 `上游原文/AdaptixC2/`） | 行范围与重点 | 阅读建议 |
| --- | --- | --- | --- |
| 1. [BeaconHTTP监听器-pl_transport注释.md](BeaconHTTP监听器-pl_transport注释.md) | `beacon_listener_http/config.yaml`、`ax_config.axs`、`pl_main.go`、`pl_transport.go` | `config.yaml:1-7`；`ax_config.axs:12-57、111-120、140-155`；`pl_main.go:13-34、36-76、79-116、127-175、197-205`；`pl_transport.go:44-72、74-158、160-188、202-268、270-291、293-391、393-438、440-469、512-516` | 先读。看默认 443 明文 HTTP、`validConfig` 正则与两个可绕过校验的配置边界、`Edit` 只拷 9 字段、`Start` 500ms 竞争与无 Recovery 路由、URI/Host/UA 精确匹配、心跳 `parseBeatAndData` 用静态 `encrypt_key` 解密并剥 8 字节、页面占位符切片与忽略解密错误的 200 返回 |
| 2. [Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md](Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md) | `beacon_agent/config.yaml`、`Makefile`、`pl_main.go`、`pl_packer.go`；`src_beacon/beacon/AgentConfig.cpp`、`Agent.cpp`、`AgentInfo.cpp`、`Crypt.cpp` | `config.yaml:1-12`；`Makefile:1-13`；`pl_main.go:296-301、305-335、357-370、372-419、420-472、503-528、538-548、599-631、689-741、744-803`；`pl_packer.go:14-74、111-128、147-170、171-219`；`AgentConfig.cpp:18-111`；`Agent.cpp:18-149`；`AgentInfo.cpp:16-46`；`Crypt.cpp:3-43` | 第二读。理解插件构建前提（`GOEXPERIMENT`、MinGW、`sh`、单监听器限制）、Go `PackArray` 小端/C++ `Unpack32` 小端配对、内嵌 profile 外层 `[LE4 密文长][RC4 密文][16B encrypt_key]` 与 `<<<PAYLOAD_DATA>>>` 前后缀偏移计算、MinGW 现场编译链接 `config.o` 与 Shellcode 前置 stub 拼接、`BuildBeat` 大端字段布局、`CreateAgent` 拿到已解密剥头 `beat` 的 19 项字段解析、随机 `agent_id` 与 flag 位域 |
| 3. [Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md](Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md) | `src_beacon/beacon/Packer.cpp`、`ConnectorHTTP.cpp`、`MainAgent.cpp`、`Connector.h`、`WaitMask.cpp`；`beacon_agent/pl_main.go`、`pl_utils.go`；`core/server/utils.go` | `Packer.cpp:32-39、72-175、190-217`；`ConnectorHTTP.cpp:91-133、183-240、249-311、312-396、398-414、416-457`；`MainAgent.cpp:36-115`；`Connector.h:5-31`；`WaitMask.cpp:3-49`；`pl_main.go:807-851、1489-1522、1524-1579、2468-2492`；`pl_utils.go:207-239、363-394`；`utils.go:107-123` | 第三读。串起 SessionKey RC4 对称加密、`PackTasks` 中 taskId 追加在参数尾部（引用未归档 `Commander.cpp` 行号说明客户端对应读法）、上行大端下行小端配对、WinINet 每心跳重开句柄与忽略证书标志、只认 HTTP 200 与 Content-Length 循环静态风险、发送失败才切换服务器而 404 不切换、`hasOutput >= 8` 完全跳睡连发、PR #379 单向向下抖动与秒/毫秒残余比较、`decompressZlibData` 5 字节 DNS 帧头与失败原样回退、`HANDLER:` 部分提交前序任务 |
| 4. [服务端插件加载与监听器生命周期-extender-ts_listeners注释.md](服务端插件加载与监听器生命周期-extender-ts_listeners注释.md) | `core/extender/extender.go`、`ex_listener.go`、`ex_agent.go`；`core/server/ts_plugins.go`、`ts_listeners.go`、`server.go`；`core/connector/tc_listeners.go`、`connector.go`；`core/database/database.go`、`db_agents.go` | `extender.go:23-173、175-231`；`ex_listener.go:5-79`；`ex_agent.go:5-33`；`ts_plugins.go:13-34、46-66`；`ts_listeners.go:31-113、115-149、151-192`；`tc_listeners.go:21-47`；`connector.go:228-260、282-353、574-598`；`server.go:81-130、149-231`；`database.go:19-59`；`db_agents.go:45-95` | 第四读。看三类插件 `InitPlugin` 签名差异与 Go `plugin` 非 Windows 约束、`wm_agent_types` 与 `activeListeners` 两张映射、Stop 与 Pause 在实例表/数据库上的语义差别、`TsListenerStart` 启动失败仍入库返回 nil 导致 REST 报 `ok:true`、管理端 `gin.Recovery()`/JWT/OTP/404 头/TLS1.2–1.3 与 Beacon 监听器的对比、`stopped` nil 通道与 `ListenAndServeTLS` 不可达通知、SQLite WAL 单连接与 `DbAgentUpdate` 仅 9 列 |
| 5. [AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md](AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md) | `core/axscript/engine.go`、`manager.go`、`registry.go`、`parser.go`、`hooks.go`；`core/server/ts_axscript.go`、`ts_agent.go`；`beacon_agent/ax_config.axs`、`pl_main.go` | `engine.go:26-116、144-169、218-232`；`manager.go:102-154、427-501、509-643、706-712`；`registry.go:99-123`；`parser.go:69-209`；`hooks.go:90-124`；`ts_axscript.go:205-257`；`ts_agent.go:131-168`；`ax_config.axs:251-275`；`pl_main.go:877-913` | 第五读（也可在读完第 3 篇后穿插阅读）。理解 goja 引擎隔离与空 `console`、文件路径沙箱 `allowedRoots` 与 `CallCallable` 持锁期间 JS 回调、`nosave` 与重复加载行为、宽参数合并、preHook 收到 3 参数且返回值被丢弃故必须内部调 `ax.execute_alias`、preHook 完全短路原生 `TsAgentCommand` 且报错也 `return nil`、`shell`/`powershell`/`interact` 三个改写示例到 `CreateCommand` 小端打包的闭环 |

## 阅读顺序说明

- 主线顺序按表中 1 → 2 → 3 → 4 → 5 即可从网络入口反推到配置载荷，再进任务协议主循环，最后补齐服务端插件/持久化与脚本钩子两层支撑面。
- 若读者更关心「操作员敲一条命令后发生了什么」，可按 5（命令解析与钩子改写）→ 3（`PackTasks` 小端打包与 `MainAgent` 收发）→ 1（`processRequest` 与 `TsAgentProcessData`）的顺序交叉阅读。
- 各篇正文出现的未归档上游文件（如 `src_beacon/beacon/Commander.cpp`、`core/axscript/bridge_ax.go`、`extenders/beacon_agent/ConnectorDNS.cpp` 等）只用反引号行内代码标路径与已核实的行号，不生成指向不存在文件的 Markdown 链接。

## 许可与出处

- 各篇代码块摘录自 AdaptixC2 上游固定提交，适用上游 `GPL-3.0` 许可证，原文许可全文见 [上游原文/AdaptixC2/LICENSE](../上游原文/AdaptixC2/LICENSE)，SHA-256 校验清单见 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 「补写注释」及导读文字为本库补写，采用 MIT 许可（详见 [专题 README](../README.md) 的来源与许可表）。未执行声明与来源登记见库内来源说明文件（不在本目录重复存放副本）。

<!-- kb-navigation:start -->

- [AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md](AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md)
- [BeaconHTTP监听器-pl_transport注释.md](BeaconHTTP监听器-pl_transport注释.md)
- [Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md](Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md)
- [Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md](Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md)
- [服务端插件加载与监听器生命周期-extender-ts_listeners注释.md](服务端插件加载与监听器生命周期-extender-ts_listeners注释.md)

<!-- kb-navigation:end -->
