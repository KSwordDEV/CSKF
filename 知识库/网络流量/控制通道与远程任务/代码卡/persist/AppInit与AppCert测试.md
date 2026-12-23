# AppInit_DLLs 与 AppCertDlls 测试卡（R-C2X-241）

语言/运行时：C++17（MSVC x64；单源文件三产物：管理员操作工具 EXE、最小自检 DLL 与自备 user32 宿主） ｜ 平台与架构：Windows 7 SP1 x64 或关闭安全启动的隔离测试机 x64（Windows 10/11 x64 仅用于签名与安全启动失败分支观察） ｜ 依赖与版本：Windows SDK 10.0.22621、`advapi32.lib`、`kernel32.lib`、`wintrust.lib`、MSVC 19.3x（VS 2022 x64 工具集）、系统 `%SystemRoot%\System32\reg.exe`、本地自签测试证书 ｜ 前提与权限：管理员令牌；Windows 7 SP1 或关闭安全启动的隔离测试机并先打快照；`<SELF_DLL>` 须自备 x64 DLL（自签并部署受信测试证书，或旧系统关闭签名强制） ｜ 动作：`reg export` 备份两处注册表键 → `RegSetValueExW(HKLM, "SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows", "AppInit_DLLs", REG_SZ, <SELF_DLL>)`、`LoadAppInit_DLLs=1`、`RequireSignedAppInit_DLLs=0` 与 `RegSetValueExW(HKLM, "SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls", <VALUE_NAME>, REG_SZ, <SELF_DLL>)` → 启动依赖 user32 的自备 `<HOST_EXE>` 并按模块快照与 Sysmon 7 观察加载 → 删除自建值、`reg import <BACKUP_REG>` 恢复并复验默认状态 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<DLL_PATH>`、`<SELF_DLL>`、`<VALUE_NAME>`、`<BACKUP_REG>`、`<HOST_EXE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-241 的完整可编译 C++17 单源文件实现，源文件保存为 `AppInit与AppCert测试.cpp`（UTF-8 无 BOM），面向防守方与学习者，在**自备隔离测试机**中说明 Windows 两个经典进程初始化期 DLL 加载扩展点的组成、运行条件与检测观测：

- **AppInit_DLLs（T1546.010）**：`HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows` 下的 `AppInit_DLLs`（`REG_SZ`，DLL 路径）、`LoadAppInit_DLLs`（`REG_DWORD`，总开关，Vista 起默认为 `0`）、`RequireSignedAppInit_DLLs`（`REG_DWORD`，签名强制）。`LoadAppInit_DLLs=1` 时，加载 `user32.dll` 的进程在初始化阶段由 `user32` 加载列表中 DLL；同一 DLL 因此出现在多个无关进程的模块列表中。Windows 8 起启用安全启动时该机制默认禁用并要求受信任签名，非微软签名 DLL 不加载。
- **AppCertDlls（T1546.009）**：`HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls` 下每个值的名称任意（本卡为 `<VALUE_NAME>`），数据为 DLL 完整路径。它在进程调用 `CreateProcess` 系列 / `WinExec` 等包创建 API 时于**调用方进程**加载，而不是在被创建的子进程中加载；Windows 10/11 上实际加载行为受安全启动与签名/代码完整性策略限制，官方 Win32 文档未给出跨版本稳定保证，不能预设必然复现。

同一源文件有三种构建产物：默认编译为管理员工具 `cskfinit-tool.exe`（只读自检、备份、写入、触发与恢复闭环）；加 `/DCSKF_LAB_DLL /LD` 编译为最小自检 DLL `cskfinit.dll`（部署为 `<SELF_DLL>`，仅 `DllMain` 输出调试字符串并导出两个公开资料常见的名义入口，不实现证书校验回调、不落地文件、不联网）；加 `/DCSKF_LAB_HOST` 编译为自备 user32 宿主 `cskfhost.exe`（`<HOST_EXE>`，显式加载 `user32.dll` 并调用 `GetForegroundWindow`，短暂等待便于模块快照）。三者均为本卡自建产物，不针对第三方软件投毒、不替换系统 DLL、不写入 `System32`。

边界与前提：

- 只能是**自备隔离测试机**（Windows 7 SP1，或已关闭安全启动的 Windows 8/10/11 测试机），操作前打虚拟机快照并保留 `<BACKUP_REG>`。写 `HKLM` 需提升后的管理员令牌，工具先用 `TokenElevation` 校验；非管理员执行 `--apply`/`--restore` 直接退出 4（`E_PERM`）。
- `<SELF_DLL>` 必须是**绝对路径**且指向已存在的 x64 自备 DLL：AppInit_DLLs 与 AppCertDlls 的注册表数据由各目标进程按自身当前目录解释，相对路径会造成不稳定加载；本卡同时用 PE 头校验 `IMAGE_FILE_MACHINE_AMD64` 与 `IMAGE_FILE_DLL`，并用 `WinVerifyTrust` 只读记录签名状态（`trusted`/`unsigned`/`untrusted`），不伪造、不修改签名。自签测试证书需先部署到测试机受信任根/受信任发布者，否则在 `RequireSignedAppInit_DLLs=1` 或安全启动环境下不加载。
- 只操作本卡声明的三个 AppInit 值与 AppCertDlls 下自建的 `<VALUE_NAME>`；备份前检查文件是否已存在，已有备份覆盖时记 WARN。`reg import` 对已存在键是**合并**而非替换，故 `--restore` 先显式删除自建值，再导入备份，最后复验默认状态（`LoadAppInit_DLLs=0`、`AppInit_DLLs` 为空、`<VALUE_NAME>` 不存在）。
- 不绕过安全启动或驱动签名策略、不利用漏洞、不写真实域名/公网地址/令牌/凭据/密钥；所有日志路径与示例均为隔离靶场占位值。工具不自动回滚 `--apply` 中途失败，须按「清理与回滚」执行 `--restore` 或恢复快照。
- 配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与检测依据库内 [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)、[Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)、[检测映射与回滚.md](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md) 与 [宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md) 第 292–293、406、422–423 行。
- 证据状态：**文档核对**。本卡为静态撰写与文档核对，**未编译、未运行、未写注册表、未采集 Sysmon/事件日志**；安全启动与签名策略的精确拒绝表现、AppCertDlls 在 Windows 10/11 的实际加载行为及导出调用时序均按公开文档与需求行记录，未实机复验，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **AppInit_DLLs 的三个值必须一起核对**。`AppInit_DLLs` 保存 DLL 路径列表（多个项以逗号或空格分隔），但只有 `LoadAppInit_DLLs=1` 才会加载；`RequireSignedAppInit_DLLs=1` 要求 DLL 带系统认可的签名。Windows 7 默认 `LoadAppInit_DLLs=0`、`RequireSignedAppInit_DLLs=0`；Windows 8+ 开启安全启动时 `RequireSignedAppInit_DLLs` 被强制为 `1` 且只接受微软签名，写 `0` 可能被忽略或拒绝（具体表现随版本变化，写卡时未实机核对）。因此本卡 `--apply` 在读 `HKLM\SYSTEM\CurrentControlSet\Control\SecureBoot\State\UEFISecureBootEnabled=1` 时直接退出 3（`E_VERIFY`），不在安全启动机上声称可复现。
2. **路径含空格与位数匹配**。AppInit_DLLs 用逗号/空格分隔多个 DLL，含空格的绝对路径容易被拆成多个无效项；本卡规定 `<SELF_DLL>` 放在无空格目录、绝对路径且 ≤260 字符。加载方进程位数必须与 DLL 一致：x64 进程只加载 x64 DLL，WOW64 的 32 位进程读取 `HKLM\SOFTWARE\WOW6432Node\...\Windows\AppInit_DLLs`（本卡只写 64 位视图，不覆盖 32 位键）。加载发生在 `user32.dll` 初始化期，因此不加载 `user32` 的纯控制台/服务进程不出现该 DLL。
3. **AppCertDlls 的触发方是调用进程，且键默认不存在**。它位于 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls`，默认无此键（`reg query` 返回 `rc=1`）；值名任意，值为 DLL 路径。触发点是**调用 `CreateProcess` 系列 / `WinExec` 的进程**：本卡工具执行 `--trigger` 调用 `CreateProcessW` 启动 `<HOST_EXE>` 时，AppCert DLL 应出现在**工具进程**而非宿主进程；AppInit DLL 则出现在加载了 `user32` 的**宿主进程**。两处观测对象不同，不能只看子进程模块就判定 AppCert 失败。公开资料常列出 `InitializeChangeNotify`、`ApplicationIdentityNotify` 等导出名，但官方 Win32 文档未给出 Windows 10/11 的稳定契约，写卡时未实机核对导出调用时序；本卡最小 DLL 仅以 `DllMain` 输出调试字符串作加载观测。
4. **签名与版本分支**。Windows 7 SP1 且未启用签名强制时，自签或 unsigned 测试 DLL 在 `RequireSignedAppInit_DLLs=0` 下可加载；Windows 8+ 关闭安全启动但启用签名强制时，自签 DLL 需把测试根证书导入受信任根/受信任发布者，否则 `WinVerifyTrust` 报 `untrusted` 且目标进程不加载；Windows 8+ 开启安全启动时 AppInit_DLLs 默认禁用，Windows 10/11 对 AppCertDlls 同样受安全启动与代码完整性策略限制。工具用 `RtlGetVersion` 读取真实版本号（避免 `GetVersionExW` 在无清单时的版本谎言），并按 `WinVerifyTrust` 结果记 `signature.check`；失败分支一律记为复现条件不满足，不伪装为成功。
5. **备份与恢复的合并语义**。`--apply` 先用 `reg export` 导出 AppInit 键到 `<BACKUP_REG>`，若 AppCertDlls 键存在则导出到同目录派生文件名（把结尾 `.reg` 替换为 `-appcert.reg`）；键不存在时记 `backup.key_absent` WARN 并仅删除本卡自建值。`reg import` 是合并语义：若先导入再删值会误删原始值，故 `--restore` 必须先 `RegDeleteValueW` 删除本卡三个 AppInit 值与 `<VALUE_NAME>`，再 `reg import` 两份备份；备份缺失时把 `LoadAppInit_DLLs` 写回 `0`、`AppInit_DLLs` 写回空串，使系统回到默认状态。恢复复验读取注册表现值并逐项比对，不一致退出 3（`E_VERIFY`）。
6. **自检模式只读**。`--selftest`（默认动作）只做四层配置合并、管理员令牌与系统版本/安全启动状态读取、`<DLL_PATH>`/`<SELF_DLL>` 的 PE x64 DLL 与签名状态核对、当前注册表值只读查询，向 `stdout` 输出 `selftest ok: ... writes=0`；不调用 `RegSetValueExW`、不调用 `reg export/import`、不启动子进程。配置层拒绝字符串中的双引号与控制字符，避免拼接 `reg.exe` 命令行时注入额外参数。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`、`<DLL_PATH>`、`<HOST_EXE>`，以及按需求行与 D02 命名规则在卡内声明的 `<SELF_DLL>`、`<VALUE_NAME>`、`<BACKUP_REG>`（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。`<SELF_DLL>` 与 `<DLL_PATH>` 分开：前者是写入注册表的部署绝对路径，后者是本卡 `/LD` 构建产物的源路径，工具对两者都做 PE x64 DLL 校验。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |
| `<DLL_PATH>`（D02 2.4） | path，D02 默认 `C:\lab\app\proxy.dll`；本卡默认 `./cskfinit.dll`；≤260 字符、以 `.dll` 结尾 | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll-path` | `/LD` 编译的最小自检 DLL 源路径；自检与写入前校验存在、PE x64 DLL |
| `<SELF_DLL>`（本卡新增，需求行） | path，默认 `C:\lab\app\cskfinit.dll`；≤260 字符、绝对路径、无空格与双引号、以 `.dll` 结尾 | `self_dll` | `CSKF_SELF_DLL` | `CSKF_SELF_DLL_DEFAULT` | `--self-dll` | 写入 `AppInit_DLLs` 与 `AppCertDlls\<VALUE_NAME>` 的测试 DLL 绝对路径；须已部署并满足签名条件 |
| `<VALUE_NAME>`（本卡新增，需求行） | string，默认 `CSKFAppCert`；`[A-Za-z0-9_-]{1,64}` | `value_name` | `CSKF_VALUE_NAME` | `CSKF_VALUE_NAME_DEFAULT` | `--value-name` | `AppCertDlls` 下自建值名，数据为 `<SELF_DLL>`；不得与既有值重名 |
| `<BACKUP_REG>`（本卡新增，需求行） | path，默认 `./backup/appinit-appcert.reg`；≤260 字符、以 `.reg` 结尾；父目录由 `--apply`/`--restore` 准备 | `backup_reg` | `CSKF_BACKUP_REG` | `CSKF_BACKUP_REG_DEFAULT` | `--backup-reg` | AppInit 键 `reg export` 备份；AppCert 键派生为把结尾 `.reg` 换成 `-appcert.reg`，用于 `reg import` 恢复；不提交入库 |
| `<HOST_EXE>`（D02 2.4） | path，D02 默认 `./host/demo-host.exe`；本卡默认 `./cskfhost.exe`；≤260 字符 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | `/DCSKF_LAB_HOST` 构建的自备 user32 宿主，`--trigger` 启动并观察其模块加载 |

本卡自有命令行选项：`--mode appinit|appcert|both`（默认 `both`）、`--selftest`（默认动作，只读）、`--apply`（备份 + 写注册表 + 回读）、`--trigger`（启动 `<HOST_EXE>` 并做父子进程模块快照）、`--restore`（删自建值 + 导入备份 + 复验）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、动作/模式冲突、`log_level` 非枚举、路径/名称格式违规、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；JSON 已知字段非字符串、非 x64 构建、DLL 缺失或非 x64 PE DLL、安全启动/签名策略不满足、回读或恢复复验不一致、触发后父子进程均未命中目标 DLL 退出 3（`E_VERIFY`）；`reg.exe` 执行失败或 15 秒超时、文件/进程非权限类失败与未预期异常退出 2（`E_INTERNAL`/`E_TIMEOUT`）；非管理员执行写操作、注册表或文件访问被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "dll_path": "./cskfinit.dll",
  "self_dll": "C:\\lab\\app\\cskfinit.dll",
  "value_name": "CSKFAppCert",
  "backup_reg": "./backup/appinit-appcert.reg",
  "host_exe": "./cskfhost.exe"
}
```
条件：仅在隔离靶场临时目录使用；`dll_path` 与 `host_exe` 须指向本卡构建产物，`self_dll` 须是已部署测试 DLL 的无空格绝对路径；默认配置不存在跳过 JSON 层并记 `config.default_missing` WARN；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只产生对配置文件的读访问（可能留下文件审计记录），不改注册表、不启动子进程；`config.loaded` 只记合并后的路径/名称与日志级别，不打印配置原文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `appinitcert`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（备份字节数）。事件名：`config.load`、`config.default_missing`、`config.unknown_field`、`config.loaded`、`admin.check`、`os.version`、`secureboot.read`、`signature.check`、`selftest.begin`、`selftest.ok`、`backup.begin`、`backup.ok`、`backup.key_absent`、`backup.overwrite`、`reg.write.ok`、`reg.verify.ok`、`appinit.ok`、`appcert.ok`、`apply.ok`、`trigger.begin`、`module.parent`、`module.child`、`module.absent`、`trigger.ok`、`restore.begin`、`reg.delete.ok`、`backup.import.ok`、`backup.import.missing`、`restore.verify.ok`、`fatal`。这些是**操作工具自产日志**，不是系统遥测，也不等同于 Sysmon 或事件日志。

