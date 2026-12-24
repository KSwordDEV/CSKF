# TPMS 与防盗应答器只读观察（R-DEEP-086）

- 服务：13.56 MHz 防盗应答器（ISO 14443-A / ISO 18092 FeliCa）与 315/433 MHz TPMS 传感器被动观察 ｜ 端口：无 IP 端口（Proxmark3 USB 串口 `<PM3_PORT>`；SDR 设备 `<SDR_DEVICE>`） ｜ 动作：只读识别、离线解码与字段整理，不发射、不唤醒、不写卡 ｜ 工具：`proxmark3`（Iceman 分支客户端）、`rtl_433` ｜ 适用系统与版本：Linux/macOS/Windows + Proxmark3 客户端与硬件；rtl_433 源码对照提交 `48bcaf762cd284c731a614aebc2cb46a0a0d3f6e`，命令参数以本机版本 `--help` 为准 ｜ 前提：仅对自有应答器、自有车辆与屏蔽环境操作；不连接生产门禁或车辆总线，不发送 125 kHz 唤醒或 UHF 重放 ｜ 占位符：`<PM3_PORT>`、`<SDR_DEVICE>`、`<OWN_TAG>`、`<UHF_FREQ>`、`<DECODER_ID>`、`<SENSOR_ID>` ｜ 证据状态：文档核对

## 应答器只读识别（Proxmark3）

`proxmark3 -p <PM3_PORT> -c "hf search"`
条件：已连接 Proxmark3 与自有应答器，需识别 13.56 MHz 协议类型时使用。
作用：依次探测常见 HF 协议；只读识别不写卡，无设备时输出 `OFFLINE mode` 与 `Sending bytes to proxmark failed - offline`。
`proxmark3 -p <PM3_PORT> -c "hf tune"`
条件：读卡前需要评估天线电压与谐振状态或调整 `<OWN_TAG>` 距离时使用。
作用：输出调谐读数；读数偏低或波动时先检查天线连接、卡片位置与环境金属干扰。
`proxmark3 -p <PM3_PORT> -c "hf 14a info"`
条件：`hf search` 已识别为 ISO 14443-A 应答器，需读取 ATQA/SAK/UID 时使用。
作用：输出 14A 主要识别字段；对应 [上游原文/proxmark3/armsrc/iso14443a.c](../上游原文/proxmark3/armsrc/iso14443a.c) 第 1376–1385 行的 ATQA/UID/SAK 应答结构。
`proxmark3 -p <PM3_PORT> -c "hf 14a reader"`
条件：只需发送最小 14A 请求读取 UID/ATQA/SAK，不做深层枚举时使用。
作用：输出最小只读识别结果；比 `hf search` 探测面更窄，仍须确认 `<OWN_TAG>` 归属。
`proxmark3 -p <PM3_PORT> -c "hf 14a list"`
条件：需要查看最近一次 14A 通信帧方向与应答时序时使用。
作用：显示收发帧列表，用于排查超时或防碰撞冲突；不发起认证或写块命令。
`proxmark3 -p <PM3_PORT> -c "hf felica info"`
条件：`hf search` 识别为 FeliCa/ISO 18092 卡（如自有门禁/停车应答器）时使用。
作用：读取系统码与 IDm 等公开标识；子命令是否存在以本机 `hf felica help` 输出为准，对应 [上游原文/proxmark3/armsrc/felica.c](../上游原文/proxmark3/armsrc/felica.c) 第 29 行 `iso18092.h` 协议路径。
`proxmark3 -p <PM3_PORT> -c "hf help"`
条件：更换客户端版本后需要确认只读子命令的确切参数时使用。
作用：打印 HF 命令组签名；禁止据旧版本参数执行认证/写块/克隆类命令。

## TPMS 被动解码（rtl_433）

`rtl_433 -h`
条件：首次使用或核对当前版本是否包含 TPMS 解码器与频率参数时使用。
作用：输出 `-f`（频率）、`-R`（解码器列表）与 `-F`（输出格式）等选项；具体默认值以本机帮助为准。
`rtl_433 -R`
条件：需要列出当前版本支持的解码器名称与编号、查找 TPMS 对应 `<DECODER_ID>` 时使用。
作用：打印解码器清单；编号随版本变动，不得把其他版本的编号硬编码进本卡。
`rtl_433 -f <UHF_FREQ> -R <DECODER_ID> -F json`
条件：仅在屏蔽环境对自有车辆被动接收 315/433 MHz TPMS 帧时使用；`<DECODER_ID>` 须按本机 `rtl_433 -R` 列表查得对应 TPMS 解码器编号后填入，不硬编码。
作用：被动解码并输出 JSON，字段含 `model`、`type=TPMS`、`id`、`flags`、`learn`、`alarm`、`wakeup`、`pressure_PSI`、`mic=PARITY`（见 [上游原文/rtl_433/src/devices/schraeder.c](../上游原文/rtl_433/src/devices/schraeder.c) 第 297–328 行）；不发 125 kHz 唤醒。
`rtl_433 -f <UHF_FREQ> -F json -M level`
条件：需要同时记录信号电平以区分本车与邻车传感器时使用。
作用：在解码输出附加电平元数据；电平与位置仅作关联旁证，不证明帧归属。

## 预期输出与失败分支

