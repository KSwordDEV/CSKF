# 上游原文说明（海事 AIS / ECDIS / NMEA 0183 与 NMEA 2000）

本目录为 `R-DEEP-095` 配套的第三方上游原文归档，支撑主文档 [机制与源码拆解](../机制与源码拆解.md)、[命令卡](../命令卡/AIS与NMEA只读解码.md) 与 [检测映射](../检测映射.md) 的逐行引用与离线复核。所有源码与网页均为未改写原件副本。

- **取得时间**：`2026-12-24`（git 克隆与网页抓取同日完成）。
- **完整性清单**：[SHA256SUMS.txt](SHA256SUMS.txt) 记录除自身外本目录所有文件（含 `README.md`）的 SHA-256，格式 `<小写哈希>  <相对路径>`，路径分隔符为 `/`。
- **许可与再分发边界**：第三方材料**独立归档，不并入自写 MIT 内容**。其中 `AIS-catcher` 为 GPL-3.0，具有强 copyleft 属性；`canboat` 为 Apache-2.0；`pynmea2` 为 MIT；ECDIS 参考维基页面为 CC BY-SA 4.0（知识共享署名—相同方式共享 4.0）。

## 1. 来源仓库与许可总表

| 目录 | 上游 URL | 固定 tag / commit / 日期 | 许可证 | 许可依据 |
| --- | --- | --- | --- | --- |
| `AIS-catcher/` | https://github.com/jvde-github/AIS-catcher | tag `v0.71`，commit `a3cb3bf8f30b462dff58c9b874dd9d932b45406a` | GPL-3.0 | [AIS-catcher/LICENSE](AIS-catcher/LICENSE)（GNU General Public License Version 3 全文）；**独立归档，不并入自写 MIT 内容** |
| `canboat/` | https://github.com/canboat/canboat | tag `v9.2.0`，commit `5add9cefe5711d3d3ab600ea4b37caa95a17f2f6` | Apache-2.0 | [canboat/LICENSE](canboat/LICENSE)（CANboat 短许可证声明文件，明确 Licensed under the Apache License, Version 2.0，并给出 apache.org 许可证全文链接；保留原文件原貌）；**独立归档，不并入自写 MIT 内容** |
| `pynmea2/` | https://github.com/Knio/pynmea2 | tag `1.18.0`，commit `c546442d1ba38e488f47ef8a190eb5e890260aa2` | MIT | [pynmea2/LICENSE](pynmea2/LICENSE)（MIT License 全文） |
| `ECDIS参考/` | 维基百科词条（URL 见 2.4 节） | 抓取日期 `2026-12-24` | CC BY-SA 4.0 | 页面页脚明确许可为 Creative Commons Attribution-ShareAlike（页脚链接 4.0 许可文本）；独立归档，不并入自写 MIT 内容 |

## 2. 文件清单与原文路径映射

### 2.1 `AIS-catcher/`（5 个文件，GPL-3.0）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [AIS-catcher/LICENSE](AIS-catcher/LICENSE) | `LICENSE` | GPL-3.0 许可证全文 |
| [AIS-catcher/Source/Marine/Message.cpp](AIS-catcher/Source/Marine/Message.cpp) | `Source/Marine/Message.cpp` | AIS 消息解析核心：按 ITU-R M.1371 消息类型（MsgType 1/2/3 位置报告 Class A、5 静态与航次数据、18 Class B 位置、19/24 等）提取 MMSI、经纬度缩放、SOG/COG/航向与字段有效性 |
| [AIS-catcher/Source/Marine/NMEA.cpp](AIS-catcher/Source/Marine/NMEA.cpp) | `Source/Marine/NMEA.cpp` | NMEA `!AIVDM`/`!AIVDO` 封装与解封装：句标签 talker 识别、句序号/总句数（多句分片拼接）、无线电信道字段 A/B、6-bit ASCII 载荷与 XOR 校验和 |
| [AIS-catcher/Source/Application/Usage.cpp](AIS-catcher/Source/Application/Usage.cpp) | `Source/Application/Usage.cpp` | 命令行参数说明与帮助文本（含频率 `-f 161975000 162025000` 双信道、RTL-SDR/SDR 设备参数、解码输出格式开关等），用于核对只读接收参数含义 |
| [AIS-catcher/Source/Tracking/SlotTable.h](AIS-catcher/Source/Tracking/SlotTable.h) | `Source/Tracking/SlotTable.h` | TDMA 时隙表数据结构：按帧号（1–2250 帧，2250 帧/分钟对应 26.67 ms 时隙长度，数值口径以文件内常量与注释为准）追踪各 MMSI 占用的时隙分配/冲突状态，是理解 AIS TDMA 冲突观测的直接结构体 |

