# macOS launchd LaunchAgent/LaunchDaemon 持久化（R-C2X-269）
语言/运行时：bash 3.2+ 与 plist XML（macOS 自带 `/bin/bash`、`plutil`、`launchctl`、`log`；本机测试程序由实验者自备） ｜ 平台与架构：macOS 13/14（Ventura/Sonoma）隔离虚拟机，arm64 或 x86_64 ｜ 依赖与版本：macOS 13/14 系统自带 `launchctl`、`plutil`、`log`、`find`、`date`；Xcode Command Line Tools（clang 15+，仅编译自备测试程序时可选） ｜ 前提与权限：仅在自有离线隔离 macOS 虚拟机、仅使用自备无网络测试程序；用户级 LaunchAgent 无需 root（写入 `~/Library/LaunchAgents` 并加载到 `gui/<UID>`），系统级 LaunchDaemon 需 root（写入 `/Library/LaunchDaemons` 并加载到 `system`）；动手前记录现有 LaunchAgents/LaunchDaemons 基线，清理后复核 ｜ 动作：`基线采集 → 生成 plist XML（Label=<LABEL>、ProgramArguments 首项 <TEST_BINARY>、RunAtLoad=true、StartInterval=<INTERVAL_SEC> 或 StartCalendarInterval、KeepAlive=false）→ plutil -lint → 用户级 launchctl bootstrap gui/<UID> 或系统级 chown root:wheel + chmod 644 + launchctl bootstrap system → launchctl print 与 log show 查注册/启动 → launchctl bootout → rm → launchctl print 与基线复核` ｜ 占位符：`<LABEL>`、`<TEST_BINARY>`、`<PLIST_PATH>`、`<UID>`、`<INTERVAL_SEC>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-269 的离线教学代码卡，面向防守方与学习者，在 macOS 13/14 隔离虚拟机中说明 launchd 作业（LaunchAgent / LaunchDaemon）的配置结构、加载条件、观察手段与回滚办法。交付物是一个可运行的 bash 单文件脚本 `launchd持久化配置与清理.sh`（UTF-8 无 BOM）；脚本按 `--action install|status|cleanup` 与 `--scope agent|daemon` 生成、校验、加载、查询、卸载并复核 plist，生成的 plist XML 是完整可校验的 launchd 配置文件。

示例只使用本机自备测试程序、本机日志路径与占位符：不写真实域名、公网 IP、密钥、令牌或外部服务地址；测试程序应在被加载时只向本机测试日志写一条标记并立即退出，不发起网络请求、不修改系统文件。本卡不提供绕过 SIP/TCC、伪装签名或投递真实载荷的步骤；`KeepAlive=false` 保证测试程序退出后不被反复重启，注册与周期调度由 launchd 自身执行。

调用链、键语义与目录前置约束按库内 [机制与源码拆解](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md) 第 2.3、3 节，[检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 2.1、5–6 节，归档的 [launchd.plist.5](../../../检测响应/持久化与启动链/macOS持久化/上游原文/launchd/man/launchd.plist.5) 与 [launchctl.1](../../../检测响应/持久化与启动链/macOS持久化/上游原文/launchd/man/launchctl.1)；格式与注释按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」、[写作规范](../../../../项目文档/写作规范.md) 与 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）。本卡仅做静态撰写与文档核对，**未编译自备测试程序、未在 macOS 实机执行 `launchctl`、未采集统一日志**，证据状态为 `文档核对`，不写成 `靶场实测`；脚本中的系统行为均来自手册、归档源码与交接需求行，目标版本的精确消息文本需现场核对。

### 调用链关键约定与易错点

1. **目录、域与权限的三元对应**。用户级 LaunchAgent 的 plist 位于 `~/Library/LaunchAgents/<LABEL>.plist`，由实验用户所有且 group/other 不可写，加载到 `gui/<UID>` 域（`<UID>` 为该用户登录会话的 UID）；系统级 LaunchDaemon 位于 `/Library/LaunchDaemons/<LABEL>.plist`，必须 `chown root:wheel` + `chmod 644`，加载到 `system` 域。归档 `man/launchctl.1` 对旧式 `load` 明确要求系统守护进程归 root、用户 agent 归用户且不可对 group/other 可写；放到 `*LaunchDaemons` 目录不等于已在系统域运行，还需 `bootstrap system` 与权限检查通过。多用户与系统域是不同命名空间，同名 `Label` 可以分别存在，清理时必须按域分别 `bootout`。
2. **plist 最小字段与调度键选择**。`Label=<LABEL>` 是作业在域内唯一标识；`ProgramArguments` 是字符串数组，首项 `<TEST_BINARY>` 应为**绝对路径**（launchd 不继承操作终端的 `PATH`，且 `ProgramArguments` 首项同时充当 argv[0]）；`RunAtLoad=true` 使作业在加载时立即启动一次（归档 `launchd.plist.5` 第 210–211 行）；`StartInterval=<INTERVAL_SEC>` 按秒周期启动，系统休眠期间到期事件在唤醒后合并为一次（第 251–255 行）；`StartCalendarInterval` 用 `Minute`/`Hour` 等整数键按日历调度，同样在唤醒后补跑合并（第 256–262 行）。本卡在「固定秒周期」与「日历分钟」之间二选一，避免两个调度键同时作用造成判读混淆；`KeepAlive=false` 明确关闭退出后自动重启，以便观察单次与周期触发。`StandardOutPath`/`StandardErrorPath` 指向本机 `Library/Logs` 下的测试日志，便于确认执行，清理时一并删除。
3. **`launchctl bootstrap`/`bootout`/`print` 与旧式 `load`/`unload` 的区别**。macOS 13/14 使用 `launchctl bootstrap gui/<UID> <PLIST_PATH>`（或 `bootstrap system <PLIST_PATH>`）注册、`launchctl print gui/<UID>/<LABEL>`（或 `print system/<LABEL>`）查看单个服务、`launchctl bootout gui/<UID>/<LABEL>`（或 `bootout system/<LABEL>`）卸载；`load -w`/`unload` 是旧接口，`-w` 覆盖 `Disabled` 生效状态但**不写回 plist 正文**，因此只看文件内 `Disabled` 键会误判，应以 `launchctl print` 为准。归档 `man/launchctl.1` 为旧版快照，未收录 `bootstrap`/`bootout`，现代子命令语义以目标系统 `man launchctl` 与交接需求行为准（版本差异，已标注）。
4. **`<UID>` 与 bash 只读变量 `UID` 冲突**。bash 内建 `UID` 是只读变量，脚本中绝不能写 `UID=...`，否则报 `UID: readonly variable`；环境变量用 `CSKF_UID`，脚本内部变量用 `target_uid`，域写作 `gui/$target_uid`。同理 bash 3.2 不支持关联数组、`mapfile`、`${var,,}` 与 BSD `find -maxdepth`，故脚本用 POSIX 循环枚举 plist 目录，避免依赖 GNU 扩展。
5. **失败短句的归因顺序**。`Bootstrap failed: 5: Input/output error` 与旧式 `Load failed: 5` 是同一类返回码，常见原因包括：plist 属主/权限不合要求、该 `Label` 已在目标域加载、plist 语义或路径无效、目标域/会话不可用或 SIP 限制；`Path had bad ownership/permissions` 专指 LaunchDaemon 属主或权限不对（典型为非 `root:wheel` 或 group/other 可写）；`Service cannot load in requested session` 指登录 GUI 会话不存在或所用域与当前会话不匹配（`gui/<UID>` 要求该 UID 有Aqua 会话，后台会话需另行判断，本卡不默认切换）。先按 `plutil -lint` → 属主权限 → `launchctl print` 查是否已加载 → 会话状态的顺序排查，不把 `5` 当作单一原因。
6. **基线、日志与清理顺序**。操作前用文件清单与 `launchctl print` 快照记录现有 LaunchAgents/LaunchDaemons 与域服务树；清理必须按 `bootout → rm <PLIST_PATH> → launchctl print 确认找不到服务 → 基线差异复核` 执行，先删文件而不 `bootout` 会让已加载作业继续驻留，先 `bootout` 不删文件则下次登录/重启仍可能自动加载。`log show --last 5m --predicate 'subsystem == "com.apple.xpc.launchd"'`（必要时 `sudo`）用于查注册与启动记录；统一日志默认保留时间与私有数据设置因机器而异，查不到消息不能直接判定未发生注册，`launchctl print` 与进程树仍是主判据。

## 配置、占位符与日志

占位符按 D02 第 2 节列出本卡实际用到的项：`D02 标准占位符` 三行取自公共约定；`<LABEL>`、`<TEST_BINARY>`、`<PLIST_PATH>`、`<UID>`、`<INTERVAL_SEC>` 来自 R-C2X-269 交接行的卡级占位符（D02 第 2 节未收录，按本卡专用四层注入，不在源码中硬编码取值）。所有占位符只出现在卡头与说明中；源码使用对应的 `CSKF_*` 环境变量、JSON 字段与命令行选项。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | D02 `path`，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象；用系统自带 `plutil -lint` 验证语法 |
| `<LOG_LEVEL>` | D02 `enum`，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志过滤级别，低于该级别不写 |
| `<LOG_FILE>` | D02 `path`，默认 `./cskf.jsonl`；JSON Lines 追加写，仅当前用户可读写 | `log_file` | `CSKF_LOG_FILE` | `--log-file` | 本卡脚本自产 JSONL 日志路径；`--selftest` 只写 stdout 不落盘 |
| `<LABEL>` | 卡级 `string`，默认 `cskf-lab-launchd`；仅 `[A-Za-z0-9._-]`，1–128 字符，不与基线中已有 Label 冲突 | `label` | `CSKF_LABEL` | `--label` | plist `Label` 键与 `launchctl` 服务标识 |
| `<TEST_BINARY>` | 卡级 `path`，**无默认值、必填**；本机自备可执行文件的绝对路径，不含真实凭据与网络行为 | `test_binary` | `CSKF_TEST_BINARY` | `--test-binary` | `ProgramArguments` 数组首项，由 launchd 启动 |
| `<PLIST_PATH>` | 卡级 `path`，默认按 scope 推导；必须位于对应 scope 目录且文件名为 `<LABEL>.plist` | `plist_path` | `CSKF_PLIST_PATH` | `--plist-path` | plist 落盘与 `plutil -lint`/`bootstrap` 的目标 |
| `<UID>` | 卡级 `uint16`，默认 `id -u` 当前实验用户；范围 1–65535；**bash 中禁用 `UID` 变量名** | `target_uid` | `CSKF_UID` | `--uid` | 用户级域 `gui/<UID>`、用户 plist 属主与基线查询 |
| `<INTERVAL_SEC>` | 卡级 `uint32`，默认 `60`；范围 1–86400（秒） | `interval_sec` | `CSKF_INTERVAL_SEC` | `--interval` | `StartInterval` 键的值；指定 `--calendar-minute` 时改走 `StartCalendarInterval` |

本卡另有命令行专有选项：`--scope agent|daemon`（默认 `agent`）、`--action install|status|cleanup`（默认 `status`）、`--calendar-minute <0-59>`（以 `StartCalendarInterval` 的 `Minute` 替代 `StartInterval`）、`--baseline-file <path>`（基线清单路径，默认 `./launchd-baseline.txt`，同目录另写 `.gui`/`.system` 两个 `launchctl print` 快照）、`--selftest`（等价于只读 `--action selftest`）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 脚本默认常量；显式 `--config`/`CSKF_CONFIG` 不存在或不可读退出 1（`E_PERM` 用于权限拒绝），JSON 语法错误/非 UTF-8/顶层非对象退出 3（`E_JSON`），字段类型或取值非法退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段；`test_binary` 不在文件中提供，由运行时 `--test-binary` 或 `CSKF_TEST_BINARY` 注入）：

```json
{
  "log_level": "INFO",
  "log_file": "./cskf.jsonl",
  "scope": "agent",
  "label": "cskf-lab-launchd",
  "interval_sec": 60
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据、主机信息或外部地址，测试后删除，不提交入库；`plutil -lint cskf.json` 可用于语法校验。
检测/噪声：读取配置本身不改变 launchd 状态；`config.loaded` 只记合并后的作用域与日志级别，不打印配置全文或测试程序参数。

脚本按 D02 第 4 节输出 JSON Lines 到 `<LOG_FILE>`，`component` 固定 `launchdcard`；固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`，macOS BSD `date` 无 `%3N`，毫秒位写 `000`）、`level`、`component`、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`，无扩展字段。事件名：`config.load`、`config.loaded`、`baseline.saved`、`plist.written`、`plist.lint`、`service.bootstrap`、`service.print`、`log.observe`、`service.bootout`、`plist.removed`、`baseline.diff`、`selftest.ok`、`fatal`。

一条虚构的流程日志示例（时间戳与计数为示意值，不是实测输出；`session_id`/`task_id` 按 D02 空串占位）：

```jsonl
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"launchdcard","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: scope=agent log_level=INFO"}
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"launchdcard","event":"baseline.saved","session_id":"","task_id":"","rc":0,"msg":"baseline saved: plists=12 gui=1 system=1"}
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"launchdcard","event":"plist.written","session_id":"","task_id":"","rc":0,"msg":"plist written: scope=agent interval=60","bytes":512}
{"ts":"2026-12-23T08:00:00.000Z","level":"INFO","component":"launchdcard","event":"service.bootstrap","session_id":"","task_id":"","rc":0,"msg":"bootstrap ok: domain=gui/<UID>"}
{"ts":"2026-12-23T08:05:00.000Z","level":"INFO","component":"launchdcard","event":"service.cleanup","session_id":"","task_id":"","rc":0,"msg":"bootout and plist removal verified"}
```
条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 由当前用户独占读写，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `plutil -lint <LOG_FILE>` 或 `jq -c .` 校验。
检测/噪声：日志是本脚本自产记录，**不是系统遥测**；`err` 只含 D02 短码与简短原因，不含测试程序路径以外的敏感值、令牌或载荷。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`install`/`status`/`cleanup` 全部步骤成功且清理后 `launchctl print` 确认服务不存在 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--scope`/`--log-level`/`--action` 非枚举；`<LABEL>` 含非法字符；`<INTERVAL_SEC>` 越界；`<UID>` 非数字；`--calendar-minute` 越界；显式 `--config` 不存在；未提供或不存在的 `<TEST_BINARY>`；`<PLIST_PATH>` 不在对应目录或与 `<LABEL>.plist` 不一致 |
| 2 | `E_INTERNAL` | `launchctl`/`plutil`/`log` 执行失败且无法归类为权限或校验错误；外部命令未找到；未预期错误 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错、BOM、非 UTF-8、顶层非对象（`E_JSON`）；JSON 字段类型不符、`plutil -lint <PLIST_PATH>` 失败、生成的 plist 缺关键键；服务已加载导致 bootstrap 冲突；清理后 `launchctl print` 仍能查到服务（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或 plist 目录写入被拒；系统级未以 root 运行或 `chown root:wheel`/`chmod 644` 失败；`Path had bad ownership/permissions`；`Service cannot load in requested session`；`Bootstrap failed: 5: Input/output error` 或 `Load failed: 5` 归因于权限/SIP 限制 |

构建：`bash -n launchd持久化配置与清理.sh`（bash 3.2+ 与 macOS 13/14 自带工具；只做语法检查，不执行任何 `launchctl` 写操作；编译自备 `<TEST_BINARY>` 可用 `clang -O2 -o <TEST_BINARY> test_program.c`，测试程序源码与编译产物不提交）。

校验：`./launchd持久化配置与清理.sh --selftest`（只读核对配置合并、路径推导与 plist XML 输出，不写 plist、不加载服务；实际安装后另用 `plutil -lint <PLIST_PATH>` 校验生成的配置文件，D02 公共约定见 [公共约定](../../../../项目文档/代码卡组装/公共约定.md)）。

## 代码单元

脚本按职责分为 13 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `launchd持久化配置与清理.sh`。脚本生成的 plist XML 在 `install` 阶段落盘，在此之前由 `plutil -lint` 校验。

### 1. 文件头、默认常量与全局状态

本段给出 `launchd持久化配置与清理.sh` 的 shebang、脚本用途说明、D02 默认值常量与全局变量。所有占位符对应的默认值都在这一段集中声明，运行时由四层注入覆盖；全局状态只保存合并后的配置与路径，不含真实主机、凭据或外部地址。

```bash
# launchd持久化配置与清理.sh 第 1/13 段：文件头、默认常量与全局状态
#!/bin/bash
# launchd持久化配置与清理.sh —— R-C2X-269 macOS launchd LaunchAgent/LaunchDaemon 教学脚本
# 用途：在 macOS 13/14 隔离虚拟机内生成/校验/加载/查询/卸载自备测试程序的 plist 作业。
# 输入：--config/CSKF_CONFIG（D02 四层配置）、--scope、--action、--label、--test-binary、
#       --plist-path、--uid、--interval、--calendar-minute、--baseline-file、--log-level、--log-file。
# 依赖：bash 3.2+、plutil、launchctl、log、find、date（均为 macOS 13/14 自带）。
# 输出：<LOG_FILE> 上 D02 第 4 节 JSON Lines 日志；stdout 上查询/自检摘要；退出码 0–4。
# 安全边界：只操作自备测试程序与隔离虚拟机；不写真实域名、公网 IP、令牌、密钥与外部服务。
set -u

# D02 默认常量：命令行 > CSKF_* > JSON 字段 > 此处默认值
DEFAULT_CONFIG_FILE="./cskf.json"       # <CONFIG_FILE> 默认入口；显式指定缺文件按 E_ARG 处理
DEFAULT_LOG_FILE="./cskf.jsonl"         # <LOG_FILE> 默认 JSON Lines 追加路径
DEFAULT_LOG_LEVEL="INFO"                # <LOG_LEVEL> 默认日志过滤级别
DEFAULT_LABEL="cskf-lab-launchd"        # <LABEL> 默认实验标签，避免与基线中系统作业撞名
DEFAULT_INTERVAL_SEC="60"               # <INTERVAL_SEC> 默认周期秒数，便于短时观察
DEFAULT_SCOPE="agent"                   # 默认用户级 LaunchAgent，无需 root
DEFAULT_ACTION="status"                 # 默认只读查询，防止误运行写操作
DEFAULT_BASELINE_FILE="./launchd-baseline.txt"

# 合并后的运行时变量；初值留空表示尚未由任何层注入
CONFIG_FILE=""                          # 由 --config > CSKF_CONFIG > 默认常量解析
LOG_FILE=""                             # 合并后的 JSONL 日志路径
LOG_LEVEL=""                            # 合并后的日志级别
SCOPE=""                                # agent 或 daemon
ACTION=""                               # install、status、cleanup 或 selftest
LABEL=""                                # <LABEL> 合并值
TEST_BINARY=""                          # <TEST_BINARY> 合并值，必填且须绝对路径
PLIST_PATH=""                           # <PLIST_PATH> 合并值，空时按 scope 推导
TARGET_UID=""                           # <UID> 合并值；避开 bash 只读变量 UID
INTERVAL_SEC=""                         # <INTERVAL_SEC> 合并值
CALENDAR_MINUTE=""                      # 可选 StartCalendarInterval 的 Minute 值
BASELINE_FILE=""                        # 基线清单路径，另派生 .gui/.system 快照
SHOW_HELP=0                             # --help 标志，优先级高于一切配置解析

# 由配置推导出的只读运行参数
DOMAIN=""                               # gui/<UID> 或 system
SERVICE_TARGET=""                       # gui/<UID>/<LABEL> 或 system/<LABEL>
PLIST_DIR=""                            # 对应 scope 的 plist 目录
STDOUT_LOG=""                           # 作业 StandardOutPath
STDERR_LOG=""                           # 作业 StandardErrorPath
CONFIG_EXPLICIT=0                       # 是否显式指定配置路径，决定缺文件是否算 E_ARG
EXIT_OK=0; EXIT_ARG=1; EXIT_INTERNAL=2; EXIT_VERIFY=3; EXIT_PERM=4
```
条件：见卡头前提；脚本只在 macOS 13/14 隔离虚拟机内使用，默认常量均为靶场值，不得作为对外部署值。
检测/噪声：仅声明变量，无独立可观测行为，随主流程（配置合并与动作执行）触发。

### 2. 退出码、JSONL 日志与文本转义

本段实现 D02 第 5.1 节退出码、第 4 节 JSON Lines 日志与最小文本转义函数。`emit_log` 按 `<LOG_LEVEL>` 过滤并在 `--selftest` 下把日志转到 stderr 以避免落盘、保持 stdout 为纯 XML；`die` 写一条 `fatal` 后直接以对应退出码终止。

```bash
# launchd持久化配置与清理.sh 第 2/13 段：退出码、JSONL 日志与文本转义
# 将字符串转义为可在 JSON 双引号内使用的文本：反斜杠与双引号转义，换行与回车折叠为空格。
# 输入为任意单行或短文本；输出为可直接嵌入 JSON 的字符串，不含控制字符。
json_escape() {
    printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n\r\t' '   '
}

# 把 DEBUG/INFO/WARN/ERROR 映射为 0–3 的数值级别，用于日志过滤；未知值回退到 INFO(1)。
# 输入为级别字符串；输出为单个数，失败不抛错。
level_rank() {
    case "$1" in
        DEBUG) printf '0' ;;
        INFO)  printf '1' ;;
        WARN)  printf '2' ;;
        ERROR) printf '3' ;;
        *)     printf '1' ;;
    esac
}