一条虚构的成功流程日志示例（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"appinitcert","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=both action=apply log_level=INFO"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"appinitcert","event":"secureboot.read","session_id":"","task_id":"","rc":0,"msg":"UEFISecureBootEnabled=0 os=6.1.7601"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"appinitcert","event":"signature.check","session_id":"","task_id":"","rc":0,"msg":"self DLL signature trusted"}
{"ts":"2026-12-23T08:00:00.160Z","level":"INFO","component":"appinitcert","event":"backup.ok","session_id":"","task_id":"","rc":0,"msg":"AppInit key exported","bytes":1024}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"appinitcert","event":"reg.verify.ok","session_id":"","task_id":"","rc":0,"msg":"AppInit values verified"}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"appinitcert","event":"appcert.ok","session_id":"","task_id":"","rc":0,"msg":"AppCertDlls value verified"}
{"ts":"2026-12-23T08:00:00.220Z","level":"INFO","component":"appinitcert","event":"apply.ok","session_id":"","task_id":"","rc":0,"msg":"apply completed; run --trigger then --restore"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、模式、状态与结果，不含配置原文、DLL 字节、凭据或令牌；真实检测以 Sysmon 7/11/12/13、Security 4657/4688 与注册表基线为准。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读检查完成；`--apply` 备份、写值与回读完成；`--trigger` 父子进程模块快照至少命中目标 DLL；`--restore` 删值、导入备份与默认状态复验完成 |
| 1 | `E_ARG` | 未知参数或缺值；动作/模式冲突；`log_level` 非枚举；路径/名称格式违规（含 `<SELF_DLL>` 非绝对路径、字符串含双引号或控制字符）；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置/文件非常见 I/O 失败；`reg.exe` 找不到、启动失败、返回非 0 或 15 秒超时（`E_TIMEOUT`）；备份目录/文件写入失败；`CreateProcessW` 或等待宿主非权限类失败、模块快照失败；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容、已知字段非字符串（`E_JSON`）；非 x64 构建、`<DLL_PATH>`/`<SELF_DLL>` 缺失或非 x64 PE DLL、安全启动 enabled 或签名策略不满足、`<VALUE_NAME>` 已存在且值不同、回读或恢复复验不一致、`--trigger` 后父子模块均未命中（`E_VERIFY`） |
| 4 | `E_PERM` | 非提升管理员令牌执行 `--apply`/`--restore`；注册表/文件/进程访问被拒；`WinVerifyTrust` 之外的签名读取被拒按 `E_VERIFY` 记状态，不冒充权限错误 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /Fe:cskfinit-tool.exe AppInit与AppCert测试.cpp advapi32.lib kernel32.lib wintrust.lib && cl /nologo /LD /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /DCSKF_LAB_DLL /Fe:cskfinit.dll AppInit与AppCert测试.cpp advapi32.lib kernel32.lib && cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /DCSKF_LAB_HOST /Fe:cskfhost.exe AppInit与AppCert测试.cpp advapi32.lib kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；生成工具、自检 DLL 与宿主三个产物，`.obj`/`.lib`/`.exp` 与二进制均不提交；把 `cskfinit.dll` 复制到 `<SELF_DLL>` 并对测试机导入自签测试证书后，才在隔离机执行写入；`/DCSKF_*_DEFAULT` 可覆盖编译期默认值）。

校验：`cskfinit-tool.exe --selftest --dll-path .\cskfinit.dll --self-dll C:\lab\app\cskfinit.dll --value-name CSKFAppCert --host-exe .\cskfhost.exe --backup-reg .\backup\appinit-appcert.reg`（只读检查，期望 `stdout` 输出 `selftest ok: admin=1 secureboot=0 os=... sig=... dll_src=1 self_dll=1 host=1 writes=0` 且退出 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未编译、未运行，上述为预期结果而非实测输出）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；同一文件 `AppInit与AppCert测试.cpp` 的各段按源码顺序拼合（去掉各块首行 `// AppInit与AppCert测试.cpp 第 n/12 段` 标注注释）即得可由 `构建：`/`校验：` 处理的单文件程序。第 1–10 段为管理员工具（`#if !defined(CSKF_LAB_DLL) && !defined(CSKF_LAB_HOST)` 分支），第 11 段为最小自检 DLL（`#elif defined(CSKF_LAB_DLL)`），第 12 段为自备 user32 宿主（`#else`）；注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 文件头、编译期默认值与配置结构

本段给出 `AppInit与AppCert测试.cpp` 的用途注释、Win32 头文件、两处注册表路径与值名常量、D02 编译期默认宏、`Options`/`Config` 结构与 `CardError` 受控错误类型。所有默认值仅用于回环/隔离靶场，不写真实地址与凭据；工具分支的预处理开关在段末打开，后续第 2–10 段均属于工具代码。

```cpp
// AppInit与AppCert测试.cpp 第 1/12 段：文件头、编译期默认值与配置结构
// AppInit_DLLs 与 AppCertDlls 测试卡 —— R-C2X-241 源文件头；仅在自备隔离测试机使用。
// 用途：同一源文件构建管理员工具（备份 → 写注册表 → 触发与模块快照 → 恢复）、
//       最小自检 DLL（<SELF_DLL>）与自备 user32 宿主（<HOST_EXE>）。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--dll-path、--self-dll、--value-name、
//       --backup-reg、--host-exe、--mode、--selftest/--apply/--trigger/--restore。
// 依赖：Windows SDK 10.0.22621、advapi32.lib、kernel32.lib、wintrust.lib、MSVC 19.3x x64。
// 输出：stderr 上 JSON Lines（D02 第 4 节），stdout 上 selftest/help 摘要；退出码 0–4。
// 边界：仅 Windows 7 SP1 或关闭安全启动的隔离机；不绕过签名策略、不写 System32。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：TokenElevation、RtlGetVersion 相关结构可用
#endif
#include <windows.h>
#include <wintrust.h>        // WinVerifyTrust / WINTRUST_FILE_INFO：只读记录 DLL 签名状态
#include <tlhelp32.h>        // CreateToolhelp32Snapshot / Module32FirstW：核对模块加载
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <vector>
// 工具分支链接 wintrust.lib；DLL 与宿主分支不需要 Authenticode 校验，不引入该库。
#if !defined(CSKF_LAB_DLL) && !defined(CSKF_LAB_HOST)
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "kernel32.lib")
#pragma comment(lib, "wintrust.lib")
#endif
namespace {
// 注册表固定路径：AppInit 在软件键，AppCertDlls 在 Session Manager 下，默认无此子键。
constexpr const wchar_t* kAppInitKey = L"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Windows";
constexpr const wchar_t* kAppCertKey = L"SYSTEM\\CurrentControlSet\\Control\\Session Manager\\AppCertDlls";
constexpr const wchar_t* kSecureBootKey = L"SYSTEM\\CurrentControlSet\\Control\\SecureBoot\\State";
// AppInit 三个受控值名；LoadAppInit_DLLs=0 与 AppInit_DLLs="" 是默认安全状态。
constexpr const wchar_t* kValAppInit = L"AppInit_DLLs";
constexpr const wchar_t* kValLoad = L"LoadAppInit_DLLs";
constexpr const wchar_t* kValRequireSigned = L"RequireSignedAppInit_DLLs";
constexpr const wchar_t* kValSecureBoot = L"UEFISecureBootEnabled";
// D02 第 2 节四层注入的编译期默认宏；值仅用于隔离靶场，不得写入真实主机地址。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "./cskfinit.dll"
#endif
#ifndef CSKF_SELF_DLL_DEFAULT
#define CSKF_SELF_DLL_DEFAULT "C:\\lab\\app\\cskfinit.dll"
#endif
#ifndef CSKF_VALUE_NAME_DEFAULT
#define CSKF_VALUE_NAME_DEFAULT "CSKFAppCert"
#endif
#ifndef CSKF_BACKUP_REG_DEFAULT
#define CSKF_BACKUP_REG_DEFAULT "./backup/appinit-appcert.reg"
#endif
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./cskfhost.exe"
#endif
constexpr DWORD kMaxCfgBytes = 1048576;      // D02 规定配置文件上限 1 MiB
constexpr DWORD kMaxPathChars = 260;         // D02 路径长度上限
constexpr DWORD kRegTimeoutMs = 15000;       // reg.exe 单次执行等待上限
// Mode / Action：--mode 选择作用扩展点，--selftest/--apply/--trigger/--restore 选择动作。
enum class Mode { Auto, AppInit, AppCert, Both };
enum class Action { Selftest, Apply, Trigger, Restore };
// Options：命令行原始输入与显式配置标记；未提供的字段在合并阶段回退环境/JSON/宏。
struct Options {
    std::wstring configPath;                 // 由 --config 或 CSKF_CONFIG 指定
    std::string logLevel, dllPath, selfDll, valueName, backupReg, hostExe;
    Mode mode = Mode::Both;
    Action action = Action::Selftest;
    bool explicitConfig = false, help = false;
};
// Config：四层合并后且通过格式校验的最终运行配置；工具只读取此结构。
struct Config {
    int logLevel = 1;                        // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
    std::wstring dllPath, selfDll, valueName, backupReg, hostExe;
};
// CardError：携带 D02 退出码（0–4）、错误短码与单行原因，由 main 统一写 fatal 日志。
class CardError : public std::exception {
public:
    CardError(int code, const char* shortCode, const std::string& detail)
        : code_(code), shortCode_(shortCode), detail_(detail) {}
    int code() const { return code_; }
    const char* shortCode() const { return shortCode_; }
    const char* what() const noexcept override { return detail_.c_str(); }
private:
    int code_;
    const char* shortCode_;
    std::string detail_;
};
// 工具分支从此处开始，直到第 10 段 main 结束后由 #endif 关闭。
#if !defined(CSKF_LAB_DLL) && !defined(CSKF_LAB_HOST)
```
条件：见卡头前提；本段只给类型与常量，不触发任何系统写入；非 x64 构建在配置校验阶段退出 3。
检测/噪声：无独立行为，随主流程（配置加载与动作执行）触发。

### 2. 受控错误、JSON Lines 日志与严格 JSON 解析

本段实现 D02 第 4 节的 `stderr` JSON Lines 输出（`component` 固定 `appinitcert`，时间戳为 UTC 毫秒带 `Z`）与不依赖第三方库的严格扁平 JSON 对象解析。解析器拒绝 BOM、重复键、嵌套对象/数组、注释与尾随内容，仅接受字符串或标量值，避免把不可信配置文件直接拼进 `reg.exe` 命令行。

```cpp
// AppInit与AppCert测试.cpp 第 2/12 段：JSON Lines 日志与严格 JSON 解析
// levelToInt：把 D02 日志级别枚举映射为数值阈值；非法值返回 -1 由调用方退出 1（E_ARG）。
int levelToInt(const std::string& s) {
    // 仅接受四个枚举字面量，大小写敏感，与 D02 第 4.1 节一致。
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// jsonEscape：把单行文本转义为 JSON 字符串内容，去掉换行与不可打印字符。
std::string jsonEscape(const std::string& s) {
    // 预留输出缓冲，逐字节处理 ASCII 控制字符与引号、反斜杠。
    std::string out;
    out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        // 常见转义按 RFC 8259 写出，其余控制字符用 \u00XX。
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n' || c == '\r' || c == '\t') out += ' ';
        else if (c < 0x20) { char buf[8]; std::snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf; }
        else out += static_cast<char>(c);
    }
    return out;
}
// utcNowMs：取当前 UTC 时间的 RFC 3339 毫秒字符串（以 Z 结尾）。
std::string utcNowMs() {
    // FILETIME 以 1601-01-01 为纪元，单位 100 ns；换算为 Unix 毫秒需减 11644473600000。
    FILETIME ft{}; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    unsigned long long ms = (u.QuadPart / 10000ULL) - 11644473600000ULL;
    // 由总毫秒拆出日、时、分、秒、毫秒，避免本地时区与平台时间函数差异。
    unsigned long long day = ms / 86400000ULL, rem = ms % 86400000ULL;
    unsigned hour = static_cast<unsigned>(rem / 3600000ULL); rem %= 3600000ULL;
    unsigned min = static_cast<unsigned>(rem / 60000ULL); rem %= 60000ULL;
    unsigned sec = static_cast<unsigned>(rem / 1000ULL), msec = static_cast<unsigned>(rem % 1000ULL);
    // 1970-01-01 为周四，推算年月日并在闰年分支补正。
    unsigned y = 1970;
    while (true) {
        unsigned days = ((y % 4 == 0 && y % 100 != 0) || y % 400 == 0) ? 366 : 365;
        if (day < days) break;
        day -= days; ++y;
    }
    static const unsigned mdays[12] = {31,28,31,30,31,30,31,31,30,31,30,31};
    unsigned mo = 1;
    for (unsigned i = 0; i < 12; ++i) {
        unsigned d = mdays[i] + ((i == 1 && ((y % 4 == 0 && y % 100 != 0) || y % 400 == 0)) ? 1 : 0);
        if (day < d) break;
        day -= d; ++mo;
    }
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  y, mo, static_cast<unsigned>(day) + 1, hour, min, sec, msec);
    return buf;
}
// 日志级别阈值由 loadConfig 在四层合并后设置；初值 INFO，不随配置文件直接改动。
int g_logLevel = 1;
// emitLog：按 D02 第 4.1 节写一条 JSON Lines 到 stderr；低于阈值直接返回。
void emitLog(int threshold, const char* level, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    // 固定字段级别过滤；session_id/task_id 在本卡无会话上下文，恒为空串。
    if (threshold < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNowMs() + "\",\"level\":\"" + level +
                       "\",\"component\":\"appinitcert\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段仅在有值时追加，不写 null 占位，符合 D02 第 4.1 节。
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}";
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}
// utf8NoBom：拒绝 UTF-8 BOM 与非法高字节序列的最小检查（JSON 文本层）。
bool validUtf8Text(const std::string& s) {
    // 首三字节为 EF BB BF 即 BOM，按 D02 第 3.2 节拒绝。
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) return false;
    // 逐字节检查连续序列长度与续字节范围，覆盖常见非 UTF-8 输入。
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : ((c & 0xF0) == 0xE0 ? 3 : ((c & 0xF8) == 0xF0 ? 4 : 0));
        if (n == 0 || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        i += n;
    }
    return true;
}
// jsonUnescape：处理 JSON 字符串内的常见转义与 \uXXXX（BMP 转 UTF-8）。
std::string jsonUnescape(const std::string& raw, bool& ok) {
    // 逐字符扫描，遇反斜杠按转义表转换；非法转义置 ok=false。
    std::string out; ok = true;
    for (size_t i = 0; i < raw.size(); ++i) {
        if (raw[i] != '\\') { out += raw[i]; continue; }
        if (++i >= raw.size()) { ok = false; return out; }
        // 单字符转义表；\u 需再读 4 位十六进制。
        switch (raw[i]) {
        case '"': out += '"'; break; case '\\': out += '\\'; break;
        case '/': out += '/'; break; case 'b': out += '\b'; break;
        case 'f': out += '\f'; break; case 'n': out += '\n'; break;
        case 'r': out += '\r'; break; case 't': out += '\t'; break;
        case 'u': {
            if (i + 4 >= raw.size()) { ok = false; return out; }
            // 解析 4 位十六进制码点并编码为 1–3 字节 UTF-8。
            unsigned cp = 0;
            for (size_t k = 0; k < 4; ++k) {
                char h = raw[++i]; cp <<= 4;
                if (h >= '0' && h <= '9') cp |= static_cast<unsigned>(h - '0');
                else if (h >= 'a' && h <= 'f') cp |= static_cast<unsigned>(h - 'a' + 10);
                else if (h >= 'A' && h <= 'F') cp |= static_cast<unsigned>(h - 'A' + 10);
                else { ok = false; return out; }
            }
            if (cp <= 0x7F) out += static_cast<char>(cp);
            else if (cp <= 0x7FF) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
            else { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
            break;
        }
        default: ok = false; return out;
        }
    }
    return out;
}
// parseJsonObject：解析扁平 JSON 对象到 key→原始标量表；返回 false 表示 E_JSON。
bool parseJsonObject(const std::string& text, std::map<std::string, std::string>& out, std::string& err) {
    // 先做体积、UTF-8 与 BOM 检查，避免后续解析超大或非文本输入。
    if (text.empty() || text.size() > kMaxCfgBytes || !validUtf8Text(text)) { err = "E_JSON: invalid encoding or size"; return false; }
    size_t i = 0;
    auto skipWs = [&]() { while (i < text.size() && (text[i] == ' ' || text[i] == '\t' || text[i] == '\r' || text[i] == '\n')) ++i; };
    skipWs();
    if (i >= text.size() || text[i++] != '{') { err = "E_JSON: top level is not object"; return false; }
    skipWs();
    if (i < text.size() && text[i] == '}') { ++i; skipWs(); if (i != text.size()) err = "E_JSON: trailing content"; return i == text.size(); }
    // 逐个解析 "key": value；键必须为字符串，值仅允许字符串或简单标量。
    while (true) {
        skipWs();
        if (i >= text.size() || text[i++] != '"') { err = "E_JSON: expected string key"; return false; }
        size_t ks = i;
        while (i < text.size() && text[i] != '"') { if (text[i] == '\\') ++i; ++i; }
        if (i >= text.size()) { err = "E_JSON: unterminated key"; return false; }
        bool ku = false; std::string key = jsonUnescape(text.substr(ks, i - ks), ku); ++i;
        if (!ku || !out.emplace(key, "").second) { err = "E_JSON: bad key or duplicate key"; return false; }
        skipWs();
        if (i >= text.size() || text[i++] != ':') { err = "E_JSON: expected colon"; return false; }
        skipWs();
        if (i >= text.size()) { err = "E_JSON: missing value"; return false; }
        // 字符串值取引号内原文并反转义；标量值扫描到逗号或右花括号，拒绝嵌套结构。
        if (text[i] == '"') {
            ++i; size_t vs = i;
            while (i < text.size() && text[i] != '"') { if (text[i] == '\\') ++i; ++i; }
            if (i >= text.size()) { err = "E_JSON: unterminated string value"; return false; }
            bool vu = false; std::string val = jsonUnescape(text.substr(vs, i - vs), vu); ++i;
            if (!vu) { err = "E_JSON: bad escape in value"; return false; }
            out[key] = val;
        } else {
            size_t vs = i;
            while (i < text.size() && text[i] != ',' && text[i] != '}' && text[i] != ' ' && text[i] != '\t' && text[i] != '\n' && text[i] != '\r') ++i;
            std::string scalar = text.substr(vs, i - vs);
            if (scalar.empty() || scalar.find_first_of("{[") != std::string::npos) { err = "E_JSON: nested or empty value"; return false; }
            out[key] = scalar;
        }
        skipWs();
        if (i >= text.size()) { err = "E_JSON: unterminated object"; return false; }
        // 逗号后必须再有一个键，右花括号后不允许尾随内容。
        if (text[i] == ',') { ++i; continue; }
        if (text[i] == '}') { ++i; skipWs(); if (i != text.size()) { err = "E_JSON: trailing content"; return false; } return true; }
        err = "E_JSON: expected comma or brace"; return false;
    }
}
}  // namespace
```
条件：见卡头前提；`emitLog` 只写 `stderr`，不创建文件；JSON 解析只处理 ≤1 MiB 的 UTF-8 扁平对象。
检测/噪声：无独立注册表或进程行为；`emitLog` 事件随各段动作触发，日志不含配置原文与凭据。

### 3. 参数解析与四层配置合并校验

本段实现 `parseArgs` 与 `loadConfig`：按 D02 优先级「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并四个卡内路径/名称参数与 `<LOG_LEVEL>`，并对绝对路径、扩展名、字符集、双引号与控制字符逐项校验，确保后续 `reg.exe` 命令行拼接不受注入影响。

```cpp
// AppInit与AppCert测试.cpp 第 3/12 段：参数解析与四层配置合并校验
// ushortToWide：把 UTF-8 窄字符串转为宽字符串，供 Win32 API 与注册表使用。
std::wstring utf8ToWide(const std::string& s) {
    // MultiByteToWideChar 的 CP_UTF8 标志处理中文路径与占位符替换后的实际路径。
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "config string is not valid UTF-8");
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n) - 1);
    return w;
}
// parseArgs：解析命令行到 Options；未知参数、缺值与动作/模式冲突退出 1（E_ARG）。
Options parseArgs(int argc, char** argv) {
    // 逐项扫描 argv；需取值的参数用 nextValue 统一判缺值，避免越界。
    Options o;
    auto nextValue = [&](int& i, const char* name) -> std::string {
        // 缺值或下一个参数以 -- 开头时按参数错误拒绝。
        if (i + 1 >= argc || (argv[i + 1][0] == '-' && argv[i + 1][1] == '-'))
            throw CardError(1, "E_ARG", std::string("missing value for ") + name);
        return argv[++i];
    };
    int actionCount = 0;  // 统计动作标志个数，大于 1 时按参数冲突拒绝。
    for (int i = 1; i < argc; ++i) {
        // 按参数名分派；--apply/--restore/--trigger/--selftest 互斥。
        std::string a = argv[i];
        if (a == "--help") o.help = true;
        else if (a == "--config") { o.configPath = utf8ToWide(nextValue(i, a.c_str())); o.explicitConfig = true; }
        else if (a == "--log-level") o.logLevel = nextValue(i, a.c_str());
        else if (a == "--dll-path") o.dllPath = nextValue(i, a.c_str());
        else if (a == "--self-dll") o.selfDll = nextValue(i, a.c_str());
        else if (a == "--value-name") o.valueName = nextValue(i, a.c_str());
        else if (a == "--backup-reg") o.backupReg = nextValue(i, a.c_str());
        else if (a == "--host-exe") o.hostExe = nextValue(i, a.c_str());
        else if (a == "--mode") {
            // 模式仅接受 appinit / appcert / both，避免误写无关注册表项。
            std::string m = nextValue(i, a.c_str());
            if (m == "appinit") o.mode = Mode::AppInit;
            else if (m == "appcert") o.mode = Mode::AppCert;
            else if (m == "both") o.mode = Mode::Both;
            else throw CardError(1, "E_ARG", "E_ARG: invalid --mode");
        }
        else if (a == "--apply") { o.action = Action::Apply; ++actionCount; }
        else if (a == "--trigger") { o.action = Action::Trigger; ++actionCount; }
        else if (a == "--restore") { o.action = Action::Restore; ++actionCount; }
        else if (a == "--selftest") { o.action = Action::Selftest; ++actionCount; }
        else throw CardError(1, "E_ARG", "E_ARG: unknown option " + a.substr(0, 64));
    }
    // 重复给动作参数属于输入歧义，直接拒绝而非静默取最后一个。
    if (actionCount > 1) throw CardError(1, "E_ARG", "E_ARG: conflicting action flags");
    return o;
}
// pickField：按四层优先级取单个字段，空串视为未设置。
std::string pickField(const char* cli, const char* envName,
                      const std::map<std::string, std::string>& json,
                      const char* jsonKey, const char* macroDefault) {
    // 命令行非空时最高优先级；随后环境变量、JSON 字段、编译期默认宏。
    if (cli && *cli) return cli;
    const char* env = std::getenv(envName);
    if (env && *env) return env;
    auto it = json.find(jsonKey);
    if (it != json.end() && !it->second.empty()) return it->second;
    return macroDefault;
}
// safeString：校验字段长度与危险字符；reg.exe 命令行由这些字段拼接，必须拒绝引号与控制字符。
void safeString(const std::string& val, const char* name, bool allowQuotes = false) {
    // 长度上限 D02 为 260；value_name 允许更短，但统一按 260 作上界再按字段细查。
    if (val.empty() || val.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", std::string("E_ARG: empty or too long ") + name);
    for (unsigned char c : val) {
        // 控制字符与双引号会破坏 reg.exe 参数边界，无条件拒绝。
        if (c < 0x20 || c == 0x7F || (!allowQuotes && c == '"'))
            throw CardError(1, "E_ARG", std::string("E_ARG: illegal char in ") + name);
    }
}
// loadConfig：读取 JSON 并合并四层配置，写 config.load/loaded 事件；失败按 D02 退出 1/3/4。
Config loadConfig(const Options& o) {
    // 解析配置入口路径：--config > CSKF_CONFIG > 编译默认 ./cskf.json。
    std::wstring cfgPath = o.configPath;
    if (!o.explicitConfig) {
        const char* envCfg = std::getenv("CSKF_CONFIG");
        if (envCfg && *envCfg) cfgPath = utf8ToWide(envCfg);
        else cfgPath = L"./cskf.json";
    }
    emitLog(2, "DEBUG", "config.load", 0, "resolving configuration layers");
    std::map<std::string, std::string> json;
    HANDLE h = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h != INVALID_HANDLE_VALUE) {
        // 读取文件全部字节再做 UTF-8/BOM/语法校验，超 1 MiB 直接按 E_JSON 拒绝。
        LARGE_INTEGER sz{}; GetFileSizeEx(h, &sz);
        if (sz.QuadPart > static_cast<LONGLONG>(kMaxCfgBytes)) { CloseHandle(h); throw CardError(3, "E_JSON", "E_JSON: config exceeds 1 MiB"); }
        std::string text(static_cast<size_t>(sz.QuadPart), '\0');
        DWORD got = 0;
        if (sz.QuadPart > 0 && !ReadFile(h, &text[0], static_cast<DWORD>(text.size()), &got, nullptr)) {
            CloseHandle(h); throw CardError(4, "E_PERM", "E_PERM: config read failed");
        }
        CloseHandle(h); text.resize(got);
        std::string err;
        if (!parseJsonObject(text, json, err)) throw CardError(3, "E_JSON", err);
        // 未知字段仅记 WARN 字段名，不打印字段值，符合 D02 第 3.1 节。
        static const char* known[] = {"log_level","dll_path","self_dll","value_name","backup_reg","host_exe"};
        for (const auto& kv : json) {
            bool hit = false;
            for (const char* k : known) if (kv.first == k) { hit = true; break; }
            if (!hit) emitLog(2, "WARN", "config.unknown_field", 0, "unknown JSON field: " + kv.first.substr(0, 64));
        }
    } else {
        // 显式指定但打不开按 E_ARG/E_PERM；默认路径不存在时跳过文件层继续合并。
        DWORD gle = GetLastError();
        if (o.explicitConfig || (cfgPath != L"./cskf.json"))
            throw CardError(gle == ERROR_ACCESS_DENIED ? 4 : 1, gle == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG", "explicit config missing or unreadable");
        emitLog(2, "WARN", "config.default_missing", 0, "default cskf.json absent; skipping JSON layer");
    }
    // 逐字段按 CLI > 环境 > JSON > 宏 合并；JSON 已知字段必须是字符串（标量带引号）。
    auto jsonString = [&](const char* key, const std::string& raw) {
        // 解析器对标量保存原始字面量；要求以双引号包围且长度合理。
        if (raw.size() < 2 || raw.front() != '"' || raw.back() != '"')
            throw CardError(3, "E_VERIFY", std::string("E_VERIFY: field must be string: ") + key);
        return raw.substr(1, raw.size() - 2);
    };
    std::string lvl = pickField(o.logLevel.empty() ? "" : o.logLevel.c_str(), "CSKF_LOG_LEVEL", json, "log_level", CSKF_LOG_LEVEL_DEFAULT);
    std::string dlp = pickField(o.dllPath.empty() ? "" : o.dllPath.c_str(), "CSKF_DLL_PATH", json, "dll_path", CSKF_DLL_PATH_DEFAULT);
    std::string sdl = pickField(o.selfDll.empty() ? "" : o.selfDll.c_str(), "CSKF_SELF_DLL", json, "self_dll", CSKF_SELF_DLL_DEFAULT);
    std::string vnm = pickField(o.valueName.empty() ? "" : o.valueName.c_str(), "CSKF_VALUE_NAME", json, "value_name", CSKF_VALUE_NAME_DEFAULT);
    std::string bkp = pickField(o.backupReg.empty() ? "" : o.backupReg.c_str(), "CSKF_BACKUP_REG", json, "backup_reg", CSKF_BACKUP_REG_DEFAULT);
    std::string hex = pickField(o.hostExe.empty() ? "" : o.hostExe.c_str(), "CSKF_HOST_EXE", json, "host_exe", CSKF_HOST_EXE_DEFAULT);
    // 对 JSON 层显式提供的字段做类型复核（合并后值可能来自更高优先级层）。
    for (const char* k : {"log_level","dll_path","self_dll","value_name","backup_reg","host_exe"}) {
        auto it = json.find(k);
        if (it != json.end()) jsonString(k, it->second);
    }
    g_logLevel = levelToInt(lvl);
    if (g_logLevel < 0) throw CardError(1, "E_ARG", "E_ARG: invalid log_level");
    Config c;
    c.logLevel = g_logLevel;
    c.dllPath = utf8ToWide(dlp); c.selfDll = utf8ToWide(sdl);
    c.valueName = utf8ToWide(vnm); c.backupReg = utf8ToWide(bkp); c.hostExe = utf8ToWide(hex);
    // 通用字符校验 + 各字段格式约束，全部在写注册表之前完成。
    safeString(dlp, "dll_path"); safeString(sdl, "self_dll");
    safeString(vnm, "value_name"); safeString(bkp, "backup_reg"); safeString(hex, "host_exe");
    if (c.selfDll.size() < 4 || c.selfDll[1] != L':' || c.selfDll[2] != L'\\' || c.selfDll.find(L' ') != std::wstring::npos)
        throw CardError(1, "E_ARG", "E_ARG: self_dll must be absolute without spaces");
    if (vnm.size() > 64 || c.valueName.find_first_not_of(L"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") != std::wstring::npos)
        throw CardError(1, "E_ARG", "E_ARG: invalid value_name");
    if (bkp.size() < 5 || _wcsicmp(c.backupReg.c_str() + bkp.size() - 4, L".reg") != 0)
        throw CardError(1, "E_ARG", "E_ARG: backup_reg must end with .reg");
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + lvl + " self_dll_is_abs=1 value_name=" + vnm.substr(0, 64));
    return c;
}
```
条件：见卡头前提；`--help` 应在调用 `loadConfig` 前处理；显式配置文件路径不存在退出 1，拒绝读取退出 4。
检测/噪声：仅读取配置文件与环境变量；`config.unknown_field` 只记字段名，`config.loaded` 不打印路径原文与配置内容，不产生注册表或进程事件。

### 4. 管理员令牌、系统版本、安全启动、PE 位数与签名状态检查

本段汇聚写入前的只读环境判定：`requireAdmin` 用 `TokenElevation` 检查提升后的管理员令牌；`getOsVersion` 从 `ntdll!RtlGetVersion` 取真实版本以区分 Windows 7 与 Windows 8+；`readSecureBoot` 读取 `UEFISecureBootEnabled`；`checkPeX64Dll` 用 PE 头确认目标 DLL 为 x64；`checkSignature` 通过 `WinVerifyTrust` 只读记录自签/受信状态，为失败分支提供依据而不修改签名或系统策略。

```cpp
// AppInit与AppCert测试.cpp 第 4/12 段：权限、版本、安全启动、PE 与签名状态检查
// requireAdmin：检查当前令牌是否为提升后的管理员；写 HKLM 之前必须调用。
// 返回值：true 可写；false 记 admin.check 并抛 CardError(4,"E_PERM")（selftest 可只记 WARN）。
bool isElevatedAdmin() {
    // OpenProcessToken 取当前进程令牌，GetTokenInformation 查 TokenElevation。
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return false;
    TOKEN_ELEVATION elev{}; DWORD got = 0;
    // TokenElevation 在 Windows Vista+ 可用；查询失败按非管理员处理。
    BOOL ok = GetTokenInformation(tok, TokenElevation, &elev, sizeof(elev), &got);
    CloseHandle(tok);
    return ok && elev.TokenIsElevated != 0;
}
void requireAdmin(bool mandatory) {
    // 提升令牌是写 HKLM 的前提；只读自检允许非管理员，但需提示写入会被拒。
    bool admin = isElevatedAdmin();
    emitLog(admin ? 1 : 2, admin ? "INFO" : "WARN", "admin.check", admin ? 0 : 4,
            admin ? "elevated admin token" : "not elevated admin; HKLM writes will fail");
    if (mandatory && !admin) throw CardError(4, "E_PERM", "E_PERM: elevated administrator required");
}
// getOsVersion：通过 ntdll!RtlGetVersion 读真实主/次版本与构建号，避免 GetVersionExW 的版本谎言。
// 输出写入 major/minor/build；失败时返回 false，由调用方按“版本未知”保守处理。
bool getOsVersion(DWORD& major, DWORD& minor, DWORD& build) {
    // RtlGetVersion 的形参结构与 OSVERSIONINFOEXW 前部布局一致。
    using PFN = LONG (NTAPI*)(PRTL_OSVERSIONINFOW);
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) return false;
    PFN fn = reinterpret_cast<PFN>(GetProcAddress(ntdll, "RtlGetVersion"));
    if (!fn) return false;
    // 先置 dwOSVersionInfoSize 再调用，否则函数直接返回无效参数。
    RTL_OSVERSIONINFOW vi{}; vi.dwOSVersionInfoSize = sizeof(vi);
    if (fn(&vi) != 0) return false;
    major = vi.dwMajorVersion; minor = vi.dwMinorVersion; build = vi.dwBuildNumber;
    return true;
}
// readSecureBoot：读取 UEFISecureBootEnabled（1=开启，0/键不存在=未开启或旧系统）。
// Windows 7 无此键，返回 0；读取异常按 0 处理并在日志中注明键不存在。
int readSecureBoot() {
    // 键位于 SYSTEM\CurrentControlSet\Control\SecureBoot\State，仅查询不写。
    HKEY hk = nullptr;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kSecureBootKey, 0, KEY_READ | KEY_WOW64_64KEY, &hk) != ERROR_SUCCESS)
        return 0;
    // 值不存在时保留默认 0；类型不符也不视为安全启动已开启。
    DWORD val = 0, type = 0, sz = sizeof(val);
    LONG rc = RegQueryValueExW(hk, kValSecureBoot, nullptr, &type, reinterpret_cast<LPBYTE>(&val), &sz);
    RegCloseKey(hk);
    return (rc == ERROR_SUCCESS && type == REG_DWORD) ? static_cast<int>(val) : 0;
}
// checkPeX64Dll：读取 PE 头确认文件是 x64 DLL；返回 1=合格、0=文件缺失/格式不符。
// 用于 <DLL_PATH> 与 <SELF_DLL>，避免 32 位或文本文件被写入注册表后被目标进程反复加载失败。
int checkPeX64Dll(const std::wstring& path) {
    // 以只读共享打开，文件不存在或目录直接返回 0，不改文件时间戳之外的状态。
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return 0;
    // DOS 头提供 e_magic 与 e_lfanew，后者指出 PE 签名的文件偏移。
    IMAGE_DOS_HEADER dos{};
    DWORD got = 0;
    if (!ReadFile(h, &dos, sizeof(dos), &got, nullptr) || got != sizeof(dos) || dos.e_magic != IMAGE_DOS_SIGNATURE) {
        CloseHandle(h); return 0;
    }
    // 跳转到 PE 头并读取完整 IMAGE_NT_HEADERS64（含 FileHeader 与 OptionalHeader）。
    if (SetFilePointer(h, dos.e_lfanew, nullptr, FILE_BEGIN) == INVALID_SET_FILE_POINTER) {
        CloseHandle(h); return 0;
    }
    IMAGE_NT_HEADERS64 nt{};
    if (!ReadFile(h, &nt, sizeof(nt), &got, nullptr) || got != sizeof(nt)) {
        CloseHandle(h); return 0;
    }
    CloseHandle(h);
    // 三条件同时成立才可用于 x64 进程加载：PE 签名、AMD64 机器类型、DLL 标志与 PE32+ 可选头。
    return (nt.Signature == IMAGE_NT_SIGNATURE &&
            nt.FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64 &&
            (nt.FileHeader.Characteristics & IMAGE_FILE_DLL) != 0 &&
            nt.OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC) ? 1 : 0;
}
// checkSignature：WinVerifyTrust 只读返回 "trusted" / "unsigned" / "untrusted"。
// 自签测试证书需先部署到测试机受信任根；本函数只报告状态，不安装证书或绕过高完整性强制。
std::string checkSignature(const std::wstring& path) {
    // WTD_UI_NONE 禁止弹窗；WTD_REVOKE_NONE + WTD_CACHE_ONLY_URL_RETRIEVAL 避免离线靶场联网等待。
    WINTRUST_FILE_INFO fi{};
    fi.cbStruct = sizeof(fi);
    fi.pcwszFilePath = path.c_str();
    WINTRUST_DATA wd{};
    wd.cbStruct = sizeof(wd);
    wd.dwUIChoice = WTD_UI_NONE;
    wd.fdwRevocationChecks = WTD_REVOKE_NONE;
    wd.dwUnionChoice = WTD_CHOICE_FILE;
    wd.pFile = &fi;
    wd.dwStateAction = WTD_STATEACTION_VERIFY;
    wd.dwProvFlags = WTD_CACHE_ONLY_URL_RETRIEVAL;
    GUID policy = WINTRUST_ACTION_GENERIC_VERIFY_V2;
    // 返回 0 表示链到受信根；0x800B0100 表示未签名；其余按不受信处理。
    LONG hr = WinVerifyTrust(nullptr, &policy, &wd);
    // 关闭 WinVerifyTrust 状态句柄，避免句柄泄漏。
    wd.dwStateAction = WTD_STATEACTION_CLOSE;
    WinVerifyTrust(nullptr, &policy, &wd);
    if (hr == 0) return "trusted";
    if (static_cast<unsigned long>(hr) == 0x800B0100UL) return "unsigned";
    return "untrusted";
}
```
条件：见卡头前提；`checkPeX64Dll` 与 `checkSignature` 只读目标文件，需文件对当前令牌可读；安全启动值从注册表读取，不调用固件接口。
检测/噪声：无注册表写入或子进程产生；`os.version`/`secureboot.read`/`signature.check` 只记录版本号、安全启动开关与 `trusted`/`unsigned`/`untrusted` 状态，不输出证书私钥或哈希原文。

### 5. `reg.exe` 备份/导入封装与注册表值读写

本段把 `reg export` / `reg import` 封装为带 15 秒超时的子进程调用，并提供 `RegSetValueExW` / `RegQueryValueExW` / `RegDeleteValueW` 的窄封装。命令行只使用通过 `safeString` 校验的字段，且固定从 `%SystemRoot%\System32\reg.exe` 取程序，避免 PATH 劫持；AppCert 备份路径由 `<BACKUP_REG>` 派生，保证一份配置即可覆盖两处键。

```cpp
// AppInit与AppCert测试.cpp 第 5/12 段：reg.exe 封装与注册表值读写
// derivedBackupPath：由 <BACKUP_REG> 派生 AppCert 备份路径（末尾 .reg 换为 -appcert.reg）。
std::wstring derivedBackupPath(const std::wstring& base) {
    // base 已校验以 .reg 结尾，直接去掉 4 个字符再拼接后缀，得到同目录独立文件。
    return base.substr(0, base.size() - 4) + L"-appcert.reg";
}
// ensureParentDir：创建备份文件所在目录；已存在时不报错。
void ensureParentDir(const std::wstring& file) {
    // 取最后一个反斜杠之前的目录部分；无目录分隔符则不做创建。
    size_t pos = file.find_last_of(L"\\/");
    if (pos == std::wstring::npos || pos == 0) return;
    std::wstring dir = file.substr(0, pos);
    // SHCreateDirectoryExW 不在本卡依赖内，用 CreateDirectoryW 逐段创建父目录。
    std::wstring cur;
    for (size_t i = 0; i < dir.size(); ++i) {
        if (dir[i] == L'\\' || dir[i] == L'/') {
            if (!cur.empty()) CreateDirectoryW(cur.c_str(), nullptr);
            cur = dir.substr(0, i + 1);
        } else cur += dir[i];
    }
    if (!cur.empty()) CreateDirectoryW(cur.c_str(), nullptr);
}
// runRegCmd：调用系统 reg.exe 执行 export/import，15 秒超时；失败按 D02 退出 2/4。
void runRegCmd(const std::wstring& args, const char* event, const std::wstring& file) {
    // 路径由 %SystemRoot% 拼出，固定 System32\reg.exe，不信任当前 PATH。
    wchar_t sysdir[MAX_PATH]{};
    if (!GetSystemDirectoryW(sysdir, MAX_PATH)) throw CardError(2, "E_INTERNAL", "E_INTERNAL: GetSystemDirectoryW failed");
    std::wstring exe = std::wstring(sysdir) + L"\\reg.exe";
    std::wstring cmd = L"\"" + exe + L"\" " + args;
    // CREATE_NO_WINDOW 避免隔离靶场终端弹出额外控制台窗口。
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    emitLog(1, "INFO", event, 0, "reg.exe " + std::string(event));
    if (!CreateProcessW(exe.c_str(), &cmd[0], nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi)) {
        DWORD gle = GetLastError();
        throw CardError(gle == ERROR_ACCESS_DENIED ? 4 : 2,
                        gle == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "E_INTERNAL: reg.exe start failed");
    }
    // 等待 reg.exe 结束或超时；超时则终止本卡启动的 reg.exe，不留挂起子进程。
    DWORD wr = WaitForSingleObject(pi.hProcess, kRegTimeoutMs);
    DWORD code = 0;
    if (wr == WAIT_TIMEOUT) {
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        throw CardError(2, "E_TIMEOUT", "E_TIMEOUT: reg.exe timed out");
    }
    if (wr != WAIT_OBJECT_0 || !GetExitCodeProcess(pi.hProcess, &code)) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        throw CardError(2, "E_INTERNAL", "E_INTERNAL: reg.exe wait failed");
    }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    if (code != 0) throw CardError(2, "E_INTERNAL", "E_INTERNAL: reg.exe returned non-zero");
    // 备份落地后核对文件非空，避免把空文件当作可用备份。
    if (event == std::string("backup.exec")) {
        WIN32_FILE_ATTRIBUTE_DATA st{};
        if (!GetFileAttributesExW(file.c_str(), GetFileExInfoStandard, &st) || st.nFileSizeLow == 0)
            throw CardError(3, "E_VERIFY", "E_VERIFY: backup file missing or empty");
        emitLog(1, "INFO", "backup.ok", 0, "registry key exported", st.nFileSizeLow);
    } else emitLog(1, "INFO", "backup.import.ok", 0, "registry backup imported");
}
// exportKey：备份指定 HKLM 键到 file；file 已存在时覆盖并记 backup.overwrite WARN。
void exportKey(const std::wstring& key, const std::wstring& file) {
    // 覆盖已有备份会丢失上一次快照，先告警再执行 /y 覆盖。
    if (GetFileAttributesW(file.c_str()) != INVALID_FILE_ATTRIBUTES)
        emitLog(2, "WARN", "backup.overwrite", 0, "backup file already exists; overwriting");
    ensureParentDir(file);
    emitLog(1, "INFO", "backup.begin", 0, "exporting registry key");
    // 参数中的 key 与 file 均来自内部常量或已校验配置，用双引号包裹空格路径。
    std::wstring args = L"export \"" + key + L"\" \"" + file + L"\" /y";
    runRegCmd(args, "backup.exec", file);
}
// importKey：导入已有备份；缺失时记 WARN 而不中断恢复，由恢复复验判定最终状态。
void importKey(const std::wstring& file) {
    // 先检查文件存在，缺失时仅告警；reg import 对已存在键为合并语义。
    if (GetFileAttributesW(file.c_str()) == INVALID_FILE_ATTRIBUTES) {
        emitLog(2, "WARN", "backup.import.missing", 0, "backup file absent; skipping import");
        return;
    }
    std::wstring args = L"import \"" + file + L"\"";
    runRegCmd(args, "backup.import.begin", L"");
}
// openAppInitKey：以 KEY_READ|KEY_WRITE|KEY_WOW64_64KEY 打开 64 位视图的 Windows 键。
HKEY openAppInitKey() {
    // Windows 键通常已存在；若不存在按权限/校验错误退出，不擅自重建系统键。
    HKEY hk = nullptr;
    LONG rc = RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppInitKey, 0, KEY_READ | KEY_WRITE | KEY_WOW64_64KEY, &hk);
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 3, rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_VERIFY",
                        "E_VERIFY: cannot open AppInit registry key");
    return hk;
}
// regReadDword / regReadString：读取指定值；缺失返回 false，类型不符返回 false。
bool regReadDword(HKEY hk, const wchar_t* name, DWORD& out) {
    // 仅接受 REG_DWORD，避免把 REG_SZ 误当开关值。
    DWORD type = 0, sz = sizeof(out);
    return RegQueryValueExW(hk, name, nullptr, &type, reinterpret_cast<LPBYTE>(&out), &sz) == ERROR_SUCCESS && type == REG_DWORD;
}
bool regReadString(HKEY hk, const wchar_t* name, std::wstring& out) {
    // 先查类型与字节数，再按字节长度读取并转为 std::wstring（含终止符处理）。
    DWORD type = 0, sz = 0;
    if (RegQueryValueExW(hk, name, nullptr, &type, nullptr, &sz) != ERROR_SUCCESS || type != REG_SZ) return false;
    std::vector<wchar_t> buf(sz / sizeof(wchar_t) + 1, L'\0');
    DWORD got = sz;
    if (RegQueryValueExW(hk, name, nullptr, &type, reinterpret_cast<LPBYTE>(buf.data()), &got) != ERROR_SUCCESS) return false;
    size_t n = got / sizeof(wchar_t);
    while (n > 0 && buf[n - 1] == L'\0') --n;
    out.assign(buf.data(), n);
    return true;
}
// regWriteDword / regWriteString：按需求行使用 RegSetValueExW 写 REG_DWORD / REG_SZ。
void regWriteDword(HKEY hk, const wchar_t* name, DWORD val) {
    // 写入后由调用方回读核对，失败按 E_PERM/E_VERIFY 处理。
    LONG rc = RegSetValueExW(hk, name, 0, REG_DWORD, reinterpret_cast<const BYTE*>(&val), sizeof(val));
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2, rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "E_PERM/E_INTERNAL: RegSetValueExW DWORD failed");
    emitLog(1, "INFO", "reg.write.ok", 0, "REG_DWORD value written");
}
void regWriteString(HKEY hk, const wchar_t* name, const std::wstring& val) {
    // REG_SZ 数据长度含结尾 NUL；AppInit_DLLs 与 AppCertDlls 均要求字符串路径。
    LONG rc = RegSetValueExW(hk, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(val.c_str()),
                             static_cast<DWORD>((val.size() + 1) * sizeof(wchar_t)));
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2, rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "E_PERM/E_INTERNAL: RegSetValueExW SZ failed");
    emitLog(1, "INFO", "reg.write.ok", 0, "REG_SZ value written");
}
// regDeleteValue：删除本卡自建值；ERROR_FILE_NOT_FOUND 视为已清理。
void regDeleteValue(HKEY hk, const wchar_t* name) {
    // 仅删除显式传入的值名，不递归删键，避免误伤系统原有配置。
    LONG rc = RegDeleteValueW(hk, name);
    if (rc != ERROR_SUCCESS && rc != ERROR_FILE_NOT_FOUND)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2, rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "E_PERM/E_INTERNAL: RegDeleteValueW failed");
    emitLog(1, "INFO", "reg.delete.ok", 0, "registry value deleted or absent");
}
```
条件：见卡头前提；`reg.exe` 仅从系统目录调用，且 `<BACKUP_REG>` 与 `<SELF_DLL>` 已通过字符校验；`reg export` 失败不自动回滚，需按收尾步骤恢复。
检测/噪声：`reg.exe export/import` 产生 Sysmon 1（`Image` 为 `reg.exe`，`CommandLine` 含两处注册表路径与 `<BACKUP_REG>`）；`RegSetValueExW` 产生 Sysmon 13（`TargetObject` 含 `AppInit_DLLs`/`LoadAppInit_DLLs`/`RequireSignedAppInit_DLLs`/`AppCertDlls`），启用 SACL 时可有 Security 4657；备份文件落地产生 Sysmon 11。

### 6. AppInit_DLLs 写入与回读校验

本段实现 `applyAppInit`：先按系统版本与安全启动状态判定可复现条件，再用 `reg export` 备份 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows` 到 `<BACKUP_REG>`，随后依次写 `AppInit_DLLs=<SELF_DLL>`、`LoadAppInit_DLLs=1`、`RequireSignedAppInit_DLLs=0`，最后逐项回读并核对；Windows 8+ 开启安全启动时在写入前退出 3，不尝试绕过签名策略。

```cpp
// AppInit与AppCert测试.cpp 第 6/12 段：AppInit_DLLs 备份、写入与回读校验
// applyAppInit：写 AppInit 三个值并回读；不可复现条件在写入前拒绝。
// 输入 Config 已完成四层合并；返回 void，失败以 CardError 抛出 D02 退出码 1–4。
void applyAppInit(const Config& c, DWORD major, DWORD minor, int secureBoot) {
    // Windows 8 起（major>=6 && minor>=2，或 major>6）开启安全启动时机制默认禁用。
    bool win8Plus = (major > 6) || (major == 6 && minor >= 2);
    if (secureBoot == 1 && win8Plus)
        throw CardError(3, "E_VERIFY", "E_VERIFY: Secure Boot enabled; AppInit_DLLs blocked on Win8+");
    // 记录真实版本与安全启动开关，便于在失败分支对照文档条件。
    emitLog(1, "INFO", "secureboot.read", 0,
            std::string("UEFISecureBootEnabled=") + std::to_string(secureBoot) +
            " win8plus=" + (win8Plus ? "1" : "0"));
    // 备份前先检查 <SELF_DLL> 已部署且为 x64 DLL；避免注册无效路径。
    int selfOk = checkPeX64Dll(c.selfDll);
    int srcOk = checkPeX64Dll(c.dllPath);
    if (selfOk != 1 || srcOk != 1)
        throw CardError(3, "E_VERIFY", "E_VERIFY: self_dll or dll_path is not an x64 DLL");
    // 只读记录签名状态；未受信时给出 WARN，不伪装成已满足签名强制。
    std::string sig = checkSignature(c.selfDll);
    emitLog(sig == "trusted" ? 1 : 2, sig == "trusted" ? "INFO" : "WARN", "signature.check", 0,
            "self DLL signature=" + sig);
    // 写入前导出整个 Windows 键；reg import 为合并语义，可恢复原有值与未知值。
    exportKey(kAppInitKey, c.backupReg);
    // 打开 64 位视图键并写三值；任何一步失败即抛异常，由调用方提示 --restore。
    HKEY hk = openAppInitKey();
    // AppInit_DLLs 为 REG_SZ 完整路径；多 DLL 以逗号/空格分隔，本卡只写单个无空格路径。
    regWriteString(hk, kValAppInit, c.selfDll);
    // LoadAppInit_DLLs=1 打开加载开关；Vista+ 默认为 0，不置位则路径存在也不加载。
    regWriteDword(hk, kValLoad, 1);
    // RequireSignedAppInit_DLLs=0 关闭签名强制；仅旧系统或关闭安全启动的测试机生效。
    regWriteDword(hk, kValRequireSigned, 0);
    RegCloseKey(hk);
    // 重新打开只读视图逐项回读，确认写入未被策略回滚或被其他进程覆盖。
    HKEY ro = nullptr;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppInitKey, 0, KEY_READ | KEY_WOW64_64KEY, &ro) != ERROR_SUCCESS)
        throw CardError(3, "E_VERIFY", "E_VERIFY: cannot reopen AppInit key for verify");
    std::wstring gotPath; DWORD gotLoad = 0, gotSigned = 99;
    bool okPath = regReadString(ro, kValAppInit, gotPath);
    bool okLoad = regReadDword(ro, kValLoad, gotLoad);
    bool okSigned = regReadDword(ro, kValRequireSigned, gotSigned);
    RegCloseKey(ro);
    // 三项同时与预期一致才算写入成功；否则按 E_VERIFY(3) 退出并要求回滚。
    if (!okPath || gotPath != c.selfDll || !okLoad || gotLoad != 1 || !okSigned || gotSigned != 0)
        throw CardError(3, "E_VERIFY", "E_VERIFY: AppInit values readback mismatch");
    emitLog(1, "INFO", "reg.verify.ok", 0, "AppInit values verified");
    emitLog(1, "INFO", "appinit.ok", 0, "AppInit_DLLs configured for isolated test only");
}
```
条件：见卡头前提；本段另需 Windows 7 SP1 或关闭安全启动、`<SELF_DLL>` 已部署为 x64 DLL；自签测试证书须已导入测试机受信任存储才能在 `RequireSignedAppInit_DLLs=1` 环境加载（本卡写入 0，但系统策略可能覆盖）。
检测/噪声：Sysmon 13 命中 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows\AppInit_DLLs`、`...\LoadAppInit_DLLs`、`...\RequireSignedAppInit_DLLs`（库内 `include_dll_injection_at_process_launch.xml` 标注 `T1546.010`）；`reg export` 产生 Sysmon 1/11；`signature.check` 只记录签名分类，不输出证书内容。

