# macOS quarantine 与 TCC 状态只读检查脚本（R-C2X-271）
语言/运行时：bash 3.2（macOS 自带 `/bin/bash`，兼容 zsh 调用；无编译步骤） ｜ 平台与架构：macOS 13/14（Ventura/Sonoma）隔离虚拟机，arm64 或 x86_64 ｜ 依赖与版本：macOS 13/14 自带 `xattr`、`mdls`、`/usr/bin/sqlite3`（`-readonly`）、`csrutil`、`spctl`、`plutil`、`date`、`wc`、`mkdir`、`mv`；仅使用系统自带命令 ｜ 前提与权限：仅在已授权的离线隔离 macOS 虚拟机内对自建测试目标采集基线；读取用户/系统 TCC.db 要求执行终端具备 Full Disk Access（FDA），部分系统库行仍受版本与额外授权影响；只读、不修改系统安全属性 ｜ 动作：`四层配置合并 → xattr -l <TARGET_APP> 读取 com.apple.quarantine（flag;timestamp;agent;UUID）→ mdls -name kMDItemWhereFroms -name kMDItemDownloadedDate <TARGET_APP> 解析来源 URL 与时间 → /usr/bin/sqlite3 -readonly 查询 $HOME/Library/Application Support/com.apple.TCC/TCC.db 与 /Library/Application Support/com.apple.TCC/TCC.db 的 access 表（service,client,auth_value,last_modified）→ csrutil status 与 spctl --status 采集 SIP/Gatekeeper 状态 → 汇总错误并写出 JSON 到 <OUTPUT_JSON>；不调用 tccutil reset、不改 TCC 数据库、不剥离 quarantine、不绕过授权弹窗` ｜ 占位符：`<TARGET_APP>`、`<OUTPUT_JSON>`、`<WORK_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-271 的离线教学代码卡，面向防守方与学习者，在 macOS 13/14 隔离虚拟机中说明 quarantine 扩展属性、Spotlight 下载来源元数据、TCC 授权数据库、SIP 与 Gatekeeper 状态的组成、读取条件、输出结构与检测观测面。交付物是单文件只读脚本 `quarantine与TCC状态检查.sh`（UTF-8 无 BOM），另存后可直接运行；脚本把各检查段结果汇总为一个 JSON 基线文件 `<OUTPUT_JSON>`，把阶段记录写成 D02 的 JSON Lines 日志 `<LOG_FILE>`。

脚本的全部系统命令都是只读查询：`xattr -l`（列属性，不含 `-d`/`-c`）、`mdls`（读元数据）、`/usr/bin/sqlite3 -readonly`（只读打开并执行 `select`）、`csrutil status`、`spctl --status`。脚本**不调用** `tccutil reset`、不向 TCC.db 写 SQL、不执行 `xattr -d com.apple.quarantine`、不执行 `spctl --master-disable` 或 `csrutil disable`、不修改授权弹窗行为、不申请或提升权限、不访问网络。写操作只限于 `<WORK_DIR>` 内的命令原始输出暂存、`<LOG_FILE>` 与 `<OUTPUT_JSON>` 三个用户指定路径。示例中的来源 URL 只用本机回环测试服务（如 `http://127.0.0.1:8080/lab/Sample.dmg`），不写真实域名、公网 IP、密钥、令牌或外部服务地址；`<TARGET_APP>` 指向自建测试应用或测试目录，不对真实个人应用或生产机采集。

