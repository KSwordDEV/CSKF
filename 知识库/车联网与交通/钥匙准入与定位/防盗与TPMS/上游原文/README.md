# 上游原文清单：防盗应答器与 TPMS

取得时间：2026-12-24。按固定提交浅克隆后原样复制，未改写、未编译、未运行。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 1. Proxmark3（ISO 14443-A / ISO 18092 FeliCa 应答器侧）

- 来源 URL：<https://github.com/RfidResearchGroup/proxmark3>
- 固定提交：`26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`（`git clone --depth 1`，提交时间 2026-12-24）
- 许可：GNU General Public License v3（`LICENSE.txt` 全文）。**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态阅读 ISO 14443-A 防碰撞/ATQA/SAK 与 FeliCa（ISO 18092）帧处理实现；不刷固件、不接天线、不对真实车辆应答器读写

| 文件（相对本目录） | 用途 |
| --- | --- |
| `proxmark3/armsrc/iso14443a.c` | ISO 14443-A REQA/WUPA 帧（153–192 行）、ATQA/UID/SAK 应答结构（1376–1385 行）、`crypto1_auth_state`（202 行）与嗅探/模拟入口 |
| `proxmark3/armsrc/iso14443a.h` | ISO 14443-A 命令与状态常量定义 |
| `proxmark3/armsrc/felica.c` | FeliCa/ISO 18092 轮询与帧处理（1–45 行包含 `iso18092.h`，CRC 与 polling guard 定义） |
| `proxmark3/armsrc/felica.h` | FeliCa 卡选择结构与帧长常量 |
| `proxmark3/LICENSE.txt` | GNU GPL v3 许可全文 |

## 2. rtl_433（315/433 MHz TPMS 传感器解码）

- 来源 URL：<https://github.com/merbanan/rtl_433>
- 固定提交：`48bcaf762cd284c731a614aebc2cb46a0a0d3f6e`（`git clone --depth 1`，提交时间 2026-12-24）
- 许可：GNU General Public License v2（`COPYING` 全文）。**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态阅读 TPMS 帧布局、传感器 ID、学习/唤醒标志与完整性字段；不运行 SDR 解码器、不接收或重放真实车辆胎压帧

| 文件（相对本目录） | 用途 |
| --- | --- |
| `rtl_433/src/devices/schraeder.c` | 125 kHz 线圈唤醒/学习模式（195–200 行）、24 位 ID 与 8 位压力、2 位校验和解析（297–328 行） |
| `rtl_433/src/devices/tpms_toyota.c` | FSK 9 字节差分曼彻斯特帧、32 位 ID、CRC-8（0x07/0x80）与双压力校验（18–27、47–78 行） |
| `rtl_433/src/devices/tpms_gm.c` | 130 位帧布局、ID/FLAGS/低电量与学习模式、modulo 256 校验和（22–49 行） |
| `rtl_433/COPYING` | GNU GPL v2 许可全文 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单，本说明文件亦不计入上游原件。