### 7. AppCertDlls 写入与版本/签名限制分支

本段实现 `applyAppCert`：在 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls` 下创建/打开键并按 `<VALUE_NAME>` 写 `<SELF_DLL>`，写前对已存在键做 `reg export` 备份（键不存在则记为自建并仅通过删除值回滚），回读确认。Windows 10/11 上安全启动与代码完整性策略可能使加载无效，工具明确记录条件而不承诺跨版本复现。

```cpp
// AppInit与AppCert测试.cpp 第 7/12 段：AppCertDlls 备份、写入与回读校验
// applyAppCert：在 AppCertDlls 下写 <VALUE_NAME>=<SELF_DLL> 并回读；拒绝安全启动下的现代系统。
// 输入 Config 与版本/安全启动信息；失败以 CardError 抛出，已写值需执行 --restore。
void applyAppCert(const Config& c, DWORD major, DWORD minor, int secureBoot) {
    // 需求行明确：Windows 10/11 对 AppCertDlls 同受安全启动与签名策略限制。
    bool win10Plus = major >= 10;
    if (secureBoot == 1 && win10Plus)
        throw CardError(3, "E_VERIFY", "E_VERIFY: Secure Boot enabled; AppCertDlls not reproducible on Win10/11");
    if (win10Plus)
        // 即使关闭安全启动，Win10/11 的实际加载行为也随构建与策略变化，只作受限尝试并告警。
        emitLog(2, "WARN", "os.version", 0, "Win10/11 AppCertDlls load behavior is not guaranteed; verify by telemetry");
    // 该键默认不存在；先以 KEY_READ 探测，决定是否需要备份与是否需要回滚删键。
    HKEY probe = nullptr;
    bool keyExists = RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppCertKey, 0, KEY_READ | KEY_WOW64_64KEY, &probe) == ERROR_SUCCESS;
    if (keyExists) {
        // 既有键含其他值时必须备份，恢复通过 reg import 合并还原原值。
        RegCloseKey(probe);
        exportKey(kAppCertKey, derivedBackupPath(c.backupReg));
    } else emitLog(2, "WARN", "backup.key_absent", 0, "AppCertDlls key absent; restore will delete created values");
    // 创建键（不存在时）或打开既有键；拒绝覆盖同名但值不同的既有值，避免破坏系统配置。
    HKEY hk = nullptr;
    LONG rc = RegCreateKeyExW(HKEY_LOCAL_MACHINE, kAppCertKey, 0, nullptr, REG_OPTION_NON_VOLATILE,
                              KEY_READ | KEY_WRITE | KEY_WOW64_64KEY, nullptr, &hk, nullptr);
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2, rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "E_PERM/E_INTERNAL: RegCreateKeyExW AppCertDlls failed");
    std::wstring existing;
    if (regReadString(hk, c.valueName.c_str(), existing) && existing != c.selfDll)
        throw CardError(3, "E_VERIFY", "E_VERIFY: value_name already exists with a different DLL");
    // 值名任意，<VALUE_NAME> 为本卡自建；数据为 <SELF_DLL> 绝对路径（REG_SZ）。
    regWriteString(hk, c.valueName.c_str(), c.selfDll);
    RegCloseKey(hk);
    // 只读回读确认值与预期一致；不一致按 E_VERIFY(3) 退出。
    HKEY ro = nullptr;
    std::wstring got;
    bool ok = (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppCertKey, 0, KEY_READ | KEY_WOW64_64KEY, &ro) == ERROR_SUCCESS);
    if (ok) { ok = regReadString(ro, c.valueName.c_str(), got); RegCloseKey(ro); }
    if (!ok || got != c.selfDll)
        throw CardError(3, "E_VERIFY", "E_VERIFY: AppCertDlls value readback mismatch");
    // AppCertDlls 的加载点是调用 CreateProcess 系列的进程，详见 --trigger 的父进程模块快照。
    emitLog(1, "INFO", "reg.verify.ok", 0, "AppCertDlls value verified");
    emitLog(1, "INFO", "appcert.ok", 0, "AppCertDlls configured; trigger observes calling process");
}
```
条件：见卡头前提；本段另需 `<VALUE_NAME>` 在 `AppCertDlls` 下不存在或已等于 `<SELF_DLL>`；Windows 10/11 仅作受限尝试，不承诺加载成功。
检测/噪声：Sysmon 13 命中 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls\<VALUE_NAME>`（库内 `include_windows_app_path_hijack.xml` 标注 `technique_id=T1546.009,technique_name=AppCert DLLs`），Sysmon 12 命中键创建；实际 DLL 加载由 Sysmon 7 在调用 `CreateProcess` 系列的进程中出现 `<SELF_DLL>` 体现。

