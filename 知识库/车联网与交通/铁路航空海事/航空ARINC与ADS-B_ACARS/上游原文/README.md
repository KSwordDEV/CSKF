# 上游原文说明（航空 ARINC 429 / ADS-B / ACARS）

本目录为 `R-DEEP-094` 配套的第三方上游原文归档，供离线核对主文档 [机制与源码拆解](../机制与源码拆解.md)、[命令卡](../命令卡/ADS-B与ACARS只读接收.md) 与 [检测映射](../检测映射.md)。所有文件逐字节复制自固定提交的克隆仓库或公开网页抓取结果（`crc.c` 由同一提交 `dump1090` 仓库根目录复制，补齐 `mode_s.c` 的 CRC 校验实现出处），未改写代码内容。

- **取得时间（克隆与抓取）**：`2026-12-24`。
- **完整性校验**：同目录 [SHA256SUMS.txt](SHA256SUMS.txt) 记录本目录内除 `SHA256SUMS.txt` 自身以外所有文件（含本 `README.md`）的 SHA-256（格式 `<小写哈希>  <相对路径>`，相对本目录，路径分隔符 `/`）。
- **许可总原则**：各上游材料**独立归档，不并入自写 MIT 内容**，保留原许可文件与源文件头声明。其中非 MIT 许可（GPL-2.0-or-later、GNU Library GPL v2 / LGPL-2.0）文件仅限只读研究与接口核对；对外再分发修改版时须遵守对应 copyleft 条款。

## 1. 来源仓库与许可总表

| 项目目录 | 上游仓库 URL | 固定 tag / commit | 许可证 | 许可文件与说明 |
| --- | --- | --- | --- | --- |
| `PyARINC429/` | https://github.com/aeroneous/PyARINC429 | commit `50b4df6acc272d69645ffcc0dcfa868ca701e06c`（无精确 tag） | MIT | [PyARINC429/LICENSE](PyARINC429/LICENSE)（Copyright 2016 Jason Hodge，MIT 全文） |
| `dump1090/` | https://github.com/flightaware/dump1090 | tag `v9.0`，commit `a80ba8f82a74c90a29619ddbc10909c561198541` | GPL-2.0-or-later | [dump1090/LICENSE](dump1090/LICENSE)（明确写明 "This version of dump1090 is licensed under the GPL, v2 or later"）与 GPL-2.0 全文 [dump1090/COPYING](dump1090/COPYING)；**独立归档，不并入自写 MIT 内容** |
| `acarsdec/` | https://github.com/TLeconte/acarsdec | tag `acarsdec-3.7`，commit `9edcce08838634c9452c6c9e2453136ee20a6ea8` | LGPL-2.0（GNU Library General Public License version 2） | 上游根目录**没有独立 LICENSE/COPYING 文件**（如实说明，未伪造或代造 LICENSE）；许可证声明原文在 [acarsdec/README.md](acarsdec/README.md) L238 及各 `.c` 文件头（如 [acarsdec/acars.c](acarsdec/acars.c) L6、L12：GNU Library General Public License version 2） |
| `libacars/` | https://github.com/szpajder/libacars | tag `v2.2.3`，commit `88402846bd0521627503e13c7c69e513f37979a0` | MIT | [libacars/LICENSE.md](libacars/LICENSE.md)（MIT License，Copyright (c) 2018-2023 Tomasz Lemiech） |
| `FAA/` | 美国联邦航空管理局公开网页（见下） | 网页抓取日期 `2026-12-24`（网页无 git commit） | 美国政府公开网页内容 | 保留原始 HTML 未改动；URL 与标题见第 2.5 节 |

## 2. 文件清单与原文路径映射

### 2.1 `PyARINC429/`（2 个文件，MIT）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [PyARINC429/LICENSE](PyARINC429/LICENSE) | `LICENSE` | MIT 许可证原文 |
| [PyARINC429/arinc429.py](PyARINC429/arinc429.py) | `arinc429.py` | ARINC 429 字解码：32 位字段切分、Label（八进制表示与反转位序）、SDI、Data、SSM 符号/状态矩阵与奇偶校验处理逻辑 |

