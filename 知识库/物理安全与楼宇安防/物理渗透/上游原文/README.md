# 物理渗透上游原文说明

本目录归档 [USB与遥控入口.md](../命令卡/USB与遥控入口.md) 所依据的开源上游原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交/标签 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `facedancer/` | `greatscottgadgets/facedancer`，<https://github.com/greatscottgadgets/facedancer> | `98790aa1b70785b235bfb2a39344c128a7c24ba9` | BSD-3-Clause（`facedancer/LICENSE`） | 独立归档，不并入自写 MIT 内容；仅作 USB HID/MSC 描述符与模拟设备机制静态摘录 |
| `rtl_433/` | `merbanan/rtl_433`，<https://github.com/merbanan/rtl_433> | 标签 `25.12`，提交 `ea7d504877df751a202432d47dbb0c425ab0a93c` | GPL-2.0-or-later（`rtl_433/COPYING`） | 独立归档，不并入自写 MIT 内容；GPL 源码仅作只接收解码器与帧结构核对，不作衍生分发 |

## 文件说明

- `facedancer/facedancer/classes/hid/descriptor.py`：`_hid_item_generator` 短项编码、`HIDReportDescriptor` 字段拼装，对应 USB HID 1.1 报告描述符。
- `facedancer/facedancer/devices/keyboard.py`：USB 键盘 HID 类描述符、报告描述符（修饰键/零填充/按键数组）与 `type_scancode` 发送节奏。
- `facedancer/examples/rubber-ducky.py`：键盘模拟示例（仅用于理解设备枚举，不作为投递脚本）。
- `facedancer/facedancer/devices/umass/umass.py`：Mass Storage 类三元组（`0x08/0x06/0x50`）、BOT CBW/CSW 与 SCSI 命令分派。
- `facedancer/facedancer/devices/umass/disk_image.py`：`DiskImage` 512 字节扇区、`RawDiskImage`/`FAT32DiskImage` 镜像接口。
- `facedancer/examples/mass-storage.py`：U 盘模拟示例（理解设备移除/挂载边界）。
- `rtl_433/README.md`：rtl_433 支持频段、CLI 接收参数与输出格式。
- `rtl_433/src/devices/somfy_rts.c`：Somfy RTS 56 位帧、扰码与重放计数器/地址字段。
- `rtl_433/src/devices/chamberlain_cwpirc.c`：Chamberlain CWPIRC 帧与定时变化说明。
- `rtl_433/src/devices/generic_remote.c`：PT2262/EV1527 等固定码遥控解码。
- `rtl_433/src/devices/somfy_iohc.c`：Somfy io-homecontrol MAC/CRC 帧核对。

## 排除范围与校验

未复制二进制、厂商 SDK、测试向量与文档图片；`rtl_433` 仅保留相关设备解码源文件与 README/COPYING；单文件均小于 5 MB。`rtl_433` 为 GPL-2.0-or-later，保留 `COPYING` 并独立归档，不并入自写 MIT 内容。

复验方式：在本目录运行 `Get-FileHash -Algorithm SHA256` 逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