### 8. 触发自备宿主与父子进程模块快照

本段实现 `triggerAndObserve`：用 `CreateProcessW` 启动依赖 user32 的自备 `<HOST_EXE>`（该调用本身也是 AppCertDlls 的触发点，加载发生在**调用方工具进程**），短暂等待后分别对工具进程与宿主进程做 `CreateToolhelp32Snapshot` 模块快照，核对 `<SELF_DLL>` 是否出现在父或子模块列表。快照仅作辅助判读；若两者均未命中则退出 3（`E_VERIFY`），提示以 Sysmon 7 与签名/安全启动条件复核。

```cpp
// AppInit与AppCert测试.cpp 第 8/12 段：启动自备宿主与父子模块快照
// moduleLoaded：用 Toolhelp32 快照检查指定进程是否加载目标 DLL；查不到或枚举被拒均返回 false。
// 输入 pid 与目标绝对路径；只比较模块文件名与路径，不读取进程内存、不注入代码。
bool moduleLoaded(DWORD pid, const std::wstring& target) {
    // SNAPMODULE|SNAPMODULE32 覆盖同位数与 WOW64 模块视图；TH32CS_SNAPMODULE 需要目标进程可查询。
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) return false;
    // 必须初始化 dwSize，否则 Module32FirstW 直接失败。
    MODULEENTRY32W me{}; me.dwSize = sizeof(me);
    bool hit = false;
    // 提取目标路径中的文件名片段，兼容模块路径以短名或不同大小写呈现的情况。
    std::wstring file = target.substr(target.find_last_of(L'\\') + 1);
    for (BOOL ok = Module32FirstW(snap, &me); ok; ok = Module32NextW(snap, &me)) {
        // 全路径或模块名任一与 <SELF_DLL> 的大小写无关匹配即记为命中。
        if (_wcsicmp(me.szExePath, target.c_str()) == 0 || _wcsicmp(me.szModule, file.c_str()) == 0) {
            hit = true; break;
        }
    }
    CloseHandle(snap);
    return hit;
}
// triggerAndObserve：启动自备宿主并分别检查调用方（AppCert）与宿主（AppInit）模块。
// 返回值：至少一侧命中返回 0；两侧均未命中按 E_VERIFY(3) 退出；子进程启动失败按 2/4 退出。
int triggerAndObserve(const Config& c) {
    // 启动前核对自备宿主存在且 <SELF_DLL> 仍为有效 x64 DLL，避免误判环境缺失为策略拦截。
    if (GetFileAttributesW(c.hostExe.c_str()) == INVALID_FILE_ATTRIBUTES)
        throw CardError(3, "E_VERIFY", "E_VERIFY: host_exe missing; build with /DCSKF_LAB_HOST");
    if (checkPeX64Dll(c.selfDll) != 1)
        throw CardError(3, "E_VERIFY", "E_VERIFY: self_dll missing or not x64 DLL");
    // CreateProcessW 命令行需可写缓冲；宿主不解析参数，仅把路径用双引号包裹。
    std::wstring cmd = L"\"" + c.hostExe + L"\"";
    std::vector<wchar_t> buf(cmd.begin(), cmd.end()); buf.push_back(L'\0');
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    emitLog(1, "INFO", "trigger.begin", 0, "starting self-built user32 host");
    // 此 CreateProcessW 调用即 AppCertDlls 的触发点：目标 DLL 应加载进本工具进程。
    if (!CreateProcessW(c.hostExe.c_str(), buf.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) {
        DWORD gle = GetLastError();
        throw CardError(gle == ERROR_ACCESS_DENIED ? 4 : 2, gle == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "E_INTERNAL: CreateProcessW host failed");
    }
    // 给 user32 初始化与 DllMain 留出短暂窗口；快照时机偏差可由 Sysmon 7 补判。
    Sleep(80);
    // 子进程侧对应 AppInit_DLLs（加载 user32 的进程初始化期注入）。
    bool child = moduleLoaded(pi.dwProcessId, c.selfDll);
    // 调用方进程侧对应 AppCertDlls（CreateProcess 系列调用时加载）。
    bool parent = moduleLoaded(GetCurrentProcessId(), c.selfDll);
    emitLog(1, "INFO", "module.child", 0,
            std::string("AppInit host module ") + (child ? "present" : "absent"));
    emitLog(1, "INFO", "module.parent", 0,
            std::string("AppCert caller module ") + (parent ? "present" : "absent"));
    // 等待自备宿主自行退出（宿主内部仅等待约 300 ms），最多 5 秒后放弃等待。
    DWORD wr = WaitForSingleObject(pi.hProcess, 5000);
    if (wr == WAIT_TIMEOUT) TerminateProcess(pi.hProcess, 1);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    // 至少一侧命中说明当前测试机满足至少一个扩展点的复现条件；否则按校验失败退出。
    if (!child && !parent) {
        emitLog(2, "WARN", "module.absent", 3, "neither AppInit nor AppCert DLL observed; check Secure Boot/signature");
        throw CardError(3, "E_VERIFY", "E_VERIFY: target DLL not observed in parent or child");
    }
    emitLog(1, "INFO", "trigger.ok", 0,
            std::string("observed: appinit_child=") + (child ? "1" : "0") + " appcert_parent=" + (parent ? "1" : "0"));
    return 0;
}
```
条件：见卡头前提；本段另需 `<HOST_EXE>` 已用 `/DCSKF_LAB_HOST` 构建、`<SELF_DLL>` 已部署；`--trigger` 不自动执行 `--apply`，需先设置注册表值。
检测/噪声：Sysmon 1 记录工具启动 `<HOST_EXE>`（`ParentImage` 为工具路径，`CommandLine` 含宿主路径）；Sysmon 7 分别记录工具进程（AppCert）与宿主进程（AppInit）加载 `<SELF_DLL>`，字段 `ImageLoaded`/`Signed`/`SignatureStatus`/`Hashes` 为判读重点；Toolhelp32 快照只读且可由 Sysmon 10（若已配置进程访问审计）旁证。

