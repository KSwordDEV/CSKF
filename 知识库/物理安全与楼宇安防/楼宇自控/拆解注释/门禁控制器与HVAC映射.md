# 门禁控制器与 HVAC/BA 集成点映射（R-DEEP-153）

## 1. 标题与范围

本文对应 `RED-HANDOFF.md` 的 R-DEEP-153，连接门禁检测映射 [门禁控制器检测映射.md](../../门禁与智能锁/检测映射/门禁控制器检测映射.md)（B-DEEP-098）与 OT 集成基线（R-OT-01），从 bacnet-stack 对象实现与 libmodbus 协议层拆解“BACnet 对象 → 门/空调物理点”“BACnet ↔ Modbus 网关”的映射关系，并给出默认凭据与固件版本的文件/配置核对方向。不涉及任何厂商默认口令清单、口令尝试或生产设备写操作；示例地址只用回环/私网/文档网段。BACnet 标准正文（ASHRAE 135）与 Modbus 规范正文未归档，机制取自固定提交源码；BACnet/Modbus 网关内部点表由厂商配置决定，**映射细节写卡时按实际设备点表核对**。证据状态：**文档核对**。

## 2. 集成点映射总览

| 物理/子系统 | BACnet 对象类型（Wireshark 表） | 典型属性/只读线索 | 对应 Modbus 常见载体（需按点表核对） |
| --- | --- | --- | --- |
| 门禁控制器/门 | `Access Door`（type 30，见 `BACnetObjectType` 与 `access_door.c`） | `present-value`(85)、`door-status`(231)、`lock-status`(233)、`door-alarm-state`(226)、`out-of-service`(81)、`priority-array`(87) | 网关常映射为线圈（FC01/05/0F）或保持寄存器（FC03/06/10）位域 |
| 空调冷/热水阀、风阀、执行器 | `Analog Output`（type 1） | `present-value`(85)、`units`、`priority-array`(87)、`relinquish-default`、`out-of-service`(81) | 保持寄存器 4xxxx（FC03/06/10）或线圈 |
| 温度/湿度/压差/流量传感器 | `Analog Input`（type 0） | `present-value`(85)、`units`、`cov-increment`、`out-of-service`(81) | 输入寄存器 3xxxx（FC04）或保持寄存器 |
| 风机/泵启停、阀门开关 | `Binary Output` / `Binary Input` | `present-value`、`priority-array`、`out-of-service` | 线圈 0xxxx（FC01/05/0F）或离散输入 1xxxx（FC02） |
| 房间设定值/模式/时间表 | `Analog Value` / `Binary Value` / `Multi-state Value` | `present-value`、`priority-array`（若可命令） | 保持寄存器（FC03/06/10） |
| 控制器自身资产 | `Device`（type 8） | `firmware-revision`(44)、`model-name`(70)、`vendor-identifier`(120)、`object-list`、`device-address-binding` | 网关/控制器 Web 或 Modbus 设备信息寄存器 |

