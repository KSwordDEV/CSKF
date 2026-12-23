# Modbus/TCP 版本与单元标识读取（R-OT-01）

服务：Modbus/TCP ｜ 端口：502/tcp ｜ 动作：用 NSE 与 Python 客户端识别从站单元 ID、设备标识与寄存器只读数据 ｜ 工具：`nmap`、`pymodbus`、`tshark` ｜ 适用系统与版本：Modbus/TCP 502/tcp；nmap 7.99（NSE `modbus-discover`）、pymodbus 3.16.3、tshark 4.6.9 ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作 ｜ 占位符：`<TARGET_IP>`、`<UNIT_ID>`、`<PCAP_FILE>` ｜ 证据状态：靶场实测

## 只读识别与寄存器读取

`nmap -Pn -p 502 --script modbus-discover <TARGET_IP>`
条件：确认 502 端口是否开放并从从站读取 Slave ID 与设备标识时使用；只发送功能码 0x11 与 0x2B 只读请求。
作用：-Pn 跳过主机发现，-p 502 指定端口，--script 调用 modbus-discover 发送 Report Slave ID 与 Read Device Identification。
`python3 -c "from pymodbus.client import ModbusTcpClient; c=ModbusTcpClient('<TARGET_IP>', port=502, timeout=3); print(c.connect()); r=c.read_holding_registers(0, count=4, device_id=<UNIT_ID>); print(r.isError(), r.registers); r=c.read_input_registers(0, count=4, device_id=<UNIT_ID>); print(r.isError(), r.registers); c.close()"`
条件：需要按单元 ID 读取保持寄存器与输入寄存器来判断数据模型时使用；<UNIT_ID> 即从站单元号。
作用：依次调用 read_holding_registers 与 read_input_registers，count=4 读取 4 个 16 位寄存器，isError() 判断异常响应。
`python3 -c "from pymodbus.client import ModbusTcpClient; c=ModbusTcpClient('<TARGET_IP>', port=502, timeout=3); print(c.read_coils(0, count=4, device_id=<UNIT_ID>).bits); print(c.read_discrete_inputs(0, count=4, device_id=<UNIT_ID>).bits); c.close()"`
条件：需要只读线圈与离散输入状态时使用；返回位列表，按位偏移判读。
作用：read_coils 读线圈，read_discrete_inputs 读离散输入，count=4 对应 4 个地址位。
`nice -n 10 tshark -r <PCAP_FILE> -Y 'modbus.func_code==43' -T fields -e frame.number -e modbus.mei -e modbus.object_id -e modbus.object_str_value`
条件：已有 Modbus 流量抓包时，提取 Read Device Identification 响应中的对象值用于资产归属时使用。
作用：-Y 按显示过滤只保留功能码 43，-T fields 逐字段输出 MEI、对象 ID 与对象字符串值。
`tshark -r <PCAP_FILE> -Y 'modbus.func_code>=5 && modbus.func_code<=16' -T fields -e frame.number -e modbus.func_code`
条件：需要核查抓包中是否存在写线圈/写寄存器功能码（5–16）时使用；无输出表示只有只读请求。
作用：按功能码区间过滤写类请求，输出帧号与功能码，避免对生产从站执行写操作。
## 预期输出与失败分支

- `modbus-discover` 命中时输出 `sid 0x<UNIT_ID>:`，后随 `Slave ID data:` 与 `Device identification:` 字符串；设备不支持 0x2B 时只显示 Slave ID 或提示无设备标识。
- `pymodbus` 连接成功打印 `True`；寄存器读取返回 `False` 与整数列表；非法地址返回 `ExceptionResponse`，`isError()` 为 `True`。
- 端口关闭或主站静默：`nmap` 报 `filtered`/`closed`，连接超时；写功能码过滤应无输出。
- 不发送功能码 6/16 等写操作，也不做未授权的地址递增扫描。
## 判读要点

- Slave ID 文本与设备标识可对应厂商、型号与固件版本，是 OT 资产归属的起点。
- 读请求均匀、无写功能码说明当前流量为只读采集；出现写功能码需核对是否为工艺操作。
- Modbus 无内建认证，依赖网络分区与网关控制访问，只读本身也需授权。
## 对应检测观测

- 网络层：Suricata `modbus` 解析器与规则，字段见 [Modbus字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/Modbus字段.md)。
- 抓包层：tshark 显示过滤与字段提取见 [tshark字段提取](../../协议命令卡/tshark字段提取.md)。
- 对照 OPC UA 与 MQTT 的检测映射见 [OPCUA检测映射](../OPCUA安全机制/检测映射.md) 与 [Mosquitto检测映射](../Mosquitto消息代理解析与ACL边界/检测映射.md)。
## 相关

- [S7comm.md](S7comm.md)、[DNP3.md](DNP3.md)、[OT检测.md](OT检测.md)、[安全边界.md](安全边界.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## 来源与许可

- 项目自行补写，MIT 许可；命令依据 nmap 7.991、pymodbus 3.16.3、TShark 4.6.9 与本地 Modbus 仿真从站靶场实测。
