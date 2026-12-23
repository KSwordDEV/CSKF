# BACnet 设备与对象发现（R-OT-07）

服务：BACnet/IP ｜ 端口：47808/udp ｜ 动作：用 Who-Is/I-Am 与 ReadProperty 发现设备并读取厂商、对象名、固件与位置等属性 ｜ 工具：`nmap`、`tshark` ｜ 适用系统与版本：BACnet/IP（BVLC + NPDU + APDU）；nmap 7.99（NSE `bacnet-info`）、tshark 4.6.9 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<PCAP_FILE>` ｜ 证据状态：靶场实测

## 设备与属性读取

`nmap -n -Pn -sU -p 47808 --script bacnet-info <TARGET_IP>`
条件：需要向 BACnet 设备发 Who-Is 并按需读取设备属性时使用；-n 避免 UDP 脚本触发 DNS 解析依赖。
作用：-n 禁用反向 DNS，-sU 指定 UDP，-p 47808 指定 BACnet/IP 端口，--script bacnet-info 发 Who-Is 与 ReadProperty。
`nmap -n -Pn -sU -p 47808 <TARGET_IP>`
条件：需要仅确认 47808/udp 是否开放而不发送 BACnet 应用层请求时使用。
作用：-n -Pn 跳过 DNS 与主机发现，-sU 端口扫描，结果可能为 open 或 open|filtered。
`tshark -r <PCAP_FILE> -Y 'bacnet' -T fields -e frame.number -e bvlc.function -e _ws.col.Info`
条件：已有 BACnet 抓包时，区分 BVLC 功能与 APDU 服务（Who-Is、ReadProperty、COV 通知）时使用。
作用：-Y 过滤 bacnet，提取 bvlc.function 与 Info 中的服务名与对象标识。
`tshark -r <PCAP_FILE> -Y 'bacapp.property_identifier' -T fields -e frame.number -e bacapp.confirmed_service -e bacapp.property_identifier`
条件：需要按 ReadProperty 请求的属性标识（对象标识、厂商号、固件、位置等）过滤时使用。
作用：bacapp.property_identifier 为属性号，confirmed_service 显示 readProperty 等服务类型。
`tshark -r <PCAP_FILE> -Y 'bacapp.objectIdentifier || bacapp.vendor_identifier' -T fields -e frame.number -e bacapp.objectIdentifier -e bacapp.vendor_identifier`
条件：需要从复杂确认/确认响应中读取对象标识与厂商号字段时使用。
作用：按 bacapp 解码出的对象标识与厂商号字段过滤，避免手工解析 BER 标签。
## 预期输出与失败分支

- `bacnet-info` 输出 `Vendor ID`、`Vendor Name`、`Object-identifier`、`Firmware`、`Application Software`、`Object Name`、`Model Name`、`Description` 与 `Location`。
- 端口过滤或设备只响应广播 Who-Is 时单播无结果：`nmap` 显示 `open|filtered`，需改为广播地址或抓包看 I-Am。
- 设备未实现某些属性时对应字段为空；脚本只发送 Who-Is 与 ReadProperty，不改写 Present_Value。
- WSL/容器内 netns 跑 `bacnet-info` 时若缺少 `-n` 可能触发脚本断言失败；无线程或桥接 UDP 时也会失败。
## 判读要点

- Object-identifier 低 22 位为设备实例号，是 BACnet 网络中的唯一设备标识。
- Vendor ID 与 Model Name、Firmware 对应楼控设备型号与版本，用于漏洞适用性评估。
- BACnet 无认证（BACnet/SC 除外），依赖网络分区；只做 ReadProperty，不写 Present_Value 或 TimeSynchronization。
## 对应检测观测

- 网络层：Suricata 可用 `bacnet` 解析器编写 Who-Is/ReadProperty 规则，配置方法见 [Suricata配置](../../协议命令卡/Suricata配置.md)。
- 抓包层：tshark 过滤与字段参见 [tshark字段提取](../../协议命令卡/tshark字段提取.md)。
- 非常规源地址的 Who-Is 广播、批量 ReadProperty 与 COV 订阅为可观测异常。
## 相关

- [OPCUA.md](OPCUA.md)、[Modbus.md](Modbus.md)、[测绘与分区.md](测绘与分区.md)、[OT检测.md](OT检测.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 nmap 7.991、TShark 4.6.9 与本地 BACnet/IP 仿真设备靶场实测。
