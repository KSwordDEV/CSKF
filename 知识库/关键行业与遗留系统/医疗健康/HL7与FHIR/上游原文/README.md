# 上游原文归档说明：HL7 v2.x MLLP 与 FHIR REST/SMART

本目录保存 [接口机制.md](../接口机制.md)、[代码卡/MLLP解析校验.md](../代码卡/MLLP解析校验.md) 与 [命令卡/HL7接口只读核查.md](../命令卡/HL7接口只读核查.md) 引用与核对的源码、官方标准 HTML 与许可原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：`python-hl7` 为 BSD-3-Clause，`elixir-mllp` 为 Apache-2.0；HL7 官方 HTML 版权归 HL7。第三方原文**独立归档，不并入自写 MIT 内容**，保留原版权头与许可文本。
- 证据状态：`文档核对`（未连接真实 HL7 接口引擎、FHIR 服务器或授权服务器）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `python-hl7/` | johnpaulett/python-hl7，<https://github.com/johnpaulett/python-hl7> | 分支 `main`，commit `ba1c5cb374cb2f19a6618ad85641758b1b0a360f` | BSD-3-Clause（`LICENSE`） | 5 |
| `elixir-mllp/` | HCA-Healthcare/elixir-mllp，<https://github.com/HCA-Healthcare/elixir-mllp> | 分支 `main`，commit `27e5164d17ce7eb1de440574261952c757721258` | Apache-2.0（`LICENSE`） | 3 |
| `文档/` | HL7 官方公开标准页面（逐 URL 见下表） | 版本见下表；抓取日期 2026-12-24 | HL7 标准文本版权归 HL7，仅作离线条款核对 | 5 |

### 官方 HTML 抓取清单（`文档/`）

| 归档文件 | 原始 URL | 版本与抓取日期 |
| --- | --- | --- |
| `fhir-R4-http.html` | <https://hl7.org/fhir/R4/http.html> | FHIR v4.0.1（R4，Normative）；2026-12-24 |
| `fhir-R5-http.html` | <https://hl7.org/fhir/R5/http.html> | FHIR v5.0.0（R5，Normative，3.2.0）；2026-12-24 |
| `smart-scopes-and-launch-context.html` | <https://hl7.org/fhir/smart-app-launch/scopes-and-launch-context.html> | SMART App Launch v2.2.0（STU 2.2，基于 FHIR R4）；2026-12-24 |
| `smart-app-launch.html` | <https://hl7.org/fhir/smart-app-launch/index.html> | SMART App Launch v2.2.0；2026-12-24 |
| `bulkdata-STU4-export.html` | <https://hl7.org/fhir/uv/bulkdata/4.0.0/en/export.html> | FHIR Bulk Data Access STU 4 v4.0.0（2026-12-18 发布）；2026-12-24 |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键定义 | 对应主文档小节 |
| --- | --- | --- | --- |
| `python-hl7/hl7/mllp/streams.py` | `hl7/mllp/streams.py` | `START_BLOCK 0x0B`、`END_BLOCK 0x1C`、`CARRIAGE_RETURN 0x0D`、`DEFAULT_LIMIT 16 MiB`（L19–26）；`readblock()` / `_readblock()`（L179–248）；`writeblock()`（L277–282）；`HL7StreamReader.readmessage()`（L385–403） | 1 |
| `python-hl7/hl7/parser.py` | `hl7/parser.py` | `parse()`（L59–102）；`_split()` 对 MSH/BHS/FHS 首段处理（L309–333）；`create_parse_plan()` 分隔符与转义符推导（L344–391） | 2 |
| `python-hl7/hl7/containers.py` | `hl7/containers.py` | `extract_field()` 树路径访问（L433–470、L742–831）；`escape()`/`unescape()` 说明（L493–548）；`create_ack()`（L550–636）、`_create_err()`/`_create_legacy_err()`（L638–690）、`ack_mode()`（L692–705） | 2、3 |
| `python-hl7/hl7/util.py` | `hl7/util.py` | `escape()`（L90–137）与 `unescape()`（L140–277）的 `DEFAULT_MAP`、`\Xhh\` 与未闭合序列处理 | 2 |
| `python-hl7/hl7/ack.py` | `hl7/ack.py` | `AckCode`（L13–31）、`ErrorCode` Table 0357（L34–69）、`Severity`（L95–105）、`AckType`（L108–121）、`AckMode`（L159–206） | 3 |
| `elixir-mllp/lib/mllp/packet_framer.ex` | `lib/mllp/packet_framer.ex` | 帧边界常量（L15–25）、`handle_packet()` 递归分帧（L40–77、L114–149）、`handle_unframed()` 错误日志（L155–178）、`get_message_type()`（L184–186） | 1 |
| `elixir-mllp/lib/mllp/ack.ex` | `lib/mllp/ack.ex` | `get_ack_for_message()`（L61–84、L86–113）、`verify_ack_against_message()`（L141–184） | 3 |
| `elixir-mllp/lib/mllp/default_packet_framer.ex` | `lib/mllp/default_packet_framer.ex` | 默认分帧器声明（L1–3） | 1 |
| `文档/fhir-R4-http.html` | 官方页面 | RESTful API 交互框架、Level 2、认证/授权/审计不在核心 API 内 | 4 |
| `文档/fhir-R5-http.html` | 官方页面 | R5 RESTful API 与版本变化 | 4 |
| `文档/smart-scopes-and-launch-context.html` | 官方页面 | OAuth scope 三类数据、`patient/*.rs` 等示例、启动上下文协商 | 4 |
| `文档/smart-app-launch.html` | 官方页面 | SMART App Launch 独立启动与 EHR 启动流程 | 4 |
| `文档/bulkdata-STU4-export.html` | 官方页面 | `POST [fhir base]/Patient/$export`、`/Group/[id]/$export`、`/$export` 与 `_type` | 4 |
| `*/LICENSE`、`*/README.rst`、`*/README.md` | 对应根目录 | 许可全文与项目说明 | 来源与许可 |

## 排除范围与校验

- 排除了 `python-hl7` 的测试与文档构建文件、`elixir-mllp` 的 TLS 证书脚本与测试；官方 HTML 仅保存主页面，未保存其外链 CSS/JS 资源，离线阅读以正文文本为准。
- HL7 v2.x 标准正文（Chapter 2 转义、Chapter 2.9.2 ACK）为付费标准未归档；条款号以源码注释与官方文档核对，写卡时以现行标准文本复核。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
