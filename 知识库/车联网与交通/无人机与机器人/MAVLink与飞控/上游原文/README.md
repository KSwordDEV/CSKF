# 上游原文说明（MAVLink 2 签名与飞控边界）

本目录为 `R-DEEP-096` 配套的第三方上游原文归档，支撑 [机制与源码拆解](../机制与源码拆解.md)、[代码卡](../代码卡/MAVLink签名配置与解析.md) 与 [检测映射](../检测映射.md)。所有文件均复制/抓取自固定 tag/commit 或官方 API/网页，保留原件字节未改写。

- **取得时间**：`2026-12-24`（含 NVD API 查询响应时间戳，JSON 内部 `timestamp` 字段可核对）。
- **哈希清单**：[SHA256SUMS.txt](SHA256SUMS.txt) 包含本目录除 `SHA256SUMS.txt` 自身外全部文件（含 `README.md`）的 SHA-256。
- **许可声明**：各上游材料**独立归档，不并入自写 MIT 内容**；注意 `pymavlink`、`mavlink` 生成器与 `ArduPilot` 部分文件为 GPL/LGPL 系列许可证，再分发或链接集成须遵循相应条款及生成代码例外规则。

## 1. 来源与许可总表

| 目录 | 上游 URL | 固定 tag / commit | 许可证与许可文件 |
| --- | --- | --- | --- |
| `pymavlink/` | https://github.com/ArduPilot/pymavlink | tag `v2.4.50`，commit `e0d2baee863cf6c78149e91634e5354ddfe4a672` | 仓库说明见 [pymavlink/COPYING](pymavlink/COPYING)（生成器 LGPLv3 + 生成代码 MIT 例外全文）；具体文件头部另有精确声明：`mavgen_python.py` 头部写明 `GNU GPL version 3 or later`（GPL-3.0-or-later），`mavutil.py` 头部写明 `GNU LGPL version 3 or later`（LGPL-3.0-or-later） |
| `mavlink/` | https://github.com/mavlink/mavlink | commit `7f40b8ce41941cd35f0b58075f7d5121e637dfb0`（分支 HEAD，无 tag） | 仓库 [mavlink/COPYING](mavlink/COPYING)：生成器为 (L)GPL v3 并附生成代码（generator output）MIT 例外条款；`common.xml` 文件本身开头无单独 license 头，按仓库 COPYING 与生成例外理解 |
| `mavlink-guide/` | MAVLink 官方指南页面（URL 见 2.3） | 抓取日期 `2026-12-24` | 抓取所得 HTML 页脚未检出明确许可证字段，按官方在线文档原样保留、仅供引用核对；具体再分发许可写卡时核对上游文档仓库声明（独立归档，不并入自写 MIT 内容） |
| `px4-1.15.4/` | https://github.com/PX4/PX4-Autopilot | tag `v1.15.4`，commit `99c40407ffd7ac184e2d7b4b293f36f10fe561ef` | BSD-3-Clause，[px4-1.15.4/LICENSE](px4-1.15.4/LICENSE) |
| `ardupilot-Plane-4.6.3/` | https://github.com/ArduPilot/ardupilot | tag `Plane-4.6.3`，commit `3fc7011a7d3dc047cbb17d8bd98ee94577d144c6` | GPL-3.0，[ardupilot-Plane-4.6.3/COPYING.txt](ardupilot-Plane-4.6.3/COPYING.txt)（GNU GPL Version 3 全文） |
| `NVD/` | NIST NVD CVE API 2.0（`https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=<CVE_ID>`） | 查询取得时间 `2026-12-24`（各 JSON `timestamp` 字段在 05:49–05:50 UTC 段） | NVD 数据为美国政府公开漏洞数据（NVD 网站数据使用声明，署名为宜）；保留原始 API JSON 响应未改写 |

## 2. 文件清单与上游路径映射

### 2.1 `pymavlink/`（3 个文件）

| 本地路径 | 上游仓库路径 | 关键内容与许可头 |
| --- | --- | --- |
| [pymavlink/COPYING](pymavlink/COPYING) | `COPYING` | 生成器 LGPLv3 与生成代码 MIT 例外条款全文 |
| [pymavlink/generator/mavgen_python.py](pymavlink/generator/mavgen_python.py) | `generator/mavgen_python.py` | Python 消息类代码生成模板逻辑：CRC_EXTRA 计算、字段排序与 `pack`/`unpack` 结构格式串生成、消息 ID 与 header 拼装、签名接口调用位置。文件头声明 GPL v3 or later |
| [pymavlink/mavutil.py](pymavlink/mavutil.py) | `mavutil.py` | 串口/UDP/TCP MAVLink 连接封装、字节流解析状态机、消息收发与日志读写工具；头部声明 LGPL v3 or later |