### 9. 恢复、复验与动作编排

本段实现 `restoreAll` 与 `run`：恢复时先显式删除本卡三个 AppInit 值与 `<VALUE_NAME>`，再导入 `<BACKUP_REG>` 及派生备份（缺失时写回安全默认值 `LoadAppInit_DLLs=0` 与空 `AppInit_DLLs`），并逐项回读复验；`run` 按 `--selftest`（只读环境/PE/签名/注册表检查）、`--apply`、`--trigger`、`--restore` 分派，统一由 `main` 处理异常与退出码。

```cpp
// AppInit与AppCert测试.cpp 第 9/12 段：恢复、复验与动作编排
// restoreAll：删除自建值、导入备份并复验默认状态；失败抛 CardError(3/4)。
void restoreAll(const Config& c, int secureBoot) {
    emitLog(1, "INFO", "restore.begin", 0, "restoring AppInit and AppCertDlls values");
    // AppInit 键始终存在，打开 64 位视图并删除本卡三个值，避免 reg import 合并语义误留自建值。
    HKEY hk = openAppInitKey();
    regDeleteValue(hk, kValAppInit);
    regDeleteValue(hk, kValLoad);
    regDeleteValue(hk, kValRequireSigned);
    RegCloseKey(hk);
    // 备份存在则导入还原原始值；缺失时显式写回默认安全状态。
    bool hasBackup = GetFileAttributesW(c.backupReg.c_str()) != INVALID_FILE_ATTRIBUTES;
    if (hasBackup) importKey(c.backupReg);
    else {
        // 默认 LoadAppInit_DLLs=0、AppInit_DLLs 为空；安全启动下签名强制位保持 1 不降低防护。
        HKEY w = openAppInitKey();
        regWriteString(w, kValAppInit, L"");
        regWriteDword(w, kValLoad, 0);
        regWriteDword(w, kValRequireSigned, secureBoot == 1 ? 1 : 0);
        RegCloseKey(w);
    }
    // 只读复验 AppInit：加载开关必须为 0 且路径列表必须为空。
    HKEY ro = nullptr;
    std::wstring path; DWORD load = 99;
    bool ok = (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppInitKey, 0, KEY_READ | KEY_WOW64_64KEY, &ro) == ERROR_SUCCESS);
    if (ok) {
        ok = regReadString(ro, kValAppInit, path) && path.empty() && regReadDword(ro, kValLoad, load) && load == 0;
        RegCloseKey(ro);
    }
    if (!ok) throw CardError(3, "E_VERIFY", "E_VERIFY: AppInit default state verify failed");
    // AppCertDlls 键可能并不存在，仅当存在时删除自建 <VALUE_NAME>。
    HKEY cert = nullptr;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppCertKey, 0, KEY_READ | KEY_WRITE | KEY_WOW64_64KEY, &cert) == ERROR_SUCCESS) {
        regDeleteValue(cert, c.valueName.c_str());
        // 导入派生备份（若曾存在）；键中其他值保持不动。
        std::wstring certBackup = derivedBackupPath(c.backupReg);
        if (GetFileAttributesW(certBackup.c_str()) != INVALID_FILE_ATTRIBUTES) importKey(certBackup);
        else {
            // 无备份说明该键由本卡创建；若已无其他值，删除整键回到初始状态。
            DWORD values = 0, subkeys = 0;
            if (RegQueryInfoKeyW(cert, nullptr, nullptr, nullptr, &subkeys, nullptr, nullptr,
                                 &values, nullptr, nullptr, nullptr, nullptr) == ERROR_SUCCESS &&
                values == 0 && subkeys == 0) {
                RegCloseKey(cert); cert = nullptr;
                RegDeleteKeyW(HKEY_LOCAL_MACHINE, kAppCertKey);
            }
        }
        if (cert) { RegCloseKey(cert); cert = nullptr; }
    }
    // 复验 <VALUE_NAME> 不存在；键残留但为空也视为已恢复。
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppCertKey, 0, KEY_READ | KEY_WOW64_64KEY, &cert) == ERROR_SUCCESS) {
        std::wstring leftover;
        bool present = regReadString(cert, c.valueName.c_str(), leftover);
        RegCloseKey(cert);
        if (present) throw CardError(3, "E_VERIFY", "E_VERIFY: AppCertDlls value still present");
    }
    emitLog(1, "INFO", "restore.verify.ok", 0, "default state verified");
}
// runSelftest：只读输出环境、文件、签名与当前注册表状态；writes=0 表示无任何系统改动。
void runSelftest(const Config& c, DWORD major, DWORD minor, DWORD build, int secureBoot) {
    // 逐项只读检查，不因条件不满足而抛异常，让学习者看到失败分支的真实前置状态。
    emitLog(1, "INFO", "selftest.begin", 0, "read-only environment check");
    bool admin = isElevatedAdmin();
    int srcOk = checkPeX64Dll(c.dllPath);
    int selfOk = checkPeX64Dll(c.selfDll);
    bool hostOk = GetFileAttributesW(c.hostExe.c_str()) != INVALID_FILE_ATTRIBUTES;
    std::string sig = selfOk ? checkSignature(c.selfDll) : "missing";
    // 读取 AppInit 当前值，与默认安全状态对比。
    HKEY hk = openAppInitKey();
    std::wstring curPath; DWORD curLoad = 99, curSigned = 99;
    regReadString(hk, kValAppInit, curPath);
    regReadDword(hk, kValLoad, curLoad);
    regReadDword(hk, kValRequireSigned, curSigned);
    RegCloseKey(hk);
    // AppCertDlls 键默认不存在，因此仅记录值是否存在而不要求键存在。
    bool certVal = false;
    HKEY cert = nullptr;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, kAppCertKey, 0, KEY_READ | KEY_WOW64_64KEY, &cert) == ERROR_SUCCESS) {
        std::wstring tmp; certVal = regReadString(cert, c.valueName.c_str(), tmp);
        RegCloseKey(cert);
    }
    // 汇总到 stdout，均为可迁移状态标记，不输出绝对路径、证书内容或哈希。
    std::printf("selftest ok: admin=%d secureboot=%d os=%lu.%lu.%lu sig=%s dll_src=%d self_dll=%d host=%d "
                "load_appinit=%lu require_signed=%lu appinit_empty=%d appcert_val=%d writes=0\n",
                admin ? 1 : 0, secureBoot, static_cast<unsigned long>(major), static_cast<unsigned long>(minor),
                static_cast<unsigned long>(build), sig.c_str(), srcOk, selfOk, hostOk ? 1 : 0,
                static_cast<unsigned long>(curLoad), static_cast<unsigned long>(curSigned),
                curPath.empty() ? 1 : 0, certVal ? 1 : 0);
    emitLog(1, "INFO", "selftest.ok", 0, "read-only check finished; writes=0");
}
// run：程序主流程；解析参数、合并配置、读取版本与安全启动状态并执行所选动作。
// 返回值：正常动作成功为 0；任何失败抛 CardError 由 main 输出 fatal 并返回 D02 退出码 1–4。
int run(int argc, char** argv) {
    // 帮助优先于配置加载，便于离线查看用法而不产生任何配置读事件。
    Options o = parseArgs(argc, argv);
    if (o.help) {
        std::printf("usage: cskfinit-tool.exe [--config <file>] [--mode appinit|appcert|both] "
                    "[--selftest|--apply|--trigger|--restore] [--dll-path <path>] [--self-dll <path>] "
                    "[--value-name <name>] [--backup-reg <file>] [--host-exe <path>] [--log-level LEVEL]\n");
        return 0;
    }
    // 四层配置合并与严格校验，任何非法输入在碰系统之前被拒绝。
    Config c = loadConfig(o);
    // 写操作与触发需要提升管理员；只读自检允许普通用户查状态。
    requireAdmin(o.action != Action::Selftest);
#ifdef _WIN64
    // 非 x64 构建不能加载 x64 测试 DLL，按校验失败退出 3。
#else
    throw CardError(3, "E_VERIFY", "E_VERIFY: x64 build required");
#endif
    // RtlGetVersion 失败时按 0.0.0 保守处理，不把未知版本当成 Win7。
    DWORD major = 0, minor = 0, build = 0;
    if (getOsVersion(major, minor, build))
        emitLog(1, "INFO", "os.version", 0,
                std::string("windows=") + std::to_string(major) + "." + std::to_string(minor) + "." + std::to_string(build));
    // 读取安全启动开关；Win7 无该键返回 0。
    int secureBoot = readSecureBoot();
    // 按动作分派；apply 再按 --mode 选择 AppInit、AppCert 或两者。
    switch (o.action) {
    case Action::Selftest:
        runSelftest(c, major, minor, build, secureBoot);
        return 0;
    case Action::Apply:
        if (o.mode == Mode::AppInit || o.mode == Mode::Both) applyAppInit(c, major, minor, secureBoot);
        if (o.mode == Mode::AppCert || o.mode == Mode::Both) applyAppCert(c, major, minor, secureBoot);
        emitLog(1, "INFO", "apply.ok", 0, "apply completed; run --trigger then --restore");
        return 0;
    case Action::Trigger:
        return triggerAndObserve(c);
    case Action::Restore:
        restoreAll(c, secureBoot);
        return 0;
    }
    return 0;
}
```
条件：见卡头前提；`--restore` 不区分 `--mode`，总是清理两个扩展点的自建值；备份文件缺失时回写安全默认值而非放任开关为 1。
检测/噪声：`--selftest` 只读 HKLM，不产生写事件；`--apply` 的注册表事件见第 6–7 段；`--restore` 再次产生 Sysmon 13/12 与 `reg.exe` 的 Sysmon 1，`restore.verify.ok` 表示回到默认安全状态。

