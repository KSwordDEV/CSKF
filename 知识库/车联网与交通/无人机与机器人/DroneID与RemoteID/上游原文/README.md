# 上游原文说明（DJI DroneID 与 Remote ID）

本目录为 `R-DEEP-097` 配套的第三方上游原文归档，供核对 [机制与源码拆解](../机制与源码拆解.md) 与 [检测映射](../检测映射.md)。所有文件为固定提交原样副本或官方网页原 HTML 快照，未修改源码内容。

- **取得时间**：`2026-12-24`。
- **完整性清单**：[SHA256SUMS.txt](SHA256SUMS.txt) 记录除自身外本目录全部文件（含 `README.md`）的 SHA-256，格式 `<小写哈希>  <相对路径>`。
- **许可总原则**：第三方材料**独立归档，不并入自写 MIT 内容**，全部保留 Apache-2.0 许可证文本；FAA 网页为美国政府公开页面，保留原始 HTML 供离线核对。

## 1. 来源与许可总表

| 目录 | 上游 URL | 固定 tag / commit | 许可与文件 |
| --- | --- | --- | --- |
| `opendroneid-core-c/` | https://github.com/opendroneid/opendroneid-core-c | tag `v2.0`，commit `4785de4570e2ecd418543d130d16147108181d0e` | Apache-2.0，[opendroneid-core-c/LICENSE](opendroneid-core-c/LICENSE) |
| `samples2djidroneid/` | https://github.com/anarkiwi/samples2djidroneid | commit `e9895afdeaea222cac8428e288fc4e099776fff0`（默认分支 HEAD，无 tag） | Apache-2.0，[samples2djidroneid/LICENSE](samples2djidroneid/LICENSE) |
| `FAA/` | https://www.faa.gov/uas/getting_started/remote_id | 抓取日期 `2026-12-24`（无 commit） | 美国政府 FAA 公开网页（HTML 原样快照，[FAA/faa-remote-id.html](FAA/faa-remote-id.html)） |

## 2. 文件清单与原文路径映射

### 2.1 `opendroneid-core-c/`（5 个文件，Apache-2.0）

| 本地相对路径 | 上游仓库内路径 | 关键内容与行号参考 |
| --- | --- | --- |
| [opendroneid-core-c/LICENSE](opendroneid-core-c/LICENSE) | `LICENSE` | Apache License Version 2.0 全文 |
| [opendroneid-core-c/libopendroneid/opendroneid.h](opendroneid-core-c/libopendroneid/opendroneid.h) | `libopendroneid/opendroneid.h` | 常量与枚举：`ODID_MESSAGE_SIZE 25`（L23）、`ODID_ID_SIZE 20`（L24）、`ODID_STR_SIZE 23`（L25）、版本注释 0/1/2（L26–45）、`ODID_PROTOCOL_VERSION 2`（L47）、`ODID_AUTH_MAX_PAGES 16`（L54–55）、`ODID_BASIC_ID_MAX_MESSAGES 2`（L70）、`ODID_PACK_MAX_MESSAGES 9`（L73）、经纬度/时间戳范围宏（L89–95）、`ODID_messagetype_t`（L98–106）、`ODID_MessagePack_encoded` 位域与字段布局（L599–610） |
| [opendroneid-core-c/libopendroneid/opendroneid.c](opendroneid-core-c/libopendroneid/opendroneid.c) | `libopendroneid/opendroneid.c` | 各类型 encode/decode 函数（BasicID L278/673、Location L300/694、Auth L371/746、SelfID L419/794、System L438/812、OperatorID L485/842）、`checkPackContent`（L504–531）、`encodeMessagePack`（L540–558）、`decodeMessageType`（L887–908，`byte >> 4`）、`decodeOpenDroneID`（L926–1005，`*Valid` 标志语义） |
| [opendroneid-core-c/libopendroneid/wifi.c](opendroneid-core-c/libopendroneid/wifi.c) | `libopendroneid/wifi.c` | Wi-Fi IE 常量（L62–64）、NAN Cluster ID 固定 `50-6F-9A-01-00-FF` 注释（L66–73）、Vendor IE 布局 `0xDD`/`oui_type 0x13`（L307–313）、OUI `50:6F:9A` 与 `service_id`（L280–285）、`odid_message_process_pack`（L524–537）、Beacon 帧构造（L442 起，含 ASD-STAN OUI `FA:0B:BC` L449 与 6 Mbps `0x8C` 速率 IE L490）与 NAN Action 帧接收校验（L539–562） |
| [opendroneid-core-c/libmav2odid/mav2odid.c](opendroneid-core-c/libmav2odid/mav2odid.c) | `libmav2odid/mav2odid.c` | MAVLink `OPEN_DRONE_ID_*` 到 ODID 编码结构的桥接：`m2o_init`（L44–50）、`m2o_cycleMessages`（L121）、`m2o_collectMessagePack`（L180）、`m2o_basicId`（L237–246）、`m2o_location`（L265）、`m2o_authentication`（L297–324，含 Page 0 特殊长度处理） |

### 2.2 `samples2djidroneid/`（5 个文件，Apache-2.0）