### 2.2 `mavlink/`（2 个文件）

| 本地路径 | 上游仓库路径 | 关键内容 |
| --- | --- | --- |
| [mavlink/COPYING](mavlink/COPYING) | `COPYING` | 许可证与生成代码 MIT 例外全文 |
| [mavlink/message_definitions/v1.0/common.xml](mavlink/message_definitions/v1.0/common.xml) | `message_definitions/v1.0/common.xml`（约 693 KB） | 通用消息定义：`HEARTBEAT`(0)、`COMMAND_LONG`(76)、`COMMAND_ACK`(77)、`RADIO_STATUS`(109)、`SERIAL_CONTROL`(126)、`SETUP_SIGNING`(256) 及 `<field>` 线序类型定义；我们已用 `pymavlink` 对该固定 XML 运行 `mavgen` 验证 CRC_EXTRA 与字段格式串 |

### 2.3 `mavlink-guide/`（1 个网页）

| 本地路径 | 原始 URL | 说明 |
| --- | --- | --- |
| [mavlink-guide/mavlink-message-signing.html](mavlink-guide/mavlink-message-signing.html) | https://mavlink.io/en/guide/message_signing.html | MAVLink 官方消息签名指南：13 字节签名块（`link_id` 1B + 6B 时间戳（48 位，10 µs 刻度）+ 6B SHA-256 截断签名）、密钥 32 字节、`SETUP_SIGNING` 分发限制、时间戳窗口与重放防护说明。抓取日期 2026-12-24 |

### 2.4 `px4-1.15.4/`（4 个文件，BSD-3-Clause）

| 本地路径 | 上游仓库路径 | 关键内容 |
| --- | --- | --- |
| [px4-1.15.4/LICENSE](px4-1.15.4/LICENSE) | `LICENSE` | BSD 3-Clause 许可证全文 |
| [px4-1.15.4/src/modules/mavlink/mavlink_receiver.cpp](px4-1.15.4/src/modules/mavlink/mavlink_receiver.cpp) | `src/modules/mavlink/mavlink_receiver.cpp` | PX4 接收端 `COMMAND_LONG`（`handle_message_command` 相关入口）与 `SERIAL_CONTROL` 处理函数、`handle_message` 消息分发与参数边界检查 |
| [px4-1.15.4/src/modules/mavlink/mavlink_main.cpp](px4-1.15.4/src/modules/mavlink/mavlink_main.cpp) | `src/modules/mavlink/mavlink_main.cpp` | PX4 MAVLink 模块实例、模式配置、流发送与模块参数；用于核对 v1.15.4 的链路层消息签名支持边界（与 ArduPilot 原生签名配置路径不同） |
| [px4-1.15.4/patches/4395d4f00c49.patch](px4-1.15.4/patches/4395d4f00c49.patch) | 上游 git commit 导出补丁（非仓库树内文件） | commit `4395d4f00c49b888f030f5b43e2a779f1fa78708`（作者 Beat Küng，2025-06-19，标题 `fix mavlink: add mutex for mavlink shell`），修复关闭 shell 时主线程与接收线程竞争 `_mavlink_shell` 空指针/释放后竞争问题（PR/commit URL 对应上游仓库 commit 哈希） |

### 2.5 `ardupilot-Plane-4.6.3/`（5 个文件，GPL-3.0，独立归档不并入自写 MIT）

| 本地路径 | 上游仓库路径 | 关键内容 |
| --- | --- | --- |
| [ardupilot-Plane-4.6.3/COPYING.txt](ardupilot-Plane-4.6.3/COPYING.txt) | `COPYING.txt` | GPL-3.0 全文 |
| [ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_Signing.cpp](ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_Signing.cpp) | `libraries/GCS_MAVLink/GCS_Signing.cpp` | ArduPilot 消息签名核心：`Signing` 类、`sign_packet`/`check_signature`、时间戳单调性检查与重放窗口、未签名包白名单/通道策略与 `SETUP_SIGNING` 处理入口 |
| [ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_serial_control.cpp](ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_serial_control.cpp) | `libraries/GCS_MAVLink/GCS_serial_control.cpp` | `SERIAL_CONTROL` 处理实现：声明的 `data` 70 字节缓冲与 `count` 写入/回包循环（修复前 `count > 70` 越界读取栈内存路径，结合补丁核对） |
| [ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_Common.cpp](ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_Common.cpp) | `libraries/GCS_MAVLink/GCS_Common.cpp` | 通用 `COMMAND_LONG` 分发与处理入口、签名检查挂载点（`check_packet` 调用链）及命令权限检查 |
| [ardupilot-Plane-4.6.3/patches/pr32587-ac2769f.patch](ardupilot-Plane-4.6.3/patches/pr32587-ac2769f.patch) | PR #32587 对应 commit 导出补丁 | commit `ac2769f3ae80013f9892fab22d0c5606988e19eb`（作者 Thomas Watson，2026-03-28，标题 `GCS_MAVLink: fix buffer overread on invalid SERIAL_CONTROL write`）：在写入前把 `packet.count` 截断到 `sizeof(packet.data)`（70），官方修复 commit 原文补丁 |