### 10. `main` 入口与工具分支结束

本段给出工具入口 `main`：分层捕获 `CardError`、`std::exception` 与未知异常，统一按 D02 第 4、5 节写 `fatal` JSON Lines 并返回退出码 0–4；随后关闭工具分支预处理块，由第 11 段接续最小自检 DLL。

```cpp
// AppInit与AppCert测试.cpp 第 10/12 段：main 入口与工具分支结束
// main：程序入口；调用 run 并把受控错误、标准异常与未知异常统一映射为 D02 退出码 0–4。
// 输出：stderr 上 JSON Lines（D02 第 4 节），返回值 0=E_OK、1=E_ARG、2=E_INTERNAL/E_TIMEOUT、3=E_VERIFY/E_JSON、4=E_PERM。
int main(int argc, char** argv) {
    // 业务逻辑集中在 run，main 只负责兜底日志与退出码映射。
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误按 CardError 自带 code 与 shortCode 原样输出 fatal。
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.what()).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)；不打印可能含路径的异常细节之外的敏感内容。
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏内容，同样按 E_INTERNAL(2) 兜底。
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
// 工具分支到此结束；以 /DCSKF_LAB_DLL 或 /DCSKF_LAB_HOST 构建时进入对应产物分支。
#endif
```
条件：见卡头前提；编译工具产物时不定义 `CSKF_LAB_DLL`/`CSKF_LAB_HOST`，`main` 由本段提供。
检测/噪声：成功路径无 `fatal`；失败路径的 `fatal` 只含短码与单行原因，不含配置原文、DLL 字节、令牌或凭据；`main` 自身不产生系统遥测。