- `OFFLINE mode` / `Sending bytes to proxmark failed - offline`：`<PM3_PORT>` 错误、未连接硬件、固件不匹配或串口权限不足；只读命令树可继续核对，但不代表读卡成功。
- `No known/supported 13.56 MHz tags found`：无应答器、距离/角度不对或协议不在当前客户端支持列表；不要改用认证/破解命令。
- `hf 14a info` 无 ATQA/SAK 应答：卡片非 14A、处于休眠或场强不足；先确认协议归属，勿反复试探。
- `rtl_433` 无 TPMS 输出：频率与传感器不符、调制/编码未覆盖、信号过弱或邻车干扰；核对 `-R` 列表与天线，不通过发送唤醒帧强制触发。
- `mic=CRC` / `mic=PARITY` 校验失败或 `Toyota TPMS pressure check error`：噪声、多径或帧不完整；`mic` 仅检错非认证，失败不等于伪造。
- `id` 突现：可能来自换胎、传感器更换、学习工具激活或邻近车辆串扰；须与维修记录和电平/位置旁证核对（见 [tpms_gm.c](../上游原文/rtl_433/src/devices/tpms_gm.c) 第 39–48 行与 [tpms_toyota.c](../上游原文/rtl_433/src/devices/tpms_toyota.c) 第 18–27 行）。
- `hf tune` 读数异常偏低：天线未接、`<OWN_TAG>` 距离过远或周围金属屏蔽；调整位置后重测，不通过提高发射功率补偿。
- `hf felica info` 子命令不存在或超时：客户端版本差异、卡片非 FeliCa/ISO 18092 或处于休眠；先以 `hf felica help` 与 `hf search` 核对协议分支。
- `rtl_433 -R` 未列出目标 TPMS 解码器：当前版本未覆盖该车型帧格式；记录为「未覆盖」，不得自行发送 LF 唤醒或伪造帧试探。
- 读卡或解码后门禁/车辆异常：立即停止并保留现场状态，联系授权方核对，不继续写入或重放。

## 只读输出字段说明

| 字段 | 来源 | 用途与限制 |
| --- | --- | --- |
| `ATQA`/`SAK`/`UID` | `hf 14a info`、[iso14443a.c](../上游原文/proxmark3/armsrc/iso14443a.c) 1376–1385 行 | 识别 14A 应答器类型与长度；UID 不等于车辆身份或密钥 |
| 系统码/`IDm` | `hf felica info`、[felica.c](../上游原文/proxmark3/armsrc/felica.c) 29–45 行 | 识别 FeliCa/ISO 18092 应答器；CRC 仅检错 |
| `id` / `serial_id` | `rtl_433` JSON、[schraeder.c](../上游原文/rtl_433/src/devices/schraeder.c) 297–328 行 | 传感器基线 ID；换胎或学习工具可合法引入新值 |
| `flags`/`learn`/`wakeup`/`alarm` | `rtl_433` JSON、[tpms_gm.c](../上游原文/rtl_433/src/devices/tpms_gm.c) 39–48 行 | 学习、唤醒与压力突变标志；须与维修工单核对 |
| `mic` | `rtl_433` JSON、`mic=CRC`/`PARITY` | 仅表示完整性校验类型，不是消息认证码 |

## 只读执行顺序（未执行）

1. 先核对客户端版本与命令树（`proxmark3 -t`、`rtl_433 -h`、`rtl_433 -R`），确认只读子命令与 TPMS 解码器编号存在。
2. 再对自有应答器按 `hf tune` → `hf search` → `hf 14a info`/`hf felica info` → `hf 14a list` 顺序做最小只读识别。
3. 最后在屏蔽环境被动接收 `<UHF_FREQ>`，以 `rtl_433 -R <DECODER_ID> -F json` 与 `-M level` 整理 `<SENSOR_ID>` 与电平元数据。
4. 全程不执行写块、认证试探、125 kHz 唤醒或 UHF 重放；导出文件仅保留脱敏字段。

## 对应检测观测

- 应答器侧：ATQA/SAK/UID 或 FeliCa 系统码/IDm 的基线集合变化、认证失败与重复轮询计数；字段口径见 [检测映射.md](../检测映射.md)。
- TPMS 侧：单位时间窗内 `<SENSOR_ID>` 集合的突现/消失、`learn`/`wakeup`/`alarm` 标志、`pressure_PSI` 跳变与 `mic` 校验失败率。
- 主机与物理审计：`proxmark3`/`rtl_433` 进程、USB 串口与 SDR 设备插拔、导出 JSON 文件；授权测试的人员、设备、屏蔽环境与时间窗记录。
- 数据保护：UID、IDm 与 `<SENSOR_ID>` 属可关联标识，报告仅保留脱敏片段与必要字段，不保存可重放完整帧。

## 来源与许可

- 上游原文：[上游原文/proxmark3/](../上游原文/proxmark3/)（提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`，GPL v3）与 [上游原文/rtl_433/](../上游原文/rtl_433/)（提交 `48bcaf762cd284c731a614aebc2cb46a0a0d3f6e`，GPL v2）；**独立归档，不并入自写 MIT 内容**。
- 库内命令卡口径：[RFID高频.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/RFID高频.md)、[SDR接收.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/SDR接收.md)；机制解释见 [机制与源码拆解.md](../机制与源码拆解.md)。
- 自写卡面：项目补写，MIT 许可；仅用于自有设备与屏蔽环境只读观察，取得 2026-12-24。
- 证据状态：文档核对（命令树与源码字段静态核对，未连接硬件或 SDR 实收）。