| 本地相对路径 | 上游仓库内路径 | 关键内容与行号参考 |
| --- | --- | --- |
| [samples2djidroneid/LICENSE](samples2djidroneid/LICENSE) | `LICENSE` | Apache License Version 2.0 全文 |
| [samples2djidroneid/README.md](samples2djidroneid/README.md) | `README.md` | 项目定位说明（基于 `proto17/dji_droneid` 与 Kismet 解析器，L6）、15.36e6 采样率与专有频率算法说明（L12）、JSON 样例输出（L17–25，`framelen: 88, msgtype: 16, version: 2` 等）、采样率与 Wi-Fi 干扰限制（L30–31） |
| [samples2djidroneid/samples2djidroneid.py](samples2djidroneid/samples2djidroneid.py) | `samples2djidroneid.py` | IQ 文件处理入口：`PROCESS_FILE` 硬编码路径（L8）、`--samp-rate` 默认值与 choices（L15–19）、`--center-offset`（L22–24）、`octave-cli` 调用与 `'FRAME'` 行过滤及调用解码器（L35–50） |
| [samples2djidroneid/decode_djidroneid.py](samples2djidroneid/decode_djidroneid.py) | `decode_djidroneid.py` | 字段元组 `DRONEID_FIELDS`（L14–39，24 项字段，小端合计 91 字节）、`int2deg`（L9–10，除 174533.0）、`decode`（L42–49，`data[:91]` 解包且不验 CRC）与 `main`（L62–70，无异常捕获） |
| [samples2djidroneid/process_file.patch](samples2djidroneid/process_file.patch) | `process_file.patch` | 用于修改外部 MATLAB/Octave 依赖脚本的补丁（Zadoff-Chu 相关/速率匹配调整，注释掉 `figure` 绘图调用避免无头环境卡死） |

### 2.3 `FAA/`（1 个网页 HTML）

| 本地路径 | 原始 URL | 抓取日期与内容要点 |
| --- | --- | --- |
| [FAA/faa-remote-id.html](FAA/faa-remote-id.html) | https://www.faa.gov/uas/getting_started/remote_id | 2026-12-24。页面标题与正文列出三种合规方式（Standard Remote ID Drone 内置广播、Remote ID Broadcast Module 外挂模块广播无人机与起飞点位置、在 FAA-Recognized Identification Area（FRIA）内目视飞行），以及注册时须填写序列号、模块可在同一清单内换机而 Part 107 须逐架注册、核查 FAA 接受的 Declaration of Compliance 等要求 |

## 3. 未归档与未取得项（如实说明）

- **蓝牙链路收发源码不在上游该目录**：`opendroneid-core-c` 提交 `v2.0` 的 `libopendroneid/` 下仅有 `opendroneid.c` 和 `wifi.c` 等源文件，没有独立的蓝牙广播收发 `.c` 文件（上游 README 说明了移动端 OS 蓝牙 API 限制）；本归档如实保留现有源码，未伪造蓝牙收发实现文件。
- **ASTM F3411-22a 标准全文未取得**：付费标准文本，`astm.org` 产品页通过 Python `urllib` 抓取返回 HTTP 403、PowerShell `Invoke-WebRequest` 访问 `https://www.astm.org/f3411_f3411m-22a.html` 返回 HTTP 404，因此未归档任何 ASTM 标准文本或产品页 HTML（避免伪造或归档错误页充当标准原文）。主文档中 `-22a` 精确条款一律标「写卡时核对正式标准」，字段以 OpenDroneID 开源实现为准。
- **Network Remote ID / UTM / IETF DRIP 规范未归档**：上游 README 指向 `interuss`、`uastech/standards` 与 IETF DRIP，本轮未克隆这些外部规范仓库，仅在正文中按上游 README 指引说明边界。
- **运行时外部依赖未归档**：
  - `samples2djidroneid` 处理 IQ 所依赖的 `proto17/dji_droneid` MATLAB 脚本目录（通过 `process_file.patch` 打补丁后使用）未单独克隆归档（保持目录轻量、避免引入另一份未逐文件核对许可头的脚本集；补丁文件本身已归档以证明改动内容）；需要重跑 IQ 解码时从上游公开仓库固定 commit 获取并核对许可。
  - `decode_djidroneid.py` 注释引用的第三方分析报告 PDF（petapixel.com 托管）与 Kismet 仓库 `dot11_parsers/dot11_ie_221_dji_droneid.h` 未单独下载归档，字段表以归档的 `decode_djidroneid.py` 与 `README.md` 样例为准。
- **纯源码无 >5MB 文件**：所有归档文件均远小于 5 MB，无 vendor、二进制或编译产物。未生成 `__pycache__` 或 `.pyc` 缓存副本。归档的第三方 `samples2djidroneid/README.md` 原文内引用的截图 `single_droneid_gain40_1_2429500000Hz_15360000sps.png` 属上游二进制图片，按排除二进制/非必要图片规则未复制进本目录（保持上游 README 原文不改，图片不可点不影响源码核对；`SHA256SUMS.txt` 已收录的原件按库内 provenance 规则作为只读原件处理）。

## 4. 使用条件

仅用于被动只读射频接收、离线公开 IQ 样本分析和蓝队字段校验；不得用 SDR 发射模拟 Remote ID / DroneID 广播或干扰真实无人机通信链路。代码版权归原作者所有，遵循 Apache-2.0 许可。
