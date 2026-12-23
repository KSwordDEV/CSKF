# DNP3 链路与 Class 0 只读（R-OT-03）

服务：DNP3 ｜ 端口：20000/tcp（或 20000/udp） ｜ 动作：发送链路状态/复位与 Class 0 只读请求，识别 Outstation 与主站 ｜ 工具：Python 标准库 `socket`/`struct`、`tshark`、`xxd` ｜ 适用系统与版本：DNP3 IEEE 1815；Python 3.11+（实测 3.14.8）、tshark 4.6.9 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<PCAP_FILE>` ｜ 证据状态：靶场实测

## 链路层探测

`python3 -c "import socket; s=socket.create_connection(('<TARGET_IP>',20000),timeout=5); s.sendall(bytes.fromhex('056405c9010002003b95')); print(s.recv(1024).hex()); s.close()"`
条件：确认 DNP3 Outstation 响应链路状态请求时使用；帧内目的地址取自占位符约定，示例帧地址对为 1/2。
作用：发送长度 5、控制码 0xC9（Request Link Status）的链路帧，打印十六进制响应。
`python3 -c "import socket; s=socket.create_connection(('<TARGET_IP>',20000),timeout=5); s.sendall(bytes.fromhex('05640cc4010002005740c0c1013c01060673ff')); print(s.recv(1024).hex()); s.close()"`
条件：需要确认 Outstation 是否响应 Class 0 只读请求时使用；功能码 0x01 Read、对象组 60 变体 1。
作用：应用层功能码 0x01（Read）对象组 0x3c/变体 1/限定码 0x06，库级只读，不发送控制或写类功能码。
`python3 -c "import socket; s=socket.create_connection(('<TARGET_IP>',20000),timeout=5); s.sendall(bytes.fromhex('056405c00100020074e3')); print(s.recv(1024).hex()); s.close()"`
条件：需要观察链路复位（Reset of Remote Link）响应以确认 Outstation 地址时使用；控制码 0xC0 仅复位链路状态，不改工艺数据。
作用：发送控制码 0xC0 链路帧，判读响应中的目的/源地址与链路功能码。
`tshark -r <PCAP_FILE> -Y 'dnp3' -T fields -e frame.number -e dnp3.src -e dnp3.dst -e dnp3.ctl -e dnp3.al.func -e _ws.col.Info`
条件：已有 DNP3 抓包时，区分链路功能（Request Link Status、Reset、ACK）与应用读写时使用。
作用：-Y 过滤 dnp3，提取源/目的地址、链路控制码与 app 层功能码，Info 给出功能名。
`tshark -r <PCAP_FILE> -Y 'dnp3.al.func==1' -V | grep -A6 'Application Layer' | head -10`
条件：需要展开应用层 Read 请求的细化对象与限定符时使用。
作用：只取 al.func==1（Read）的应用层解析文本，-V 展开字段细节。
## 预期输出与失败分支

- 链路状态与复位响应为 10 字节十六进制帧，形如 `0564050002000100<CRC>`；控制码 `0x00` 表示 ACK，`dest`/`src` 对应链路地址。
- Class 0 只读若 Outstation 仅回 ACK 而无应用响应，说明需先复位链路或功能被禁用；完整响应应包含功能码 0x81 与响应对象。
- 端口关闭/拒绝：`ConnectionRefusedError` 或超时；非 DNP3 服务返回无法解析的字节。
- 帧 CRC 使用 IEEE 1815 多项式；自算帧若 CRC 错会被 Outstation 丢弃。
## 判读要点

- 链路地址（0–65519）用于点对点寻址，主站与 Outstation 角色由源/目的与 DIR/PRM 位区分。
- 只读 Class 0 返回静态数据点；Class 1/2/3 为事件数据，进一步请求可能触发事件确认流程。
- 不发送功能码 2/4/5（Select/Operate/直接操作）等控制类请求。
## 对应检测观测

- 网络层：Suricata `dnp3` 解析器与规则，字段见 [DNP3字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/DNP3字段.md)。
- 抓包层：tcpdump 捕获与过滤见 [tcpdump基础](../../协议命令卡/tcpdump基础.md)。
- 正常 DNP3 流量以周期轮询为主；异常来源的链路状态/复位 burst 可作为观测点。
## 相关

- [Modbus.md](Modbus.md)、[IEC104.md](IEC104.md)、[测绘与分区.md](测绘与分区.md)、[OT检测.md](OT检测.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Python 3.14.8、TShark 4.6.9 与本地 DNP3 仿真 Outstation 靶场实测。
