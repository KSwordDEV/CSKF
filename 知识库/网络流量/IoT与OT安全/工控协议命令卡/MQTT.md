# MQTT 代理主题订阅与发布（R-KALI-254）

- 服务：MQTT 消息代理的主题订阅、发布与 TLS/认证核对 ｜ 端口：1883/tcp（明文）、8883/tcp（TLS）；WebSocket 常见 8083/8084 ｜ 动作：有界订阅、测试消息发布、TLS 订阅、URL 形式连接与 ACL/认证失败判读 ｜ 工具：`mosquitto_sub`、`mosquitto_pub`（Eclipse Mosquitto 2.1.4） ｜ 适用系统与版本：Kali GNU/Linux Rolling 的 mosquitto-clients 2.1.4（MQTT 3.1.1/5.0）；broker 版本与 ACL 由目标决定 ｜ 前提：仅限书面授权的 MQTT/隔离 IoT 靶场；订阅 `#`、发布消息、保留消息和 QoS 2 都会影响 broker/业务，必须在测试主题和可清理范围内执行；凭据不要写入报告 ｜ 占位符：`<BROKER_IP>`、`<PORT>`、`<TOPIC>`、`<COUNT>`、`<MSG>`、`<USER>`、`<PASSWORD>`、`<CA_PEM>` ｜ 证据状态：文档核对

## 明文订阅与发布

`mosquitto_sub -h <BROKER_IP> -p <PORT> -t '<TOPIC>' -v -C <COUNT>`
条件：已确认 broker 属于授权靶场、主题/ACL 允许读取，并需要有限条数观察消息时使用；不要默认订阅 `#`。
作用：订阅指定主题并打印主题名/消息（`-v`）；`-C <COUNT>` 收到指定条数后退出，`-W` 可加超时，`-q` 设置 QoS；无消息可能是 ACL、主题拼写或 broker 无发布，不等于主题不存在。

`mosquitto_pub -h <BROKER_IP> -p <PORT> -t '<TOPIC>' -m '<MSG>' -q 1 -u <USER> -P <PASSWORD>`
条件：仅向授权测试主题发布可识别、可清理的测试消息；`-P` 会把口令放进进程参数/历史，优先使用测试账号。
作用：向 `<TOPIC>` 发布 `<MSG>`，`-q 1` 使用至少一次交付；`-r` 会保留消息并影响后续订阅者（测试后应清理），`-q 2` 可能重复投递；不要把真实业务主题作为测试目标。

`mosquitto_sub -h <BROKER_IP> -p 8883 --cafile <CA_PEM> -t '#' -v -C <COUNT>`
条件：broker 启用 TLS、已有正确 CA 证书，且明确授权读取全部主题时使用；`#` 会接收所有匹配主题，可能包含敏感数据。
作用：经 8883/TLS 订阅 `#`，`--cafile` 校验证书链，`-v`/`-C` 控制输出与退出；主机名不匹配时不要在生产使用 `--insecure`，应修正证书或使用正确主机名。

## URL 形式与认证

`mosquitto_pub -L 'mqtts://<USER>:<PASSWORD>@<BROKER_IP>:8883/<TOPIC>' -m '<MSG>'`
条件：需要用单条 URL 统一 host/port/认证/主题，且只向授权测试主题发布时使用；URL 中口令会出现在进程列表/历史。
作用：`mqtts://` 使用 TLS，默认 8883；`-L` 支持 `mqtt://`/`mqtts://`/`ws://`/`wss://`；发布前核对 topic 与 QoS，测试后清理保留消息与订阅。

## 预期输出与失败分支

- `Connection refused`/超时：broker 未监听、端口/防火墙、TLS 与端口不匹配；先确认 1883/8883，TLS 端口需 `--cafile` 或正确 URL scheme，`-d` 可看握手。
- `Connection Refused: not authorised`/返回码 5：用户名/口令、匿名策略或 ACL 拒绝；不要暴力猜口令，按 broker 配置与账号授权排查。
- 订阅 `#` 无消息：ACL 只允许特定主题、没有发布者或保留消息已清；用已知测试主题做发布/订阅闭环，不能据此断定 broker 为空。
- `mosquitto_pub` 成功但订阅端无消息：QoS/主题通配符、retain/clean session、broker 桥接或 ACL 都可能影响；用 `-d` 和 broker 日志核对。
- 口令泄露：`-P` 与 `-L` URL 会把口令放进 argv/历史；只在授权测试账号使用，测试后清理 shell 历史、日志与抓包。
- 保留消息：`-r` 会让消息留给后续订阅者；测试后向同一主题发布空 retained 消息或按 broker 管理接口清理，不能留下业务可见状态。
- TLS：`--cafile` 需匹配 broker 证书链/主机名；`--insecure` 只用于隔离实验，不能作为生产默认。客户端证书场景需 `--cert`/`--key`，按 broker 要求配置。
- 自动化边界：`mqtt-pwn` 等字典/利用工具未纳入本卡；如使用需单独核对授权、主题字典、并发和 broker 负载。

## 对应检测观测

- broker：连接/订阅/发布日志、ACL 拒绝、认证失败、保留消息变化、会话与客户端 ID；异常 `#` 订阅和短时间大量发布是重点。
- 网络：1883/8883（及 8083/8084）连接、TLS 握手、客户端源地址与频率；`mosquitto_sub`/`mosquitto_pub` 进程与命令行。
- 业务侧：测试主题不应影响生产；若出现配置/保留消息/订阅者变化，应结合 broker 审计与变更记录。
- ATT&CK：服务发现对应 T1046（Network Service Discovery），应用层协议交互对应 T1071（Application Layer Protocol）；本卡只做授权测试主题的订阅/发布，不执行漏洞利用。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未连接真实 broker，未订阅/发布真实主题。
- Eclipse Mosquitto 2.1.4（Kali mosquitto-clients 包）`mosquitto_sub`/`mosquitto_pub` 手册：`-t`/`-v`/`-C`/`-W`/`-q`/`-u`/`-P`/`--cafile`/`-L`/`--insecure`、1883/8883 与 `mqtts` 默认端口；MQTT 3.1.1/5.0 行为以 broker 配置为准。
- MQTT 规范与 Eclipse Mosquitto 文档；Mosquitto 按 Eclipse 公共许可执行；取得 2027-01-01 UTC。
- 仅限书面授权的 MQTT/隔离 IoT 靶场，其他 broker/ACL/TLS 配置需按目标复核。
