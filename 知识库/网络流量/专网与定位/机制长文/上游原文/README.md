# 上游原文说明：TETRA/DMR/P25 专网（R-DEEP-050）与 UWB 测距定位（R-DEEP-051）

本目录归档以下两篇主文档引用的上游源码、配置样例与许可证，取得与归档日期均为 **2026-12-24**：

- `知识库/网络流量/专网与定位/机制长文/TETRA_DMR_P25专网安全.md`（`osmo-tetra`、`dsd`、`trunk-recorder`）
- `知识库/网络流量/专网与定位/机制长文/UWB测距与定位安全.md`（`pica`、`arduino-dw1000`）

所有文件按上游原样复制，未改动字符；SHA-256 校验清单见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：osmocom/osmo-tetra（TETRA 协议栈与 TEA 算法实现）

- 仓库 URL：<https://github.com/osmocom/osmo-tetra>
- 固定版本：默认分支浅克隆（`git clone --depth 1`），提交 `e0f1dc95be43e7531f029a636d76e7e6eabca4fc`
- 取得时间：2026-12-24
- 许可：AGPL-3.0-or-later（见 [osmo-tetra/COPYING](osmo-tetra/COPYING) 与源文件头 `SPDX-License-Identifier: AGPL-3.0+`，Copyright (C) 2023 Midnight Blue B.V. 等）。AGPL 上游独立归档，不并入自写 MIT 内容；引用或二次分发须遵守 AGPL-3.0。

| 文件 | 内容说明 |
| --- | --- |
| [osmo-tetra/COPYING](osmo-tetra/COPYING) | GNU Affero GPL v3 许可全文 |
| [osmo-tetra/src/crypto/tetra_crypto.c](osmo-tetra/src/crypto/tetra_crypto.c) | 密钥类型（CCK/SCK、DCK、MGCK、GCK）、KSG 类型（TEA1–TEA7 与 PROPRIETARY）、安全等级字符串表与 `load_keystore`（第 291 行，80-bit 密钥与密钥库文本格式） |
| [osmo-tetra/src/crypto/tea1.c](osmo-tetra/src/crypto/tea1.c) | TEA1 密钥流生成器（80-bit 密钥 + 帧号派生 IV 的 32 位寄存器状态结构） |
| [osmo-tetra/src/crypto/tea2.c](osmo-tetra/src/crypto/tea2.c) | TEA2 密钥流生成器（结构同 TEA1 但 S-Box/LUT 不同） |
| [osmo-tetra/src/crypto/tea3.c](osmo-tetra/src/crypto/tea3.c) | TEA3 密钥流生成器 |
| [osmo-tetra/src/tetra_mm_pdu.c](osmo-tetra/src/tetra_mm_pdu.c) | TETRA MM 层 PDU 类型名称表，含 `D-AUTHENTICATION`（第 28 行）、`D-LOCATION UPDATE *` 等 |

未归档说明：`src/tetra-rx.c`（主程序，`-d` 导出目录、`-k` 密钥库，输入为每字节 1 bit 的解调比特流并经 `tetra_gsmtap_init("localhost", 0)` 输出 GSMTAP）、`src/crypto/hurdle.c`（HURDLE 分组密码）未复制；正文引用时给出上游仓库 URL、上述提交与行号。

## 来源 2：szechyjs/dsd（Digital Speech Decoder 1.7.0-dev）

- 仓库 URL：<https://github.com/szechyjs/dsd>
- 固定版本：默认分支浅克隆（`git clone --depth 1`），提交 `59423fa46be8b41ef0bd2f3d2b45590600be29f0`（最后提交日期 2022-03-13）
- 取得时间：2026-12-24
- 许可：ISC（仓库根目录 `COPYRIGHT` 说明除列名的 dstar/fcs/descramble 文件为 GPL-2.0 外，其余代码采用 ISC 风格许可；本批归档的 5 个源/头文件文件头均为 DSD Author ISC 声明）。许可证文件名为 `COPYRIGHT`，非 GPL 单一许可，但含 GPL-2.0 子文件，统一按「非 MIT 上游独立归档，不并入自写 MIT 内容」处理。

