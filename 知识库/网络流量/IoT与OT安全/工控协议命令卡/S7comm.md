# S7comm 设备识别（R-OT-02）

服务：S7comm/S7comm-plus ｜ 端口：102/tcp ｜ 动作：读取 CPU 模块、硬件、固件版本与系统名等只读标识 ｜ 工具：`nmap`、`tshark` ｜ 适用系统与版本：S7comm over ISO-on-TCP；nmap 7.99（NSE `s7-info`）、tshark 4.6.9 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<PCAP_FILE>` ｜ 证据状态：靶场实测

## 设备识别

`nmap -Pn -p 102 --script s7-info <TARGET_IP>`
条件：确认 102 端口是否为 S7 并读取模块、硬件、固件与系统名时使用；脚本只发 Setup communication 与 Read SZL 请求。
作用：-p 102 指定 ISO-on-TCP 端口，--script s7-info 读取 SZL 0x0011/0x001c 等只读标识。
`tshark -r <PCAP_FILE> -Y 's7comm' -T fields -e frame.number -e s7comm.header.rosctr -e s7comm.param.func -e _ws.col.Info`
条件：已有抓包时，核对 S7 会话方向与 ROSCTR/功能码时使用。
作用：-Y 只保留 s7comm 报文，提取 rosctr、param.func 与 Info，区分 Job、Userdata 与 Ack_Data。
`tshark -r <PCAP_FILE> -Y 'tpkt && cotp' -T fields -e frame.number -e _ws.col.Info`
条件：需要区分 COTP CR/CC 建立阶段与后续数据阶段时使用。
作用：先过滤连接层 TPKT/COTP，Info 列显示 CR TPDU、CC TPDU 等连接请求与确认。
`tshark -r <PCAP_FILE> -Y 's7comm.param.func==0x00' -T fields -e frame.number -e _ws.col.Info`
条件：需要列出 Userdata 中的 CPU 功能（如 Read SZL）请求时使用。
作用：按 param.func 0x00 过滤 Userdata，Info 列给出 CPU functions 与 SZL ID。
`tshark -r <PCAP_FILE> -Y 's7comm.header.rosctr==3' -T fields -e frame.number -e s7comm.header.rosctr`
条件：需要核对 Ack_Data 响应帧是否成对返回（Setup/Read SZL 的应答）时使用。
作用：按 rosctr 3（Ack_Data）过滤，输出帧号确认响应数量与请求匹配。
## 预期输出与失败分支

- `s7-info` 命中时输出 `Module`、`Basic Hardware`、`Version`、`System Name`、`Module Type` 与 `Plant Identification`；`Version` 形如 `<主>.<次>.<补丁>`。
- 支持 S7comm-plus 的设备若 s7-info 无输出，需注意 s7-info 只覆盖经典 S7comm（TCP 102），PLUS 设备可能同一端口返回不同结构。
- 端口关闭或非 S7 服务：`nmap` 报 `closed`/`filtered`，脚本输出为空；连接被 ACL 重置时无响应。
- 只执行读取类 SZL 请求，不发送写存储区或控制类功能。
## 判读要点

- 模块型号与固件版本用于对照厂商公告与已知漏洞适用性；Plant Identification 为空说明未配置工程名。
- tshark 中 `Ack_Data` 旁若标注 `Malformed Packet`，多为解析器对 SZL 响应字段覆盖不全，需结合原始字节看长度。
- S7 无内建认证（旧型号），读取本身可能泄露工艺信息。
## 对应检测观测

- 网络层：Suricata 自定义规则与整数条件语法参见 [整数条件](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/整数条件.md)。
- 抓包与字段提取参见 [tshark读取](../../协议命令卡/tshark读取.md) 与 [tshark字段提取](../../协议命令卡/tshark字段提取.md)。
- 设备侧访问日志（若有集成的 PLC EWS 审计）可按来源 IP 与 SZL 请求核对。
## 相关

- [Modbus.md](Modbus.md)、[IEC104.md](IEC104.md)、[PLC管理面.md](PLC管理面.md)、[OT检测.md](OT检测.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 nmap 7.991、TShark 4.6.9 与本地 S7comm 仿真端点靶场实测。