### 2.2 `canboat/`（5 个文件，Apache-2.0）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [canboat/LICENSE](canboat/LICENSE) | `LICENSE` | Apache-2.0 许可声明与链接 |
| [canboat/analyzer/analyzer.c](canboat/analyzer/analyzer.c) | `analyzer/analyzer.c` | CAN 帧转 N2K 消息主流程、输入解析（串口/文本/PCAP 等输入格式）、PGN 查找、字段格式化与未知/保留字段输出策略 |
| [canboat/analyzer/pgn.c](canboat/analyzer/pgn.c) | `analyzer/pgn.c` | PGN 字段查找与基础类型解析函数（按 `Field` 元数据做位域/字节序取值，处理快速包 Fast Packet 多帧重组状态） |
| [canboat/analyzer/print.c](canboat/analyzer/print.c) | `analyzer/print.c` | 解析结果向 NMEA 0183 风格文本、XML/JSON 或可读字符串输出的格式化函数 |
| [canboat/analyzer/pgn-generated-data.h](canboat/analyzer/pgn-generated-data.h) | `analyzer/pgn-generated-data.h`（约 1.1 MB，小于 5 MB） | 由 `pgns.xml` 生成的 PGN 与字段定义数据表：PGN 号、包名、字段偏移/位长、分辨率缩放因子、单位、类型枚举与非法/不可用值编码 |

### 2.3 `pynmea2/`（3 个文件，MIT）

| 本地相对路径 | 上游仓库内路径 | 说明 |
| --- | --- | --- |
| [pynmea2/LICENSE](pynmea2/LICENSE) | `LICENSE` | MIT License 全文 |
| [pynmea2/pynmea2/nmea.py](pynmea2/pynmea2/nmea.py) | `pynmea2/nmea.py` | NMEA 0183 语句解析主逻辑：`parse(data, check=False)` 与 `checksum(nmea_str)`（异或校验函数）、`$` 起始与 `*XX` 校验和切分、`check=True` 时的校验失败异常分支 |
| [pynmea2/pynmea2/types/talker.py](pynmea2/pynmea2/types/talker.py) | `pynmea2/types/talker.py` | Talker ID（`GP`/`GN`/`GL`/`GA` 等 GNSS talker）语句类定义（如 GGA/RMC 等字段位置表），核对字段序号含义 |

### 2.4 `ECDIS参考/`（1 个公开网页 HTML）

| 本地相对路径 | 原始 URL | 页面标题 | 抓取日期与许可 |
| --- | --- | --- | --- |
| [ECDIS参考/wikipedia-enc-ecdis.html](ECDIS参考/wikipedia-enc-ecdis.html) | https://en.wikipedia.org/wiki/Electronic_navigational_chart | `Electronic navigational chart - Wikipedia` | 2026-12-24；CC BY-SA 4.0（页面页脚可核对 `creativecommons.org/licenses/by-sa/4.0/` 链接） |

- 内容用途：仅作为 ECDIS / ENC（电子航海图）与 raster/vector chart、IHO S-52/S-57 背景关系的公开百科辅助说明。
- **不能替代正式标准**：Wikipedia 词条不是 IMO/IHO 强制规范原文；精确合规要求仍以 IMO 决议与 IHO 规范为准。

## 3. 排除项与上游未取得说明（如实记录）

- **排除超大文件与网页噪声**：`AIS-catcher` 的 Web 前端资源（如 `Source/Web/WebDB.cpp` 约 5.65 MB，超过单文件 5 MB 上限）**明确排除未归档**；各仓库测试数据、波形/图片、`.png` 图与构建产物未复制。
- **ECDIS / 海图标准正式原文未取得（原因如实列出）**：
  - **IEC 61174**（ECDIS 性能测试标准）：IEC Webstore 付费标准，本轮尝试抓取公开产品页返回 HTTP 404，未取得正式标准文本；
  - **IMO MSC.232(82)**（ECDIS 性能标准决议）：IMO 官方文档检索页本轮请求超时/返回 Coming Soon 提示，未获取可归档官方页面；
  - **IHO S-52（显示规范）、S-57（数据交换标准）、S-63（数据保护方案）**：IHO 官方下载页本轮连接超时，未取得 PDF；
  - 因此本目录**未伪造任何 IEC/IMO/IHO 条款编号引用文本**，主文档涉及这些标准的精确条款均写明「上游原文未取得」并标「写卡时核对正式标准」，只依据开源代码与公开百科核对机制与接口行为。
- **NMEA 2000 完整数据库（NMEA2000 标准 C++ XML）许可**：canboat 的 `pgns.xml` 依据 NMEA 公开部分整理生成，本目录仅归档已生成的 `pgn-generated-data.h` 源码（未单独复制 XML 原表，如需查原始 XML 注释需到上游 `v9.2.0` 仓库查看）；NMEA 官方标准文档为付费标准未归档。

## 4. 使用条件

所有接收和解码示例仅针对只读天线/被动监听信道与离线录制文件；不得向 AIS 信道发射仿真位置报文（AIS 发射台伪造会导致真实船舶避碰误判，属严重违法行为）。各源文件遵循原项目许可证；CC BY-SA 4.0 词条摘录若再分发需保留署名与相同方式共享条款。
