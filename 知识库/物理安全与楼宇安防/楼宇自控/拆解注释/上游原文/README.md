# 楼宇自控拆解注释上游原文说明

本目录归档 [门禁控制器与HVAC映射.md](../门禁控制器与HVAC映射.md) 所依据的开源上游原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交/标签 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `bacnet-stack/` | `bacnet-stack/bacnet-stack`，<https://github.com/bacnet-stack/bacnet-stack> | 标签 `bacnet-stack-1.8.0`，提交 `2b3179bee7699482a88a0638dd4bf514213d5acc` | 仓库整体 GPL-2.0-or-later WITH GCC-exception-2.0（`bacnet-stack/README.md` L55-L73）；本目录所引 `access_door.c`/`ao.c`/`ai.c`/`device.c` 文件头为 MIT | 独立归档，不并入自写 MIT 内容；仅作对象属性/写权限静态拆解 |
| `libmodbus/` | `stephane/libmodbus`，<https://github.com/stephane/libmodbus> | 标签 `v3.2.0`，提交 `a9b025d12289855490b10d77461c99e001abfc0f` | LGPL-2.1-or-later（`libmodbus/COPYING.LESSER`） | 独立归档，不并入自写 MIT 内容；仅作 Modbus 功能码与 MBAP/API 静态摘录 |

## 文件说明

- `bacnet-stack/src/bacnet/basic/object/access_door.c`：`Access_Door` 必需/可选/可写属性、`Access_Door_Write_Property` 对 `present-value`（优先级 6 保留）与 `out-of-service` 约束下的状态写入。
- `bacnet-stack/src/bacnet/basic/object/ao.c`：`Analog_Output` 属性表、`Analog_Output_Present_Value_Write`/`Relinquish` 的优先级/范围/Out_Of_Service 与物理写回调。
- `bacnet-stack/src/bacnet/basic/object/ai.c`：`Analog_Input` 属性与只读 `present-value`/`units`/`cov-increment`。
- `bacnet-stack/src/bacnet/basic/object/device.c`：Device 对象必需/可选/可写属性与版本/型号/对象列表读取编码。
- `libmodbus/src/modbus.h`：Modbus 功能码常量与读写字数限制。
- `libmodbus/src/modbus.c`：`modbus_read_registers`/`modbus_write_register`/`modbus_write_registers` 等客户端 API。
- `libmodbus/src/modbus-tcp.c`：MBAP 事务号/协议号/长度/单元号构造与响应校验。

## 排除范围与校验

未复制协议栈其余对象、测试、构建脚本、示例二进制与 Wireshark/厂商点表；单文件均小于 5 MB。`bacnet-stack` 整体为 GPL-with-exception、`libmodbus` 为 LGPL-2.1-or-later，均保留许可文本并独立归档，不并入自写 MIT 内容。

复验方式：在本目录运行 `Get-FileHash -Algorithm SHA256` 逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