调用链、字段语义与错误短句按交接需求行、库内 [osquery 计划查询与查询包原文](../../../检测响应/基础与实践/osquery计划查询与查询包/原文.md) 第 543–622 行给出的 TCC.db `access` 表结构与路径、[macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 1、2.2、5–6 节的观测面说明，以及 [隔离实验规范/检测映射](../../../检测响应/检测工程与证据/隔离实验规范/检测映射.md) 的隔离与证据门禁整理。配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未在 macOS 实机执行脚本、未采集真实 TCC.db 或统一日志**，证据状态为 `文档核对`，不写成 `靶场实测`；版本相关的精确输出文案须在目标 macOS 13/14 上核对。

### 调用链关键约定与易错点

1. **`com.apple.quarantine` 的字段结构与 `xattr -l` 输出形态**。`xattr -l <TARGET_APP>` 列出目标所有扩展属性，quarantine 行形如 `com.apple.quarantine: 0083;1700000000;Safari;00000000-0000-0000-0000-000000000000`，值为分号分隔的四段 `flag;timestamp;agent;UUID`：`flag` 为十六进制标志位（按 macOS 版本解释不同，脚本只保留原始十六进制与十进制值，不臆测各比特语义），`timestamp` 为 Unix 秒时间戳，`agent` 为写入属性的进程/浏览器标识，`UUID` 为本次下载事件标识。易错点：`xattr -l` 对其他二进制属性（如 `com.apple.metadata:kMDItemWhereFroms`）会输出 `00000000  62 70 6c 69 ...` 形式的十六进制续行，解析时不能把这些续行当作 quarantine 值；文件不存在时报错 `xattr: No such file`（或含 `No such file or directory`），归 `E_NOT_FOUND`。`xattr -l` 只读列属性，与剥离属性的 `xattr -d`/`-c` 不同。
2. **`mdls` 的来源元数据与 Spotlight 依赖**。`mdls -name kMDItemWhereFroms -name kMDItemDownloadedDate <TARGET_APP>` 输出 OpenStep 风格文本，例如 `_kMDItemWhereFroms = (\n "http://127.0.0.1:8080/lab/Sample.dmg"\n);` 与 `_kMDItemDownloadedDate = (\n "2026-12-23 08:00:00 +0000"\n);`，未索引或无元数据时打印 `(null)`。它不是 JSON，可能有多个 URL 与多个下载时间；脚本按状态机收集引号内值并转成 JSON 数组。`kMDItemWhereFroms` 只反映浏览器/系统写入的来源线索，可被清除或与 quarantine 不一致；Spotlight 被关闭、索引尚未完成或目标位于未索引卷时结果为 `(null)`，不等于“没有下载来源”。示例 URL 仅来自本机自建回环测试服务。
3. **TCC.db 双库路径与 `access` 表字段**。用户库为 `$HOME/Library/Application Support/com.apple.TCC/TCC.db`，系统库为 `/Library/Application Support/com.apple.TCC/TCC.db`。库内 osquery 原文第 588 行给出的表结构含 `service`、`client`、`client_type`、`auth_value`、`auth_reason`、`auth_version`、`csreq`、`policy_id`、`indirect_object_identifier_type`、`indirect_object_identifier`、`indirect_object_code_identity`、`flags`、`last_modified`；本卡按需求行只查 `service,client,auth_value,last_modified`。`auth_value` 的常见取值为 `0`（Denied）、`1`（Unknown）、`2`（Allowed）、`3`（Limited，受限于特定目录/范围）；`last_modified` 为 Unix 秒。`service` 常见值包括 `kTCCServiceCamera`（Camera）、`kTCCServiceMicrophone`（Microphone）、`kTCCServiceAccessibility`（Accessibility）、`kTCCServiceSystemPolicyAllFiles`（Full Disk Access）、`kTCCServiceAppleEvents`（AppleEvents）、`kTCCServiceScreenCapture`、`kTCCServiceInputMonitoring`、`kTCCServicePhotos`；用户库与系统库承载的服务集合不同，必须分别采集，不能把单库缺失解释为“无授权”。使用 `-readonly` 打开，不用 `immutable=1`（后者可能忽略 WAL 中的新状态）。
4. **Full Disk Access 与两类典型数据库错误**。macOS 对两个 TCC.db 施加 TCC 保护，执行脚本的终端/二进制须先在系统设置中被授予 Full Disk Access；否则 `/usr/bin/sqlite3 -readonly` 常见报错为 `Operation not permitted`，或在路径不可访问时报 `unable to open database file`。本卡把 `Operation not permitted` 与 `unable to open database file` 归 `E_PERM`（退出码 4），把数据库文件不存在归 `E_NOT_FOUND`（退出码 1）。出现拒绝时**不能**通过修改数据库、注入 `tccutil` 或绕过弹窗解决，只能由授权管理员在隔离测试机显式授予 FDA 后重采。部分系统库查询在不同 macOS 13/14 构建上还可能要求 root 或额外策略，属于需现场核对的版本差异。
5. **`csrutil status` 与 `spctl --status` 的语义边界**。`csrutil status` 在正常启动的 macOS 下可打印 `System Integrity Protection status: enabled.`（可带自定义标志文本），只有 `csrutil enable/disable` 等写操作才需要恢复模式；本卡只读状态。`spctl --status` 打印 `assessments enabled` 或 `assessments disabled`，只反映 Gatekeeper 评估总开关，**不等于**对 `<TARGET_APP>` 的逐应用公证/签名判定，也不等于 XProtect/_notarization 服务状态。`spctl` 不可用（命令缺失或执行失败）时按 `E_NOT_FOUND` 记录，不据此推断 Gatekeeper 已关闭。
6. **按段独立失败、JSON 仍落盘与退出码汇总**。命令行/配置错误直接退出（参数 1、JSON 3、权限 4）；进入采集阶段后六个检查段相互独立：任一段失败都记入日志与报告 `errors[]`，继续采集其余段，最后在 `<OUTPUT_JSON>` 写出部分基线并按 `max(各段退出码)` 返回 0–4。这样即使终端缺少 FDA，也能看到 `xattr`/`mdls`/`csrutil`/`spctl` 的结果及 TCC 段的 `E_PERM` 原因。
7. **JSON 写出与脱敏边界**。macOS BSD `date` 无 `%3N`，日志时间戳统一写 `.000Z` 毫秒位；报告 JSON 由脚本拼接后经 `plutil -lint` 校验并原子 `mv` 落盘。日志与报告只含阶段、状态、计数、短码与简因；`err` 不写完整命令输出，`<TARGET_APP>` 为测试路径；不写主机名、用户名、真实令牌、密钥与外部地址。`<WORK_DIR>/stage/` 保存原始命令输出供靶场排障，用完按清理节删除，不提交入库。
8. **bash 3.2 兼容约束**。不使用关联数组、`mapfile`、`${var,,}`、GNU `find -maxdepth`；字段合并用位置参数与全局 `MERGED_VAL` 传递，配置解析用系统自带 `plutil -extract <key> json -o -` 区分字符串与非字符串字段（非字符串归 `E_VERIFY`），拒绝含 `\uXXXX` 的复杂字符串转义以免误解码路径。`set -u` 打开但未开 `set -e`，所有外部命令失败均显式分类。

## 配置、占位符与日志

占位符按 D02 第 2 节列出本卡实际用到的项：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>` 为 D02 标准项；`<TARGET_APP>`、`<OUTPUT_JSON>`、`<WORK_DIR>` 来自 R-C2X-271 交接行，按本卡专用四层注入，不在源码中硬编码取值。所有占位符只出现在卡头与说明文字中，源码使用对应的 `CSKF_*` 环境变量、JSON 字段与命令行选项。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期默认宏（shell 承接） | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | D02 `path`，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象；用 `plutil -lint` 校验 |
| `<LOG_LEVEL>` | D02 `enum`，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | JSON Lines 过滤阈值，低于该级别不写 |
| `<LOG_FILE>` | D02 `path`，默认 `./cskf.jsonl`；JSON Lines 追加写，仅当前用户可读写 | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `--log-file` | 脚本自产阶段日志路径；配置加载前写 `stderr` |
| `<TARGET_APP>` | 卡级 `path`，默认 `./lab/Sample.app`；可为绝对路径或相对路径，长度 ≤260，不含 `..` | `target_app` | `CSKF_TARGET_APP` | `CSKF_TARGET_APP_DEFAULT` | `--target-app` | `xattr -l` 与 `mdls` 的检查目标；自建测试应用或目录 |
| `<OUTPUT_JSON>` | 卡级 `path`，默认 `./quarantine-tcc-baseline.json`；长度 ≤260，不含 `..` | `output_json` | `CSKF_OUTPUT_JSON` | `CSKF_OUTPUT_JSON_DEFAULT` | `--output-json` | 汇总基线 JSON 落盘路径，先写 `.tmp` 再 `plutil -lint` 与原子替换 |
| `<WORK_DIR>` | 卡级 `path`，默认 `./cskf-work`；长度 ≤260，不含 `..` | `work_dir` | `CSKF_WORK_DIR` | `CSKF_WORK_DIR_DEFAULT` | `--work-dir` | 创建 `<WORK_DIR>/stage/` 保存各命令原始输出，便于靶场排障 |

合并顺序：命令行 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > `CSKF_*_DEFAULT` 默认值。默认配置文件不存在时跳过文件层并记 WARN；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`）；配置读权限被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB 或顶层非对象退出 3（`E_JSON`）；JSON 字段非字符串或含 `\uXXXX` 转义退出 3（`E_VERIFY`）；未知字段只记字段名 WARN 并忽略；`<LOG_LEVEL>` 非枚举或路径越界/含 `..` 退出 1（`E_ARG`）。脚本另有 `--help` 与 `--selftest`（纯内存自检，不调用外部检查命令、不写文件、不读 TCC.db）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `plutil -lint cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "log_file": "./cskf.jsonl",
  "target_app": "./lab/Sample.app",
  "output_json": "./quarantine-tcc-baseline.json",
  "work_dir": "./cskf-work"
}
```
条件：仅在隔离靶场临时目录使用；`target_app` 指向本地自建测试目标，不写外部地址与凭据，测试后删除，不提交入库；JSON 不支持注释与尾随逗号。
检测/噪声：读取配置只访问本地配置文件，不产生网络包、`xattr`/`sqlite3` 调用或 TCC 变更；`config.loaded` 只记合并后的日志级别与路径摘要，不打印配置全文。

脚本按 D02 第 4 节向 `<LOG_FILE>`（配置加载前为 `stderr`）输出 JSON Lines，`component` 固定 `tccquar`；固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`，BSD `date` 无 `%3N` 故毫秒位写 `000`）、`level`、`component`、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`、`duration_ms`，无扩展字段。事件名：`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`baseline.begin`、`check.begin`、`check.ok`、`check.fail`、`baseline.written`、`baseline.verified`、`selftest.ok`、`fatal`。

一条虚构的成功流程日志示例（时间戳与计数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"tccquar","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO output_json=./quarantine-tcc-baseline.json"}
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"tccquar","event":"check.ok","session_id":"","task_id":"","rc":0,"msg":"quarantine attribute parsed: flag=0083","bytes":412}
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"tccquar","event":"check.fail","session_id":"","task_id":"","rc":4,"msg":"tcc_user read failed","err":"E_PERM: Operation not permitted"}
{"ts":"2026-12-23T08:00:01.000Z","level":"INFO","component":"tccquar","event":"baseline.written","session_id":"","task_id":"","rc":4,"msg":"baseline json written and lint verified"}
```
条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 以 `umask 077` 创建并追加写，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 或 `plutil -lint` 校验；`check.fail` 的 `err` 只含短码与简短原因，不含原始 stderr 全文。
检测/噪声：日志是本脚本自产记录，**不是 macOS 系统遥测**；`msg`/`err` 不含真实 URL 之外的身份信息、令牌或密钥；`<WORK_DIR>/stage/` 原始命令输出可能含本地测试来源 URL，属靶场临时材料。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；六段采集全部成功且 JSON 写出、`plutil -lint` 通过 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`<LOG_LEVEL>` 非枚举；路径超 260 字符或含 `..`；显式 `--config` 不存在；`<TARGET_APP>` 不存在导致 `xattr: No such file`；TCC.db 文件不存在；`spctl` 不可用（`command not found`） |
| 2 | `E_INTERNAL` | 外部检查命令出现未归类非零返回；`<WORK_DIR>`/`<OUTPUT_JSON>`/`<LOG_FILE>` 创建以外的非权限 I/O 失败；未预期错误 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、顶层非对象（`E_JSON`）；JSON 字段类型非字符串或含 `\uXXXX`、quarantine/TCC 行解析失败、生成的 `<OUTPUT_JSON>` 未通过 `plutil -lint`（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置、创建 `<WORK_DIR>`/输出父目录、写 `<LOG_FILE>` 或 `<OUTPUT_JSON>` 被拒；`sqlite3 -readonly` 报 `Operation not permitted`（终端无 Full Disk Access）或 `unable to open database file`（路径不可访问） |

构建：`bash -n quarantine与TCC状态检查.sh`（bash 3.2+ 与 macOS 13/14 自带命令；仅做语法检查，不执行任何系统查询、不生成编译产物）。

校验：`./quarantine与TCC状态检查.sh --selftest`（纯内存核对 JSON 转义、quarantine 四段解析、mdls 条目提取与 `auth_value` 映射，不写文件、不调用 `xattr`/`mdls`/`sqlite3`/`csrutil`/`spctl`；期望最后一行 `selftest ok`、退出 0；D02 公共约定见 [公共约定](../../../../项目文档/代码卡组装/公共约定.md)）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `quarantine与TCC状态检查.sh`。每段块首句写明「文件名 + 第 n/12 段：职责」。

### 1. 文件头、默认常量与全局状态

本段给出 `quarantine与TCC状态检查.sh` 的用途说明、bash 3.2 运行约束、D02 默认宏承接常量与全局状态。所有占位符默认值集中在此，运行时按四层注入覆盖；`SECTIONS` 与 `ERR_*` 数组用 bash 3.2 支持的索引数组保存报告片段与失败汇总。

```bash
# quarantine与TCC状态检查.sh 第 1/12 段：文件头、默认常量与全局状态
#!/bin/bash
# quarantine与TCC状态检查.sh —— R-C2X-271 macOS quarantine 与 TCC 状态只读检查
# 用途：在授权隔离 macOS 13/14 虚拟机内只读采集 quarantine 属性、Spotlight 下载来源、
#       TCC.db 授权项与 SIP/Gatekeeper 状态，汇总为 <OUTPUT_JSON> 基线。
# 输入：--config/CSKF_CONFIG（D02 四层配置）、--target-app、--output-json、--work-dir、
#       --log-level、--log-file、--selftest、--help。
# 依赖：bash 3.2+ 与 macOS 13/14 自带 xattr、mdls、/usr/bin/sqlite3 -readonly、
#       csrutil、spctl、plutil、date、wc、tr、mkdir、mv；无第三方包与网络访问。
# 输出：<LOG_FILE> 上 D02 JSON Lines；<OUTPUT_JSON> 上基线 JSON；退出码 0–4。
# 边界：不调用 tccutil reset、不写 TCC.db、不剥离 quarantine、不绕过授权弹窗。
set -u

# D02 第 2、6 节：默认宏在 bash 中以 CSKF_<NAME>_DEFAULT 承接，构建/运行环境可覆盖。
DEFAULT_CONFIG_FILE="${CSKF_CONFIG_DEFAULT:-./cskf.json}"       # <CONFIG_FILE> 入口
DEFAULT_LOG_LEVEL="${CSKF_LOG_LEVEL_DEFAULT:-INFO}"             # <LOG_LEVEL> 阈值
DEFAULT_LOG_FILE="${CSKF_LOG_FILE_DEFAULT:-./cskf.jsonl}"       # <LOG_FILE> JSONL 追加
DEFAULT_TARGET_APP="${CSKF_TARGET_APP_DEFAULT:-./lab/Sample.app}"  # <TARGET_APP> 检查目标
DEFAULT_OUTPUT_JSON="${CSKF_OUTPUT_JSON_DEFAULT:-./quarantine-tcc-baseline.json}"
DEFAULT_WORK_DIR="${CSKF_WORK_DIR_DEFAULT:-./cskf-work}"        # <WORK_DIR> 暂存目录

# 合并后的运行时变量；空串表示尚未由任何层注入。
CONFIG_FILE=""                 # 由 --config > CSKF_CONFIG > DEFAULT_CONFIG_FILE 决定
LOG_FILE=""                    # 合并后的 JSONL 路径；配置前 emit_log 写 stderr
LOG_LEVEL=""                   # 合并后的日志级别名
LOG_THRESHOLD=1                # 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
TARGET_APP=""                  # <TARGET_APP> 合并值
OUTPUT_JSON=""                 # <OUTPUT_JSON> 合并值
WORK_DIR=""                    # <WORK_DIR> 合并值
STAGE_DIR=""                   # 由 WORK_DIR 派生，保存命令原始输出

# 命令行覆盖值与模式标记；EXPLICIT_CONFIG 决定默认文件缺失是否按 E_ARG 退出。
CLI_CONFIG=""; CLI_LOG_LEVEL=""; CLI_LOG_FILE=""
CLI_TARGET_APP=""; CLI_OUTPUT_JSON=""; CLI_WORK_DIR=""
EXPLICIT_CONFIG=0              # 1 表示 --config 或 CSKF_CONFIG 显式指定
DO_HELP=0                      # --help 不读配置、不调用系统命令
DO_SELFTEST=0                  # --selftest 纯内存自检，不写文件

# D02 第 5.1 节退出码常量与日志组件名。
RC_OK=0; RC_ARG=1; RC_INTERNAL=2; RC_VERIFY=3; RC_PERM=4
COMPONENT="tccquar"            # D02 第 4.1 节 component 短名，全卡保持一致

# run_capture 的本次结果：数值分类、错误短码与简短原因，供各采集段判定。
LAST_RC=0; LAST_SHORT=""; LAST_ERR=""

# 报告片段与失败汇总；bash 3.2 无关联数组，采用并行索引数组记录错误。
SECTIONS=()                    # 每项为 "json_key":{...} 形式的报告片段
ERR_CODES=(); ERR_SHORTS=(); ERR_SECTIONS=(); ERR_MSGS=()
FINAL_RC=0                     # main 汇总所有失败段后的最大退出码
KNOWN_FIELDS=" log_level log_file target_app output_json work_dir "
```
条件：见卡头前提；本段只有声明与静态默认值，需在 bash 3.2 或更高版本解释，默认宏可被 `CSKF_*_DEFAULT` 环境变量覆盖。
检测/噪声：无独立行为，随主流程触发；不创建文件、不调用外部命令、不产生系统遥测。

### 2. UTC 时间戳、JSON 转义与日志写出

本段实现 `now_utc`、`json_escape`、`emit_log`、`die`、`record_error` 与 `max_error_code`。日志按 D02 第 4 节在 `<LOG_FILE>` 或配置加载前的 `stderr` 上输出固定字段与可选字段；`die` 用于命令行与配置的立即终止，`record_error` 用于采集段的非致命失败汇总。

```bash
# quarantine与TCC状态检查.sh 第 2/12 段：UTC 时间戳、JSON 转义与日志写出
# now_utc：生成 RFC 3339 UTC 毫秒时间戳；无输入，返回 "YYYY-MM-DDTHH:MM:SS.000Z" 字符串。
# macOS BSD date 不支持 %3N，故毫秒位固定 000，不伪造采样精度。
now_utc() {
    printf '%s.000Z' "$(date -u '+%Y-%m-%dT%H:%M:%S')"
}

# json_escape：把任意单行/多行文本转义为可嵌入 JSON 双引号的内容（不含外层引号）。
# 输入为原始字符串，输出为转义后文本；UTF-8 多字节按字节保留，C0 控制字符转 \u00XX。
json_escape() {
    local s="$1" out="" i c ord
    local LC_ALL=C               # 按字节解释，避免多字节字符被 printf 字符常量误读
    for ((i = 0; i < ${#s}; i++)); do
        c="${s:i:1}"
        case "$c" in
            '"') out+='\"' ;;    # JSON 字符串分隔符必须转义
            '\') out+='\\' ;;    # 反斜杠自身转义
            $'\t') out+='\t' ;;  # 制表符与换行不得原样出现在单行 JSON 中
            $'\r') out+='\r' ;;
            $'\n') out+='\n' ;;
            *)
                # 单引号无法用 printf 的 'X 字符常量形式表达自身，直接保留
                if [[ "$c" == "'" ]]; then out+="'"; continue; fi
                printf -v ord '%d' "'$c" 2>/dev/null || ord=32
                if ((ord < 32)); then
                    printf -v c '\\u%04x' "$ord"
                fi
                out+="$c"
                ;;
        esac
    done
    printf '%s' "$out"
}

# emit_log：按 D02 第 4 节写一条 JSON Lines；输入 level/event/rc/msg 与可选 --err/--bytes/--duration-ms。
# 低于 LOG_THRESHOLD 直接返回；msg/err 截断 256 字节；写日志失败不改变程序流程与退出码。
emit_log() {
    local level="$1" event="$2" rc="$3" msg="$4" thr err="" bytes="" duration_ms=""
    shift 4
    # 逐项解析可选字段；不识别的参数忽略，保证调用简单
    while (($#)); do
        case "$1" in
            --err) err="${2:-}"; shift 2 ;;
            --bytes) bytes="${2:-}"; shift 2 ;;
            --duration-ms) duration_ms="${2:-}"; shift 2 ;;
            *) shift ;;
        esac
    done
    case "$level" in
        DEBUG) thr=0 ;; INFO) thr=1 ;; WARN) thr=2 ;; ERROR) thr=3 ;; *) thr=1 ;;
    esac
    ((thr >= LOG_THRESHOLD)) || return 0
    local line
    line="{\"ts\":\"$(now_utc)\",\"level\":\"$level\",\"component\":\"$COMPONENT\","
    line+="\"event\":\"$(json_escape "$event")\",\"session_id\":\"\",\"task_id\":\"\","
    line+="\"rc\":$rc,\"msg\":\"$(json_escape "${msg:0:256}")\""
    # 可选字段仅在提供时追加，不写 null 占位
    [[ -n "$err" ]] && line+=",\"err\":\"$(json_escape "${err:0:256}")\""
    [[ -n "$bytes" ]] && line+=",\"bytes\":$bytes"
    [[ -n "$duration_ms" ]] && line+=",\"duration_ms\":$duration_ms"
    line+="}"
    # 配置加载前 LOG_FILE 为空，直接写 stderr；之后追加到仅当前用户可读的文件
    if [[ -n "$LOG_FILE" && -f "$LOG_FILE" ]]; then
        printf '%s\n' "$line" >> "$LOG_FILE" 2>/dev/null || printf '%s\n' "$line" >&2
    else
        printf '%s\n' "$line" >&2
    fi
}

# die：命令行或配置致命错误入口；输入退出码、D02 短码与简短原因，写 fatal 日志后退出。
die() {
    local code="$1" short="$2" msg="$3"
    emit_log ERROR fatal "$code" "aborted" --err "$short: $msg"
    printf 'fatal [%s]: %s\n' "$short" "$msg" >&2
    exit "$code"
}

# record_error：登记一段非致命失败，供报告 errors[] 与最终退出码汇总。
record_error() {
    ERR_CODES+=("$1"); ERR_SHORTS+=("$2"); ERR_SECTIONS+=("$3"); ERR_MSGS+=("$4")
}

# max_error_code：遍历 ERR_CODES 返回最大退出码；无错误返回 0（E_OK）。
max_error_code() {
    local i m=0 c
    for ((i = 0; i < ${#ERR_CODES[@]}; i++)); do
        c="${ERR_CODES[i]}"
        ((c > m)) && m="$c"
    done
    printf '%s' "$m"
}
```
条件：见卡头前提；`emit_log` 写 `stderr` 或已存在的 `<LOG_FILE>`，日志写失败不影响退出码；`emit_log`、`die` 与 `record_error` 在配置加载前后的行为由 `LOG_FILE` 是否非空切换。
检测/噪声：无独立系统行为，随主流程触发；日志为本脚本自产记录，不是 macOS 统一日志或 TCC 审计事件。

### 3. 文本辅助、用法与命令行参数解析

本段提供 `trim_ws`（去首尾空白）、`to_dec`（去前导零避免八进制误读）、`auth_label`（TCC `auth_value` 语义映射）、`usage` 与 `parse_args`。参数解析只写入 `CLI_*` 覆盖值与模式标记，不访问文件或外部命令，缺值与未知参数按 `E_ARG` 退出 1。

```bash
# quarantine与TCC状态检查.sh 第 3/12 段：文本辅助、用法与命令行参数解析
# trim_ws：去除字符串首尾空白；输入原始文本，返回去空白后的文本，空串返回空串。
trim_ws() {
    local s="$1"
    s="${s#"${s%%[![:space:]]*}"}"
    s="${s%"${s##*[![:space:]]}"}"
    printf '%s' "$s"
}

# to_dec：去掉十进制数字串的前导零；用于 timestamp 等可能带前导零的字段，避免算术八进制解释。
to_dec() {
    local s="$1"
    while [[ "$s" == 0* && ${#s} -gt 1 ]]; do s="${s#0}"; done
    [[ "$s" =~ ^[0-9]+$ ]] || s=0
    printf '%s' "$s"
}

# auth_label：把 TCC access.auth_value 整数映射为可读标签；未知值返回 "unknown(N)" 而不丢弃原值。
auth_label() {
    case "$1" in
        0) printf '%s' "denied" ;;
        1) printf '%s' "unknown" ;;
        2) printf '%s' "allowed" ;;
        3) printf '%s' "limited" ;;
        *) printf 'unknown(%s)' "$1" ;;
    esac
}

# usage：向 stdout 打印本卡命令行用法与四层配置优先级，无输入/返回值。
usage() {
    cat <<'EOF'
macOS quarantine & TCC read-only baseline check (R-C2X-271)
  --config <file>        JSON config (D02: CLI > env > JSON > default)
  --log-level <L>        DEBUG|INFO|WARN|ERROR
  --log-file <path>      JSON Lines log path
  --target-app <path>    app or directory to inspect with xattr -l / mdls
  --output-json <path>   baseline JSON output path
  --work-dir <path>      staging directory for raw command outputs
  --selftest             pure in-memory check; no commands, no file writes
  --help                 print this message
EOF
}

# parse_args：扫描 argv，把命令行覆盖值写入 CLI_* 与模式标记；未知参数或缺值抛 E_ARG。
parse_args() {
    local name val
    while (($#)); do
        name="$1"
        case "$name" in
            --help) DO_HELP=1; return 0 ;;
            --selftest) DO_SELFTEST=1; shift ;;
            --config|--log-level|--log-file|--target-app|--output-json|--work-dir)
                # 每个带值选项都要求下一个参数存在且非空，避免空串意外覆盖下层配置
                (($# >= 2)) && [[ -n "$2" ]] || die "$RC_ARG" E_ARG "$name requires a non-empty value"
                val="$2"; shift 2
                case "$name" in
                    --config) CLI_CONFIG="$val"; EXPLICIT_CONFIG=1 ;;
                    --log-level) CLI_LOG_LEVEL="$val" ;;
                    --log-file) CLI_LOG_FILE="$val" ;;
                    --target-app) CLI_TARGET_APP="$val" ;;
                    --output-json) CLI_OUTPUT_JSON="$val" ;;
                    --work-dir) CLI_WORK_DIR="$val" ;;
                esac
                ;;
            *) die "$RC_ARG" E_ARG "unknown argument: $name" ;;
        esac
    done
}
```
条件：见卡头前提；`--help` 与 `--selftest` 不读取配置文件；其余选项只记录覆盖值，实际合并与校验在 `load_config` 执行。
检测/噪声：参数解析只读 argv 并写 `stderr`（错误时），不调用系统检查命令、不创建目录或文件、不写 TCC 相关状态。

### 4. 四层配置合并、JSON 字段读取与路径校验

本段实现 `cfg_get_string`、`merge_field`、`validate_path` 与 `load_config`。配置路径与字段按命令行 > `CSKF_*` > JSON > 默认宏合并；`plutil -lint` 校验语法，`plutil -extract <key> json -o -` 以首字符是否为双引号区分字符串与非字符串类型，未知字段仅记 WARN 字段名。

```bash
# quarantine与TCC状态检查.sh 第 4/12 段：四层配置合并、JSON 字段读取与路径校验
# cfg_get_string：从 CONFIG_FILE 读取单个字符串字段；返回 0 并输出结果，2 表示字段缺失，3 表示类型不符或转义不支持。
cfg_get_string() {
    local key="$1" raw
    raw="$(/usr/bin/plutil -extract "$key" json -o - "$CONFIG_FILE" 2>/dev/null)" || return 2
    # plutil 的 json 输出对字符串保留外层双引号；其他类型（数字/布尔/null/对象）首字符不是引号
    [[ "${raw:0:1}" == '"' && "${raw: -1}" == '"' ]] || return 3
    raw="${raw:1:${#raw}-2}"
    # 本卡路径与级别值只接受常见转义；含 \uXXXX 拒绝以免路径误解码
    [[ "$raw" == *'\u'* ]] && return 3
    raw="${raw//\\\"/\"}"      # 还原 JSON 的 \"
    raw="${raw//\\\\/\\}"      # 还原 JSON 的 \\
    printf '%s' "$raw"
}

# merge_field：按 D02 优先级合并单字段，结果放入全局 MERGED_VAL；输入顺序为 CLI、环境、JSON、默认值。
merge_field() {
    local cli="$1" envv="$2" jsonv="$3" defv="$4"
    if [[ -n "$cli" ]]; then MERGED_VAL="$cli"
    elif [[ -n "$envv" ]]; then MERGED_VAL="$envv"
    elif [[ -n "$jsonv" ]]; then MERGED_VAL="$jsonv"
    else MERGED_VAL="$defv"
    fi
}

# validate_path：校验路径长度 ≤260 且不含 ".."；输入字段名与路径值，非法时按 E_ARG 退出。
validate_path() {
    local name="$1" path="$2"
    ((${#path} <= 260)) || die "$RC_ARG" E_ARG "$name exceeds 260 characters"
    [[ "$path" != *".."* ]] || die "$RC_ARG" E_ARG "$name must not contain '..'"
}

# load_config：完成路径解析、语法校验、四层合并与值校验，并设置 LOG_THRESHOLD 与 STAGE_DIR。
# 失败分支：显式配置缺失 E_ARG(1)、读取拒绝 E_PERM(4)、JSON 非法 E_JSON(3)、字段类型 E_VERIFY(3)、枚举/路径 E_ARG(1)。
load_config() {
    local raw="" json_val="" jr envv="" bytes key line
    if [[ -n "$CLI_CONFIG" ]]; then
        CONFIG_FILE="$CLI_CONFIG"; EXPLICIT_CONFIG=1
    elif [[ -n "${CSKF_CONFIG:-}" ]]; then
        CONFIG_FILE="$CSKF_CONFIG"; EXPLICIT_CONFIG=1
    else
        CONFIG_FILE="$DEFAULT_CONFIG_FILE"; EXPLICIT_CONFIG=0
    fi
    if [[ ! -f "$CONFIG_FILE" ]]; then
        # 默认配置文件不存在时跳过文件层；显式指定的路径不存在必须报错
        ((EXPLICIT_CONFIG)) && die "$RC_ARG" E_ARG "explicit config not found"
        emit_log WARN config.default_missing 1 "default config missing; defaults used"
    else
        [[ -r "$CONFIG_FILE" ]] || die "$RC_PERM" E_PERM "config file read denied"
        bytes="$(wc -c < "$CONFIG_FILE" 2>/dev/null | tr -d '[:space:]')"
        [[ -n "$bytes" ]] || die "$RC_INTERNAL" E_INTERNAL "config size check failed"
        ((bytes <= 1048576)) || die "$RC_VERIFY" E_JSON "config exceeds 1 MiB"
        # BSD head 检查 UTF-8 BOM；存在 BOM 归 E_JSON
        read -r -n 3 raw < "$CONFIG_FILE" || true
        [[ "$raw" == $'\xef\xbb\xbf' ]] && die "$RC_VERIFY" E_JSON "config contains UTF-8 BOM"
        /usr/bin/plutil -lint "$CONFIG_FILE" >/dev/null 2>&1 || die "$RC_VERIFY" E_JSON "config JSON invalid"
        # 逐字段读取；返回 2 视为缺失继续，返回 3 视为类型/编码不符
        json_val=""
        if json_val="$(cfg_get_string log_level)"; then :; else
            jr="$?"; ((jr == 2)) || die "$RC_VERIFY" E_VERIFY "log_level must be a JSON string"
        fi
        LOG_LEVEL_JSON="$json_val"
        json_val=""
        if json_val="$(cfg_get_string log_file)"; then :; else
            jr="$?"; ((jr == 2)) || die "$RC_VERIFY" E_VERIFY "log_file must be a JSON string"
        fi
        LOG_FILE_JSON="$json_val"
        json_val=""
        if json_val="$(cfg_get_string target_app)"; then :; else
            jr="$?"; ((jr == 2)) || die "$RC_VERIFY" E_VERIFY "target_app must be a JSON string"
        fi
        TARGET_APP_JSON="$json_val"
        json_val=""
        if json_val="$(cfg_get_string output_json)"; then :; else
            jr="$?"; ((jr == 2)) || die "$RC_VERIFY" E_VERIFY "output_json must be a JSON string"
        fi
        OUTPUT_JSON_JSON="$json_val"
        json_val=""
        if json_val="$(cfg_get_string work_dir)"; then :; else
            jr="$?"; ((jr == 2)) || die "$RC_VERIFY" E_VERIFY "work_dir must be a JSON string"
        fi
        WORK_DIR_JSON="$json_val"
        # 未知字段只记录字段名，不打印值，避免误放的配置内容进入日志
        while IFS= read -r line; do
            [[ "$line" == *" => "* ]] || continue
            key="${line%% => *}"; key="${key#\"}"; key="${key%\"}"
            case " $KNOWN_FIELDS " in *" $key "*) ;; *)
                emit_log WARN config.unknown_field 0 "unknown config field ignored: $key" ;;
            esac
        done < <(/usr/bin/plutil -p "$CONFIG_FILE" 2>/dev/null)
    fi
    # 四层合并：命令行 > 环境变量 > JSON 字段 > 默认常量
    envv="${CSKF_LOG_LEVEL:-}";    merge_field "$CLI_LOG_LEVEL" "$envv" "${LOG_LEVEL_JSON:-}" "$DEFAULT_LOG_LEVEL"; LOG_LEVEL="$MERGED_VAL"
    envv="${CSKF_LOG_FILE:-}";     merge_field "$CLI_LOG_FILE" "$envv" "${LOG_FILE_JSON:-}" "$DEFAULT_LOG_FILE"; LOG_FILE="$MERGED_VAL"
    envv="${CSKF_TARGET_APP:-}";   merge_field "$CLI_TARGET_APP" "$envv" "${TARGET_APP_JSON:-}" "$DEFAULT_TARGET_APP"; TARGET_APP="$MERGED_VAL"
    envv="${CSKF_OUTPUT_JSON:-}";  merge_field "$CLI_OUTPUT_JSON" "$envv" "${OUTPUT_JSON_JSON:-}" "$DEFAULT_OUTPUT_JSON"; OUTPUT_JSON="$MERGED_VAL"
    envv="${CSKF_WORK_DIR:-}";     merge_field "$CLI_WORK_DIR" "$envv" "${WORK_DIR_JSON:-}" "$DEFAULT_WORK_DIR"; WORK_DIR="$MERGED_VAL"
    case "$LOG_LEVEL" in
        DEBUG) LOG_THRESHOLD=0 ;; INFO) LOG_THRESHOLD=1 ;;
        WARN) LOG_THRESHOLD=2 ;; ERROR) LOG_THRESHOLD=3 ;;
        *) die "$RC_ARG" E_ARG "log_level must be DEBUG/INFO/WARN/ERROR" ;;
    esac
    validate_path log_file "$LOG_FILE"; validate_path target_app "$TARGET_APP"
    validate_path output_json "$OUTPUT_JSON"; validate_path work_dir "$WORK_DIR"
    STAGE_DIR="${WORK_DIR%/}/stage"    # 命令原始输出的固定暂存位置
    emit_log INFO config.loaded 0 "config loaded: log_level=$LOG_LEVEL output_json=$OUTPUT_JSON work_dir=$WORK_DIR"
}
```
条件：见卡头前提；`plutil` 须支持 `-extract <key> json -o -`（macOS 13/14 自带）；配置示例只使用本地测试路径；未知字段只记字段名。
检测/噪声：读取配置会访问本地配置文件并写 `stderr`/`<LOG_FILE>`；不调用 `xattr`/`mdls`/`sqlite3`/`csrutil`/`spctl`，不产生网络流量或 TCC 变更。

### 5. 只读命令执行、原始输出分类与错误登记

本段实现 `run_capture`：把外部只读命令的 stdout/stderr 合并到 `<WORK_DIR>/stage/` 下的固定文件，按输出文本把非零返回分类为 `E_PERM`（`Operation not permitted`、`unable to open database file`）、`E_NOT_FOUND`（`xattr: No such file`、`command not found`）或 `E_INTERNAL`，并通过 `classify_capture` 记录 `check.begin`/`check.ok`/`check.fail` 日志。

```bash
# quarantine与TCC状态检查.sh 第 5/12 段：只读命令执行、输出分类与错误登记
# classify_capture：按 outfile 的错误短句设置 LAST_RC/LAST_SHORT/LAST_ERR；输入段名、命令返回码与输出文件。
# "Operation not permitted" 与 "unable to open database file" 归 E_PERM(4)，文件/命令缺失归 E_NOT_FOUND(1)。
classify_capture() {
    local section="$1" cmd_rc="$2" outfile="$3" text="" bytes=""
    if ((cmd_rc == 0)); then
        LAST_RC=0; LAST_SHORT=""; LAST_ERR=""; return 0
    fi
    text="$(<"$outfile")"
    bytes="$(wc -c < "$outfile" 2>/dev/null | tr -d '[:space:]')"
    case "$text" in
        *"Operation not permitted"*)
            LAST_RC="$RC_PERM"; LAST_SHORT="E_PERM"; LAST_ERR="Operation not permitted (TCC/FDA required)" ;;
        *"unable to open database file"*)
            LAST_RC="$RC_PERM"; LAST_SHORT="E_PERM"; LAST_ERR="unable to open database file" ;;
        *"xattr: No such file"*|*"No such file or directory"*)
            LAST_RC="$RC_ARG"; LAST_SHORT="E_NOT_FOUND"; LAST_ERR="target file not found" ;;
        *"command not found"*)
            LAST_RC="$RC_ARG"; LAST_SHORT="E_NOT_FOUND"; LAST_ERR="required system command unavailable" ;;
        *)
            LAST_RC="$RC_INTERNAL"; LAST_SHORT="E_INTERNAL"; LAST_ERR="command failed with status $cmd_rc" ;;
    esac
    emit_log ERROR check.fail "$LAST_RC" "$section read failed" --err "$LAST_SHORT: $LAST_ERR" --bytes "${bytes:-0}"
    record_error "$LAST_RC" "$LAST_SHORT" "$section" "$LAST_ERR"
    return 1
}

# run_capture：执行只读命令并把输出写入 outfile；输入段名、输出路径与完整命令数组。
# 失败不中断主流程，返回 classify_capture 的分类结果；调用方据此写出失败段 JSON。
run_capture() {
    local section="$1" outfile="$2"
    shift 2
    LAST_RC=0; LAST_SHORT=""; LAST_ERR=""
    emit_log DEBUG check.begin 0 "starting read-only check: $section"
    # 只收集命令输出，不修改命令参数；调用方保证参数中不含 shell 元字符注入
    "$@" > "$outfile" 2>&1 || LAST_RC=$?
    if ((LAST_RC == 0)); then
        local bytes
        bytes="$(wc -c < "$outfile" 2>/dev/null | tr -d '[:space:]')"
        emit_log INFO check.ok 0 "$section read ok" --bytes "${bytes:-0}"
        return 0
    fi
    classify_capture "$section" "$LAST_RC" "$outfile"
}

# append_failed_section：把一个失败段写入 SECTIONS，保留短码与简因供报告读者判读。
append_failed_section() {
    local key="$1"
    SECTIONS+=("\"$key\":{\"status\":\"failed\",\"short\":\"$(json_escape "$LAST_SHORT")\",\"detail\":\"$(json_escape "$LAST_ERR")\"}")
}
```
条件：见卡头前提；本段另需 `<WORK_DIR>/stage` 已创建且可写；被调用命令必须是白名单内的只读系统工具，不拼接字符串命令执行。
检测/噪声：执行 `xattr`/`mdls`/`sqlite3`/`csrutil`/`spctl` 会产生对应的文件元数据读取与进程 exec 事件（若主机部署了 Endpoint Security 或审计代理）；脚本自身日志只记短码与简因，不写原始 stderr 全文。

### 6. quarantine 扩展属性采集与四段解析

本段实现 `parse_quarantine_value` 与 `collect_quarantine`。先用 `-e`/`-L` 预检 `<TARGET_APP>`（缺失直接记 `E_NOT_FOUND`，对应 `xattr: No such file` 分支），再执行 `xattr -l`；仅解析 `com.apple.quarantine: ` 行的 `flag;timestamp;agent;UUID`，跳过其他属性与十六进制续行，并把列出的属性名收集进 `listed_attributes` 数组。

```bash
# quarantine与TCC状态检查.sh 第 6/12 段：quarantine 扩展属性采集与四段解析
# parse_quarantine_value：解析 "flag;timestamp;agent;UUID"；输入原始值，输出 JSON 对象字符串，成功返回 0，字段数或格式非法返回 1。
parse_quarantine_value() {
    local raw="$1" IFS=';' flag ts agent uuid dec="" qraw
    local -a parts
    qraw="$(json_escape "$raw")"
    read -r -a parts <<< "$raw"
    if (( ${#parts[@]} != 4 )); then
        printf '{"raw":"%s","parse_error":"expected 4 semicolon-separated fields"}' "$qraw"
        return 1
    fi
    flag="${parts[0]}"; ts="${parts[1]}"; agent="${parts[2]}"; uuid="${parts[3]}"
    # flag 为十六进制标志位；仅记录原文与十进制值，具体比特语义随版本变化
    if [[ "$flag" =~ ^[0-9a-fA-F]{4,}$ ]] && [[ "$ts" =~ ^[0-9]+$ ]]; then
        printf -v dec '%d' "0x$flag"
        printf '{"flag":"%s","flag_dec":%d,"timestamp":%s,"agent":"%s","uuid":"%s","raw":"%s"}' \
            "$(json_escape "$flag")" "$dec" "$(to_dec "$ts")" \
            "$(json_escape "$agent")" "$(json_escape "$uuid")" "$qraw"
        return 0
    fi
    printf '{"raw":"%s","parse_error":"flag or timestamp format invalid"}' "$qraw"
    return 1
}

# collect_quarantine：执行 xattr -l <TARGET_APP> 并解析 quarantine 行；无返回值，结果追加至 SECTIONS。
# 失败分支：目标不存在按 E_NOT_FOUND 登记；xattr 非零由 run_capture 分类；四段格式错误记 parse_error 并归 E_VERIFY。
collect_quarantine() {
    local outfile="$STAGE_DIR/xattr.txt" line name qraw="" attrs="" qobj="" qr
    if [[ ! -e "$TARGET_APP" && ! -L "$TARGET_APP" ]]; then
        LAST_RC="$RC_ARG"; LAST_SHORT="E_NOT_FOUND"; LAST_ERR="xattr: No such file"
        emit_log ERROR check.fail "$RC_ARG" "quarantine read failed" --err "E_NOT_FOUND: $LAST_ERR"
        record_error "$RC_ARG" "E_NOT_FOUND" "quarantine" "$LAST_ERR"
        append_failed_section quarantine
        return 1
    fi
    if ! run_capture quarantine "$outfile" /usr/bin/xattr -l "$TARGET_APP"; then
        append_failed_section quarantine
        return 1
    fi
    # xattr -l 的属性行形如 "name: value"；8 位十六进制开头的行是二进制属性十六进制续行
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            com.apple.quarantine:*) qraw="${line#com.apple.quarantine: }" ;;
            ""|[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]'  '*) ;;
            *:*)
                name="${line%%: *}"
                attrs+="${attrs:+,}\"$(json_escape "$name")\""
                ;;
        esac
    done < "$outfile"
    if [[ -z "$qraw" ]]; then
        SECTIONS+=("\"quarantine\":{\"status\":\"ok\",\"present\":false,\"listed_attributes\":[$attrs]}")
        emit_log INFO check.ok 0 "quarantine attribute not present" --bytes 0
        return 0
    fi
    qobj="$(parse_quarantine_value "$qraw")"; qr="$?"
    ((qr == 0)) || { record_error "$RC_VERIFY" E_VERIFY quarantine "quarantine value format invalid";
        emit_log WARN check.fail "$RC_VERIFY" "quarantine value parse error" --err "E_VERIFY: expected flag;timestamp;agent;UUID"; }
    SECTIONS+=("\"quarantine\":{\"status\":\"ok\",\"present\":true,\"value\":$qobj,\"listed_attributes\":[$attrs]}")
}
```
条件：见卡头前提；`<TARGET_APP>` 须为授权隔离靶场内的自建应用/目录；`xattr -l` 只读列属性，不含 `-d`/`-c`。
检测/噪声：`xattr -l` 触发目标路径的扩展属性读取（可由 Endpoint Security 文件事件观测）；报告中的 `flag` 为十六进制原文与十进制值，`agent`/`UUID`/来源线索仅反映本地测试目标状态。

### 7. Spotlight 下载来源与下载时间解析

本段实现 `collect_mdls`，执行 `mdls -name kMDItemWhereFroms -name kMDItemDownloadedDate <TARGET_APP>`。输出为 OpenStep 风格的多行数组或 `(null)`；脚本按字段名状态机收集引号内的来源 URL 与下载时间，转成 JSON 字符串数组，避免把 `mdls` 文本直接当作 JSON。

```bash
# quarantine与TCC状态检查.sh 第 7/12 段：Spotlight 下载来源与下载时间解析
# collect_mdls：执行 mdls 并解析 kMDItemWhereFroms 与 kMDItemDownloadedDate；无返回值，结果追加至 SECTIONS。
# 失败分支：目标缺失按 E_NOT_FOUND 登记；mdls 非零由 run_capture 分类；属性为 (null) 时输出空数组。
collect_mdls() {
    local outfile="$STAGE_DIR/mdls.txt" line field="" val froms="" dates=""
    if [[ ! -e "$TARGET_APP" && ! -L "$TARGET_APP" ]]; then
        LAST_RC="$RC_ARG"; LAST_SHORT="E_NOT_FOUND"; LAST_ERR="mdls: target not found"
        emit_log ERROR check.fail "$RC_ARG" "mdls read failed" --err "E_NOT_FOUND: $LAST_ERR"
        record_error "$RC_ARG" "E_NOT_FOUND" "mdls" "$LAST_ERR"
        append_failed_section mdls
        return 1
    fi
    if ! run_capture mdls "$outfile" /usr/bin/mdls -name kMDItemWhereFroms -name kMDItemDownloadedDate "$TARGET_APP"; then
        append_failed_section mdls
        return 1
    fi
    # OpenStep 数组以 "_key = (" 起始、");" 结束；"(null)" 表示属性不存在或未索引
    while IFS= read -r line || [[ -n "$line" ]]; do
        case "$line" in
            _kMDItemWhereFroms*)
                if [[ "$line" == *"(null)"* ]]; then field=""; else field="where_froms"; fi
                ;;
            _kMDItemDownloadedDate*)
                if [[ "$line" == *"(null)"* ]]; then field=""; else field="downloaded_dates"; fi
                ;;
            ");"*) field="" ;;
            *)
                [[ -n "$field" ]] || continue
                val="$(trim_ws "$line")"
                # 仅收集被双引号包裹的值，去掉外层引号并还原 \" 转义
                [[ "${val:0:1}" == '"' && "${val: -1}" == '"' ]] || continue
                val="${val:1:${#val}-2}"; val="${val//\\\"/\"}"
                if [[ "$field" == "where_froms" ]]; then
                    froms+="${froms:+,}\"$(json_escape "$val")\""
                else
                    dates+="${dates:+,}\"$(json_escape "$val")\""
                fi
                ;;
        esac
    done < "$outfile"
    SECTIONS+=("\"mdls\":{\"status\":\"ok\",\"where_froms\":[$froms],\"downloaded_dates\":[$dates]}")
}
```
条件：见卡头前提；`mdls` 的元数据依赖 Spotlight 索引，未索引或索引关闭时两数组为空；示例来源 URL 只允许本机回环测试服务。
检测/噪声：`mdls` 读取目标文件的元数据索引（可产生文件属性/元数据服务查询事件）；报告保留原始来源字符串，教学时应确认 `<TARGET_APP>` 仅含本地测试下载记录，不含真实个人 URL。

### 8. TCC.db 只读查询与授权项解析

本段实现 `collect_tcc_db`，分别对 `$HOME/Library/Application Support/com.apple.TCC/TCC.db` 与 `/Library/Application Support/com.apple.TCC/TCC.db` 执行 `/usr/bin/sqlite3 -readonly -noheader -separator '|'` 与 `select service,client,auth_value,last_modified from access;`。解析每行四列并映射 `auth_value`（0 denied、1 unknown、2 allowed、3 limited），记录 `row_count`；数据库文件不存在归 `E_NOT_FOUND`，`Operation not permitted`/`unable to open database file` 归 `E_PERM`。

```bash
# quarantine与TCC状态检查.sh 第 8/12 段：TCC.db 只读查询与授权项解析
# collect_tcc_db：只读查询单个 TCC.db 的 access 表；输入段名、数据库路径、暂存文件路径，结果追加至 SECTIONS。
# 失败分支：文件缺失 E_NOT_FOUND(1)；sqlite3 权限/打开失败由 run_capture 归 E_PERM(4)；行字段非法记 parse_warnings。
collect_tcc_db() {
    local label="$1" db_path="$2" outfile="$3"
    local line svc cli auth lm extra="" label_txt rows="" count=0 warns=0
    if [[ ! -f "$db_path" ]]; then
        LAST_RC="$RC_ARG"; LAST_SHORT="E_NOT_FOUND"; LAST_ERR="TCC database file not found: $label"
        emit_log ERROR check.fail "$RC_ARG" "TCC db missing: $label" --err "E_NOT_FOUND: $LAST_ERR"
        record_error "$RC_ARG" "E_NOT_FOUND" "$label" "TCC database file not found"
        append_failed_section "$label"
        return 1
    fi
    # -readonly 保证即使权限允许也不会写入；-separator '|' 让 bash 可按四列解析
    if ! run_capture "$label" "$outfile" /usr/bin/sqlite3 -readonly -noheader -separator '|' "$db_path" \
            "select service,client,auth_value,last_modified from access;"; then
        append_failed_section "$label"
        return 1
    fi
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ -z "$line" ]] && continue
        IFS='|' read -r svc cli auth lm extra <<< "$line"
        # 合法行须恰有四列，auth_value 与 last_modified 为非负整数
        if [[ -n "$extra" ]] || [[ ! "$auth" =~ ^[0-9]+$ ]] || [[ ! "$lm" =~ ^[0-9]+$ ]]; then
            ((warns++))
            continue
        fi
        label_txt="$(auth_label "$auth")"
        rows+="${rows:+,}{\"service\":\"$(json_escape "$svc")\",\"client\":\"$(json_escape "$cli")\","
        rows+="\"auth_value\":$(to_dec "$auth"),\"auth_value_label\":\"$label_txt\","
        rows+="\"last_modified\":$(to_dec "$lm")}"
        ((count++))
    done < "$outfile"
    ((warns > 0)) && emit_log WARN check.fail "$RC_VERIFY" "$label row parse warnings" \
        --err "E_VERIFY: malformed rows skipped" --bytes "$warns"
    SECTIONS+=("\"$label\":{\"status\":\"ok\",\"query\":\"select service,client,auth_value,last_modified from access\",\"row_count\":$count,\"parse_warnings\":$warns,\"entries\":[$rows]}")
}
```
条件：见卡头前提；用户库路径依赖 `$HOME`，系统库路径为 `/Library/Application Support/com.apple.TCC/TCC.db`；终端需 Full Disk Access 才可读两库，`-readonly` 只做只读打开。
检测/噪声：`sqlite3 -readonly` 读取受 TCC 保护的数据库文件，若采集代理开启可观测文件打开与 exec（`sqlite3 -readonly ... select ... from access`）；报告只列授权项，不修改 `auth_value` 或 `last_modified`。

### 9. SIP 与 Gatekeeper 状态采集

本段实现 `collect_csrutil` 与 `collect_spctl`，分别执行只读的 `csrutil status` 与 `spctl --status`。解析输出中的 `enabled`/`disabled` 关键字形成结构化状态并保留 `raw` 行；`spctl` 不可用（`command not found`）按 `E_NOT_FOUND` 记录，不据此推断 Gatekeeper 已关闭。

```bash
# quarantine与TCC状态检查.sh 第 9/12 段：SIP 与 Gatekeeper 状态采集
# collect_csrutil：执行 csrutil status，从输出判断 SIP 开关并保留原文；无返回值，结果追加至 SECTIONS。
# 失败分支：命令缺失归 E_NOT_FOUND(1)，其他非零归 E_INTERNAL(2)；无法识别状态文本记 state="unknown"。
collect_csrutil() {
    local outfile="$STAGE_DIR/csrutil.txt" text="" state="unknown"
    if ! run_capture csrutil "$outfile" /usr/bin/csrutil status; then
        append_failed_section csrutil; return 1
    fi
    text="$(trim_ws "$(<"$outfile")")"
    case "$text" in
        *"disabled"*) state="disabled" ;;
        *"enabled"*) state="enabled" ;;
    esac
    SECTIONS+=("\"csrutil\":{\"status\":\"ok\",\"state\":\"$state\",\"raw\":\"$(json_escape "$text")\"}")
}

# collect_spctl：执行 spctl --status，判断 Gatekeeper assessments 总开关并保留原文。
# 失败分支：spctl 不可用由 run_capture 归 E_NOT_FOUND(1)，明确记入 errors[]；状态文本不可识别记 state="unknown"。
collect_spctl() {
    local outfile="$STAGE_DIR/spctl.txt" text="" state="unknown"
    if ! run_capture spctl "$outfile" /usr/bin/spctl --status; then
        append_failed_section spctl; return 1
    fi
    text="$(trim_ws "$(<"$outfile")")"
    case "$text" in
        *"assessments disabled"*) state="disabled" ;;
        *"assessments enabled"*) state="enabled" ;;
    esac
    SECTIONS+=("\"spctl\":{\"status\":\"ok\",\"state\":\"$state\",\"raw\":\"$(json_escape "$text")\"}")
}
```
条件：见卡头前提；`csrutil status` 与 `spctl --status` 均为只读查询，无需 root 或恢复模式；`spctl --status` 只反映 Gatekeeper 全局评估开关，不判定单个应用的公证状态。
检测/噪声：两个命令的执行可由进程审计/Endpoint Security exec 事件观测；报告中的 `state` 与 `raw` 仅为状态快照，脚本不调用 `spctl --master-disable` 或 `csrutil disable`。

### 10. 基线 JSON 组装、校验与落盘

本段实现 `ensure_parent_dir` 与 `write_report`。报告把 `SECTIONS` 与 `ERR_*` 汇总为带 `schema`、`generated_at_utc`、`scope`、`checks`、`errors`、`exit_code` 的合法 JSON；先写同目录 `.tmp`、经 `plutil -lint` 校验后原子 `mv` 到 `<OUTPUT_JSON>`，避免半写文件。

```bash
# quarantine与TCC状态检查.sh 第 10/12 段：基线 JSON 组装、校验与落盘
# ensure_parent_dir：确保目标文件路径的父目录存在；输入为文件路径，失败按 E_PERM(4) 退出。
ensure_parent_dir() {
    local path="$1" parent
    parent="${path%/*}"
    [[ "$parent" == "$path" ]] && parent="."
    [[ -d "$parent" ]] && return 0
    /bin/mkdir -p "$parent" || die "$RC_PERM" E_PERM "cannot create parent directory: $parent"
}

# write_report：拼装六段检查结果与错误数组，校验后写出 OUTPUT_JSON；无返回值，校验/写失败按 E_VERIFY 或 E_PERM 退出。
write_report() {
    local tmp="${OUTPUT_JSON}.tmp" sections="" errors="" item i
    for item in "${SECTIONS[@]}"; do
        sections+="${sections:+,}$item"
    done
    for ((i = 0; i < ${#ERR_CODES[@]}; i++)); do
        errors+="${errors:+,}{\"section\":\"$(json_escape "${ERR_SECTIONS[i]}")\","
        errors+="\"rc\":${ERR_CODES[i]},\"short\":\"$(json_escape "${ERR_SHORTS[i]}")\","
        errors+="\"detail\":\"$(json_escape "${ERR_MSGS[i]}")\"}"
    done
    # 写出到同目录临时文件；umask 077 保证仅当前用户可读写的中间产物
    (umask 077; {
        printf '{\n'
        printf '  "schema": "cskf.macos.quarantine_tcc.baseline.v1",\n'
        printf '  "generated_at_utc": "%s",\n' "$(now_utc)"
        printf '  "scope": "authorized-isolated-lab-only",\n'
        printf '  "target_app": "%s",\n' "$(json_escape "$TARGET_APP")"
        printf '  "checks": {%s},\n' "$sections"
        printf '  "errors": [%s],\n' "$errors"
        printf '  "exit_code": %d\n' "$FINAL_RC"
        printf '}\n'
    } > "$tmp") || { /bin/rm -f "$tmp"; die "$RC_PERM" E_PERM "cannot write temporary baseline json"; }
    # plutil 同时校验 JSON 语法；校验失败删除临时文件并按 E_VERIFY 退出
    if ! /usr/bin/plutil -lint "$tmp" >/dev/null 2>&1; then
        /bin/rm -f "$tmp"
        die "$RC_VERIFY" E_VERIFY "generated baseline json failed plutil lint"
    fi
    /bin/mv -f "$tmp" "$OUTPUT_JSON" || { /bin/rm -f "$tmp"; die "$RC_PERM" E_PERM "cannot publish baseline json"; }
    emit_log INFO baseline.verified 0 "baseline json lint verified"
}
```
条件：见卡头前提；`<OUTPUT_JSON>` 父目录须存在或可创建；`plutil -lint` 须可用；临时文件与 `<OUTPUT_JSON>` 同目录以保证原子替换。
检测/噪声：写出 `<OUTPUT_JSON>` 会产生目标路径的文件创建/重命名事件；报告 `scope` 固定为 `authorized-isolated-lab-only`，不含主机名与真实凭据，`errors[]` 只保留短码与简因。

### 11. `--selftest` 离线纯内存自检

本段实现 `run_selftest`，只用 bash 内建功能验证 `json_escape`、`to_dec`、`auth_label`、`parse_quarantine_value` 与 `trim_ws` 的关键分支；样例使用回环测试 URL 与全零占位 UUID，不调用任何外部检查命令、不写文件、不读取 TCC.db，便于在无 macOS 授权的环境做语法与解析逻辑核对。

```bash
# quarantine与TCC状态检查.sh 第 11/12 段：--selftest 离线纯内存自检
# run_selftest：对解析与转义原语做内联断言；无输入/返回值，失败按 E_VERIFY(3) 退出，成功打印摘要并返回 0。
run_selftest() {
    local esc dec lbl qobj qr trimmed checks=0
    # JSON 转义：双引号、反斜杠与控制字符不得破坏单行结构
    esc="$(json_escape 'a"b\c'$'\t'"d')"
    [[ "$esc" == 'a\"b\\c\td' ]] || die "$RC_VERIFY" E_VERIFY "selftest: json_escape mismatch"
    ((checks++))
    # 前导零与 auth_value 标签映射
    dec="$(to_dec 0083)"
    [[ "$dec" == "83" ]] || die "$RC_VERIFY" E_VERIFY "selftest: to_dec mismatch"
    lbl="$(auth_label 2)"
    [[ "$lbl" == "allowed" ]] || die "$RC_VERIFY" E_VERIFY "selftest: auth_label mismatch"
    ((checks += 2))
    # quarantine 四段解析：十六进制 flag、Unix 秒、测试 agent 与全零 UUID
    qobj="$(parse_quarantine_value '0083;1700000000;lab-agent;00000000-0000-0000-0000-000000000000')"
    qr="$?"
    ((qr == 0)) || die "$RC_VERIFY" E_VERIFY "selftest: quarantine parse failed"
    [[ "$qobj" == *'"flag":"0083"'* && "$qobj" == *'"flag_dec":131'* &&
       "$qobj" == *'"timestamp":1700000000'* ]] || die "$RC_VERIFY" E_VERIFY "selftest: quarantine fields mismatch"
    ((checks++))
    # 非法 quarantine 值应返回非零并带 parse_error
    qobj="$(parse_quarantine_value 'not-a-quarantine-value')"; qr="$?"
    ((qr != 0)) && [[ "$qobj" == *"parse_error"* ]] || die "$RC_VERIFY" E_VERIFY "selftest: malformed quarantine accepted"
    ((checks++))
    # 空白裁剪与回环来源字符串转义
    trimmed="$(trim_ws '   http://127.0.0.1:8080/lab/Sample.dmg   ')"
    [[ "$trimmed" == 'http://127.0.0.1:8080/lab/Sample.dmg' ]] || die "$RC_VERIFY" E_VERIFY "selftest: trim_ws mismatch"
    esc="$(json_escape "$trimmed")"
    [[ "$esc" == 'http://127.0.0.1:8080/lab/Sample.dmg' ]] || die "$RC_VERIFY" E_VERIFY "selftest: URL escape mismatch"
    ((checks += 2))
    emit_log INFO selftest.ok 0 "in-memory parser checks passed; no commands run, no files written"
    printf 'selftest ok: checks=%d no_external_commands=1 no_file_writes=1\n' "$checks"
}
```
条件：见卡头前提；`--selftest` 不要求 Full Disk Access，不调用 `xattr`/`mdls`/`sqlite3`/`csrutil`/`spctl`，不写 `<LOG_FILE>` 与 `<OUTPUT_JSON>`（日志写 `stderr`）。
检测/噪声：无独立系统行为，随 `--selftest` 触发；仅向 `stderr` 写一条 D02 JSON Lines 与向 `stdout` 写一行摘要，不产生文件、进程或 TCC 遥测。

### 12. 主流程、目录准备与退出码汇总

本段给出 `main` 与脚本入口：解析参数 → `--help`/`--selftest` 快捷返回 → 加载配置 → 创建 `<WORK_DIR>/stage` 与输出父目录 → 以 `umask 077` 追加创建 `<LOG_FILE>` → 依次执行六段只读采集 → 汇总最大退出码 → 写基线 JSON 并记录 `baseline.written`。采集段失败不中断整体流程。

```bash
# quarantine与TCC状态检查.sh 第 12/12 段：主流程、目录准备与退出码汇总
# main：脚本主入口；输入为命令行参数，返回 D02 退出码 0–4；配置错误直接退出，采集段失败汇总后仍写 JSON。
main() {
    parse_args "$@"
    ((DO_HELP)) && { usage; return "$RC_OK"; }
    ((DO_SELFTEST)) && { run_selftest; return "$?"; }
    load_config
    # 仅创建用户指定的工作与输出目录，不触碰系统安全属性目录
    /bin/mkdir -p "$STAGE_DIR" || die "$RC_PERM" E_PERM "cannot create work_dir/stage"
    ensure_parent_dir "$OUTPUT_JSON"
    ensure_parent_dir "$LOG_FILE"
    # umask 077 保证日志与后续临时报告仅当前用户可读写
    (umask 077; : >> "$LOG_FILE") || die "$RC_PERM" E_PERM "cannot open log_file"
    emit_log INFO baseline.begin 0 "read-only baseline collection started"
    # 六段采集按调用链顺序执行；每段自行登记错误并追加 SECTIONS
    collect_quarantine
    collect_mdls
    collect_tcc_db "tcc_user" "${HOME:-}/Library/Application Support/com.apple.TCC/TCC.db" \
        "$STAGE_DIR/tcc_user.txt"
    collect_tcc_db "tcc_system" "/Library/Application Support/com.apple.TCC/TCC.db" \
        "$STAGE_DIR/tcc_system.txt"
    collect_csrutil
    collect_spctl
    # 汇总失败段的最大退出码，保证部分基线仍落盘且退出码反映最严重错误
    FINAL_RC="$(max_error_code)"
    write_report
    emit_log INFO baseline.written "$FINAL_RC" "baseline json written and lint verified"
    return "$FINAL_RC"
}

# 脚本入口：main 的返回值即进程退出码；不使用 set -e，避免外部只读命令非零时提前终止。
main "$@"
```
条件：见卡头前提；执行终端需对 `<WORK_DIR>`、`<OUTPUT_JSON>`、`<LOG_FILE>` 的父目录有写权限；读取 TCC.db 另需 Full Disk Access。
检测/噪声：成功路径产生六个只读系统命令、`<WORK_DIR>/stage/` 原始输出、`<LOG_FILE>` 与 `<OUTPUT_JSON>`；`baseline.written` 的 `rc` 反映最严重采集失败（例如无 FDA 时为 4），不是进程崩溃。

## 预期行为与失败分支

正常链路：脚本先按命令行 > `CSKF_*` > JSON > 默认宏合并配置，再以只读命令依次采集 `xattr -l <TARGET_APP>` 的 `com.apple.quarantine`（`flag;timestamp;agent;UUID`）、`mdls -name kMDItemWhereFroms -name kMDItemDownloadedDate <TARGET_APP>` 的来源 URL 与下载时间、用户与系统两个 TCC.db 的 `access` 表（`service,client,auth_value,last_modified`）、`csrutil status` 与 `spctl --status`。各段结果连同 `errors[]` 与最大退出码写入 `<OUTPUT_JSON>`；即使 TCC 段因无 FDA 失败，quarantine、mdls 与状态段仍会写入报告，便于隔离靶场诊断授权前提。

| 情况 | 预期行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不调用系统命令 | 0 | `E_OK` |
| `--selftest` | 纯内存核对转义、四段解析、裁剪与 `auth_value` 映射，`stdout` 末行 `selftest ok`，不写文件 | 0 | `E_OK`（`selftest.ok`） |
| 六段全部成功 | 生成合法 `<OUTPUT_JSON>`，其中 `checks` 含 `quarantine`、`mdls`、`tcc_user`、`tcc_system`、`csrutil`、`spctl`，`errors` 为空 | 0 | `E_OK`（`baseline.written`） |
| 终端无 Full Disk Access，`sqlite3 -readonly` 报 `Operation not permitted` | TCC 段记失败并继续其余段，报告 `errors[]` 标注 `E_PERM`，不尝试绕过或改库 | 4 | `E_PERM`（`check.fail`） |
| TCC.db 不可打开报 `unable to open database file` | 归权限类失败；若数据库文件本身不存在则归 `E_NOT_FOUND`，不创建或修复数据库 | 4 或 1 | `E_PERM` / `E_NOT_FOUND` |
| `<TARGET_APP>` 不存在导致 `xattr: No such file` | quarantine 与 mdls 段预检即记失败，其余段继续采集 | 1 | `E_NOT_FOUND`（`check.fail`） |
| `spctl` 不可用（`command not found` 或二进制缺失） | spctl 段记失败，不推断 Gatekeeper 关闭；其余段继续 | 1 | `E_NOT_FOUND`（`check.fail`） |
| `com.apple.quarantine` 非四段或 flag/timestamp 格式非法 | 保留 `raw` 与 `parse_error`，记 WARN 与 `E_VERIFY`，其余段继续 | 3 | `E_VERIFY`（`check.fail`） |
| TCC `access` 行字段数不为四或 `auth_value`/`last_modified` 非整数 | 跳过畸形行并累计 `parse_warnings`，不中断查询 | 0 或 3 | 跳过本身不改变退出码；WARN 日志 |
| 显式 `--config`/`CSKF_CONFIG` 不存在；参数缺值、非枚举、路径超 260 或含 `..` | 立即终止，不执行采集 | 1 | `E_ARG` |
| 配置 BOM、非 UTF-8、语法错误、空文件、超 1 MiB、顶层非对象 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段非字符串或含 `\uXXXX`；生成报告未通过 `plutil -lint` | 类型校验失败或删除 `.tmp` 后终止 | 3 | `E_VERIFY` |
| 创建 `<WORK_DIR>`/输出父目录、写 `<LOG_FILE>`/`<OUTPUT_JSON>` 被拒 | 立即终止，不修改系统安全属性 | 4 | `E_PERM` |

`--selftest` 期望 `stdout` 末行（写卡时只做静态核对，未在本机运行）：

```text
selftest ok: checks=7 no_external_commands=1 no_file_writes=1
```

## 对应检测观测

以下观测面来自本卡采集字段、库内 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 1、2.2、5–6 节、[隔离实验规范/检测映射](../../../检测响应/检测工程与证据/隔离实验规范/检测映射.md) 与 [osquery 计划查询与查询包原文](../../../检测响应/基础与实践/osquery计划查询与查询包/原文.md) 第 543–622 行。**本卡未在 macOS 实机采集日志**，规则名、阈值与具体日志 subsystem 需在隔离靶场取基线后回填；macOS 没有 Windows Sysmon/ETW 或 Linux auditd/eBPF 的通用等价面，不移植 Windows 事件号字段。

- **quarantine 属性与来源线索（对应 T1083 File and Directory Discovery）**：基线输出 `quarantine.value.flag`（十六进制与十进制）、`timestamp`（Unix 秒）、`agent`、`uuid` 与 `listed_attributes`；`mdls.where_froms` 与 `mdls.downloaded_dates` 给出来源 URL 与下载时间。防守方对**基线之外新增**的 `com.apple.quarantine` 属性、来源 URL 突然变化，或相反地**已有 quarantine 属性被移除**（`xattr -l` 由 `present:true` 变 `present:false` 而文件仍来自下载目录）设告警。可通过 Endpoint Security 的文件/属性事件或主机文件审计监控 `xattr -d`/`-c` 相关写入，具体事件类型常量与字段随 SDK/版本核对；同时注意合法安装器、浏览器“打开”流程与开发工具也会写入或清除 quarantine，单条变化不能定性，需结合进程谱与可执行文件路径。
- **TCC.db 授权项与变更监控（对应 T1548.006 TCC Manipulation，T1548 的子技术）**：基线逐行记录 `service`、`client`、`auth_value`（0 denied、1 unknown、2 allowed、3 limited）与 `last_modified`。重点关注 `kTCCServiceCamera`（Camera）、`kTCCServiceMicrophone`（Microphone）、`kTCCServiceAccessibility`（Accessibility）、`kTCCServiceSystemPolicyAllFiles`（Full Disk Access）、`kTCCServiceAppleEvents`（AppleEvents）、`kTCCServiceScreenCapture`、`kTCCServiceInputMonitoring`、`kTCCServicePhotos` 中新增或由 0/1 变为 2/3 的条目，以及 `last_modified` 短时间集中跳变。对两个 TCC.db 的文件写入/rename 监控与定期 `select ... from access` 快照差集可作告警；库内 osquery 原文的 `auto_table_construction` 示例给出同构只读查询，可用于终端侧基线化。误报来自用户正常授权、应用升级重写 `csreq` 与 MDM 配置描述文件下发；缺少 Full Disk Access 时读不到数据库，**不能把读取失败当作“无新增授权”**。注意 `T1548.002` 是 Windows UAC 绕过，不适用于本题；ATT&CK 中 macOS TCC 操作对应子技术为 `T1548.006`（<https://attack.mitre.org/techniques/T1548/006/>，页面版本以官方站点为准）。
- **SIP 与 Gatekeeper 状态（对应 T1518.001 Security Software Discovery）**：`csrutil.state` 与 `spctl.state` 及其 `raw` 行记录保护状态；`csrutil status` 出现 `disabled` 或 `spctl --status` 出现 `assessments disabled` 且偏离基线时告警。攻击者探测保护状态本身是 T1518.001 的典型发现动作（Security Software Discovery），但管理员排障也会运行同样命令，需结合调用进程、父进程与后续动作；`spctl` 不可用应单列为采集缺口，不解释为评估被关闭。库内 [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 1 节列出的统一日志、Endpoint Security 与平台状态查询是适用的观测面，具体 predicate 与字段需现场确认。
- **进程 exec 与关联遥测**：若隔离测试机部署了 Endpoint Security 或主机审计，可观察 `xattr`、`mdls`、`/usr/bin/sqlite3 -readonly ... select ...`、`csrutil status`、`spctl --status` 的进程创建与命令行；本脚本自产的 `<LOG_FILE>` 只是教学记录，**不是系统遥测**。把“TCC.db 变更 + `tccutil`/`sqlite3` 写操作 + quarantine 属性消失 + 新签名/未签名可执行落盘”做时间窗关联，比单条命令命中更可靠。库内没有本卡专属 Sigma/ES 规则，规则名、阈值与字段落点**写卡时回填**；规则目录见 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md)。
- **ATT&CK 对照**：`T1083`（File and Directory Discovery，<https://attack.mitre.org/techniques/T1083/>）、`T1518.001`（Security Software Discovery，<https://attack.mitre.org/techniques/T1518/001/>）、`T1548.006`（TCC Manipulation，<https://attack.mitre.org/techniques/T1548/006/>）；`T1548` 父技术为 Abuse Elevation Control Mechanism。本卡是只读基线采集与状态判读，**不实施** TCC 修改或属性剥离；链接的库内检测映射条目与具体规则名待隔离靶场基线化后回填。

## 清理与回滚

- **系统状态**：脚本不修改 TCC.db、quarantine 属性、SIP 或 Gatekeeper 状态，正常与异常路径均无需回滚系统安全属性；若需在靶场验证“无副作用”，在采集前后各运行一次 `xattr -l <TARGET_APP>`、`csrutil status`、`spctl --status` 与只读 TCC 查询并比对快照。若曾为授权 FDA 或修改过测试机设置，按测试前保存的虚拟机快照整体回滚，并复核 FDA 授权列表恢复原状。
- **测试产物**：删除脚本另存文件、`cskf.json`、`<WORK_DIR>`（含 `stage/xattr.txt`、`stage/mdls.txt`、`stage/tcc_user.txt`、`stage/tcc_system.txt`、`stage/csrutil.txt`、`stage/spctl.txt`）、`<OUTPUT_JSON>` 及其 `.tmp`、`<LOG_FILE>`；不要把基线 JSON、stage 原始输出或日志提交入库。
- **环境变量**：清除本次临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_LOG_FILE`、`CSKF_TARGET_APP`、`CSKF_OUTPUT_JSON`、`CSKF_WORK_DIR` 及 `CSKF_*_DEFAULT`，在 Bash 执行 `unset` 或 zsh 执行 `unset`，用 `env | grep '^CSKF_'` 核对无残留。
- **复验**：执行 `bash -n quarantine与TCC状态检查.sh` 与 `./quarantine与TCC状态检查.sh --selftest` 均退出 0；核对 `<WORK_DIR>`、`<OUTPUT_JSON>`、`<LOG_FILE>` 已删除且 TCC/quarantine/SIP/Gatekeeper 状态与测试前一致；未部署时无需清理系统状态。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-271 需求行与交付约定）。
- [osquery 计划查询与查询包原文](../../../检测响应/基础与实践/osquery计划查询与查询包/原文.md)（第 543–622 行：TCC.db 双库路径、`access` 表结构、`SELECT service, client, auth_value, last_modified FROM access;` 与 `auto_table_construction` 示例；只读核对，未在本机运行 osquery）。
- [macOS 持久化检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md)（第 1、2.2、5–6 节：macOS 遥测面、TCC/权限事件、统一日志限制与预期推理边界）、[隔离实验规范/检测映射](../../../检测响应/检测工程与证据/隔离实验规范/检测映射.md)（隔离边界与证据完整性门禁）、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)（规则目录）、[控制通道与远程任务代码卡 README](README.md)（目录导航；本次按限制只写目标卡文件，未改 README 与交接表）。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | 核对内容 | 许可与版本说明 |
| --- | --- | --- |
| macOS 13/14 自带手册：`xattr(1)`、`mdls(1)`、`sqlite3(1)`、`csrutil(1)`、`spctl(1)`、`plutil(1)` | `xattr -l` 只读列属性、`com.apple.quarantine` 四段值、`mdls` 命名属性输出、`sqlite3 -readonly`、`csrutil status` 与 `spctl --status` 的只读语义 | 以隔离靶场目标系统 `man` 页为准；BSD `date` 无 `%3N` 已按同目录 [launchd持久化配置与清理.md](launchd持久化配置与清理.md) 口径处理 |
| Apple Platform Security / Gatekeeper 与 TCC 说明 | TCC.db 受 TCC 保护、Full Disk Access 前提、quarantine 与 Gatekeeper 评估的关系 | 官方文档版权归 Apple Inc.，仅作机制出处标注；未并入原文 |
| osquery 官方文档（库内归档见上） | `access` 表结构、用户/系统 TCC.db 路径与只读查询语句 | 原文见库内链接；本卡未运行 osquery |
| MITRE ATT&CK：T1083、T1518.001、T1548 / T1548.006 | 文件与目录发现、安全软件发现、TCC Manipulation 子技术编号对照；`T1548.006` 子技术名在库内 [T1548-002 页面](../../../身份权限/凭据获取与身份攻击/令牌与权限模型/上游原文/mitre-attack-cti/T1548-002.html) 子技术列表中核对 | The MITRE Corporation，CC BY-SA 4.0（编号与名称仅作出处标注）；页面版本以官方站点为准 |

### 许可

本文与所附 bash 脚本为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Apple 产品名称、命令名、属性名、TCC 服务名、osquery 查询语句与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；本卡未复制上游原文，未包含真实 C2 地址、令牌、凭据、密钥、真实个人 URL 或恶意代码。示例中的 `./lab/Sample.app`、`http://127.0.0.1:8080/lab/Sample.dmg`、`0083;1700000000;lab-agent;00000000-0000-0000-0000-000000000000` 与时间戳均为隔离靶场占位或虚构值。

取得日期：2026-12-23。