# 生成 RFC 3339 UTC 时间戳；macOS BSD date 不支持 %3N，毫秒位固定补 000 以符合 D02 格式。
# 无输入；输出形如 2026-12-23T08:00:00.000Z。
utc_stamp() {
    date -u '+%Y-%m-%dT%H:%M:%S.000Z'
}

# 写一条 D02 第 4 节 JSON Lines 日志；参数依次为 level、event、rc、msg，可选 err、bytes、duration_ms。
# 低于 LOG_LEVEL 的事件直接跳过；selftest 模式写 stderr 以保持只读，其余模式追加到 LOG_FILE。
# 不写配置全文、凭据或外部地址；失败时静默返回，不把日志故障伪装成业务成功或失败。
emit_log() {
    [ $# -ge 4 ] || return 0
    local lvl="$1" ev="$2" rc="$3" msg="$4" err="${5:-}" bytes="${6:-}" dur="${7:-}"
    [ "$(level_rank "$lvl")" -ge "$(level_rank "${LOG_LEVEL:-INFO}")" ] || return 0
    local line
    line="{\"ts\":\"$(utc_stamp)\",\"level\":\"$(json_escape "$lvl")\",\"component\":\"launchdcard\""
    line="${line},\"event\":\"$(json_escape "$ev")\",\"session_id\":\"\",\"task_id\":\"\""
    line="${line},\"rc\":${rc},\"msg\":\"$(json_escape "$msg")\""
    [ -n "$err" ] && line="${line},\"err\":\"$(json_escape "$err")\""
    case "$bytes" in ''|*[!0-9]*) ;; *) line="${line},\"bytes\":${bytes}" ;; esac
    case "$dur" in ''|*[!0-9]*) ;; *) line="${line},\"duration_ms\":${dur}" ;; esac
    line="${line}}"
    # selftest 或尚未确定日志路径时只输出到 stderr，使 selftest 的 stdout 保持纯 XML 与摘要、不创建文件。
    if [ "${ACTION:-}" = "selftest" ] || [ -z "${LOG_FILE:-}" ]; then
        printf '%s\n' "$line" >&2
    else
        printf '%s\n' "$line" >> "$LOG_FILE" 2>/dev/null || true
    fi
}