| 文件 | 内容说明 |
| --- | --- |
| [dsd/COPYRIGHT](dsd/COPYRIGHT) | 上游版权与许可声明（ISC 主体 + dstar/fcs/descramble GPL-2.0 例外说明） |
| [dsd/src/dmr_data.c](dsd/src/dmr_data.c) | DMR 数据突发分类（PI Header、VOICE Header、TLC、CSBK、MBC、RATE 1/2、Rate 1 等子类型字符串） |
| [dsd/src/dmr_voice.c](dsd/src/dmr_voice.c) | DMR 语音突发处理、同步字（`DMR_BS_DATA_SYNC`/`DMR_MS_DATA_SYNC`）识别与倒相信道处理 |
| [dsd/src/p25p1_hdu.c](dsd/src/p25p1_hdu.c) | P25 Phase 1 HDU（Header Data Unit）解析，提取 MI（消息指示符）、MFID、ALGID 与 Key ID，注释明确 `0x80` 为未加密 |
| [dsd/src/p25p1_ldu1.c](dsd/src/p25p1_ldu1.c) | P25 Phase 1 LDU1 语音帧处理 |
| [dsd/include/dmr_const.h](dsd/include/dmr_const.h) | DMR AMBE 交织表 `rW/rX/rY/rZ` 常量（共 64 行） |

未归档说明：`src/dsd_main.c`（命令行参数帮助：`-fr` DMR/MOTOTRBO、`-f1` P25 Phase 1、`-fa` 自动、`-i` 音频输入、`-w` WAV 输出、`-pu` 解开加密静音等，第 252–322 行）与 `include/dsd.h` 的 DMR 同步字宏（第 251–254 行：`DMR_BS_DATA_SYNC = "313333111331131131331131"`、`DMR_BS_VOICE_SYNC = "131111333113313313113313"`、`DMR_MS_DATA_SYNC`、`DMR_MS_VOICE_SYNC`）已在线核对未复制，正文引用时注明其行号。

## 来源 3：robotastic/trunk-recorder（集群系统被动接收与录音）

- 仓库 URL：<https://github.com/robotastic/trunk-recorder>
- 固定版本：默认分支浅克隆（`git clone --depth 1`），提交 `c26a1041472fcc57fa67b47e67aaa4e51dea1a28`
- 取得时间：2026-12-24
- 许可：GPL-3.0（见 [trunk-recorder/LICENSE](trunk-recorder/LICENSE)；内置 `lib/op25_repeater` 源文件同为 GPL-3.0-or-later）。GPL 上游独立归档，不并入自写 MIT 内容。

| 文件 | 内容说明 |
| --- | --- |
| [trunk-recorder/LICENSE](trunk-recorder/LICENSE) | GPL-3.0 许可全文 |
| [trunk-recorder/lib/op25_repeater/lib/p25_crypt_algs.cc](trunk-recorder/lib/op25_repeater/lib/p25_crypt_algs.cc) | OP25 P25 语音加解密包装：`key()` 忽略 `algid == 0x80`（未加密），`prepare`/`process` 仅实现 `case 0xaa`（ADP RC4）并返回失败分支 |
| [trunk-recorder/lib/op25_repeater/lib/p25p2_tdma.cc](trunk-recorder/lib/op25_repeater/lib/p25p2_tdma.cc) | P25 Phase 2 TDMA 解码器（双时隙 `slotid` 断言 0/1，IMBE 声码器输出） |
| [trunk-recorder/examples/config-p25-hackrf.json](trunk-recorder/examples/config-p25-hackrf.json) | P25 + HackRF/Soapy/OsmoSDR 配置样例（`center`、`rate`、`error`、`ifGain`、`bbGain`、`digitalRecorders`、`type: "p25"`、`modulation: "qpsk"`） |
| [trunk-recorder/examples/config-dmr-trunked.json](trunk-recorder/examples/config-dmr-trunked.json) | DMR Tier III 集群配置样例（`dmrRecorders`、`type: "dmr"`、`squelch`、`lcnTable` 与 `channels` 关系说明） |

未归档说明：`trunk-recorder/trunk-recorder/main.cc`（`--help,-h`、`--config,-c` 默认 `./config.json`、`--version,-v`）、`docs/CONFIGURE.md`（`driver` 取值 `"usrp"`/`"osmosdr"`/`"iio"`，`ppm`、`error`、`dmrRecorders` 等字段说明）与 `examples/config-iq-file.json`（`device` 用 `file=...,freq=...,rate=...,repeat=true,throttle=true` 离线 IQ 回放）已在线核对未复制，正文给出对应 URL 与提交。

