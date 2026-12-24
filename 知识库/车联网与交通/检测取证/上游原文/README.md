# 上游原文说明（跨载具日志与取证参考）

本目录为 `R-DEEP-098`（跨载具日志时间线与脱敏取证）配套的上游原文归档，供核对 [跨载具日志与时间线](../跨载具日志与时间线.md)。

- **取得时间**：`2026-12-24`。
- **完整性清单**：[SHA256SUMS.txt](SHA256SUMS.txt) 记录本目录除 `SHA256SUMS.txt` 自身以外所有文件（含 `README.md` 与 PDF 原件）的 SHA-256，格式 `<小写哈希>  <相对路径>`。
- **许可声明**：第三方源码与文档**独立归档，不并入自写 MIT 内容**；`pyulog` 为 BSD 3-Clause，NIST SP 800-86 为美国政府公开出版物（原文声明不受版权保护，希望署名）。

## 1. 来源与许可总表

| 目录 | 上游 URL | 固定 tag / commit / 版本 | 许可证 |
| --- | --- | --- | --- |
| `pyulog/` | https://github.com/PX4/pyulog | commit `07efc5ba91eea280fa48b6f8a061c9512c7b5c2b`（默认分支 HEAD，无精确 tag） | BSD 3-Clause，[pyulog/LICENSE.md](pyulog/LICENSE.md)（Copyright (c) 2016 PX4 Pro Drone Autopilot） |
| `NIST-SP800-86/` | 正式 PDF：`https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-86.pdf`（CSRC 落地页：`https://csrc.nist.gov/pubs/sp/800/86/final`） | NIST Special Publication 800-86（2006 年 8 月版正式出版物，共 121 页 PDF） | 原文声明不受版权保护：`It may be used by nongovernmental organizations on a voluntary basis and is not subject to copyright, though attribution is desired.`（使用可自愿遵循，署名值得提倡） |

## 2. 文件清单与原文路径映射

### 2.1 `pyulog/`（4 个文件，BSD-3-Clause）

| 本地相对路径 | 上游仓库内路径 | 关键常量、函数与行号 |
| --- | --- | --- |
| [pyulog/LICENSE.md](pyulog/LICENSE.md) | `LICENSE.md` | BSD 3-Clause 许可证全文 |
| [pyulog/pyulog/core.py](pyulog/pyulog/core.py) | `pyulog/core.py` | ULog 核心解析器：`HEADER_BYTES = b'\x55\x4c\x6f\x67\x01\x12\x35'`（L32）、`SYNC_BYTES`（L33）、`MSG_TYPE_FORMAT='F'`（L36）、`MSG_TYPE_DATA='D'`（L37）、`MSG_TYPE_INFO='I'`（L38）、`MSG_TYPE_INFO_MULTIPLE='M'`（L39）、`MSG_TYPE_PARAMETER='P'`（L40）、`MSG_TYPE_DROPOUT = ord('O')`（L45）、`MSG_TYPE_LOGGING = ord('L')`（L46）、`MSG_TYPE_LOGGING_TAGGED = ord('C')`（L47）；`_write_file_header`（L263–269：7B magic + 1B version + `<Q` 8B start_timestamp = 16B）；消息头 `<HB` 打包（如 L458、L484）；`_start_timestamp`/`_last_timestamp`（L112–113）、`start_timestamp`（L145–147）、`last_timestamp`（L150–152）、`changed_parameters`（L181–183）、`list_value_changes`（L547–550 忽略 timestamp==0 说明）；读取循环中 Logging 分支（L990、L1148–1151 区域）与 `MSG_TYPE_DROPOUT` 分支（L1164） |
| [pyulog/pyulog/ulog2csv.py](pyulog/pyulog/ulog2csv.py) | `pyulog/ulog2csv.py` | `.ulg` 转 CSV 命令行脚本：argparse 参数定义（`filename` L20–21、`-m/--messages` L23–25、`-d/--delimiter` L26–27、`-o/--output` L30–32、`-i/--ignore` L33–34、`-ts/--time_s` L37–38、`-te/--time_e` L41–42）；`timestamp` 置首列（L112–114）、输出文件名 `<prefix>_<topic>_<multi_id>.csv`（L119）与 `time_s` 过滤（L133–135） |
| [pyulog/pyulog/extract_message.py](pyulog/pyulog/extract_message.py) | `pyulog/extract_message.py` | 按消息/字段条件从 `.ulg` 提取单条消息的辅助工具源码 |

### 2.2 `NIST-SP800-86/`（1 个 PDF 原件）

| 本地相对路径 | 文件大小 | 说明 |
| --- | --- | --- |
| [NIST-SP800-86/nistspecialpublication800-86.pdf](NIST-SP800-86/nistspecialpublication800-86.pdf) | 2,818,618 字节（约 2.82 MB，< 5 MB 单文件上限） | NIST SP 800-86 官方 PDF 原件（未做任何页面抽取或重压缩，保留完整 121 页版式）。本目录主文档引用的关键章节：§3.1.2 保管链与数据哈希核验、§4.2.1–4.2.3 复制/写保护/文件 MAC 时间与位流镜像保留时间、§4.4 用时间与文件时间重建时间线及工具 atime 差异、第 5 章 OS/BIOS 时间与易失数据采集顺序、§8.3 多源数据关联建议 |

## 3. 未归档项说明

- **CSRC 落地页 HTML 未归档**：只归档了正式规范 PDF 原件；落地页仅作为来源索引 URL 在正文中列出，未下载重复 HTML。
- **NIST SP 800-86 提取的中间文本未归档**：核对时生成的纯文本中间文件只放在 git 忽略的临时工作目录，未放入正式知识库（符合 AGENTS.md「清理 OCR/中间暂存副本、正式材料收原件」要求）。
- **ArduPilot DataFlash（`.bin`）专用解析器源码未归档在本目录**：取证覆盖多类飞控时，ArduPilot DataFlash 解析可交叉参考库内 [MAVLink 与飞控上游目录](../../无人机与机器人/MAVLink与飞控/上游原文/README.md)（其中已归档 ArduPilot `GCS_MAVLink` 与 `pymavlink` 文件）；具体 `.bin` 二进制块解析字段以目标固件 `FMT` 消息自述定义为准（写卡时核对 pymavlink `DFReader`）。
- **ROS bag（`.bag` / `.db3` / `.mcap`）解析库未归档**：本文未直接复制 rosbag/roskbag2 源码，相关时间戳字段（`SourceTimestamp` 与 bag 记录时刻）按机制说明列出并注明版本写卡时核对。

## 4. 使用条件

`pyulog` 代码遵循 BSD 3-Clause；NIST SP 800-86 PDF 为公共领域文档，引用时建议注明 "NIST Special Publication 800-86"。本目录材料仅用于授权取证分析与防御研究。