# 统一失败出口：写 fatal 日志（err 为「短码: 原因」）并以 D02 退出码终止脚本。
# 输入为退出码 0–4、错误短码与单行原因；不返回，调用点无需再判断返回值。
die() {
    local code="$1" short="$2" detail="$3"
    emit_log "ERROR" "fatal" "$code" "aborted" "${short}: ${detail}"
    exit "$code"
}
```
条件：见卡头前提；`<LOG_FILE>` 由调用方保证仅当前用户可读写；`emit_log` 在 `--selftest` 下不写文件。
检测/噪声：`fatal` 日志按 D02 短码输出，不含令牌与载荷；成功阶段的日志行仅反映本脚本动作，不是系统遥测。

### 3. 命令行参数与用法

本段解析全部命令行选项，支持 `--opt value` 形式并记录是否显式指定 `--config`；`--help` 只打印用法后退出 0，不读取配置文件也不访问 launchd。未知参数、缺值与枚举外的初始选项在参数层拒绝，避免进入后续写文件阶段。

```bash
# launchd持久化配置与清理.sh 第 3/13 段：命令行参数与用法
# 打印用法到 stdout；只列本卡实际使用的选项，不展开 launchctl 参数全集。
# 无输入、无副作用，成功返回 0。
usage() {
    cat <<'EOF'
用法: launchd持久化配置与清理.sh [选项]
  --config <path>          可选 JSON 配置（默认 ./cskf.json；显式指定但不存在退出 1）
  --log-level <level>      DEBUG|INFO|WARN|ERROR（默认 INFO）
  --log-file <path>        JSONL 日志路径（默认 ./cskf.jsonl）
  --scope <agent|daemon>   agent=~/Library/LaunchAgents + gui/<UID>；daemon=/Library/LaunchDaemons + system（需 root）
  --action <name>          install|status|cleanup（默认 status；--selftest 等价于只读检查）
  --label <name>           <LABEL>，仅 [A-Za-z0-9._-]，默认 cskf-lab-launchd
  --test-binary <path>     <TEST_BINARY>，自备测试程序绝对路径（install 必填）
  --plist-path <path>      <PLIST_PATH>，须落在对应 scope 目录且名为 <LABEL>.plist
  --uid <num>              <UID>，用户级域 UID（默认 id -u；bash 中不可赋值 UID 变量）
  --interval <sec>         <INTERVAL_SEC>，StartInterval 秒数 1–86400（默认 60）
  --calendar-minute <0-59> 改用 StartCalendarInterval 的 Minute 键调度
  --baseline-file <path>   基线清单路径（默认 ./launchd-baseline.txt）
  --selftest               只读核对配置与路径，输出生成的 plist XML，不写盘、不加载
  --help                   打印本用法并退出 0
EOF
}

# 解析命令行并写入全局选项变量；遇到未知选项、缺值或 --help 时直接处理。
# 输入为 "$@"；成功返回 0，参数错误按 die 1 E_ARG 退出。
parse_args() {
    while [ $# -gt 0 ]; do
        case "$1" in
            --help)
                SHOW_HELP=1
                shift
                ;;
            --selftest)
                ACTION="selftest"
                shift
                ;;
            --config|--log-level|--log-file|--scope|--action|--label|--test-binary|\
            --plist-path|--uid|--interval|--calendar-minute|--baseline-file)
                # 选项必须成对出现；缺值立即退出，避免把下一个选项误当取值。
                [ $# -ge 2 ] || die "$EXIT_ARG" "E_ARG" "missing value for $1"
                case "$1" in
                    --config)          CONFIG_FILE="$2"; CONFIG_EXPLICIT=1 ;;
                    --log-level)       LOG_LEVEL="$2" ;;
                    --log-file)        LOG_FILE="$2" ;;
                    --scope)           SCOPE="$2" ;;
                    --action)          ACTION="$2" ;;
                    --label)           LABEL="$2" ;;
                    --test-binary)     TEST_BINARY="$2" ;;
                    --plist-path)      PLIST_PATH="$2" ;;
                    --uid)             TARGET_UID="$2" ;;
                    --interval)        INTERVAL_SEC="$2" ;;
                    --calendar-minute) CALENDAR_MINUTE="$2" ;;
                    --baseline-file)   BASELINE_FILE="$2" ;;
                esac
                shift 2
                ;;
            *)
                die "$EXIT_ARG" "E_ARG" "unknown argument: $1"
                ;;
        esac
    done
}
```
条件：见卡头前提；`--help` 不读取配置、不访问系统状态。
检测/噪声：`parse_args` 自身无文件与 launchd 副作用；若解析失败，`die` 产生一条 `fatal` 日志并退出 1。

### 4. 配置读取与四层合并

本段实现 D02 第 3 节四层注入：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 脚本默认常量。JSON 语法用 macOS 自带 `plutil -lint` 校验（等价于 D02 推荐的 `jq -e .`，不额外引入依赖）；标量提取 `json_get` 只支持扁平键值对，复杂配置需改用 `jq`。缺省配置文件不存在时跳过文件层；显式指定但不存在按 `E_ARG` 退出。

```bash
# launchd持久化配置与清理.sh 第 4/13 段：配置读取与四层合并
# 从扁平 JSON 顶层对象提取一个标量字段值；只支持字符串、数字与布尔，不解析嵌套对象或数组。
# 输入为字段名与文件路径；输出为去引号去逗号后的值，字段不存在时输出空串。
json_get() {
    local key="$1" file="$2"
    awk -v k="$key" '
        index($0, "\"" k "\"") > 0 {
            sub(/^[^:]*:/, "", $0)
            sub(/^[ \t]+/, "", $0)
            sub(/[ \t,}]+$/, "", $0)
            if (substr($0, 1, 1) == "\"") { sub(/^"/, "", $0); sub(/"$/, "", $0) }
            print $0
            exit
        }' "$file"
}