Wireshark 对象类型枚举在 `packet-bacapp.c` 的 `BACnetObjectType`（[packet-bacapp.c L3538-L3552](../上游原文/wireshark/epan/dissectors/packet-bacapp.c#L3538-L3552) 可见 `analog-input`、`analog-output` 等）；属性号表见 [packet-bacapp.c L4244-L4431](../上游原文/wireshark/epan/dissectors/packet-bacapp.c#L4244-L4431)。上表的“典型载体”是楼控行业常见做法，**不是源码中的固定映射**：实际对应关系必须读取网关工程文件/点表，并在只读核对时用 BACnet 对象列表与 Modbus 寄存器表交叉验证。

## 3. 代码拆解：Access Door 对象

`access_door.c` 的属性清单（[access_door.c L31-L68](上游原文/bacnet-stack/src/bacnet/basic/object/access_door.c#L31-L68)）：

- 必需属性含 `present-value`、`status-flags`、`event-state`、`reliability`、`out-of-service`、`priority-array`、`relinquish-default`、`door-pulse-time`、`door-extended-pulse-time`、`door-open-too-long-time`、`current-command-priority`。
- 可选属性含 `door-status`(231)、`lock-status`(233)、`secured-status`、`door-unlock-delay-time`、`door-alarm-state`(226)。
- 可写清单 `Writable_Properties[]`（L64-L68）**仅** `PROP_PRESENT_VALUE`、`PROP_OUT_OF_SERVICE`、`PROP_DOOR_STATUS`、`PROP_LOCK_STATUS`、`PROP_DOOR_ALARM_STATE`；其余属性写请求在 `Access_Door_Write_Property`（[access_door.c L607-L746](上游原文/bacnet-stack/src/bacnet/basic/object/access_door.c#L607-L746)）中返回 `WRITE_ACCESS_DENIED`（L723-L739）或 `UNKNOWN_PROPERTY`（L740-L743）。

```c
/* access_door.c L641-L662（省略部分错误处理） */
case PROP_PRESENT_VALUE:
    status = write_property_type_valid(wp_data, &value, BACNET_APPLICATION_TAG_ENUMERATED);
    if (status) {
        /* Command priority 6 is reserved for use by Minimum On/Off
           algorithm and may not be used for other purposes in any object. */
        status = Access_Door_Present_Value_Set(wp_data->object_instance,
            (BACNET_DOOR_VALUE)value.type.Enumerated, wp_data->priority);
        if (wp_data->priority == 6) {
            wp_data->error_class = ERROR_CLASS_PROPERTY;
            wp_data->error_code = ERROR_CODE_WRITE_ACCESS_DENIED;
        } else if (!status) { ... VALUE_OUT_OF_RANGE ... }
    } else { /* NULL → Access_Door_Present_Value_Relinquish(...) */ }
```

**门禁相关语义与观测要点**：

- `present-value` 为枚举型门状态（如门开/关/锁闭等，枚举定义以标准/实现为准），可按优先级写入并可用 NULL 卸载；`priority == 6` 被保留给 Minimum On/Off 算法，写入直接返回 `WRITE_ACCESS_DENIED`（L646-L658）。
- `door-status`、`lock-status`、`door-alarm-state` **仅在 `out-of-service` 为真时允许写入**（L684-L722）；设备在线时对这些状态写会被拒绝。因此生产日志中若出现对门状态属性的写请求，要么是 `out_of_service=TRUE` 的维护态，要么是探测/错误客户端——这是高价值审计线索。
- 门对象值变化可能触发下游联动（消防/报警/视频/门禁平台）；观察“写门状态或把门对象置 `out-of-service` 再改状态”的组合，比单看一条 WriteProperty 更有判别力。门禁控制器本身协议（Wiegand、OSDP、RS-485、厂商管理口）与检测映射见 [门禁控制器检测映射.md](../../门禁与智能锁/检测映射/门禁控制器检测映射.md)。

## 4. 代码拆解：HVAC 的 Analog Output / Analog Input

`ao.c` 的必需/可选属性见 [ao.c L69-L104](上游原文/bacnet-stack/src/bacnet/basic/object/ao.c#L69-L104)：必需含 `present-value`、`priority-array`、`relinquish-default`、`units`、`out-of-service`、`current-command-priority`，可选含 `min-pres-value`、`max-pres-value`、`cov-increment`、`description`、`reliability`；可写清单含 `present-value`、`out-of-service`、`units`、`cov-increment`、`min/max-pres-value`、`object-name`、`description`。

`Analog_Output_Present_Value_Write`（[ao.c L471-L528](上游原文/bacnet-stack/src/bacnet/basic/object/ao.c#L471-L528)）把写入条件集中在一段布尔判断：

```c
if ((priority >= 1) && (priority <= BACNET_MAX_PRIORITY) &&
    isgreaterequal(value, pObject->Min_Pres_Value) &&
    islessequal(value, pObject->Max_Pres_Value)) {
    if (priority != 6) {
        old_value = Analog_Output_Present_Value(object_instance);
        Analog_Output_Present_Value_Set(object_instance, value, priority);
        if (pObject->Out_Of_Service) {
            /* The physical point ... is not in service. This means that changes to
               the Present_Value property are decoupled from the physical output ... */
        } else if (Analog_Output_Write_Present_Value_Callback) {
            new_value = Analog_Output_Present_Value(object_instance);
            Analog_Output_Write_Present_Value_Callback(object_instance, old_value, new_value);
        }
        status = true;
    } else { WRITE_ACCESS_DENIED }
} else { VALUE_OUT_OF_RANGE }
```

**暖通空调相关语义与观测要点**：

- 优先级必须 1–16 且不等于 6；数值必须在 `Min_Pres_Value`–`Max_Pres_Value` 之间，否则返回 `VALUE_OUT_OF_RANGE`；卸载路径 `Analog_Output_Present_Value_Relinquish_Write`（[ao.c L539-L583](上游原文/bacnet-stack/src/bacnet/basic/object/ao.c#L539-L583)）同样拒绝优先级 6。
- `Out_Of_Service == FALSE` 且注册了 `Analog_Output_Write_Present_Value_Callback` 时，写入 Present_Value 会触发回调驱动物理输出（阀位/风门/频率给定）。**这是 BACnet 写入直接影响生产空调的代码路径**：任何对 `out-of-service=FALSE` 的 AO `present-value` 的改写在授权核对中都必须视为物理控制操作；反之 `out-of-service=TRUE` 只改内存值，常被调试/仿真使用，但“临时把 AO 置 out-of-service”本身也应是审计事件。
- `ai.c` 的 `Analog_Input`（[ai.c L42-L55](上游原文/bacnet-stack/src/bacnet/basic/object/ai.c#L42-L55)、读处理 L1444-L1490）只读 `present-value`/`units`/`cov-increment`；输入对象的数值通常来自传感器采样，若在日志中看到未授权主机订阅其 COV（`subscribeCOVProperty`），可推断为室内环境/运行状态采集。

## 5. 代码拆解：Device 对象与版本/资产核对

`device.c` 的 `Device_Properties_Required`（[device.c L1371-L1395](上游原文/bacnet-stack/src/bacnet/basic/object/device.c#L1371-L1395)）把设备身份与版本属性全部列为必需：`vendor-name`、`vendor-identifier`、`model-name`、`firmware-revision`、`application-software-version`、`protocol-version`/`revision`、`protocol-services-supported`、`protocol-object-types-supported`、`object-list`、`device-address-binding`、`database-revision`；可选含 `serial-number`（L1410）、`location`、`description`、`active-cov-subscriptions`（L1409）。读取编码在 `Device_Property_Read`/`Device_Read_Property` 分支（[device.c L3220-L3348](上游原文/bacnet-stack/src/bacnet/basic/object/device.c#L3220-L3348)）：`VENDOR_IDENTIFIER` 编码为 Unsigned、`MODEL_NAME`/`FIRMWARE_REVISION`/`APPLICATION_SOFTWARE_VERSION` 编码为字符串、`PROTOCOL_VERSION` 为 Unsigned、`OBJECT_LIST` 用 `bacnet_array_encode` 按数组索引分段。

- 资产核对：只读读取 `model-name`(70)、`firmware-revision`(44)、`application-software-version`(12)、`vendor-identifier`(120)、`serial-number`(372)、`object-list`、`device-address-binding`，即可得到控制器型号/固件与所挂对象清单（门/空调/传感器数量）。Wireshark 属性号表见 [packet-bacapp.c L4244-L4431](../上游原文/wireshark/epan/dissectors/packet-bacapp.c#L4244-L4431)；这些只读命令见 [BACnet只读发现.md](../../命令卡/BACnet只读发现.md)。
- 权限注意：`device.c` 的 `Writable_Properties[]` 包含 `object-identifier`、`object-name`、`system-status`、`vendor-identifier`、`model-name`、`location`、`description`、`apdu-timeout`、`apdu-retries`、`utc-offset` 等（[device.c L1439-L1464](上游原文/bacnet-stack/src/bacnet/basic/object/device.c#L1439-L1464)）。改名/改 `location`/改 APDU 超时属于**写操作**，可造成资产台账漂移或后续请求超时；本批次不执行，仅把“Device 对象非工程写入”纳入异常写监测。

## 6. BACnet–Modbus 网关映射核对

网关在 BACnet 侧表现为一个或多个 BACnet Device/对象，在 Modbus 侧表现为 RTU/TCP 从站寄存器；两侧对象并非同构，需要点表。libmodbus 给出的协议面：

- 功能码（[modbus.h L62-L74](上游原文/libmodbus/src/modbus.h#L62-L74)）：`0x01/0x02` 读线圈/离散输入、`0x03/0x04` 读保持/输入寄存器、`0x05/0x06` 写单线圈/单寄存器、`0x0F/0x10` 写多线圈/多寄存器、`0x11` 报告从站 ID、`0x16` 掩码写、`0x17` 读写多寄存器；广播地址 `0`（L76）。只读核对用 `0x01`–`0x04`/`0x11`，`0x05/0x06/0x0F/0x10/0x16` 为写入。
- Modbus/TCP MBAP 头（[modbus-tcp.c L106-L135](上游原文/libmodbus/src/modbus-tcp.c#L106-L135)、L160-L174）：事务号 2 字节（请求/响应匹配，L207-L216 校验）、协议号 2 字节固定 0（L218-L223）、长度 2 字节（=后续字节数，L165-L174）、单元号 1 字节 + 功能码 + 地址 + 数量。Wireshark 对应 `mbtcp` 解析器（本目录归档 `packet-mbtcp.c`）。
- 读写 API：`modbus_read_registers`(FC03)（[modbus.c L1596-L1620](上游原文/libmodbus/src/modbus.c#L1596-L1620)）、`modbus_read_input_registers`(FC04)（L1621 起）、`modbus_write_register`(FC06)（L1688 起）、`modbus_write_registers`(FC10)（L1762 起）；写入函数一旦被网关/集成服务调用就会改变下游设备设定或线圈状态。
- **映射要点**：常见做法是把 BACnet `AI/AV` 映射到 Modbus 输入/保持寄存器（只读或读写）、`AO/BO/BV` 映射到保持寄存器/线圈（读写）、把 `Access Door` 状态映射到线圈或寄存器位。寄存器地址偏移（0 基/1 基/40001 基）、字序（大端/字交换）、缩放（×10/×100）、单位与读写权限**完全取决于网关配置**。核对步骤：先以只读方式导出网关点表/工程文件（离线副本）→ 对照 BACnet `object-list` 与 `object-identifier` → 用只读 Modbus 功能码抽查若干寄存器 → 标记出与门禁/消防/空调关键点相关的可写寄存器；不要在生产上用写入测试来确认映射。IT/OT 边界与网关访问控制可参考既有 [Modbus.md](../../../网络流量/IoT与OT安全/工控协议命令卡/Modbus.md)。

## 7. 默认凭据、固件版本与配置核对方向

源码仓库不含厂商默认口令，不能也不应从本文生成默认凭据字典。核对方向：

1. **固件/版本**：从 BACnet `firmware-revision`/`model-name`/`vendor-identifier`（只读）与控制器 Web/串口管理界面读取版本，与厂商安全公告、资产台账比对；网关/门禁控制器管理口常独立于 BACnet 对象维护版本，需要单独盘点。Wireshark `bacapp.*` 可离线从抓包提取。
2. **默认凭据风险面**：默认口令通常存在于厂商 Web 管理页、Telnet/SSH/串口控制台、网关配置工具或云平台，而不是 BACnet 协议本身（BACnet/IP 无内建用户认证）。核对方法：确认设备是否仍保留出厂口令、是否启用强制改密/锁定策略、是否存在未被防火墙限制的管理端口；仅在自有/书面授权设备上按厂商文档验证，禁止对生产设备批量尝试或使用第三方默认口令库喷洒。
3. **配置基线**：BACnet Device 的 `object-name`/`location`/`description` 是否被非工程改动、网关 Modbus 单元号与 BACnet 实例号映射是否与台账一致、门禁对象 `out-of-service` 是否被长期置位、`priority-array` 是否被低优先级常驻值占用（导致上层控制被覆盖）、COV 订阅列表是否异常膨胀。
4. **日志关联**：BACnet 写事件（`confirmed_service==15/16`）与 Modbus 写功能码（05/06/0F/10）出现的时间窗若对应门禁放行异常或空调设定突变，应按网关两侧源 IP、事务号/调用 ID、对象/寄存器与操作账号关联；门禁控制器检测面见 [门禁控制器检测映射.md](../../门禁与智能锁/检测映射/门禁控制器检测映射.md)。

## 8. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 门禁对象状态被写或置 out-of-service | BACnet `confirmed_service==15`，目标 `objectType=30`（Access Door），`property_identifier` 为 85/81/231/233/226；随后 SimpleACK 或 Error（`WRITE_ACCESS_DENIED`） | 门禁平台联动、维护旁路、系统初始化会合法改状态；需核对操作人、变更单与旁路审批 | 写卡时核对 |
| 空调 AO 设定值/超出范围写 | `confirmed_service==15`、`objectType==1`、`property_identifier==85`、`priority` 非 6、数值在 Min/Max 内；异常源 IP 与高频变化 | 群控/时间表/温控优化会持续写入 AO；关注非工程主机、非工作时段、优先级抢占或全量对象扫描 | 写卡时核对 |
| 门状态字段未置 out-of-service 却收到写请求 | BACnet Error 响应 `WRITE_ACCESS_DENIED`（对 `door-status`/`lock-status`/`door-alarm-state` 的写，access_door.c L684-L721） | 调试工具误操作、逻辑控制器配置错误也会触发；单独一条拒绝不等于攻击成功，但与不正常源主机组合提示探测 | 写卡时核对 |
| Modbus 未授权写或异常主站 | 网关/串口侧抓包 `mbtcp` 功能码 `05/06/0F/10/16`、单元号、寄存器范围、事务号；源 IP/串口占用 | 合法 BMS/网关轮询也读写寄存器；需按主站白名单、寄存器读数范围与时间窗判断 | 写卡时核对 |
| 网关点表/映射与基线不一致 | 网关配置备份的哈希/差异、BACnet `object-list` 与 Modbus 寄存器表差异、`device-address-binding` 变化 | 调试改点、设备更换、工程变更会改映射；需对照变更记录 | 写卡时核对 |
| 默认口令尝试/管理口暴露 | 控制器/网关 Web、SSH/Telnet、串口的登录失败日志、管理端口扫描记录、固件版本与公告比对 | 运维学习/配置常出现登录失败；仅凭端口开放或旧固件不能认定被入侵 | 写卡时核对 |

核对清单：测试只对自有/授权仿真或隔离台架执行；记录 BACnet `vendor-identifier`/`model-name`/`firmware-revision`、`object-list`、门/空调对象与属性基线；导出并离线保存网关点表与 Modbus 寄存器表，标注可写寄存器；检查门禁对象 `out-of-service` 状态与旁路审批；审查管理口暴露面与默认口令策略（不尝试生产口令）；不保存真实住户/门禁事件数据。BACnet/Modbus 标准条款号、厂商点表语义、ATT&CK ID 与 R-OT-01 控制项编号写卡时核对。

## 9. 来源与许可

- 来源项目：bacnet-stack，<https://github.com/bacnet-stack/bacnet-stack>；固定标签 `bacnet-stack-1.8.0`，提交 `2b3179bee7699482a88a0638dd4bf514213d5acc`；取得时间 2026-12-24；许可 GPL-2.0-or-later WITH GCC-exception-2.0（仓库整体与多数源文件，见 [bacnet-stack/README.md](上游原文/bacnet-stack/README.md) L55-L73）；本目录引用的 `access_door.c`、`ao.c`、`ai.c`、`device.c` 文件头为 MIT（各文件 L6-L8 的 SPDX 行）。引用文件：`src/bacnet/basic/object/access_door.c`、`ao.c`、`ai.c`、`device.c`。
- 来源项目：Wireshark，<https://github.com/wireshark/wireshark>；固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`；取得时间 2026-12-24；许可 GPL-2.0-or-later（引用 `packet-bacapp.c`、`packet-mbtcp.c`，在 [../上游原文/wireshark/COPYING](../上游原文/wireshark/COPYING) 保留许可文本）。
- 来源项目：libmodbus，<https://github.com/stephane/libmodbus>；固定标签 `v3.2.0`，提交 `a9b025d12289855490b10d77461c99e001abfc0f`；取得时间 2026-12-24；许可 LGPL-2.1-or-later（[libmodbus/COPYING.LESSER](上游原文/libmodbus/COPYING.LESSER)）。引用文件：`src/modbus.h`、`src/modbus.c`、`src/modbus-tcp.c`。
- 上游原文说明与校验：[README.md](README.md)、[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。未取得材料：ASHRAE 135、Modbus Application Protocol/Implementation Guide 正文与厂商网关点表/默认口令文档；未执行 BACnet/Modbus 写操作或仿真台实测。非 MIT 的 GPL 源码（bacnet-stack、Wireshark）与 LGPL 源码（libmodbus）独立归档，不并入自写 MIT 内容；本文自写部分采用 MIT 许可。证据状态：**文档核对**。