### 2.2 `dump1090/`（8 个文件，GPL-2.0-or-later，独立归档不并入自写 MIT）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [dump1090/LICENSE](dump1090/LICENSE) | `LICENSE` | GPL-2.0-or-later 声明（另提及商业授权联系方式，未改动） |
| [dump1090/COPYING](dump1090/COPYING) | `COPYING` | GNU GPL Version 2 许可证全文 |
| [dump1090/README-json.md](dump1090/README-json.md) | `README-json.md` | `dump1090` JSON 输出字段官方说明（`aircraft.json`、`history_*.json` 字段名与单位口径） |
| [dump1090/dump1090.c](dump1090/dump1090.c) | `dump1090.c` | 主程序、命令行参数（含网络端口、JSON 输出目录、CRC 过滤与交互模式参数） |
| [dump1090/mode_s.c](dump1090/mode_s.c) | `mode_s.c` | Mode S / ADS-B 消息解调与解码核心：`decodeModesMessage`、DF 类型判断（DF17/18）、ICAO 地址提取、CRC 检查与纠错、`fix` 位纠正逻辑 |
| [dump1090/crc.c](dump1090/crc.c) | `crc.c` | Mode S CRC 多项式与预计算校验表（`modesChecksum` 相关实现核对处） |
| [dump1090/cpr.c](dump1090/cpr.c) | `cpr.c` | 紧凑位置报告（CPR）奇偶帧解码：偶帧/奇帧配对、全球解码/本地解码与位置歧义处理 |
| [dump1090/track.c](dump1090/track.c) | `track.c` | 航空器跟踪与航迹状态更新（`aircraft` 结构维护、信号强度与速度/位置更新、超时清理与多条目 ICAO 跟踪） |

### 2.3 `acarsdec/`（4 个文件，LGPL-2.0 / Library GPL v2，独立归档）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [acarsdec/README.md](acarsdec/README.md) | `README.md` | 编译依赖（`librtlsdr` 等）、运行命令行参数、输出格式与许可证声明（L238 起） |
| [acarsdec/acars.c](acarsdec/acars.c) | `acars.c` | ACARS 比特解调、MSK 时钟恢复、帧同步、奇偶校验、CRC 与块重组逻辑 |
| [acarsdec/acarsdec.c](acarsdec/acarsdec.c) | `acarsdec.c` | 主程序与参数解析、信道解调线程、UDP/文件/屏幕输出接口与退出处理 |
| [acarsdec/rtl.c](acarsdec/rtl.c) | `rtl.c` | RTL-SDR 接收机打开、采样率/中心频率/增益/PPM 设置（纯接收参数）与流读取回调 |

### 2.4 `libacars/`（4 个文件，MIT）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [libacars/LICENSE.md](libacars/LICENSE.md) | `LICENSE.md` | MIT 许可证原文 |
| [libacars/acars.c](libacars/acars.c) | `libacars/acars.c` | ACARS 消息结构、消息类型标签解析与自由文本/结构化负载入口（原目录名 `libacars/` 为子目录，下述两文件同） |
| [libacars/arinc.c](libacars/arinc.c) | `libacars/arinc.c` | ARINC 620/ACARS 应用层标签、子地址与字符编码处理函数 |
| [libacars/reassembly.c](libacars/reassembly.c) | `libacars/reassembly.c` | 多段 ACARS 下行分片重组（`MFI` 消息功能标识、`TMI` 技术/参考号、多片段超时与乱序缓冲管理） |

### 2.5 `FAA/`（1 个公开 HTML 网页）

| 本地相对路径 | 原始 URL | 页面标题 | 抓取日期 |
| --- | --- | --- | --- |
| [FAA/faa-ads-b-equip.html](FAA/faa-ads-b-equip.html) | https://www.faa.gov/air_traffic/technology/equipadsb | `Equip ADS-B \| Federal Aviation Administration` | 2026-12-24 |

- 内容用途：核对 FAA 官方对 ADS-B Out 设备、ADS-B 规则适用空域与 2020 后合规要求的公开表述（FAA 规则强制 ADS-B Out 相关表述，不是认证 ADS-B 加密或防欺骗机制）。
- 未归档的其他页面：FAA ADS-B 技术概述子页面未单独抓取（避免重复大段 HTML）。

## 3. 排除项与未取得项（如实说明）

- **排除大文件与二进制**：克隆目录中的图片/图标、编译产物、测试录音（如 IQ 录制样本、`.wav`、大体积示例日志）与 `.git` 目录均未复制；所有归档单文件均远小于 5 MB 上限。
- **`acarsdec` 无 LICENSE 文件**：未自建或补写 `LICENSE` 文本冒充上游文件；许可依据已在第 1 节标明源文件头与 README 行号，完整 LGPL-2.0 法律文本可从 FSF 官方获取（写卡时核对再分发义务）。
- **ARINC 429 / ARINC 620 / RTCA DO-260B 标准原文**：均为商业付费标准（ARINC/SAE、RTCA 版权），本轮未购买也未归档标准 PDF；本目录源码与 FAA 公开页不能替代标准正式条款，精确电气特性与格式条款写卡时核对正式标准。
- **ADS-B 1090ES 接收信道与 ACARS 频点法规**：本文档目录未归档频率划分法规 PDF，具体频率限制与执照要求按当地无线电管理机构规定核对。

## 4. 使用条件

仅用于授权离线样本解码、只读 SDR 接收测试与蓝队规则核对；严禁将 `rtl.c` 或 SDR 设备切换到发射模式（RTL-SDR 硬件本身仅收，但不得配合其他发射设备重放伪造航空器位置）。各文件版权归原项目作者所有，遵循第 1 节列出的原许可证。