# 按 D02 四层优先级合并所有占位符对应的运行时值；用户显式指定的路径缺失按 E_ARG 退出。
# 输入为全局 CLI 变量与环境变量；输出为写入全局配置变量，失败按 E_ARG/E_JSON/E_PERM 退出。
merge_config() {
    local cfg_path="${CONFIG_FILE:-${CSKF_CONFIG:-$DEFAULT_CONFIG_FILE}}"
    CONFIG_FILE="$cfg_path"
    # 显式 --config 已在 parse_args 标记；显式设置 CSKF_CONFIG 同样按 D02 视为显式指定。
    [ -z "${CSKF_CONFIG:-}" ] || CONFIG_EXPLICIT=1

    # 先按文件路径层读取；显式指定但不存在按 D02 规则退出 1，非 UTF-8 或语法错按 E_JSON 退出 3。
    if [ -f "$cfg_path" ]; then
        if ! plutil -lint "$cfg_path" >/dev/null 2>&1; then
            die "$EXIT_VERIFY" "E_JSON" "invalid JSON or non-UTF-8 config: $cfg_path"
        fi
        LOG_LEVEL="${LOG_LEVEL:-$(json_get log_level "$cfg_path")}"
        LOG_FILE="${LOG_FILE:-$(json_get log_file "$cfg_path")}"
        SCOPE="${SCOPE:-$(json_get scope "$cfg_path")}"
        ACTION="${ACTION:-$(json_get action "$cfg_path")}"
        LABEL="${LABEL:-$(json_get label "$cfg_path")}"
        TEST_BINARY="${TEST_BINARY:-$(json_get test_binary "$cfg_path")}"
        PLIST_PATH="${PLIST_PATH:-$(json_get plist_path "$cfg_path")}"
        TARGET_UID="${TARGET_UID:-$(json_get target_uid "$cfg_path")}"
        INTERVAL_SEC="${INTERVAL_SEC:-$(json_get interval_sec "$cfg_path")}"
        CALENDAR_MINUTE="${CALENDAR_MINUTE:-$(json_get calendar_minute "$cfg_path")}"
        BASELINE_FILE="${BASELINE_FILE:-$(json_get baseline_file "$cfg_path")}"
    elif [ "$CONFIG_EXPLICIT" -eq 1 ] || [ -n "${CSKF_CONFIG:-}" ]; then
        die "$EXIT_ARG" "E_ARG" "explicit config not found: $cfg_path"
    fi

    # 环境变量层覆盖 JSON；命令行选项已在 parse_args 中最先写入，不再被覆盖。
    LOG_LEVEL="${LOG_LEVEL:-${CSKF_LOG_LEVEL:-}}"
    LOG_FILE="${LOG_FILE:-${CSKF_LOG_FILE:-}}"
    LABEL="${LABEL:-${CSKF_LABEL:-}}"
    TEST_BINARY="${TEST_BINARY:-${CSKF_TEST_BINARY:-}}"
    PLIST_PATH="${PLIST_PATH:-${CSKF_PLIST_PATH:-}}"
    TARGET_UID="${TARGET_UID:-${CSKF_UID:-}}"
    INTERVAL_SEC="${INTERVAL_SEC:-${CSKF_INTERVAL_SEC:-}}"

    # 默认常量层兜底；TEST_BINARY 刻意无默认值，必须由实验者显式提供自备测试程序。
    LOG_LEVEL="${LOG_LEVEL:-$DEFAULT_LOG_LEVEL}"
    LOG_FILE="${LOG_FILE:-$DEFAULT_LOG_FILE}"
    SCOPE="${SCOPE:-$DEFAULT_SCOPE}"
    ACTION="${ACTION:-$DEFAULT_ACTION}"
    LABEL="${LABEL:-$DEFAULT_LABEL}"
    TARGET_UID="${TARGET_UID:-$(id -u)}"
    INTERVAL_SEC="${INTERVAL_SEC:-$DEFAULT_INTERVAL_SEC}"
    BASELINE_FILE="${BASELINE_FILE:-$DEFAULT_BASELINE_FILE}"

    emit_log "DEBUG" "config.load" 0 "config layers merged"
    emit_log "INFO" "config.loaded" 0 "config loaded: scope=${SCOPE} log_level=${LOG_LEVEL}"
}
```
条件：见卡头前提；JSON 配置限于扁平标量对象，`plutil -lint` 为 macOS 13/14 自带校验工具。
检测/噪声：读配置不产生 launchd 改动；`config.load` 与 `config.loaded` 只记合并结果的作用域与级别，不打印 `<TEST_BINARY>` 路径以外的配置内容。

### 5. 配置校验与路径推导

本段校验合并后的取值格式、数值范围与路径约束，并推导 `DOMAIN`、`SERVICE_TARGET`、`PLIST_DIR` 与日志路径。所有拒绝分支都在写文件与调用 `launchctl` 之前完成，确保非法配置不会在隔离机留下作业残留。

```bash
# launchd持久化配置与清理.sh 第 5/13 段：配置校验与路径推导
# 校验数值型与枚举型配置；输入为全局合并值，失败按 die 1 E_ARG 退出，成功无输出。
validate_scalars() {
    case "$SCOPE" in agent|daemon) ;; *)
        die "$EXIT_ARG" "E_ARG" "scope must be agent or daemon: ${SCOPE}"
    esac
    case "$ACTION" in install|status|cleanup|selftest) ;; *)
        die "$EXIT_ARG" "E_ARG" "action must be install, status, cleanup or selftest"
    esac
    case "$LOG_LEVEL" in DEBUG|INFO|WARN|ERROR) ;; *)
        die "$EXIT_ARG" "E_ARG" "log_level must be DEBUG/INFO/WARN/ERROR"
    esac
    case "$LABEL" in ''|*[!A-Za-z0-9._-]*)
        die "$EXIT_ARG" "E_ARG" "label must match [A-Za-z0-9._-]+"
    esac
    [ "${#LABEL}" -le 128 ] || die "$EXIT_ARG" "E_ARG" "label exceeds 128 characters"
    case "$TARGET_UID" in ''|*[!0-9]*) die "$EXIT_ARG" "E_ARG" "uid must be decimal" ;; esac
    [ "$TARGET_UID" -ge 1 ] && [ "$TARGET_UID" -le 65535 ] || \
        die "$EXIT_ARG" "E_ARG" "uid out of range 1..65535"
    case "$INTERVAL_SEC" in ''|*[!0-9]*) die "$EXIT_ARG" "E_ARG" "interval must be decimal" ;; esac
    [ "$INTERVAL_SEC" -ge 1 ] && [ "$INTERVAL_SEC" -le 86400 ] || \
        die "$EXIT_ARG" "E_ARG" "interval out of range 1..86400"
    if [ -n "$CALENDAR_MINUTE" ]; then
        case "$CALENDAR_MINUTE" in ''|*[!0-9]*)
            die "$EXIT_ARG" "E_ARG" "calendar-minute must be decimal" ;;
        esac
        [ "$CALENDAR_MINUTE" -ge 0 ] && [ "$CALENDAR_MINUTE" -le 59 ] || \
            die "$EXIT_ARG" "E_ARG" "calendar-minute out of range 0..59"
    fi
}

