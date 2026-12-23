# OPC UA 端点发现与节点浏览（R-OT-05）

服务：OPC UA ｜ 端口：4840/tcp（可配置 `<PORT>`） ｜ 动作：发现端点、判读安全策略与用户令牌策略，匿名会话浏览地址空间并只读服务器状态 ｜ 工具：`asyncua`（`uadiscover`、`uabrowse`、`uaread`）、`tshark` ｜ 适用系统与版本：OPC UA 二进制 over TCP；asyncua 3.0.0、Python 3.11+（实测 3.14.8）、tshark 4.6.9 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## 端点发现与安全策略核对

`uadiscover -u opc.tcp://<TARGET_IP>:<PORT>`
条件：需要获取服务器应用 URI、端点列表、安全模式与安全策略、用户令牌策略时使用；不建立会话。
作用：-u 指定端点 URL，uadiscover 发送 GetEndpoints 并打印 Application URI、Endpoint、Security Policy 与 User policy 列表。
`uadiscover -u opc.tcp://<TARGET_IP>:<PORT> -n`
条件：需要用 FindServersOnNetwork 对比局域网发现面与单播发现面时使用；部分服务器会拒绝该服务。
作用：-n 调用 FindServersOnNetwork 多播/网络发现服务，拒绝时返回 ServiceFault 与 BadUserAccessDenied 等状态码。
`uabrowse -u opc.tcp://<TARGET_IP>:<PORT> -n i=85`
条件：需要以匿名会话浏览 Objects 节点，确认地址空间结构时使用。
作用：-n 匿名登录，i=85 为 Objects 标准节点，uabrowse 列出 DisplayName、NodeId 与 BrowseName。
`uabrowse -u opc.tcp://<TARGET_IP>:<PORT> -n i=2253`
条件：需要查看 Server 节点下的 ServerArray、NamespaceArray、ServerStatus 与 ServiceLevel 时使用。
作用：i=2253 为 Server 节点，浏览返回其子节点及 NodeId。
`uaread -u opc.tcp://<TARGET_IP>:<PORT> -n i=2256`
条件：需要只读 ServerStatus 中的 State、BuildInfo 的 ProductName/SoftwareVersion/ManufacturerName 时使用。
作用：i=2256 为 ServerStatus 节点，uaread 按属性读取并打印值。
## 预期输出与失败分支

- `uadiscover` 列出 `Application URI`、`Endpoint URL`、`Security Mode`、`Security Policy URI` 与 `User policy: anonymous|username|certificate`；`Server Certificate: [no certificate]` 表示未配置证书。
- 同时出现 `SecurityPolicy#None` 与 `User policy: username`（策略 URI 为 None）说明凭据可能明文传输。
- `uadiscover -n` 在服务器不支持 FindServersOnNetwork 时输出 `ServiceFault (BadUserAccessDenied ...)` 后报错退出；这是能力缺失而非连接失败。
- `uaread` 对不支持属性返回 `BadAttributeIdInvalid`；会话超时参数被服务器下调时输出 `Requested session timeout ... got ...` 警告。
- 端口关闭：连接拒绝；错误端点路径返回 `BadTcpEndpointUrlInvalid` 或超时。
## 判读要点

- 端点安全策略为 None 或 Security Mode 为 None + 用户名令牌，是 OPC UA 常见弱配置；需确认是否仅用于发现。
- 匿名身份策略开放意味着未认证即可浏览/读取；证书策略存在不代表服务器强制信任。
- `uadiscover -n` 的 BadUserAccessDenied 说明网络发现服务被禁用，但单播发现仍开放。
## 对应检测观测

- 服务端日志：安全策略拒绝、证书验证失败与 StatusCode 折叠行为见 [机制与源码拆解](../OPCUA安全机制/机制与源码拆解.md) 与 [检测映射](../OPCUA安全机制/检测映射.md)。
- 网络层：GetEndpoints/CreateSession/ActivateSession 的连接模式与 TLS 封装流量，可用 tcpdump 捕获后分析，见 [tcpdump基础](../../协议命令卡/tcpdump基础.md)。
- 异常来源的端点发现、匿名会话与大量 Browse 可结合服务端 `securityRejectedSessionCount` 与 `rejectedSessionCount` 判读。
## 相关

- [EtherNetIP.md](EtherNetIP.md)、[BACnet.md](BACnet.md)、[PLC管理面.md](PLC管理面.md)、[OT检测.md](OT检测.md)。
- [OPCUA安全机制](../OPCUA安全机制/README.md)、[协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 asyncua 3.0.0 与本地 OPC UA 仿真服务器靶场实测。