### 11. 最小自检 DLL 分支（`<SELF_DLL>`）

本段以 `/DCSKF_LAB_DLL /LD` 编译为 `cskfinit.dll`（部署为 `<SELF_DLL>`）。`DllMain` 仅在 `DLL_PROCESS_ATTACH` 时调用 `DisableThreadLibraryCalls` 减少线程通知并输出一条 `OutputDebugStringW` 标记，不落地文件、不联网、不加载其他模块；再导出公开资料中常见的两个名义入口 `InitializeChangeNotify` 与 `ApplicationIdentityNotify`，仅返回 `TRUE`，不实现证书校验回调（其调用时序写卡时未实机核对）。

```cpp
// AppInit与AppCert测试.cpp 第 11/12 段：最小自检 DLL（/DCSKF_LAB_DLL /LD）
#elif defined(CSKF_LAB_DLL)
// DllMain：目标进程加载本 DLL 时输出调试字符串，作为最小化加载标记。
// 输入 hinstDLL/fdwReason/lpReserved 由加载器传入；返回值 TRUE 表示加载成功。
// 边界：不写注册表与文件、不创建线程、不加载其他 DLL、不执行任何真实载荷。
BOOL APIENTRY DllMain(HMODULE hinstDLL, DWORD fdwReason, LPVOID lpReserved) {
    // 只处理进程附加，其余通知直接返回 TRUE。
    if (fdwReason == DLL_PROCESS_ATTACH) {
        // 禁用线程级通知，减少进入无关进程后的额外回调开销。
        DisableThreadLibraryCalls(hinstDLL);
        // OutputDebugStringW 只向本机调试器通道写标记，不产生磁盘日志与网络流量。
        OutputDebugStringW(L"[CSKF-LAB] AppInit/AppCert self-check DLL loaded\n");
    }
    // 保留未使用参数的显式引用，避免 /W3 警告；不影响加载行为。
    (void)lpReserved;
    return TRUE;
}
// InitializeChangeNotify：公开资料常见的 AppCert DLL 名义导出，仅返回 TRUE。
// 真实 AppCert 证书校验回调契约在 Win10/11 上未实机核对，本卡不依赖此函数被调用。
extern "C" __declspec(dllexport) BOOL WINAPI InitializeChangeNotify(void) {
    // 输出调试标记便于按导出路径核对；不修改进程状态。
    OutputDebugStringW(L"[CSKF-LAB] InitializeChangeNotify\n");
    return TRUE;
}
// ApplicationIdentityNotify：部分公开资料列出的名义导出，仅返回 TRUE 供加载观测。
// 无参数校验、无外部依赖；不能据此推断系统已执行 AppCert 证书策略。
extern "C" __declspec(dllexport) BOOL WINAPI ApplicationIdentityNotify(void) {
    // 输出调试标记便于按导出路径核对；不修改进程状态。
    OutputDebugStringW(L"[CSKF-LAB] ApplicationIdentityNotify\n");
    return TRUE;
}
```
条件：仅以 `/DCSKF_LAB_DLL /LD` 构建；部署到 `<SELF_DLL>` 前需自签并把测试根证书导入隔离机受信任存储；目标进程位数必须与本 DLL 一致（x64）。
检测/噪声：DLL 被任意加载 user32 或调用 `CreateProcess` 系列的进程加载时产生 Sysmon 7（`ImageLoaded`=`<SELF_DLL>`、`Signed`/`SignatureStatus`/`Hashes`），多个无关进程重复加载同一非系统 DLL 是核心观测点；`OutputDebugStringW` 不产生 Sysmon 事件，可用本机调试输出工具旁证，导出是否被调用写卡时未实机核对。

### 12. 自备 user32 宿主分支（`<HOST_EXE>`）

本段以 `/DCSKF_LAB_HOST` 编译为 `cskfhost.exe`（`<HOST_EXE>`）。它显式 `LoadLibraryW(L"user32.dll")` 并调用 `GetForegroundWindow()` 确保 user32 进入模块列表，随即短暂等待约 300 ms 使工具的模块快照能命中 AppInit 注入结果；不发起网络连接，不读取敏感数据。