# 推导域、服务目标、plist 目录与作业标准输出/错误路径，并校验显式提供的路径。
# 输入为合并后的全局配置；输出为写回全局 DOMAIN/SERVICE_TARGET/PLIST_PATH/PLIST_DIR 等。
# 任何越出预期目录的 PLIST_PATH 都在写盘前被拒绝，防止误删基线中的系统 plist。
derive_paths() {
    if [ "$SCOPE" = "agent" ]; then
        PLIST_DIR="$HOME/Library/LaunchAgents"
        DOMAIN="gui/$TARGET_UID"
        STDOUT_LOG="$HOME/Library/Logs/$LABEL.out.log"
        STDERR_LOG="$HOME/Library/Logs/$LABEL.err.log"
    else
        PLIST_DIR="/Library/LaunchDaemons"
        DOMAIN="system"
        STDOUT_LOG="/Library/Logs/$LABEL.out.log"
        STDERR_LOG="/Library/Logs/$LABEL.err.log"
    fi
    SERVICE_TARGET="$DOMAIN/$LABEL"

    # 未显式指定时按 scope 与 label 推导；指定时要求绝对路径、目录一致且文件名等于 <LABEL>.plist。
    if [ -z "$PLIST_PATH" ]; then
        PLIST_PATH="$PLIST_DIR/$LABEL.plist"
    else
        case "$PLIST_PATH" in
            /*) ;;
            *) die "$EXIT_ARG" "E_ARG" "plist-path must be absolute: $PLIST_PATH" ;;
        esac
        [ "$(dirname "$PLIST_PATH")" = "$PLIST_DIR" ] || \
            die "$EXIT_ARG" "E_ARG" "plist-path directory mismatch for scope=${SCOPE}"
        [ "$(basename "$PLIST_PATH")" = "$LABEL.plist" ] || \
            die "$EXIT_ARG" "E_ARG" "plist-path basename must equal ${LABEL}.plist"
    fi

    # <TEST_BINARY> 必须是本机自备且当前执行者可读可执行的绝对路径，避免 launchd 因 PATH 或权限失败。
    [ -n "$TEST_BINARY" ] || die "$EXIT_ARG" "E_ARG" "test-binary is required (self-provided only)"
    case "$TEST_BINARY" in
        /*) ;;
        *) die "$EXIT_ARG" "E_ARG" "test-binary must be an absolute path" ;;
    esac
    [ -f "$TEST_BINARY" ] && [ -x "$TEST_BINARY" ] || \
        die "$EXIT_ARG" "E_ARG" "test-binary missing or not executable: $TEST_BINARY"

    # LaunchDaemon 需要 root 才能设置 root:wheel 属主并注册到 system 域。
    if [ "$SCOPE" = "daemon" ] && [ "$(id -u)" -ne 0 ]; then
        die "$EXIT_PERM" "E_PERM" "LaunchDaemon requires root for chown and system bootstrap"
    fi
}
```
条件：见卡头前提；`install` 与 `--selftest` 都要求 `<TEST_BINARY>` 存在且可执行，`status`/`cleanup` 沿用同一校验以保持路径一致。
检测/噪声：全部为本地校验与路径推导，不调用 `launchctl`；失败时仅产生一条 `fatal` 日志，不在磁盘创建 plist。

### 6. 基线采集与差异复核

本段在操作前记录两个目录的 plist 清单及哈希，并保存 `launchctl print gui/<UID>`、`launchctl print system` 的服务树快照；清理后用同一枚举函数做差异复核。目录枚举使用 POSIX shell 循环而非 BSD `find` 不支持的 `-maxdepth`，保持 macOS 13/14 兼容。

```bash
# launchd持久化配置与清理.sh 第 6/13 段：基线采集与差异复核
# 枚举指定 plist 目录中的 *.plist 并输出「路径 哈希」两列；不存在目录时只输出空清单标记。
# 输入为目录路径；输出为排序后的只读清单文本，不修改任何文件。
list_plists() {
    local dir="$1" f
    if [ ! -d "$dir" ]; then
        printf '# missing-dir %s\n' "$dir"
        return 0
    fi
    for f in "$dir"/*.plist; do
        # 无匹配时通配符保持字面量，用 -f 过滤；shasum 为 macOS 自带。
        [ -f "$f" ] || continue
        printf '%s %s\n' "$f" "$(shasum -a 256 "$f" 2>/dev/null | awk '{print $1}')"
    done | sort
}

# 采集本地 LaunchAgents/LaunchDaemons 与域服务树基线，写入 BASELINE_FILE 及 .gui/.system 快照。
# 输入为全局 BASELINE_FILE/TARGET_UID；输出为三个文本文件；launchctl 查询失败仅记 WARN。
collect_baseline() {
    local base_dir
    base_dir="$(dirname "$BASELINE_FILE")"
    [ -d "$base_dir" ] || mkdir -p "$base_dir" || \
        die "$EXIT_PERM" "E_PERM" "cannot create baseline directory: $base_dir"
    {
        printf '# launchd plist baseline (before lab action)\n'
        printf '# user LaunchAgents\n'
        list_plists "$HOME/Library/LaunchAgents"
        printf '# system LaunchAgents\n'
        list_plists "/Library/LaunchAgents"
        printf '# system LaunchDaemons\n'
        list_plists "/Library/LaunchDaemons"
    } > "$BASELINE_FILE" || die "$EXIT_PERM" "E_PERM" "cannot write baseline: $BASELINE_FILE"

    # 域服务树为点查快照；无 GUI 会话或非 root 时查询可能失败，仅告警不中断。
    if ! launchctl print "gui/$TARGET_UID" > "${BASELINE_FILE}.gui" 2>&1; then
        emit_log "WARN" "baseline.saved" 0 "gui domain print unavailable; see .gui snapshot"
    fi
    if ! launchctl print system > "${BASELINE_FILE}.system" 2>&1; then
        emit_log "WARN" "baseline.saved" 0 "system domain print unavailable; see .system snapshot"
    fi
    emit_log "INFO" "baseline.saved" 0 "baseline saved: ${BASELINE_FILE}"
}

# 对比基线与当前 plist 清单；清理后仅允许出现与实验有关的差异，其余差异提示复核。
# 输入为全局 BASELINE_FILE；输出为 stdout 上的 diff 文本，无差异输出 "(no plist diff)"。
check_baseline_diff() {
    local current
    current="$({
        printf '# launchd plist baseline (before lab action)\n'
        printf '# user LaunchAgents\n'
        list_plists "$HOME/Library/LaunchAgents"
        printf '# system LaunchAgents\n'
        list_plists "/Library/LaunchAgents"
        printf '# system LaunchDaemons\n'
        list_plists "/Library/LaunchDaemons"
    })"
    if diff -u "$BASELINE_FILE" - <<EOF
$current
EOF
    then
        printf '(no plist diff)\n'
    fi
    return 0
}
```
条件：见卡头前提；`shasum -a 256`、`diff` 为 macOS 自带；`launchctl print` 的完整输出可能受权限与会话影响，失败以 WARN 记录而非阻断。
检测/噪声：基线文件是本脚本在隔离靶场产生的只读记录，不是系统遥测；`diff` 只比较 plist 路径与哈希，不含服务正文或凭据。

### 7. plist XML 生成：作业标识与可执行路径

本段生成 plist XML 的公共头部，包括 XML 声明、Apple PLIST DTD、`Label=<LABEL>` 与 `ProgramArguments` 数组（首项 `<TEST_BINARY>`）以及 `RunAtLoad=true`。XML 特殊字符通过 `xml_escape` 转义，避免标签或路径含 `&`、`<` 时生成非法 plist。

```bash
# launchd持久化配置与清理.sh 第 7/13 段：plist XML 生成——作业标识与可执行路径
# 转义 plist XML 文本节点中的五个特殊字符；输入为任意字符串，输出为可放进 <string> 的文本。
xml_escape() {
    printf '%s' "$1" | sed \
        -e 's/&/\&amp;/g' \
        -e 's/</\&lt;/g' \
        -e 's/>/\&gt;/g' \
        -e 's/"/\&quot;/g' \
        -e "s/'/\&apos;/g"
}

# 输出 plist XML 头部、Label 与 ProgramArguments 数组；随后由 emit_plist_schedule 补齐调度键与尾部。
# 输入为全局 LABEL/TEST_BINARY；输出到 stdout；不写文件、不调用 launchctl。
emit_plist_header() {
    cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$(xml_escape "$LABEL")</string>
  <key>ProgramArguments</key>
  <array>
    <string>$(xml_escape "$TEST_BINARY")</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
EOF
}
```
条件：见卡头前提；`<TEST_BINARY>` 已在 `derive_paths` 中校验为绝对路径且可执行；DTD 声明与库内归档的 Atomic plist 样例一致。
检测/噪声：仅向 stdout 输出 XML 文本，无文件与 launchd 副作用；落盘后 `plutil -lint` 会校验 XML 与键结构。

### 8. plist XML 生成：调度键、KeepAlive 与作用域分发

本段补齐 `StartInterval=<INTERVAL_SEC>` 或 `StartCalendarInterval`（二选一）、`KeepAlive=false` 以及本机标准输出/错误日志路径，并关闭 `<dict>`/`<plist>`；`emit_plist` 按 `SCOPE` 分发到同一套结构，体现 LaunchAgent 与 LaunchDaemon 在 plist 键上的一致性、差异只在存放目录与加载域。

```bash
# launchd持久化配置与清理.sh 第 8/13 段：plist XML 生成——调度键与尾部
# 输出调度键、KeepAlive=false、作业日志路径与 plist 尾部；输入为全局配置，输出到 stdout。
# 指定 CALENDAR_MINUTE 时写 StartCalendarInterval 的 Minute 键，否则写 StartInterval。
emit_plist_schedule() {
    if [ -n "$CALENDAR_MINUTE" ]; then
        cat <<EOF
  <key>StartCalendarInterval</key>
  <dict>
    <key>Minute</key>
    <integer>${CALENDAR_MINUTE}</integer>
  </dict>
EOF
    else
        cat <<EOF
  <key>StartInterval</key>
  <integer>${INTERVAL_SEC}</integer>
EOF
    fi
    # KeepAlive=false 防止自备测试程序退出后被 launchd 反复重启，保持周期观察可控。
    cat <<EOF
  <key>KeepAlive</key>
  <false/>
  <key>StandardOutPath</key>
  <string>$(xml_escape "$STDOUT_LOG")</string>
  <key>StandardErrorPath</key>
  <string>$(xml_escape "$STDERR_LOG")</string>
</dict>
</plist>
EOF
}

# 输出完整的、可由 plutil -lint 校验的 launchd plist XML；输入为全局配置，输出到 stdout。
# agent 与 daemon 使用同一键集合；两者的差别由 PLIST_PATH、属主权限与加载域体现。
emit_plist() {
    emit_plist_header
    emit_plist_schedule
}
```
条件：见卡头前提；`StartInterval` 与 `StartCalendarInterval` 在 launchd 中可共存，但本卡为便于对照只启用其中一个；`StartCalendarInterval` 的休眠唤醒合并语义见归档 `launchd.plist.5` 第 256–262 行。
检测/噪声：仅生成 XML 文本；落盘后文件特征为 `Label` + `ProgramArguments` + `RunAtLoad`/`StartInterval`（或 `StartCalendarInterval`）组合，对应检测映射中的文件内容初筛线索。

### 9. plist 落盘、lint 校验与属主权限修正

本段把生成的 XML 写入 `<PLIST_PATH>`，先用 `plutil -lint` 校验再修正属主与权限，任一步失败即删除刚写入的 plist 回滚。LaunchDaemon 固定 `root:wheel` 与 `644`，LaunchAgent 固定当前 `<UID>` 与 `644`（group/other 不可写，满足 launchd 的前置约束）。

```bash
# launchd持久化配置与清理.sh 第 9/13 段：plist 落盘、lint 与属主权限修正
# 为作业的标准输出/错误日志创建父目录；失败按 E_PERM 退出，避免 launchd 启动时写日志失败。
prepare_job_log_dirs() {
    local out_dir err_dir
    out_dir="$(dirname "$STDOUT_LOG")"
    err_dir="$(dirname "$STDERR_LOG")"
    [ -d "$out_dir" ] || mkdir -p "$out_dir" || \
        die "$EXIT_PERM" "E_PERM" "cannot create job stdout dir: $out_dir"
    [ -d "$err_dir" ] || mkdir -p "$err_dir" || \
        die "$EXIT_PERM" "E_PERM" "cannot create job stderr dir: $err_dir"
}

# 写入 plist、执行 plutil -lint 并按 scope 修正属主与权限；lint 或权限失败时删除本次文件回滚。
# 输入为全局 PLIST_PATH/SCOPE/TARGET_UID/LABEL；输出为写盘文件与 plist.written/plist.lint 日志。
write_plist() {
    local dir plist_bytes
    dir="$(dirname "$PLIST_PATH")"
    if [ ! -d "$dir" ]; then
        [ "$SCOPE" = "agent" ] || die "$EXIT_PERM" "E_PERM" "missing daemon dir: $dir"
        mkdir -p "$dir" || die "$EXIT_PERM" "E_PERM" "cannot create agent dir: $dir"
    fi
    prepare_job_log_dirs

    # umask 022 使新 plist 默认 644，避免短暂出现 group/other 可写窗口。
    ( umask 022 && emit_plist > "$PLIST_PATH" ) || \
        die "$EXIT_PERM" "E_PERM" "cannot write plist: $PLIST_PATH"
    plist_bytes="$(wc -c < "$PLIST_PATH" | tr -d ' ')"
    emit_log "INFO" "plist.written" 0 "plist written: scope=${SCOPE}" "$plist_bytes"

    # plutil -lint 失败即删除本次生成的文件，避免留下会被下次登录自动加载的坏配置。
    if ! plutil -lint "$PLIST_PATH" >/dev/null 2>&1; then
        rm -f -- "$PLIST_PATH" || true
        die "$EXIT_VERIFY" "E_VERIFY" "plutil -lint failed: $PLIST_PATH"
    fi
    emit_log "INFO" "plist.lint" 0 "plutil -lint ok: ${PLIST_PATH}"

    # LaunchDaemon 必须 root:wheel 644；LaunchAgent 属主需为 <UID> 且同样不可组/其他可写。
    if [ "$SCOPE" = "daemon" ]; then
        chown root:wheel "$PLIST_PATH" 2>/dev/null || \
            { rm -f -- "$PLIST_PATH"; die "$EXIT_PERM" "E_PERM" "chown root:wheel failed"; }
        chmod 644 "$PLIST_PATH" 2>/dev/null || \
            { rm -f -- "$PLIST_PATH"; die "$EXIT_PERM" "E_PERM" "chmod 644 failed"; }
    else
        if [ "$(id -u)" -ne "$TARGET_UID" ]; then
            chown "$TARGET_UID" "$PLIST_PATH" 2>/dev/null || \
                { rm -f -- "$PLIST_PATH"; die "$EXIT_PERM" "E_PERM" "chown to target uid failed"; }
        fi
        chmod 644 "$PLIST_PATH" 2>/dev/null || \
            { rm -f -- "$PLIST_PATH"; die "$EXIT_PERM" "E_PERM" "chmod 644 failed"; }
    fi
}
```
条件：见卡头前提；`SCOPE=daemon` 时脚本须以 root 运行；`<PLIST_PATH>` 已在 `derive_paths` 中限制为 `<LABEL>.plist` 且位于对应目录。
检测/噪声：写盘产生目录与 plist 文件创建/修改事件（FSEvents、Endpoint Security 文件事件或主机审计代理）；`plist.written` 记录字节数，`plist.lint` 仅为脚本自产校验日志。

### 10. launchctl 错误分类与 bootstrap 注册

本段把 `launchctl` 输出中的常见失败短句按 D02 退出码归类，并在注册前检查目标域是否已存在同名服务。`bootstrap` 成功只代表作业已被 launchd 接受，`RunAtLoad` 的实际启动结果需由下一段 `launchctl print` 与统一日志确认。

```bash
# launchd持久化配置与清理.sh 第 10/13 段：launchctl 错误分类与 bootstrap 注册
# 将 launchctl 输出压缩为单行短原因，供 fatal 日志的 err 字段使用，避免多行 JSON 或超 256 字符。
shorten_output() {
    printf '%s' "$1" | tr '\n\r' '  ' | cut -c 1-180
}

# 按错误短句把 launchctl 失败分类为 D02 退出码与短码；输入为命令输出与操作名，不返回。
classify_launchctl_error() {
    local out="$1" op="$2" brief
    brief="$(shorten_output "$out")"
    case "$out" in
        *"Path had bad ownership"*|*"bad ownership/permissions"*)
            die "$EXIT_PERM" "E_PERM" "${op} failed (ownership/permissions): ${brief}" ;;
        *"Service cannot load in requested session"*)
            die "$EXIT_PERM" "E_PERM" "${op} failed (session unavailable): ${brief}" ;;
        *"Bootstrap failed: 5"*|*"Load failed: 5"*)
            case "$out" in
                *"already loaded"*|*"already exists"*|*"service already"*)
                    die "$EXIT_VERIFY" "E_VERIFY" "${op} failed (already loaded): ${brief}" ;;
                *)
                    die "$EXIT_PERM" "E_PERM" "${op} failed (5: permissions, loaded or SIP): ${brief}" ;;
            esac ;;
        *"Could not find service"*|*"No such process"*)
            die "$EXIT_ARG" "E_NOT_FOUND" "${op} failed (not found): ${brief}" ;;
        *)
            die "$EXIT_INTERNAL" "E_INTERNAL" "${op} failed: ${brief}" ;;
    esac
}

# 向 gui/<UID> 或 system 域注册 plist；注册前检查同名 Label，避免覆盖已有基线服务。
# 输入为全局 DOMAIN/SERVICE_TARGET/PLIST_PATH；输出为 service.bootstrap 日志，失败按分类退出。
do_bootstrap() {
    local out
    if launchctl print "$SERVICE_TARGET" >/dev/null 2>&1; then
        die "$EXIT_VERIFY" "E_VERIFY" "service already loaded: ${SERVICE_TARGET}"
    fi
    # bootstrap 是 macOS 13/14 的接口；旧式 load -w 会改变 Disabled 生效状态且不写回 plist 正文。
    out="$(launchctl bootstrap "$DOMAIN" "$PLIST_PATH" 2>&1)"
    if [ $? -ne 0 ]; then
        classify_launchctl_error "$out" "bootstrap"
    fi
    emit_log "INFO" "service.bootstrap" 0 "bootstrap ok: domain=${DOMAIN}"
}
```
条件：见卡头前提；`gui/<UID>` 要求该 UID 处于已登录 GUI 会话，`system` 要求 root；若目标环境使用 `user/<UID>` 后台域，须单独评估，本卡不默认切换。
检测/噪声：`launchctl bootstrap` 进程 exec 与参数、`com.apple.xpc.launchd` 统一日志中的 `Service stub created` 及随后的启动/退出记录；`Bootstrap failed: 5: Input/output error`、`Load failed: 5`、属主权限错误与会话错误均归为对应的失败分支。

### 11. 服务查询与统一日志观测

本段用 `launchctl print` 查看单个服务与域服务树，并用 `log show` 按 `subsystem == "com.apple.xpc.launchd"` 过滤最近 5 分钟的注册与启动线索。`log show` 结果受日志保留策略与私有数据设置影响，查询失败或无匹配只记 `WARN`，不否定 `launchctl print` 的状态判据。

```bash
# launchd持久化配置与清理.sh 第 11/13 段：服务查询与统一日志观测
# 检查单个服务在目标域是否可见；输入为全局 SERVICE_TARGET，返回 0 表示可见、非 0 表示不可见。
service_visible() {
    launchctl print "$SERVICE_TARGET" >/dev/null 2>&1
}

# 查询域服务树中是否含当前 LABEL；返回 0 表示存在、1 表示不存在。
domain_has_label() {
    local tree
    tree="$(launchctl print "$DOMAIN" 2>/dev/null)" || return 2
    printf '%s\n' "$tree" | awk -v lbl="$LABEL" 'index($0, lbl) > 0 { found=1 } END { exit(found ? 0 : 1) }'
}

# 过滤最近 5 分钟 com.apple.xpc.launchd 统一日志中的 Service stub created 与当前 LABEL 行。
# 输入为全局 LABEL；输出为 stdout 上最多 40 行线索；查询失败仅 WARN，不中断主流程。
do_log_observe() {
    local out
    out="$(log show --last 5m --predicate 'subsystem == "com.apple.xpc.launchd"' --style compact 2>&1)"
    if [ $? -ne 0 ]; then
        emit_log "WARN" "log.observe" 0 "log show unavailable (check retention/privileges)"
        return 0
    fi
    # 使用 awk index 做字面量匹配，避免 LABEL 中的点号被当作正则通配符。
    printf '%s\n' "$out" | awk -v lbl="$LABEL" \
        'index($0, "Service stub created") > 0 || index($0, lbl) > 0 { print }' | tail -n 40
    emit_log "INFO" "log.observe" 0 "launchd unified log filtered: last=5m"
}

# 输出单个服务与域服务树状态；输入为全局 SERVICE_TARGET/DOMAIN/LABEL，失败按 E_VERIFY 退出。
do_status() {
    local out
    if ! out="$(launchctl print "$SERVICE_TARGET" 2>&1)"; then
        classify_launchctl_error "$out" "print"
    fi
    printf '%s\n' "$out"
    if domain_has_label; then
        emit_log "INFO" "service.print" 0 "service visible: ${SERVICE_TARGET}"
    else
        emit_log "WARN" "service.print" 0 "service target visible but label absent in domain tree"
    fi
}
```
条件：见卡头前提；系统级 `log show` 可能需要管理员权限才能看到完整系统域消息，本脚本不自动提权；`launchctl print` 输出格式随 macOS 版本变化。
检测/噪声：可观测点包括 `launchctl print` 进程与输出、`com.apple.xpc.launchd` 日志中的 `Service stub created` 与启动/退出记录、域服务树中出现的 `<LABEL>`；无匹配日志只记 `WARN`，不编造事件。

### 12. 清理与回滚：bootout、删除 plist 与复核

本段按 `launchctl bootout → rm <PLIST_PATH> → launchctl print 确认找不到服务 → 基线差异复核` 的顺序执行。删除前再次核对目录与文件名，确保只删本卡创建的 `<LABEL>.plist`；`bootout` 报「未找到服务」时仅告警并继续删文件，避免残留下次登录自动加载的 plist。

```bash
# launchd持久化配置与清理.sh 第 12/13 段：清理与回滚
# 在双重路径校验后删除 plist 与作业标准输出/错误日志；只删本卡自建的 <LABEL> 相关文件。
# 输入为全局 PLIST_PATH/PLIST_DIR/LABEL/STDOUT_LOG/STDERR_LOG；输出为 plist.removed 日志。
safe_remove_plist() {
    [ "$(dirname "$PLIST_PATH")" = "$PLIST_DIR" ] || \
        die "$EXIT_VERIFY" "E_VERIFY" "refuse to remove path outside plist dir"
    [ "$(basename "$PLIST_PATH")" = "$LABEL.plist" ] || \
        die "$EXIT_VERIFY" "E_VERIFY" "refuse to remove unexpected plist basename"
    rm -f -- "$PLIST_PATH" || die "$EXIT_PERM" "E_PERM" "cannot remove plist: $PLIST_PATH"
    case "$(basename "$STDOUT_LOG")" in
        "${LABEL}.out.log") rm -f -- "$STDOUT_LOG" 2>/dev/null || true ;;
    esac
    case "$(basename "$STDERR_LOG")" in
        "${LABEL}.err.log") rm -f -- "$STDERR_LOG" 2>/dev/null || true ;;
    esac
    emit_log "INFO" "plist.removed" 0 "plist removed: ${PLIST_PATH}"
}

# 按 bootout → rm → launchctl print 复核 → 基线差异顺序清理实验作业。
# 输入为全局配置；输出为 stdout 上的基线差分与 cleanup 日志；残留服务按 E_VERIFY 退出。
do_cleanup() {
    local out
    out="$(launchctl bootout "$SERVICE_TARGET" 2>&1)"
    if [ $? -ne 0 ]; then
        case "$out" in
            *"Could not find service"*|*"No such process"*)
                emit_log "WARN" "service.bootout" 0 "bootout: service not loaded, continue file removal" ;;
            *) classify_launchctl_error "$out" "bootout" ;;
        esac
    else
        emit_log "INFO" "service.bootout" 0 "bootout ok: ${SERVICE_TARGET}"
    fi

    safe_remove_plist

    # 单服务 print 与域服务树双重复核；任一仍能找到 <LABEL> 即判定清理未完成。
    if service_visible; then
        die "$EXIT_VERIFY" "E_VERIFY" "service still visible after bootout: ${SERVICE_TARGET}"
    fi
    if domain_has_label; then
        die "$EXIT_VERIFY" "E_VERIFY" "label still present in domain tree: ${DOMAIN}"
    fi
    emit_log "INFO" "service.cleanup" 0 "bootout and plist removal verified: ${SERVICE_TARGET}"

    # 与操作前基线对比 plist 清单与哈希；差异仅在 stdout 输出供人工复核。
    if [ -f "$BASELINE_FILE" ]; then
        check_baseline_diff
        emit_log "INFO" "baseline.diff" 0 "baseline comparison finished"
    else
        emit_log "WARN" "baseline.diff" 0 "baseline file missing: ${BASELINE_FILE}"
    fi
}
```
条件：见卡头前提；`cleanup` 若与 `install` 分次调用，应沿用同一 `BASELINE_FILE`，否则脚本会提示基线缺失；`bootout` 失败但服务已不在域内时视为可继续。
检测/噪声：`launchctl bootout` 与 `rm` 产生进程 exec、文件删除事件及 `com.apple.xpc.launchd` 注销记录；复核阶段的 `launchctl print` 找不到 `<LABEL>` 是清理完成的判据。

### 13. 自检、主分发与入口

本段提供只读 `--selftest`（校验配置、推导路径并输出生成的 plist XML，不写盘、不加载服务），并按 `--action` 分发到安装、查询与清理流程。`main` 只负责调用 `run` 并透传退出码，所有受控失败已由 `die` 映射为 D02 的 0–4。

```bash
# launchd持久化配置与清理.sh 第 13/13 段：自检、主分发与入口
# 只读自检：核对四层配置、路径推导与 XML 语法，向 stdout 输出完整 plist，不写文件、不加载服务。
# 输入为全局配置；成功返回 0 并输出 selftest.ok，失败由 validate_scalars/derive_paths 按 die 退出。
run_selftest() {
    validate_scalars
    derive_paths
    emit_plist
    # plutil -lint - 读取 stdin 校验 XML；若目标版本不支持该形式仅记 WARN，不判定为失败。
    if emit_plist | plutil -lint - >/dev/null 2>&1; then
        emit_log "INFO" "plist.lint" 0 "generated plist xml passes plutil -lint -"
    else
        emit_log "WARN" "plist.lint" 0 "plutil -lint - unavailable; use plutil -lint <PLIST_PATH> after install"
    fi
    emit_log "INFO" "selftest.ok" 0 "selftest ok: scope=${SCOPE} domain=${DOMAIN} no_write=1"
    return "$EXIT_OK"
}

# 主流程：解析 CLI → 四层合并 → 校验与路径推导 → 按动作分发；所有写操作只在 install/cleanup 中发生。
# 输入为 "$@"；成功返回 0，失败由 die 直接以 D02 退出码终止。
run() {
    parse_args "$@"
    if [ "$SHOW_HELP" -eq 1 ]; then
        usage
        return "$EXIT_OK"
    fi
    merge_config
    validate_scalars
    derive_paths

    case "$ACTION" in
        install)
            collect_baseline
            write_plist
            do_bootstrap
            do_status
            do_log_observe
            ;;
        status)
            do_status
            do_log_observe
            ;;
        cleanup)
            # 分次调用时保留 install 阶段写入的基线，避免把原基线覆盖成清理后的状态。
            [ -f "$BASELINE_FILE" ] || collect_baseline
            do_cleanup
            ;;
        selftest)
            run_selftest
            ;;
    esac
    return "$EXIT_OK"
}

# 脚本入口：调用 run 并透传退出码，不额外吞掉 die 的退出状态。
main() {
    run "$@"
    exit $?
}

main "$@"
```
条件：见卡头前提；`--selftest` 只读，`install`/`cleanup` 才写 plist 或调用 `launchctl` 变更域状态。
检测/噪声：`--selftest` 不产生文件创建、`launchctl` 变更或网络行为；`install` 与 `cleanup` 的全部可观测行为见第 9–12 段与「对应检测观测」。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印选项摘要，不读配置、不访问 launchd | 0 | `E_OK` |
| `--selftest` | 合并四层配置、推导 `DOMAIN`/`PLIST_PATH`、向 stdout 输出完整 plist XML，向 stderr 输出 `selftest.ok`；不写盘、不加载服务 | 0 | `E_OK`（`config.loaded`/`plist.lint`/`selftest.ok`） |
| `--action install --scope agent` | 记录基线 → 写 `~/Library/LaunchAgents/<LABEL>.plist`（644，属主 `<UID>`）→ `plutil -lint` → `launchctl bootstrap gui/<UID> <PLIST_PATH>` → `launchctl print gui/<UID>/<LABEL>` 与 `log show` 观测 | 0 | `E_OK`（`plist.written`/`service.bootstrap`/`service.print`） |
| `--action install --scope daemon`（root） | 写 `/Library/LaunchDaemons/<LABEL>.plist` → `plutil -lint` → `chown root:wheel` + `chmod 644` → `launchctl bootstrap system <PLIST_PATH>` → `launchctl print system/<LABEL>` | 0 | `E_OK`（`service.bootstrap`） |
| `--calendar-minute <0-59>` | plist 写 `StartCalendarInterval`（`Minute`），不写 `StartInterval`；其余链路相同 | 0 | `E_OK` |
| `--action status` | 只读 `launchctl print <SERVICE_TARGET>` 与 `log show` 过滤；不写文件、不加载服务 | 0 | `E_OK`（`service.print`/`log.observe`） |
| `--action cleanup` | `launchctl bootout <SERVICE_TARGET>` → `rm <PLIST_PATH>` → `launchctl print <SERVICE_TARGET>` 与域树确认找不到 `<LABEL>` → 基线差异复核 | 0 | `E_OK`（`service.bootout`/`plist.removed`/`service.cleanup`） |
| `Bootstrap failed: 5: Input/output error` 或 `Load failed: 5` | plist 权限不合、已在域内加载、语义异常或 SIP 限制；脚本按是否含 `already loaded` 区分：已加载归 `E_VERIFY`，其余归 `E_PERM`；不自动重试 | 3 或 4 | `E_VERIFY` / `E_PERM`（`fatal`） |
| `Path had bad ownership/permissions` | LaunchDaemon 非 `root:wheel`、group/other 可写或属主不符；脚本在执行 `bootstrap` 前已尝试 `chown root:wheel`/`chmod 644`，失败时删 plist 回滚 | 4 | `E_PERM`（`fatal`，提示核对属主与权限） |
| `Service cannot load in requested session` | `gui/<UID>` 无对应 Aqua 登录会话，或 `system`/`gui` 域与当前会话不匹配；由 `classify_launchctl_error` 归类 | 4 | `E_PERM`（`fatal`，提示先 `launchctl print gui/<UID>` 核对会话） |
| 同名 `<LABEL>` 已在目标域加载 | 注册前 `launchctl print <SERVICE_TARGET>` 成功即拒绝，避免覆盖基线服务 | 3 | `E_VERIFY`（`fatal`） |
| 清理后 `launchctl print` 仍能查到服务 | 判定清理未完成，返回校验错误，需重新 `bootout` 或检查其他域的同名作业 | 3 | `E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（读取权限被拒退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错、BOM、非 UTF-8、顶层非对象 | `plutil -lint` 拒绝文件层 | 3 | `E_JSON` |
| `plutil -lint <PLIST_PATH>` 失败 | 删除刚写入的 plist 后退出，不留坏配置 | 3 | `E_VERIFY`（`plist.written` 后 `fatal`） |
| 缺少 `--test-binary`、路径非绝对、文件不存在或不可执行；`<LABEL>`/`<INTERVAL_SEC>`/`<UID>` 越界；`<PLIST_PATH>` 越出预期目录 | 在写盘与 `launchctl` 之前拒绝 | 1 | `E_ARG` |
| `log show` 不可用或最近 5 分钟无匹配 | 仅记 `WARN`，不影响 `launchctl` 状态判据；不能据此判定未注册 | 0 | `E_OK`（`log.observe` WARN） |

## 对应检测观测

以下观测点按库内 [检测映射](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 2.1、5、6 节与 [机制与源码拆解](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md) 第 2.3、3 节整理；本卡为 `文档核对`，**未在 macOS 实机采集事件**，规则名、阈值与日志字段需在目标 macOS 13/14 版本取得基线后回填。

- **plist 文件创建/修改**：`~/Library/LaunchAgents/<LABEL>.plist`、系统级 `/Library/LaunchDaemons/<LABEL>.plist`（以及对照目录 `/Library/LaunchAgents`）。采集面为 FSEvents、Endpoint Security 文件事件或主机审计代理；应包含 write 与 rename，不只监控 create。文件内容初筛线索为 `Label`、`ProgramArguments`（首项 `<TEST_BINARY>`）、`RunAtLoad=true`、`StartInterval` 或 `StartCalendarInterval`、`KeepAlive=false` 同时出现，且可执行路径落在用户可写目录或 `/tmp`、`/Users/Shared` 等位置；正常应用安装器同样会写这些键，单靠键名误报极高。二进制 plist 需先用 `plutil -convert xml1` 转副本查看，原文件保留哈希。对应规则名与阈值**写卡时回填**。
- **统一日志 `com.apple.xpc.launchd`**：`log show --last 5m --predicate 'subsystem == "com.apple.xpc.launchd"'` 可查 `Service stub created` 与随后的启动/退出记录、配置解析或加载失败消息；`RunAtLoad=true` 在 `bootstrap` 后立即可见一次启动，`StartInterval=<INTERVAL_SEC>` 产生周期启动与退出。系统域日志可能需要管理员权限，私有数据设置与日志保留期会改变可见内容；查不到消息不代表未发生注册。对应规则名与阈值**写卡时回填**。
- **`launchctl` 进程与参数**：`launchctl bootstrap gui/<UID> <PLIST_PATH>`、`launchctl bootstrap system <PLIST_PATH>`、`launchctl bootout <SERVICE_TARGET>`、`launchctl print` 的 exec 事件与父子关系（Endpoint Security exec 或统一日志中的进程活动）。应与同时间窗内的 plist 文件写入关联，排除常规安装器、MDM 与管理员排障；`launchctl load -w` 的旧式调用还会覆盖 `Disabled` 生效状态而不改 plist 正文，须以 `launchctl print` 为准。
- **服务树与进程树**：`launchctl print gui/<UID>`、`launchctl print system` 与 `launchctl print gui/<UID>/<LABEL>`（或 `system/<LABEL>`）可见 `<LABEL>` 的 `state`、`program`、`last exit code` 与调度配置；进程谱中服务由对应 `launchd` 实例派生（系统实例或每用户实例），即 `launchd → <TEST_BINARY>`（部分版本可能经 `xpcproxy` 目标 exec）。只看 `PPID=1` 会包含大量正常守护进程，需结合二进制路径、签名、启动目录、所属 UID 与启动时间；短命测试程序可能低于采样节奏。
- **ATT&CK 对照**：用户级 LaunchAgent 对应 **`T1543.001` Create or Modify System Process: Launch Agent**（<https://attack.mitre.org/techniques/T1543.001/>），系统级 LaunchDaemon 对应 **`T1543.004` Create or Modify System Process: Launch Daemon**（<https://attack.mitre.org/techniques/T1543.004/>）；库内检测映射第 2.1 节与 [来源说明：macOS持久化](../../../../参考资料/来源说明/红队与对抗/macOS持久化.md) 记录对应依据，规则名与字段落点**写卡时回填**。macOS 无 Sysmon/ETW/AMSI，不把 Windows 事件号或 Linux auditd/eBPF 字段直接移植；本地 plist 写入本身不产生独立网络日志，网络侧只能作旁证。

## 清理与回滚

- **脚本内清理**：执行 `./launchd持久化配置与清理.sh --action cleanup --scope agent --label <LABEL> --test-binary <TEST_BINARY>`（系统级加 `--scope daemon` 并以 root 运行），保持与 `install` 相同的 `<LABEL>`、`<UID>`、`--baseline-file` 与 `<PLIST_PATH>`。脚本依次执行 `launchctl bootout gui/<UID>/<LABEL>`（或 `system/<LABEL>`）→ `rm <PLIST_PATH>` 及 `<LABEL>.out.log`/`<LABEL>.err.log` → `launchctl print` 单服务与域树双重确认找不到服务 → 与操作前基线做 `diff -u`。
- **手工复核命令**：`launchctl print gui/<UID>/<LABEL>`（或 `system/<LABEL>`）应返回找不到服务；`launchctl print gui/<UID>` / `launchctl print system` 中不应再出现 `<LABEL>`；`ls -l ~/Library/LaunchAgents/<LABEL>.plist`（或 `/Library/LaunchDaemons/<LABEL>.plist`）应报不存在；`diff` 结果与基线一致，必要时用 `launchctl print-disabled` 核对是否有 `Disabled` 覆盖状态残留（旧式 `load -w` 可能留下此类覆盖，不体现在 plist 正文）。
- **安装阶段失败回滚**：`write_plist` 在 `plutil -lint` 或 `chown`/`chmod` 失败时立即删除本次写入的 `<PLIST_PATH>`；`bootstrap` 失败时 plist 仍在磁盘上且可能下次登录自动加载，因此须手动执行 `launchctl bootout gui/<UID>/<LABEL>`（或 `system/<LABEL>`）并 `rm <PLIST_PATH>`，再按基线 `diff` 复核。若 `bootout` 因域或会话不匹配失败，可先回滚虚拟机快照。
- **测试产物与基线清理**：删除 `<CONFIG_FILE>` 临时配置、`<LOG_FILE>` JSONL、基线文件及其 `.gui`/`.system` 快照、自备测试程序与其编译中间文件、作业标准输出/错误日志；清除本会话临时设置的 `CSKF_*` 环境变量（Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_LOG_FILE CSKF_LABEL CSKF_TEST_BINARY CSKF_PLIST_PATH CSKF_UID CSKF_INTERVAL_SEC`）。不提交编译产物、样本二进制、真实凭据与专用日志。最彻底的回滚是恢复隔离虚拟机在实验前保存的快照；不要对宿主或其他用户目录执行宽泛删除。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-269 需求行与交付约定）。
- [机制与源码拆解：macOS 持久化](../../../检测响应/持久化与启动链/macOS持久化/机制与源码拆解.md) 第 2.3、3 节（目录与 `launchctl load` 前置约束、plist 导入与 `start_pending`/`RunAtLoad` 语义）、[检测映射：macOS 持久化](../../../检测响应/持久化与启动链/macOS持久化/检测映射.md) 第 2.1、5–6 节（launchd 作业观测面、覆盖矩阵与隔离验证设计）、[README](../../../检测响应/持久化与启动链/macOS持久化/README.md) 与 [来源说明：macOS持久化](../../../../参考资料/来源说明/红队与对抗/macOS持久化.md)。
- 库内归档上游原文：[launchd.plist.5](../../../检测响应/持久化与启动链/macOS持久化/上游原文/launchd/man/launchd.plist.5)（`RunAtLoad` 第 210–211 行、`StartInterval` 第 251–255 行、`StartCalendarInterval` 第 256–262 行）、[launchctl.1](../../../检测响应/持久化与启动链/macOS持久化/上游原文/launchd/man/launchctl.1)（旧式 `load`/`print` 与属主约束，未收录 `bootstrap`/`bootout`）、[launchd/src/core.c](../../../检测响应/持久化与启动链/macOS持久化/上游原文/launchd/src/core.c)、[T1543.001 样例 plist](../../../检测响应/持久化与启动链/macOS持久化/上游原文/atomic-red-team/atomics/T1543.001/src/atomicredteam_T1543_001.plist)、[T1543.004 样例 plist](../../../检测响应/持久化与启动链/macOS持久化/上游原文/atomic-red-team/atomics/T1543.004/src/atomicredteam_T1543_004.plist)、[上游原文/README.md](../../../检测响应/持久化与启动链/macOS持久化/上游原文/README.md) 与 [许可说明](../../../检测响应/持久化与启动链/macOS持久化/上游原文/README.md)（版本、取得方式与许可依据见该目录）。本卡未复制 Atomic 样例正文，仅参照其 plist 结构与 DTD 声明。

### 官方文档与外部出处（核对时版本与许可以官方页面为准，取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Apple `launchd.plist(5)` / `launchctl(1)` 手册页 | <https://developer.apple.com/library/archive/documentation/Darwin/Reference/ManPages/man5/launchd.plist.5.html> ；<https://developer.apple.com/library/archive/documentation/Darwin/Reference/ManPages/man1/launchctl.1.html> | plist 键语义与旧式 `launchctl` 属主/会话约束；库内归档为 2021 年 launchd 快照，macOS 13/14 的 `bootstrap`/`bootout` 子命令以目标系统 `man launchctl` 为准 |
| MITRE ATT&CK T1543.001 / T1543.004 | <https://attack.mitre.org/techniques/T1543.001/> ；<https://attack.mitre.org/techniques/T1543.004/> | Launch Agent 与 Launch Daemon 创建/修改系统进程的持久化技术与检测建议；CC BY-SA 4.0（编号与名称仅作出处标注） |
| Atomic Red Team T1543.001 / T1543.004 | <https://github.com/redcanaryco/atomic-red-team/tree/master/atomics/T1543.001> ；<https://github.com/redcanaryco/atomic-red-team/tree/master/atomics/T1543.004> | 库内固定快照中的 LaunchAgent/LaunchDaemon plist 结构与键组合；MIT 许可，见库内 `atomic-red-team/LICENSE.txt` |

### 许可

本卡文字与 `launchd持久化配置与清理.sh` 为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Apple 产品名、手册键名、`launchctl` 子命令、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内归档上游原文遵守其各自许可（launchd Apache-2.0、Atomic Red Team MIT）。示例中的 `<LABEL>`、`<TEST_BINARY>`、`<PLIST_PATH>`、`<UID>`、`<INTERVAL_SEC>` 与 `cskf-lab-launchd`、`127.0.0.1` 等均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥与真实主机信息。

取得日期：2026-12-23。