### 2.6 `NVD/`（4 个 CVE JSON 文件）

| 本地路径 | 对应 NVD API URL | 漏洞摘要与状态（摘自 JSON `vulnStatus` / `descriptions`） |
| --- | --- | --- |
| [NVD/CVE-2025-5640.json](NVD/CVE-2025-5640.json) | https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-5640 | PX4-Autopilot 1.12.3 相关缺陷（`vulnStatus: Deferred`，2025-06-05 发布） |
| [NVD/CVE-2025-9020.json](NVD/CVE-2025-9020.json) | https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-9020 | PX4-Autopilot up to 1.15.4 相关函数问题（`vulnStatus: Deferred`，2025-08-15 发布）——**Deferred 表示 NVD 暂缓进一步分析，不能仅凭第三方描述当作已证实 RCE，须结合源码边界核对** |
| [NVD/CVE-2026-32709.json](NVD/CVE-2026-32709.json) | https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2026-32709 | PX4-Autopilot prior to 1.17.0 安全公告（`sourceIdentifier: security-advisories@github.com`，`vulnStatus: Analyzed`，2026-03-16 发布） |
| [NVD/CVE-2026-38971.json](NVD/CVE-2026-38971.json) | https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2026-38971 | ArduPilot through Plane-4.6.3 越界读问题（对应 `SERIAL_CONTROL` count 越界，关联 PR #32587；`vulnStatus: Modified`，2026-07-02 发布） |

## 3. 排除与未归档项（如实说明）

- **`CVE-2024-38951` 未归档独立 JSON**：该编号只在 NVD 关键词聚合搜索响应里出现，未单独落盘为独立 `nvd-CVE-2024-38951.json` 文件，故未复制进 `NVD/`；正文中已说明该条只作来源报告线索、以归档的 4 份独立 JSON 为准。
- **OWASP Drone 安全 Top 10 项目未全文归档（许可占位不明）**：仓库 `https://github.com/OWASP/www-project-top-10-drone-security-risks.git`（浅克隆 commit `b9a50c1b77446be77cc9a57061b9f3ee99183b0d`）中：
  - `LICENSE.md` 内容仅为占位符 `# TODO: Please update this file with the license of your project`，即**许可证未实际指定**；
  - `index.md` 的 front matter 仍带 `tags: example-tag` 等脚手架模板占位内容，项目处于未完工模板状态。
  - 因此**未把 `index.md` 复制进 `上游原文/`**，也未编造许可；仅在主文档 `机制与源码拆解.md` 中用自写中文归纳其 10 类风险框架名称（短标题事实性概括），注明来源 URL、commit 与「上游原文未全文归档（许可占位）」。
- **ArduPilot 与 PX4 的第三方子模块未递归克隆**：`ardupilot` 的 `modules/` 子模块（如完整 MAVLink C 库 git submodule）未 `--recursive` 拉取，但签名检查的核心调用代码已在 `GCS_Signing.cpp` 与 `GCS_Common.cpp` 中归档；MAVLink 线协议结构用固定 commit 的 `common.xml` + 本仓库 `pymavlink` 生成核对。
- **补丁来源**：`px4-1.15.4/patches/` 与 `ardupilot-Plane-4.6.3/patches/` 下的 `.patch` 文件是通过 `git format-patch -1 <commit> --stdout` 从上游已公开提交导出（原样保留 commit message 与 diff），其原始位置为对应 commit 补丁，而非 tag 树内现成文件。

## 4. 使用条件

仅用于离线协议解析核对、本地 SITL（Software In The Loop）授权实验与防御规则设计；不得针对他人真实无人机链路注入或重放签名/未签名控制帧。第三方源码版权归原项目所有，按第 1 节各自许可证使用。