## 来源 4：google/pica（FiRa UCI 与 UWB 空间仿真器）

- 仓库 URL：<https://github.com/google/pica>
- 固定版本：默认分支浅克隆（`git clone --depth 1`），提交 `e10f57608453b199c45f6863137595e260c1ebd4`
- 取得时间：2026-12-24
- 许可：Apache-2.0（见 [pica/LICENSE](pica/LICENSE)）。Apache-2.0 上游独立归档，不并入自写 MIT 内容。

| 文件 | 内容说明 |
| --- | --- |
| [pica/LICENSE](pica/LICENSE) | Apache License 2.0 全文 |
| [pica/src/ranging.rs](pica/src/ranging.rs) | TWR 测量结构（短/扩展地址）、距离、AoA 方位/俯仰 Q9.7 编码、RSSI 编码、`CHIPS_PER_MS = 499_200`（499.2 MHz 码片速率）与 `1 RSTU = 416 chips ≈ 0.833 µs` |
| [pica/src/device/session_config.rs](pica/src/device/session_config.rs) | UCI 会话配置更新：`StsIndex` 变更重置 `ccc_last_sts_index_used`、多播控制端增删与 `AddControleeWithShort/ExtendedSubSessionKey` |
| [pica/src/app_config.rs](pica/src/app_config.rs) | FiRa UCI `AppConfigTlvType` 默认值：默认 `StsConfig::Static`（第 51 行）、`ChannelNumber9`、STS Index、`PreambleCodeIndex`、`StaticStsIv`、`NumberOfStsSegments`、`StsLength`、`PrfMode::BprfMode` 等 |
| [pica/src/dl_tdoa.rs](pica/src/dl_tdoa.rs) | DL-TDoA 参数：64-bit 时间戳、公共时间基准 `CommonTimeBase`、`DsTwr` 测距方法、`AnchorCfoIncluded` 等默认值 |

## 来源 5：thotro/arduino-dw1000（DW1000 驱动与双向测距参考实现）

- 仓库 URL：<https://github.com/thotro/arduino-dw1000>
- 固定版本：默认分支浅克隆（`git clone --depth 1`），提交 `922ca3e227d7e6aecf841e9b0f9c79eb6036c42f`
- 取得时间：2026-12-24
- 许可：Apache-2.0（见 [arduino-dw1000/LICENSE.md](arduino-dw1000/LICENSE.md)）。Apache-2.0 上游独立归档，不并入自写 MIT 内容。注意 DW1000 属 IEEE 802.15.4-2011 代 HRP UWB 芯片（无 802.15.4z STS），引用时仅用于传统 ToF/TWR 时间戳与测距流程对照。

| 文件 | 内容说明 |
| --- | --- |
| [arduino-dw1000/LICENSE.md](arduino-dw1000/LICENSE.md) | Apache License 2.0 文本 |
| [arduino-dw1000/src/DW1000Ranging.cpp](arduino-dw1000/src/DW1000Ranging.cpp) | TWR 状态机（POLL、POLL_ACK、RANGE、RANGING_INIT）、时间戳打包/解析与 `myTOF.getAsMeters()` 距离计算及滤波 |
| [arduino-dw1000/src/DW1000Time.h](arduino-dw1000/src/DW1000Time.h) | 时间戳分辨率说明（每 LSB 约 15.65 ps）与光速距离换算常量 |
| [arduino-dw1000/src/DW1000Mac.cpp](arduino-dw1000/src/DW1000Mac.cpp) | 短/长 MAC 帧生成与解析（测距消息地址字段） |

## 未取得的官方标准原文

- ETSI EN 300 392（TETRA）、ETSI TS 102 361（DMR）、TIA-102（P25）、IEEE 802.15.4-2020 / IEEE 802.15.4z-2020、FiRa Consortium Core 规范全文均需会员/订阅权限，未归档标准原文。TETRA 密钥长度、鉴权算法与加密类细节以 ETSI 公开摘要 + 上游源码共同核对，正文已逐项标明边界；FiRa UCI 具体 TLV 编码以 `pica` 源码为准，IEEE 802.15.4z 帧/STS 生成细节按公开标准摘要说明并标注「写卡时核对」。