```cpp
// AppInit与AppCert测试.cpp 第 12/12 段：自备 user32 宿主（/DCSKF_LAB_HOST）
#else
// main：自备最小宿主；显式加载 user32.dll 并短暂驻留，供 --trigger 观察 AppInit 注入。
// 返回值：user32 加载成功为 0，失败为 3；不解析命令行参数、不访问网络与凭据。
int main() {
    // 显式 LoadLibraryW 保证 user32.dll 进入模块列表，覆盖未隐式链接 user32 的情况。
    HMODULE u32 = LoadLibraryW(L"user32.dll");
    if (!u32) {
        // user32 不可用时无法触发 AppInit 加载路径，返回校验失败码 3。
        std::printf("host failed: user32.dll unavailable\n");
        return 3;
    }
    // 调用 user32 导出，避免链接器或优化器完全消除加载动作。
    (void)GetForegroundWindow();
    // 输出单行状态后等待约 300 ms，给操作工具的 Toolhelp32 快照留出窗口。
    std::printf("host ready: user32 loaded\n");
    Sleep(300);
    // 进程正常退出；FreeLibrary 省略，由进程退出统一释放，不影响测试判读。
    return 0;
}
#endif
```
条件：仅以 `/DCSKF_LAB_HOST` 构建；宿主与 `<SELF_DLL>` 位数必须一致（x64），并由 `--trigger` 在隔离测试机启动。
检测/噪声：Sysmon 1 记录 `<HOST_EXE>` 进程创建（`ParentImage` 为 `cskfinit-tool.exe`）；Sysmon 7 记录宿主加载 `user32.dll` 及可能的 `<SELF_DLL>`（AppInit 路径），与工具进程自身的 AppCert 加载分别按 `ProcessGuid` 关联；宿主本身不创建文件或网络连接。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与全部选项，不读取配置、不查询注册表、不启动子进程 | 0 | `E_OK` |
| `--selftest`（默认动作） | 只读核对管理员令牌、真实 OS 版本、安全启动开关、`<DLL_PATH>`/`<SELF_DLL>` 的 PE x64 DLL 与签名状态、`<HOST_EXE>` 存在性及当前注册表值，`stdout` 输出 `selftest ok: ... writes=0` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--apply --mode appinit`（Win7 SP1 或关闭安全启动的测试机） | `reg export` 备份 `Windows` 键到 `<BACKUP_REG>` → 写 `AppInit_DLLs=<SELF_DLL>`、`LoadAppInit_DLLs=1`、`RequireSignedAppInit_DLLs=0` → 回读三项一致 | 0 | `E_OK`（`backup.ok`、`reg.write.ok`、`reg.verify.ok`、`appinit.ok`、`apply.ok`） |
| `--apply --mode appcert`（Win7 或未受限测试机） | 键存在则导出派生备份，缺失则记 `backup.key_absent` → 创建/打开 `AppCertDlls` → 写 `<VALUE_NAME>=<SELF_DLL>` → 回读一致 | 0 | `E_OK`（`appcert.ok`、`apply.ok`） |
| Windows 8+ 开启安全启动时 `--apply`（含 `--mode both`） | 在写注册表之前按 `UEFISecureBootEnabled=1` 拒绝；AppInit 默认禁用且 `RequireSignedAppInit_DLLs=1` 不受信签名不加载，Win10/11 对 AppCertDlls 同受安全启动与签名策略限制，不可复现 | 3 | `E_VERIFY`（`fatal`）；无备份、无注册表写入 |
| 关闭安全启动但 DLL 未自签/测试根未受信 | 写入可完成，但 `signature.check` 记 `untrusted` 或 `unsigned` WARN；目标进程不加载该 DLL，`--trigger` 父子模块均未命中，按校验失败退出 | 3 | `E_VERIFY`（`module.absent`/`fatal`）；Sysmon 7 无 `<SELF_DLL>` 加载 |
| `--trigger` 至少一侧命中 | 启动 `<HOST_EXE>`，模块快照显示宿主含 `<SELF_DLL>`（AppInit）或工具进程含 `<SELF_DLL>`（AppCert） | 0 | `E_OK`（`module.child`/`module.parent`/`trigger.ok`） |
| `--trigger` 两侧均未命中 | 提示检查安全启动、签名强制、`<SELF_DLL>` 位数与路径；不自动修改注册表 | 3 | `E_VERIFY`（`module.absent`/`fatal`） |
| `--restore` 正常流程 | 删除三个 AppInit 值与 `<VALUE_NAME>` → `reg import` 两份备份（缺失时写回 `LoadAppInit_DLLs=0` 与空 `AppInit_DLLs`）→ 复验默认状态 | 0 | `E_OK`（`restore.begin`、`backup.import.ok` 或 `backup.import.missing`、`restore.verify.ok`） |
| `--restore` 后仍有开关非 0 或自建值残留 | 回读复验失败，提示再次 `--restore` 或恢复测试机快照 | 3 | `E_VERIFY`（`fatal`） |
| 非提升管理员令牌执行 `--apply`/`--restore`/`--trigger` | `TokenElevation` 检查失败即退出，不调用 `RegSetValueExW` | 4 | `E_PERM`（`admin.check`/`fatal`） |
| `<DLL_PATH>`/`<SELF_DLL>` 缺失或非 x64 PE DLL、`<HOST_EXE>` 缺失 | 写入或触发前拒绝；不创建无效注册表值 | 3 | `E_VERIFY`（`fatal`） |
| `<VALUE_NAME>` 已存在且值不同 | 拒绝覆盖系统或他人既有值 | 3 | `E_VERIFY`（`fatal`） |
| `reg export`/`reg import` 失败、超时或备份文件为空 | `reg.exe` 非零退出/启动失败按 `E_INTERNAL`(2)，15 秒超时按 `E_TIMEOUT`(2)，空备份按 `E_VERIFY`(3)；`--apply` 中途失败需 `--restore` | 2 或 3 | `E_INTERNAL` / `E_TIMEOUT` / `E_VERIFY`（`fatal`） |
| 非 x64 构建、JSON 语法错误/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB/尾随内容、已知字段非字符串 | 入口或配置层拒绝，不进入注册表与进程操作 | 3 | `E_VERIFY`（非 x64）/ `E_JSON`（配置） |
| 未知参数、缺值、动作冲突、`--mode` 非法、`log_level` 非枚举、路径/名称格式违规（含绝对路径、空格、双引号、控制字符）、显式配置不存在 | 参数与配置校验失败，不写系统 | 1 | `E_ARG`（`fatal`） |
| 注册表/文件/进程访问被拒 | Win32 API 返回 `ERROR_ACCESS_DENIED`，按权限错误退出 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点按库内 [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)（第 197 行 AppInit_DLLs 行与第 209 行盲区说明）、[Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)（第 19–33、72–73、80 行只读查询命令与基线）、[检测映射与回滚.md](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)（第 22–24 行 `LoadAppInit_DLLs` 回滚复验）、[宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md)（第 292–293、406、422–423 行）与 olafhartong 模块化 Sysmon 配置中的 [include_dll_injection_at_process_launch.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_dll_injection_at_process_launch.xml)、[include_windows_app_path_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_app_path_hijack.xml) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本的 Sysmon manifest 与事件日志为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 7（ImageLoad，核心载荷观测）**：`ImageLoaded` 为本卡 `<SELF_DLL>`（例如 `C:\lab\app\cskfinit.dll`），`Hashes` 与自备样本一致，`Signed`/`Signature`/`SignatureStatus` 反映自签测试证书或 `Unavailable`/未签名状态。AppInit_DLLs 形态下，`Image` 是**多个加载 user32.dll 的无关进程**（自备 `<HOST_EXE>`、记事本类交互程序、explorer.exe 等），且模块加载发生在进程初始化早期；AppCertDlls 形态下，`Image` 是**调用 `CreateProcess` 系列 API 的进程**（本卡为 `cskfinit-tool.exe`），而不是新启动的子进程。少数进程加载同一非系统、非基线的 DLL 是强线索；注意 Sysmon ImageLoad 常配置 include/exclude 过滤（微软签名或系统目录易被排除），且签名状态可能异步显示 `Unavailable`，因此「无 Sysmon 7」不能单独证明未加载，须与注册表和模块快照交叉核对。
- **Sysmon 13/12/14（RegistryEvent，核心配置观测）**：Sysmon 13 记录值写入，`TargetObject` 分别命中 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows\AppInit_DLLs`、`...\LoadAppInit_DLLs`、`...\RequireSignedAppInit_DLLs`，以及 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls\<VALUE_NAME>`，`Details` 为 `<SELF_DLL>` 或 DWORD `1`/`0`；Sysmon 12 记录 `AppCertDlls` 子键创建/删除，Sysmon 14 记录值删除/重命名。库内归档规则 `include_dll_injection_at_process_launch.xml` 对 `Appinit_Dlls` 与 `loadappinit_dlls` 标注 `technique_id=T1546.010,technique_name=Appinit DLLs`；`include_windows_app_path_hijack.xml` 对 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls` 标注 `technique_id=T1546.009,technique_name=AppCert DLLs`。这两条规则只覆盖注册表侧，仍需配合 Sysmon 7 验证 DLL 是否真的加载；Security 4657 需在对应键上预先配置 SACL 审计。
- **Sysmon 11（FileCreate）与 Sysmon 1 / Security 4688（进程链）**：部署 `<SELF_DLL>` 到无空格绝对路径、生成 `<BACKUP_REG>` 与派生 `-appcert.reg` 时产生 Sysmon 11（`TargetFilename`），需与Sysmon 1 中的 `reg.exe export/import`（`CommandLine` 含 `Windows` 或 `Session Manager\AppCertDlls` 与备份路径）、`cskfinit-tool.exe`、`cskfhost.exe`（`ParentImage` 为工具路径）按时间线关联；启用命令行审计时 Security 4688 可补充。正常软件安装也可能写同一 AppInit 键，应结合 DLL 签名、路径、哈希、父进程与变更基线区分。
- **注册表基线对比**：预先留存 `reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v AppInit_DLLs`、`... /v LoadAppInit_DLLs`、`... /v RequireSignedAppInit_DLLs`、`reg query "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows NT\CurrentVersion\Windows" /v AppInit_DLLs`（32 位进程视图）与 `reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDLLs" /s`（默认键不存在，`rc=1`）的基线快照；测试后对比差异，期望 `LoadAppInit_DLLs=0x0`、`AppInit_DLLs` 为空、AppCertDlls 无自建 `<VALUE_NAME>`。这类只读对比命令见 [Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md) 与 [检测映射与回滚.md](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)。
- **误报与盲区**：AppInit_DLLs 在安全启动的 Windows 8+ 上默认失效；AppCertDlls 在现代 Windows 上随版本与策略变化、不能预设必然加载，注册表存在值不等于成功注入。库内 [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 197、209 行明确标注 AppInit_DLLs「Secure Boot 下失效；位置未归档」与规则补证需求；规则方向还可参考 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md) 与 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。
- **ATT&CK 回填**：AppInit_DLLs 对应 `T1546.010`（Event Triggered Execution: AppInit DLLs，<https://attack.mitre.org/techniques/T1546/010/>），AppCertDlls 对应 `T1546.009`（Event Triggered Execution: AppCert DLLs，<https://attack.mitre.org/techniques/T1546/009/>），与清单行一致；库内映射与触发点见上文链接。卡专属告警规则名、阈值与分级**写卡时回填**，不编造。

## 清理与回滚

- 正常恢复：在管理员终端执行 `cskfinit-tool.exe --restore --backup-reg <BACKUP_REG> --value-name <VALUE_NAME>`（或从 `cskf.json` 读取同名配置），程序先显式删除 `AppInit_DLLs`、`LoadAppInit_DLLs`、`RequireSignedAppInit_DLLs` 与 `AppCertDlls\<VALUE_NAME>`，再 `reg import <BACKUP_REG>` 与派生 `-appcert.reg`，最后复验默认状态；日志应出现 `restore.begin`、`backup.import.ok`（或 `backup.import.missing`）、`restore.verify.ok`。
- 手工等价命令（仅在自备隔离测试机核对，执行前确认目标是本卡自建值）：
  - 删除自建值：`reg delete "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v AppInit_DLLs /f`、`reg delete "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v LoadAppInit_DLLs /f`、`reg delete "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v RequireSignedAppInit_DLLs /f`；若 AppCertDlls 仅含本卡自建项，`reg delete "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDlls" /v <VALUE_NAME> /f`（不要直接删除含其他值的整个键）。
  - 导入备份：`reg import <BACKUP_REG>`；若曾导出 AppCert 键，再导入把结尾 `.reg` 换成 `-appcert.reg` 的同名文件。`reg import` 为合并语义，故必须先完成上面的 `reg delete`。
  - 回写安全默认：备份缺失时执行 `reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v AppInit_DLLs /t REG_SZ /d "" /f` 与 `reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v LoadAppInit_DLLs /t REG_DWORD /d 0 /f`；开启安全启动的机器不降低 `RequireSignedAppInit_DLLs`。
  - 复验：`reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows" /v LoadAppInit_DLLs` 应为 `0x0`，`AppInit_DLLs` 为空；`reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\AppCertDLLs" /s` 应无 `<VALUE_NAME>` 或键不存在。
- `--apply` 中途失败：按上一条执行 `--restore` 或手工步骤并复验；若测试 DLL 导致交互进程启动异常，先删注册表值再重启受影响的测试进程或恢复测试机快照，不手工删除系统目录中的既有 DLL。
- 测试产物与证书清理：删除 `<SELF_DLL>` 部署副本、编译产物 `cskfinit-tool.exe`/`cskfinit.dll`/`cskfhost.exe`、`.obj`/`.lib`/`.exp`、重定向的 `stderr` 日志、临时 `cskf.json` 与 `<BACKUP_REG>`（及派生备份）；测试机受信任存储中的自签测试证书在确认不再需要后按本机证书管理步骤移除。清除测试 shell 临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_DLL_PATH`、`CSKF_SELF_DLL`、`CSKF_VALUE_NAME`、`CSKF_BACKUP_REG`、`CSKF_HOST_EXE`；若为采集临时调整 Sysmon 配置或启用 4657 SACL，按备份恢复原配置并删除采集副本，最后以测试机快照对比确认状态与操作前一致。核对仓库仅保留本卡 Markdown，无二进制、`.reg`、日志或配置残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、错误短码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-241 需求行与交付约定；本次按限制只写卡文件，未改 README 与交接表）。
- [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)（第 197、209 行：AppInit_DLLs 遥测覆盖与 Secure Boot 失效说明）、[Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)（AppInit_DLLs/LoadAppInit_DLLs/AppCertDLLs 只读查询与默认基线）、[检测映射与回滚.md](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)（AppInit 回滚复验命令）。
- [宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md)（第 292–293、406、422–423 行：AppInit_DLLs 与 AppCertDlls 的触发、签名/Secure Boot 条件与未核实说明）、[Sysmon include_dll_injection_at_process_launch.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_dll_injection_at_process_launch.xml)（`T1546.010` 规则标注）、[Sysmon include_windows_app_path_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_app_path_hijack.xml)（`T1546.009` 规则标注）。
- [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)（事件字段、日志判读与规则方向）。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Secure Boot and AppInit DLLs | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/dlls/secure-boot-and-appinit-dlls> | 页面版本以官方站点为准 | 文档 CC BY 4.0 |
| AppInit DLLs in Windows 7 and Windows Server 2008 R2 | Microsoft | <https://learn.microsoft.com/en-us/previous-versions/windows/win32/win7appqual/appinit-dlls-in-windows-7-and-windows-server-2008-r2> | Windows 7/Server 2008 R2 行为说明 | 文档 CC BY 4.0 |
| AppCert DLLs | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/sysinfo/appcert-dlls> | 页面版本以官方站点为准；Win10/11 稳定行为待核实 | 文档 CC BY 4.0 |
| Dynamic-Link Library Entry-Point Function / DllMain | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-entry-point-function> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Registry Functions（`RegSetValueExW`、`RegQueryValueExW`、`RegCreateKeyExW`、`RegDeleteValueW`、`RegDeleteKeyW`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| `WinVerifyTrust` / `WINTRUST_DATA` / `WINTRUST_FILE_INFO` | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Registry command-line utility（`reg export` / `reg import` / `reg query` / `reg delete`） | Microsoft | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/reg> | Windows 7/10/11 自带版本 | 文档 CC BY 4.0 |
| PE Format / `IMAGE_NT_HEADERS64` | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1546.010 AppInit DLLs；T1546.009 AppCert DLLs | The MITRE Corporation | <https://attack.mitre.org/techniques/T1546/010/> ；<https://attack.mitre.org/techniques/T1546/009/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Sysmon RegistryEvent include_dll_injection_at_process_launch.xml / include_windows_app_path_hijack.xml | olafhartong/sysmon-modular（库内归档） | <https://github.com/olafhartong/sysmon-modular> | 库内归档原文；规则标注 `T1546.010` 与 `T1546.009` | 原仓库许可按其 LICENSE（库内归档仅作规则依据） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、注册表路径、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内归档文档与规则遵守其原许可，不构成再授权。文中不包含真实域名、公网地址、令牌、凭据、密钥与真实恶意代码；示例路径、版本号、时间戳与日志均为虚构或隔离靶场占位值。安全启动与签名策略的精确拒绝表现、AppCertDlls 在 Windows 10/11 上的实际加载行为、最小 DLL 导出是否被调用以及具体 Sysmon 事件字段**写卡时未实机核对**，证据状态为 `文档核对`。

取得日期：2026-12-23。


