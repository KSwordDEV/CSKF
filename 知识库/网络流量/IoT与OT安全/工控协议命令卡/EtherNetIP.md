# EtherNet/IP ListIdentity 与设备识别（R-OT-06）

服务：EtherNet/IP（CIP） ｜ 端口：44818/tcp、44818/udp ｜ 动作：发送 ListIdentity 请求识别设备类型、厂商、产品名、序列号与状态，并用 tshark 解析 CIP 响应 ｜ 工具：`nmap`、`nc`、`xxd`、`tshark` ｜ 适用系统与版本：EtherNet/IP CIP；nmap 7.99（NSE `enip-info`）、netcat、tshark 4.6.9 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<PCAP_FILE>` ｜ 证据状态：靶场实测

## ListIdentity 与服务识别

`nmap -Pn -p 44818 --script enip-info <TARGET_IP>`
条件：需要识别 EtherNet/IP 设备并读取厂商、设备类型、产品名、序列号与状态时使用；脚本只发 ListIdentity。
作用：-p 44818 指定 EtherNet/IP 显式消息端口，--script enip-info 发送 0x63 ListIdentity 并解析 Identity Item。
`printf '63000000000000000000000000000000c1debed100000000' | xxd -r -p | nc -w 3 <TARGET_IP> 44818 | xxd -p`
条件：需要用原始帧单独确认 ListIdentity 是否响应，并观察无封装头时响应长度时使用。
作用：构造 24 字节 ENIP 封装头：命令 0x0063、长度 0、会话 0、状态 0、上下文 0，发送后以十六进制打印响应。
`tshark -r <PCAP_FILE> -Y 'enip' -T fields -e frame.number -e enip.command -e enip.status -e _ws.col.Info`
条件：已有抓包时，区分 ListIdentity、RegisterSession 等命令与状态码时使用。
作用：-Y 过滤 enip，提取 command、status 与 Info 列的命令名。
`tshark -r <PCAP_FILE> -Y 'enip.command==0x0063' -T fields -e frame.number -e enip.lir.vendor -e enip.lir.name -e enip.lir.state`
条件：需要从 ListIdentity 响应中提取厂商 ID、产品名与状态字段时使用。
作用：enip.lir.* 为 ListIdentity Reply 字段，vendor 为厂商号，name 为产品名，state 为设备状态。
`tshark -r <PCAP_FILE> -Y 'cip' -T fields -e frame.number -e cip.service -e _ws.col.Info`
条件：抓包包含已建立的 CIP 会话时，核对服务码与请求/响应类型时使用。
作用：过滤 cip 层，提取服务码与 Info；仅做离线判读，不发送 CIP 写服务。
## 预期输出与失败分支

- `enip-info` 输出 `type`、`vendor`、`productName`、`serialNumber`、`productCode`、`revision`、`status`、`state` 与 `deviceIp`。
- 原始 ListIdentity 响应的封装头以 `6300` 开头，`status` 为 `00000000` 表示成功，数据段长度由偏移 2–3 字节给出。
- 设备只支持 UDP 44818 广播发现时 TCP 无响应；`nmap` 报 `filtered`/`closed`，可改用 `-sU -p 44818`。
- 端口关闭或拒绝：连接被重置或超时；非 ENIP 服务返回不可解析数据。
## 判读要点

- `vendor` 编号与 `productName`、`revision` 用于对照厂商 EDS 文件与已知漏洞。
- `state` 低 4 位表示设备状态（运行/停止等），`status` 位标志可反映故障或冗余状态。
- ListIdentity 为无认证发现请求；CIP 会话建立后的服务请求需另行授权。
## 对应检测观测

- 网络层：Suricata `enip` 解析器与 CIP 字段，字段见 [ENIP与CIP字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/ENIP与CIP字段.md)。
- 抓包层：ENIP 流量的会话建立与命令序列见 [tshark读取](../../协议命令卡/tshark读取.md)。
- 外部主机的 ListIdentity 扫描或异常 RegisterSession 可作为告警观测点。
## 相关

- [PLC管理面.md](PLC管理面.md)、[Modbus.md](Modbus.md)、[测绘与分区.md](测绘与分区.md)、[OT检测.md](OT检测.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 nmap 7.991、TShark 4.6.9 与本地 ENIP 仿真端点靶场实测。
