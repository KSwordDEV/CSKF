# 自备 PE 资源、版本信息与时间戳修整（R-C2X-50）

语言/运行时：C++17（MSVC 19.3x，x64） ｜ 平台与架构：Windows 10 22H2 / Windows 11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.dll`、`bcrypt.dll`（`bcrypt.lib`）；MSVC 19.3x（具体版本以 `cl` 输出为准） ｜ 前提与权限：已授权隔离测试机；对自备 PE 所在目录有读写权限；仅使用自建 Demo 宿主或自备宿主，Sysmon 7/11 按需开启 ｜ 动作：先备份自备 PE，再用 `BeginUpdateResourceW → UpdateResourceW(RT_VERSION/RT_MANIFEST/RT_ICON 与 RT_GROUP_ICON) → EndUpdateResourceW` 修整资源，用 `SetFileTime` 设置创建/访问/写入时间，失败时用备份恢复并输出前后 SHA-256 对照 ｜ 占位符：`<TARGET_EXE>`（另沿用 D02 通用 `<CONFIG_FILE>`，日志默认写 `stderr`、可由 `2>` 重定向到 `<LOG_FILE>`） ｜ 证据状态：文档核对

## 用途与边界

本卡给出单文件 C++17 工具，对**自备或自制 PE**做版本资源、清单、图标组与文件系统时间戳的元数据实验，并输出修改前后的 SHA-256 与 PE 头 `TimeDateStamp` 供对照。宿主来源按 [D07 宿主清单与触发点](宿主清单与触发点.md) 第 2.1 节限定为「自建 Demo 宿主」「自备开发宿主」或按公开接口使用的「合法公开测试宿主」；资源修整必须在签名之前完成，自签与验签流程见规划中的 R-C2X-51（`白加黑/自签签名与校验判读.md`，尚未交付，不建链接）。

边界条件：

- 仅对自备或自制 PE 做元数据实验。禁止修改第三方软件、系统组件、生产机器上的任何可执行文件；不点名、不针对第三方商业软件给出投毒或替换步骤。
- 禁止伪造、改写、冒用他人代码签名或证书；只使用自签测试证书，且不把自建根证书装入生产机器或域信任存储。
- 禁止用本卡规避真实安全产品、隐藏加载链或绕过日志采集；本卡只解释修改后签名与时间戳的可观测判读，不提供绕过判据的做法。
- 任何对已签名 PE 的资源、版本、时间戳或字节修改都会破坏 Authenticode 签名：`WinVerifyTrust` 不再返回 0，`Get-AuthenticodeSignature` 出现哈希不匹配/未签名等状态，Sysmon 7 的 `Signed`、`SignatureStatus`、`Hashes` 随之变化；若存在目录签名，签名判读还会受目录签名影响（见 [D07 第 2.3 节](宿主清单与触发点.md)）。签名后不得再改文件，改了须用自签脚本重签并重新记录哈希。
- 只提交源码与说明，不提交编译产物、测试样本二进制、证书私钥与运行日志；证据状态为 `文档核对`，机制与事件号已对照 Microsoft 官方文档与 D07，未在隔离机实测。

## 调用链关键约定与易错点

### BeginUpdateResourceW 与 UpdateResourceW 的资源定位

`BeginUpdateResourceW(pFileName, bDeleteExistingResources)` 打开目标 PE 的资源更新事务。`bDeleteExistingResources=FALSE` 保留原有资源树，只覆盖本次指定的类型/名称/语言项，是与「先签名、后修整」相反顺序下做单项对照的常用选择；`TRUE` 会先删除文件内全部已有资源（图标、清单、版本、自定义资源一并消失），只适用于从零重建资源树的自备宿主，对已有清单或图标的宿主会造成加载行为与 UAC 表现改变。本卡固定传 `FALSE`。

`UpdateResourceW(hUpdate, lpType, lpName, lpLanguage, lpData, cb)` 的三元组决定覆盖哪一项：

- `lpType` 为资源类型，取 `RT_VERSION`（16）、`RT_MANIFEST`（24）、`RT_ICON`（3）、`RT_GROUP_ICON`（14）等；它们在 `winuser.h` 中由 `MAKEINTRESOURCE(n)` 构造，本质是高位为 0 的整数经指针转换得到的 `LPCWSTR`，不是字符串 `"RT_VERSION"`。自定义类型才传字符串指针。
- `lpName` 为资源名，整数 ID 用 `MAKEINTRESOURCEW(id)` 传入，字符串名用 `L"..."` 传入。`RT_VERSION` 通常为 `MAKEINTRESOURCEW(1)`；EXE 创建进程清单为 `MAKEINTRESOURCEW(1)`（`CREATEPROCESS_MANIFEST_RESOURCE_ID`），隔离感知清单为 `MAKEINTRESOURCEW(2)`；默认图标组为 `MAKEINTRESOURCEW(1)`，成员图标为 `MAKEINTRESOURCEW(1..N)`。
- `lpLanguage` 是 `LANGID`（如 `0x0409` 简英），用 `MAKEINTRESOURCEW(lang_id)` 传入；资源编译器常把版本资源放在 `0x0409`，语言不匹配时会新增一条资源而原有版本资源仍在，导致 `dumpbin /resources` 出现多个版本项。本卡三种模式统一使用 `--lang-id` 指定的同一语言。
- `lpData` / `cb` 为原始资源字节与长度；`RT_VERSION` 必须是 DWORD 对齐的 `VS_VERSION_INFO` 结构，`RT_MANIFEST` 是 UTF-8/UTF-16 XML 字节，`RT_ICON` 是单个 `.ico` 图像条目（`.ico` 容器头不能整体写入 `RT_ICON`）。

### RT_VERSION：VS_VERSION_INFO 二进制结构与版本号字段

`VS_VERSION_INFO` 由三部分组成：固定头（`WORD wLength`、`WORD wValueLength`、`WORD wType`、`WCHAR szKey[]` 即 `L"VS_VERSION_INFO"`）、按 4 字节对齐的 `VS_FIXEDFILEINFO` 值（52 字节，`dwSignature=0xFEEF04BD`）、以及子块 `StringFileInfo` 与 `VarFileInfo`。每个子块遵循同一头格式，且 `wLength` 是从本块起始到子块末尾的总字节数，所有块起始地址相对 `VS_VERSION_INFO` 起点必须 4 字节对齐。

- `dwFileVersionMS/LS` 与 `dwProductVersionMS/LS` 各由两个 16 位整数拼成：`(major<<16)|minor` 与 `(build<<16)|revision`；`StringFileInfo` 中 `FileVersion`、`ProductVersion` 字符串要与这 8 个字节一致，否则资源浏览器显示的字符串与文件属性二进制字段矛盾。
- `StringTable` 的键是 8 位十六进制语言 ID 加 4 位十六进制代码页，如 `040904B0`（`0x0409` + UTF-16LE 代码页 `1200=0x04B0`）；`VarFileInfo/Translation` 的 `DWORD` 低 16 位为语言 ID、高 16 位为代码页，两者须与 `StringTable` 键一致。
- `dwFileOS=VOS_NT_WINDOWS32`、`dwFileType=VFT_APP`、`dwFileFlagsMask=0x3F`、`dwFileFlags=0`；`dwFileDateMS/LS` 本卡置 0，不伪造编译日期。改 `dwFileVersion*` 不改变 PE 头 `TimeDateStamp`，也不改变 Authenticode 签名中的摘要。

### RT_MANIFEST：清单 XML 与执行级别/兼容性

`RT_MANIFEST` 写入的是完整 XML 文档，UTF-8 无 BOM 或 UTF-16 均可；本卡默认生成 `asInvoker` 清单并带 Windows 10/11 `supportedOS` 项，也可由 `--manifest-file` 读取自备 XML（≤64 KiB）。关键易错点：

- `<trustInfo>` 中的 `<requestedExecutionLevel level="asInvoker|highestAvailable|requireAdministrator" uiAccess="false"/>` 决定宿主启动时的 UAC 行为；在自备宿主上把它改为 `requireAdministrator` 会触发提权提示，仅可在隔离机对照，且不能用于绕过 UAC。
- `<compatibility>` 的 `<supportedOS Id="{...}"/>` 影响 Windows 版本兼容 shim；清单中 `assemblyIdentity` 的 `name`、`version`、`processorArchitecture` 须与宿主自洽（x64 用 `amd64`）。
- 带清单的宿主会改变 DLL 解析行为：`.local` 重定向在应用带清单时默认被忽略（见 [D07 第 5.4 节](宿主清单与触发点.md)）；清单 XML 语法错误时加载可能产生 Application 日志 `SideBySide` 错误，宿主启动失败。
- 替换已有清单会覆盖原激活上下文声明，因此只对自备宿主操作，操作前保留备份并核对 `dumpbin /resources`。

### RT_ICON 与 RT_GROUP_ICON 图标组

Windows 加载图标时先读 `RT_GROUP_ICON` 组目录（`GRPICONDIR` 6 字节头 + `GRPICONDIRENTRY` 14 字节数组），再按每条的 `nID` 去取对应的 `RT_ICON` 资源。单写 `RT_ICON` 而不更新组目录，资源管理器仍显示旧图标或解析失败；单写组目录而成员 ID 缺失，图标显示空白。

`.ico` 文件头 `ICONDIR`（`idReserved=0`、`idType=1`、`idCount`）后是 16 字节的 `ICONDIRENTRY` 数组，其中 `dwBytesInRes`、`dwImageOffset` 指向各图像数据；`GRPICONDIRENTRY` 的前 12 字节与 `ICONDIRENTRY` 一致，最后 2 字节改为 `nID`（本卡按 1..N 分配）。图标、清单、版本资源同属资源目录，修改任意一项都会改变文件字节与 Authenticode 摘要。

### EndUpdateResourceW、校验和与签名失效

`EndUpdateResourceW(hUpdate, FALSE)` 提交资源事务并关闭句柄；`TRUE` 放弃全部未提交的 `UpdateResourceW` 更改并关闭句柄。提交后句柄失效，不能再传给 `UpdateResourceW` 或再次调用 `EndUpdateResourceW`。提交中途失败（例如文件被占用、磁盘写失败、只读属性）时，优先调用 `EndUpdateResourceW(h, TRUE)` 丢弃事务，再从备份恢复。

- PE 可选头 `CheckSum` 字段不会由 `UpdateResourceW` 自动重算；资源变动后该文件校验和失效。加载普通 EXE 通常不强制校验该字段，但内核模式组件、部分驱动与校验工具会检查；本卡不改校验和字段，只把它列为静态扫描的「元数据不一致」线索。
- Authenticode 签名覆盖 PE 头、节与资源目录中的哈希计算；任何资源字节变动都会让原签名摘要不再匹配，`WinVerifyTrust` 返回非 0（`0` 才表示受信，不能用 `SUCCEEDED` 判断），`Get-AuthenticodeSignature` 的 `Status` 变为哈希不匹配/未签名等状态（具体值随 Windows 版本与目录签名而异）。要恢复签名状态，只能按顺序「修整资源 → 用自签测试证书重签 → 记录新哈希」，见规划卡 R-C2X-51。

### SetFileTime、FILETIME 换算与 PE TimeDateStamp

`SetFileTime(hFile, lpCreationTime, lpLastAccessTime, lpLastWriteTime)` 设置 NTFS 文件系统上的三个 UTC 时间戳，句柄需有 `FILE_WRITE_ATTRIBUTES` 权限。三个参数均可传 `NULL` 表示保持该项不变；本卡同时设置三项。

- `FILETIME` 是自 1601-01-01T00:00:00Z 起的 100 纳秒间隔数（64 位），`SYSTEMTIME` 是年/月/日/时/分/秒/毫秒的公历分解；`SystemTimeToFileTime` 把 UTC `SYSTEMTIME` 换算为 `FILETIME`，`FileTimeToSystemTime` 作反向换算。不要把本地时区值直接填入 `SYSTEMTIME`，否则 `Get-Item.LastWriteTimeUtc` 与预期相差时区偏移。
- `UpdateResourceW` 提交时会把文件写入时间更新为当前系统时间，因此 `SetFileTime` 必须在 `EndUpdateResourceW(FALSE)` 之后调用，否则会被覆盖。
- PE 头 `TimeDateStamp` 位于 `e_lfanew + 8`（COFF 文件头内），是链接器写入的 32 位 Unix 纪元秒数（自 1970-01-01T00:00:00Z 起，旧工具链可能写入非时间值）。`UpdateResourceW` 与 `SetFileTime` 都不修改该字段，因此把文件系统时间设成与 `TimeDateStamp` 明显不同的日期，就产生「文件时间戳与 PE 头编译时间矛盾」的静态线索。NTFS 的 `LastAccessTime` 在现代 Windows 默认关闭实时更新，且被防病毒扫描、备份或资源管理器读取影响，判读时以 `CreationTimeUtc` 与 `LastWriteTimeUtc` 为主。

### 备份与恢复

操作前把 `<TARGET_EXE>` 复制为同目录 `<TARGET_EXE>.cskf-bak`（`CopyFileW` 的 `bFailIfExists=TRUE`，已存在则拒绝覆盖，避免破坏上一次备份），并核对备份 SHA-256 与原件一致；同时保存原三时间戳与文件属性。任何一步失败时：`EndUpdateResourceW(h, TRUE)` 丢弃未提交事务 → 用备份覆盖目标 → 恢复原三时间戳与属性 → 复验 SHA-256 与原件一致。成功时保留备份供复验，确认无误后在清理阶段删除。

## 配置占位符与日志表

### 配置注入与优先级

按 [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md) 第 2.1、3.2、6.1 节，四层优先级由高到低为：命令行参数 > 环境变量 `CSKF_<NAME>` > JSON 配置文件字段 `<name>` > 编译期默认宏 `CSKF_<NAME>_DEFAULT`。`<TARGET_EXE>` 为本卡扩展占位符，沿用同一合并规则；`<CONFIG_FILE>` 沿用 D02 第 2.4 节定义（入口路径 `--config` > `CSKF_CONFIG` > `./cskf.json`；显式指定但不存在或不可读按 `E_ARG` 退出）。`<TARGET_EXE>` 尚未登记到 D02 第 2 节统一占位符表，登记状态：写卡时回填。

| 占位符/选项 | 类型 | 默认值 | 取值范围与格式 | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_EXE>` | path | 无（须注入） | 自备/自制 PE 路径，相对路径基于当前工作目录；≤260 字符；不含 `..` 段 | `target_exe` | `CSKF_TARGET_EXE` | `CSKF_TARGET_EXE_DEFAULT` |
| `mode` | enum | `version` | `version`、`manifest`、`icon` | `mode` | `CSKF_MODE` | `CSKF_MODE_DEFAULT` |
| `version` | string | `10.0.0.0` | 四段十进制 `a.b.c.d`，每段 0–65535；仅 `version` 模式使用 | `version` | `CSKF_VERSION` | `CSKF_VERSION_DEFAULT` |
| `lang_id` | uint16 | `1033` | 十进制 1–65535（如 `1033`=`0x0409`） | `lang_id`（JSON 数字） | `CSKF_LANG_ID` | `CSKF_LANG_ID_DEFAULT` |
| `timestamp_utc` | string | `""`（不改时间） | `YYYY-MM-DDTHH:MM:SSZ`，UTC；空串表示不改时间戳 | `timestamp_utc` | `CSKF_TIMESTAMP_UTC` | `CSKF_TIMESTAMP_UTC_DEFAULT` |
| `manifest_id` | uint16 | `1` | `1`（创建进程清单）或 `2`（隔离感知清单）；仅 `manifest` 模式 | `manifest_id`（JSON 数字） | `CSKF_MANIFEST_ID` | `CSKF_MANIFEST_ID_DEFAULT` |
| `manifest_file` | path | `""`（用内置清单） | 自备 UTF-8 XML，≤64 KiB；不含 `..` 段；仅 `manifest` 模式 | `manifest_file` | `CSKF_MANIFEST_FILE` | `CSKF_MANIFEST_FILE_DEFAULT` |
| `icon_file` | path | 无（须注入） | 自备 `.ico`，≤4 MiB；不含 `..` 段；仅 `icon` 模式 | `icon_file` | `CSKF_ICON_FILE` | `CSKF_ICON_FILE_DEFAULT` |
| `group_id` | uint16 | `1` | 十进制 1–65535；`RT_GROUP_ICON` 资源 ID；仅 `icon` 模式 | `group_id`（JSON 数字） | `CSKF_GROUP_ID` | `CSKF_GROUP_ID_DEFAULT` |
| `<CONFIG_FILE>` | path | `./cskf.json` | UTF-8 无 BOM JSON 对象，≤1 MiB；显式指定但不存在或不可读按 `E_ARG` 退出 | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` |

JSON 示例（合法 JSON，不含真实地址与凭据；未知字段忽略并在 `WARN` 记一次，不打印字段值）：

```json
{
  "target_exe": "<TARGET_EXE>",
  "mode": "version",
  "version": "10.0.0.0",
  "lang_id": 1033,
  "timestamp_utc": ""
}
```
条件：仅作字段与格式示例，示例版本为四段十进制隔离靶场样例值，不含真实主机、地址与凭据；实际使用时按四层优先级注入自备 PE 的参数，用完删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只在 `WARN` 记一次计数，不打印字段名与字段值。

### 退出码与错误短码

严格对齐 D02 第 5.1 节（0–4）：

| 退出码 | 短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | `--selftest` 只读校验通过；或资源更新、时间戳设置、备份保留与哈希对照全部完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；显式 `--config` 不存在；`<TARGET_EXE>` 缺失、超长或含 `..`；`mode`/`version`/`lang_id`/`timestamp_utc` 格式非法；`icon` 模式缺少 `icon_file`；目标文件不存在（`ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`） |
| 2 | `E_NET` | 本卡无网络操作，不使用该分类 |
| 3 | `E_VERIFY` / `E_JSON` | JSON 语法错误、非 UTF-8、UTF-8 BOM、重复键、顶层非对象；已知字段类型不符；PE 头校验失败；备份已存在或备份哈希与原件不一致；`BeginUpdateResourceW`/`UpdateResourceW`/`EndUpdateResourceW`/`SetFileTime` 返回参数或格式类错误；回滚后哈希不一致 |
| 4 | `E_PERM` | 目标或备份文件读写被拒（`ERROR_ACCESS_DENIED` 等）；目标被占用导致资源更新失败；回滚阶段恢复失败 |

### stderr JSON Lines 字段

每行一个完整 JSON 对象，UTF-8 无 BOM，行尾 `\n`，单条 ≤4 KiB；固定字段每行必出，可选字段不适用时省略，不写 `null`。固定字段与可选字段定义见 D02 第 4.1 节；本卡声明 6 个扩展字段：`mode`、`resource_type`、`sha256_before`、`sha256_after`、`pe_timedatestamp`、`backup_created`（均为本地自备 PE 的元数据，不含真实主机、凭据与密钥；日志不提交入库）。

| 字段 | 类型 | 约束与含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，形如 `2026-12-22T08:00:00.123Z`，带 `Z` |
| `level` | string | `DEBUG`、`INFO`、`WARN`、`ERROR` |
| `component` | string | 固定 `pe-tool` |
| `event` | string | 小写点分：`config.load`、`selftest.pe`、`pe.header`、`pe.backup`、`pe.resource`、`pe.timestamp`、`pe.hash`、`pe.done`、`pe.rollback` |
| `session_id` | string | 本卡无会话上下文，固定 `""` |
| `task_id` | string | 本卡无任务上下文，固定 `""` |
| `rc` | integer | 本条事件结果码，0–4，与本卡退出码分类一致 |
| `msg` | string | 单行中文或英文短句，不含换行，≤256 字符 |
| `err` | string | 可选；错误短码加简短原因，如 `E_VERIFY: PE\\0\\0 signature missing` |
| `mode` | string | 扩展；合并后的 `version`/`manifest`/`icon` |
| `resource_type` | string | 扩展；`RT_VERSION`、`RT_MANIFEST` 或 `RT_ICON+RT_GROUP_ICON`；`--selftest` 时省略 |
| `sha256_before` | string | 扩展；操作前文件 SHA-256，64 位小写十六进制 |
| `sha256_after` | string | 扩展；操作后文件 SHA-256，64 位小写十六进制 |
| `pe_timedatestamp` | integer | 扩展；PE 头 COFF `TimeDateStamp` 的无符号十进制值（Unix 纪元秒），只读 |
| `backup_created` | bool | 扩展；备份是否创建成功，`true`/`false` |

## 代码单元

以下为完整自包含的单文件 C++17 源码，含四层配置合并、`--selftest` 只读 PE 头校验、备份与哈希校验、三种资源更新模式、`SetFileTime` 时间戳设置和失败回滚。

```cpp
// =============================================================================
// 文件：cskf_pe_meta.cpp（单文件 C++17，MSVC x64 编译）
// 用途：仅对已授权隔离测试机的自备/自制 PE 做资源、版本信息与时间戳修整。
// 输入：<TARGET_EXE>、mode、version、lang_id、timestamp_utc、manifest_file、icon_file
//       （命令行 > CSKF_* > JSON > 编译期默认宏，见 D02 第 2.1/3.2/6.1 节）。
// 输出：stderr 上的 JSON Lines（D02 第 4.1 节固定字段 + 本卡 6 个扩展字段）。
// 依赖：Windows SDK 10.0.22621、kernel32.dll、bcrypt.dll（bcrypt.lib）；无第三方库。
// 约束：不写真实地址/凭据/密钥；不修改第三方软件；不伪造他人签名或证书；
//       改资源会使 Authenticode 签名失效，重签见规划卡 R-C2X-51。
// =============================================================================
#include <windows.h>
#include <winnt.h>
#include <bcrypt.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <vector>
#pragma comment(lib, "bcrypt.lib")

// 编译期默认宏留空表示「须运行时注入」，不把占位符真值硬编码进源码。
// 宽字符串宏注入方式见 D02 第 6.1 节：/DCSKF_TARGET_EXE_DEFAULT=\"...\"。
#ifndef CSKF_TARGET_EXE_DEFAULT
#define CSKF_TARGET_EXE_DEFAULT L""
#endif
#ifndef CSKF_MODE_DEFAULT
#define CSKF_MODE_DEFAULT L"version"
#endif
#ifndef CSKF_VERSION_DEFAULT
#define CSKF_VERSION_DEFAULT L"10.0.0.0"
#endif
#ifndef CSKF_LANG_ID_DEFAULT
#define CSKF_LANG_ID_DEFAULT L"1033"
#endif
#ifndef CSKF_TIMESTAMP_UTC_DEFAULT
#define CSKF_TIMESTAMP_UTC_DEFAULT L""
#endif
#ifndef CSKF_MANIFEST_ID_DEFAULT
#define CSKF_MANIFEST_ID_DEFAULT L"1"
#endif
#ifndef CSKF_MANIFEST_FILE_DEFAULT
#define CSKF_MANIFEST_FILE_DEFAULT L""
#endif
#ifndef CSKF_ICON_FILE_DEFAULT
#define CSKF_ICON_FILE_DEFAULT L""
#endif
#ifndef CSKF_GROUP_ID_DEFAULT
#define CSKF_GROUP_ID_DEFAULT L"1"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT L"./cskf.json"
#endif

// winuser.h 资源类型常量：RT_ICON=MAKEINTRESOURCE(3)、RT_GROUP_ICON=MAKEINTRESOURCE(14)、
// RT_VERSION=MAKEINTRESOURCE(16)、RT_MANIFEST=MAKEINTRESOURCE(24)。
// 它们是把整数类型 ID 经 MAKEINTRESOURCE 转换得到的 LPCWSTR，不是文本 "RT_VERSION"。
static constexpr size_t kMaxPathLen = 260;           // 对齐 D02 第 2.1 节 path 上限
static constexpr size_t kMaxConfigBytes = 1024 * 1024;
static constexpr size_t kMaxManifestBytes = 64 * 1024;
static constexpr size_t kMaxIconBytes = 4 * 1024 * 1024;
static constexpr uint32_t kVsSignature = 0xFEEF04BD; // VS_FIXEDFILEINFO.dwSignature
static constexpr uint16_t kCodePageUtf16 = 0x04B0;   // 1200，StringTable 键与 Translation 用

struct Config {
    std::wstring target_exe, mode, version, timestamp_utc, manifest_file, icon_file;
    uint16_t lang_id = 1033, manifest_id = 1, group_id = 1, ver[4] = {1, 0, 0, 0};
};
struct LogExtra {
    std::string mode, resource_type, sha256_before, sha256_after;
    uint32_t pe_ts = 0;
    bool has_pe_ts = false, has_backup = false, backup_created = false;
};
struct JVal { std::wstring s; bool is_num = false; };
struct JObj { std::map<std::wstring, JVal> m; int unknown = 0; };

// 句柄 RAII：提前返回时关闭文件句柄；资源事务未提交时以 fDiscard=TRUE 丢弃全部改动。
struct ScopedFile {
    HANDLE h = INVALID_HANDLE_VALUE;
    ~ScopedFile() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); }
};
struct ScopedResource {
    HANDLE h = nullptr;
    ~ScopedResource() { if (h) (void)EndUpdateResourceW(h, TRUE); }
};

static std::string ToUtf8(const std::wstring& s) {
    if (s.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &out[0], n, nullptr, nullptr);
    return out;
}
static std::string EscapeJson(const std::string& s) {
    // JSON 字符串只转义控制字符、反斜杠与双引号；Windows 路径中的反斜杠必须转义。
    static const char kHex[] = "0123456789abcdef";
    std::string out;
    for (unsigned char c : s) {
        if (c == '\\' || c == '"') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c < 0x20) { out += "\\u00"; out.push_back(kHex[(c >> 4) & 0xF]); out.push_back(kHex[c & 0xF]); }
        else out.push_back(static_cast<char>(c));
    }
    return out;
}
static std::string UtcNowIso8601() {
    FILETIME ft{}; GetSystemTimePreciseAsFileTime(&ft); // Windows 8+，基线为 Windows 10/11
    SYSTEMTIME st{}; FileTimeToSystemTime(&ft, &st);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}
static void Emit(const char* level, const char* event, int rc, const std::string& msg,
                 const char* err = nullptr, const LogExtra& ex = {}) {
    // 固定字段每行必出；可选字段不适用时省略，不写 null（D02 第 4.1 节）。
    std::string line = "{\"ts\":\"" + UtcNowIso8601() + "\",\"level\":\"" + level +
        "\",\"component\":\"pe-tool\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + EscapeJson(msg) + "\"";
    if (err && *err) line += ",\"err\":\"" + EscapeJson(err) + "\"";
    if (!ex.mode.empty()) line += ",\"mode\":\"" + EscapeJson(ex.mode) + "\"";
    if (!ex.resource_type.empty()) line += ",\"resource_type\":\"" + EscapeJson(ex.resource_type) + "\"";
    if (!ex.sha256_before.empty()) line += ",\"sha256_before\":\"" + ex.sha256_before + "\"";
    if (!ex.sha256_after.empty()) line += ",\"sha256_after\":\"" + ex.sha256_after + "\"";
    if (ex.has_pe_ts) line += ",\"pe_timedatestamp\":" + std::to_string(ex.pe_ts);
    if (ex.has_backup) line += ex.backup_created ? ",\"backup_created\":true" : ",\"backup_created\":false";
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
static bool GetEnvW(const wchar_t* name, std::wstring& out) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (n == 0) return false; // 未设置或空值均视为未设置
    std::wstring buf(static_cast<size_t>(n), L'\0');
    DWORD got = GetEnvironmentVariableW(name, &buf[0], n);
    if (got == 0 || got >= n) return false;
    buf.resize(got);
    return !buf.empty();
}
static int MapWin32Error(DWORD e, const char* api, std::string& err) {
    // 按 D02 第 5.1 节把 Win32 错误映射到 0–4 退出码与 E_* 短码。
    const char* code = "E_VERIFY"; int rc = 3;
    if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) { code = "E_NOT_FOUND"; rc = 1; }
    else if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION || e == ERROR_LOCK_VIOLATION) { code = "E_PERM"; rc = 4; }
    err = std::string(code) + ": " + api + " failed, Win32=" + std::to_string(e);
    return rc;
}
static bool IsValidPath(const std::wstring& s) {
    // 拒绝空串、超长与 .. 段，避免把操作引到工作目录之外（对齐 D02 第 2.4 节）。
    return !s.empty() && s.size() <= kMaxPathLen && s.find(L"..") == std::wstring::npos;
}
static bool ParseUint16(const std::wstring& s, uint16_t& out) {
    if (s.empty() || s.size() > 5) return false; // 只接受十进制非负整数 0–65535
    unsigned v = 0;
    for (wchar_t c : s) {
        if (c < L'0' || c > L'9') return false;
        v = v * 10 + static_cast<unsigned>(c - L'0');
        if (v > 65535) return false;
    }
    out = static_cast<uint16_t>(v);
    return true;
}
static bool ParseVersion(const std::wstring& s, uint16_t out[4]) {
    // 四段 a.b.c.d，每段与 VS_FIXEDFILEINFO 的一个 WORD 对应。
    size_t start = 0;
    for (int i = 0; i < 4; ++i) {
        size_t dot = s.find(L'.', start);
        if ((dot == std::wstring::npos) != (i == 3)) return false;
        if (!ParseUint16(s.substr(start, (dot == std::wstring::npos ? s.size() : dot) - start), out[i])) return false;
        if (dot == std::wstring::npos) break;
        start = dot + 1;
    }
    return true;
}
static bool ParseTimestampUtc(const std::wstring& s, FILETIME& ft) {
    // 严格格式 YYYY-MM-DDTHH:MM:SSZ（20 字符）：UTC SYSTEMTIME 经 SystemTimeToFileTime
    // 换算为 FILETIME（自 1601-01-01Z 起的 100 ns 间隔数）；非法日期返回 FALSE。
    if (s.size() != 20 || s[4] != L'-' || s[7] != L'-' || s[10] != L'T' ||
        s[13] != L':' || s[16] != L':' || s[19] != L'Z') return false;
    int p[14] = {};
    for (int k = 0; k < 14; ++k) {
        size_t idx = k < 4 ? static_cast<size_t>(k) : k < 6 ? static_cast<size_t>(k + 1)
                   : k < 8 ? static_cast<size_t>(k + 2) : k < 10 ? static_cast<size_t>(k + 3)
                   : k < 12 ? static_cast<size_t>(k + 4) : static_cast<size_t>(k + 5);
        if (s[idx] < L'0' || s[idx] > L'9') return false;
        p[k] = s[idx] - L'0';
    }
    SYSTEMTIME st{};
    st.wYear = static_cast<WORD>(p[0] * 1000 + p[1] * 100 + p[2] * 10 + p[3]);
    st.wMonth = static_cast<WORD>(p[4] * 10 + p[5]);
    st.wDay = static_cast<WORD>(p[6] * 10 + p[7]);
    st.wHour = static_cast<WORD>(p[8] * 10 + p[9]);
    st.wMinute = static_cast<WORD>(p[10] * 10 + p[11]);
    st.wSecond = static_cast<WORD>(p[12] * 10 + p[13]);
    return SystemTimeToFileTime(&st, &ft) != FALSE;
}

// 最小 JSON 对象扫描器：BOM/非 UTF-8/语法错/重复键 → E_JSON(3)；已知字段类型不符 → E_VERIFY(3)。
static bool JHex4(const std::wstring& s, size_t& i, unsigned& cp) {
    cp = 0;
    if (i + 4 > s.size()) return false;
    for (int k = 0; k < 4; ++k) {
        wchar_t h = s[i++]; cp <<= 4;
        if (h >= L'0' && h <= L'9') cp |= static_cast<unsigned>(h - L'0');
        else if (h >= L'a' && h <= L'f') cp |= static_cast<unsigned>(h - L'a' + 10);
        else if (h >= L'A' && h <= L'F') cp |= static_cast<unsigned>(h - L'A' + 10);
        else return false;
    }
    return true;
}
static bool JStr(const std::wstring& s, size_t& i, std::wstring& out) {
    if (i >= s.size() || s[i] != L'"') return false;
    out.clear();
    for (++i; i < s.size();) {
        wchar_t c = s[i++];
        if (c == L'"') return true;
        if (static_cast<unsigned>(c) < 0x20) return false;
        if (c != L'\\') { out.push_back(c); continue; }
        if (i >= s.size()) return false;
        wchar_t e = s[i++];
        switch (e) {
        case L'"': case L'\\': case L'/': out.push_back(e); break;
        case L'b': out.push_back(L'\b'); break;
        case L'f': out.push_back(L'\f'); break;
        case L'n': out.push_back(L'\n'); break;
        case L'r': out.push_back(L'\r'); break;
        case L't': out.push_back(L'\t'); break;
        case L'u': {
            unsigned cp = 0;
            if (!JHex4(s, i, cp)) return false;
            out.push_back(static_cast<wchar_t>(cp));
            if (cp >= 0xD800 && cp <= 0xDBFF && i + 6 <= s.size() && s[i] == L'\\' && s[i + 1] == L'u') {
                size_t save = i; i += 2; unsigned low = 0;
                if (JHex4(s, i, low) && low >= 0xDC00 && low <= 0xDFFF) out.push_back(static_cast<wchar_t>(low));
                else i = save;
            }
            break;
        }
        default: return false;
        }
    }
    return false; // 字符串未闭合
}
static bool JSkip(const std::wstring& s, size_t& i) {
    // 未知字段的值跳过，不解析内容也不打印值（D02 第 4.3 节脱敏要求）。
    while (i < s.size() && (s[i] == L' ' || s[i] == L'\t' || s[i] == L'\r' || s[i] == L'\n')) ++i;
    if (i >= s.size()) return false;
    if (s[i] == L'"') { std::wstring tmp; return JStr(s, i, tmp); }
    if (s[i] == L'{' || s[i] == L'[') {
        wchar_t open = s[i], close = (open == L'{') ? L'}' : L']';
        int depth = 0;
        for (; i < s.size();) {
            if (s[i] == L'"') { std::wstring tmp; if (!JStr(s, i, tmp)) return false; continue; }
            if (s[i] == open) { ++depth; ++i; }
            else if (s[i] == close) { --depth; ++i; if (depth == 0) return true; }
            else ++i;
        }
        return false;
    }
    size_t start = i;
    if (s[i] == L'-') ++i;
    while (i < s.size() && s[i] >= L'0' && s[i] <= L'9') ++i;
    if (i < s.size() && s[i] == L'.') { ++i; while (i < s.size() && s[i] >= L'0' && s[i] <= L'9') ++i; }
    if (i < s.size() && (s[i] == L'e' || s[i] == L'E')) {
        ++i; if (i < s.size() && (s[i] == L'+' || s[i] == L'-')) ++i;
        while (i < s.size() && s[i] >= L'0' && s[i] <= L'9') ++i;
    }
    if (i > start) return true;
    for (const wchar_t* lit : { L"true", L"false", L"null" }) {
        size_t n = std::wcslen(lit);
        if (s.compare(i, n, lit) == 0) { i += n; return true; }
    }
    return false;
}
static int ParseJson(const std::wstring& t, JObj& o, std::string& err) {
    size_t i = 0;
    auto ws = [&]() { while (i < t.size() && (t[i] == L' ' || t[i] == L'\t' || t[i] == L'\r' || t[i] == L'\n')) ++i; };
    ws();
    if (i >= t.size() || t[i] != L'{') { err = "E_JSON: top level is not an object"; return 3; }
    for (++i;;) {
        ws();
        if (i < t.size() && t[i] == L'}') { ++i; break; }
        std::wstring key;
        if (!JStr(t, i, key) || o.m.count(key)) { err = "E_JSON: invalid or duplicate key"; return 3; }
        ws();
        if (i >= t.size() || t[i] != L':') { err = "E_JSON: missing colon"; return 3; }
        ws();
        JVal v;
        if (i < t.size() && t[i] == L'"') { if (!JStr(t, i, v.s)) { err = "E_JSON: invalid string"; return 3; } }
        else if (i < t.size() && t[i] >= L'0' && t[i] <= L'9') {
            size_t start = i;
            while (i < t.size() && t[i] >= L'0' && t[i] <= L'9') ++i;
            if (i < t.size() && (t[i] == L'.' || t[i] == L'e' || t[i] == L'E')) { err = "E_VERIFY: expected integer"; return 3; }
            v.s = t.substr(start, i - start); v.is_num = true;
        } else if (JSkip(t, i)) { ++o.unknown; }
        else { err = "E_JSON: invalid value"; return 3; }
        o.m[key] = v; // 已知字段按值类型由调用方校验，未知字段计数不打印其值
        ws();
        if (i >= t.size()) { err = "E_JSON: unexpected end of object"; return 3; }
        if (t[i] == L',') { ++i; continue; }
        if (t[i] == L'}') { ++i; break; }
        err = "E_JSON: expected comma or closing brace"; return 3;
    }
    ws();
    if (i != t.size()) { err = "E_JSON: trailing content after object"; return 3; }
    return 0;
}
static int LoadConfig(const std::wstring& path, bool required, JObj& o, std::string& err) {
    // 显式指定的路径不存在按 E_ARG(1)；默认路径不存在时跳过文件层（D02 第 3.2 节）。
    std::ifstream f(path, std::ios::binary);
    if (!f) { if (required) { err = "E_ARG: explicit --config path not readable"; return 1; } return 0; }
    std::string bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (bytes.size() > kMaxConfigBytes) { err = "E_JSON: config exceeds 1 MiB"; return 3; }
    if (bytes.size() >= 3 && static_cast<unsigned char>(bytes[0]) == 0xEF &&
        static_cast<unsigned char>(bytes[1]) == 0xBB && static_cast<unsigned char>(bytes[2]) == 0xBF) {
        err = "E_JSON: UTF-8 BOM is not allowed"; return 3;
    }
    int wlen = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(), static_cast<int>(bytes.size()), nullptr, 0);
    if (wlen <= 0) { err = "E_JSON: invalid UTF-8"; return 3; }
    std::wstring text(static_cast<size_t>(wlen), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(), static_cast<int>(bytes.size()), &text[0], wlen);
    return ParseJson(text, o, err);
}
static int ParseCli(int argc, wchar_t** argv, std::map<std::wstring, std::wstring>& opts, std::string& err) {
    // 未知参数、缺值按 E_ARG(1) 退出；--selftest 无值。
    static const wchar_t* kValOpts[] = { L"--config", L"--target-exe", L"--mode", L"--version",
        L"--lang-id", L"--timestamp-utc", L"--manifest-id", L"--manifest-file", L"--icon-file", L"--group-id" };
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        if (a == L"--selftest") { opts[a] = L"1"; continue; }
        bool ok = false;
        for (const wchar_t* k : kValOpts) if (a == k) { ok = true; break; }
        if (!ok) { err = "E_ARG: unknown argument " + ToUtf8(a); return 1; }
        if (i + 1 >= argc) { err = "E_ARG: missing value for " + ToUtf8(a); return 1; }
        opts[a] = argv[++i];
    }
    return 0;
}
static void Merge(const std::map<std::wstring, std::wstring>& opts, const wchar_t* opt,
                  const wchar_t* env_name, const wchar_t* json_key, const std::wstring& macro_val,
                  const JObj& jv, std::wstring& dst) {
    // 四层优先级：命令行 > 环境变量 > JSON 字段 > 编译期默认宏。
    auto oc = opts.find(opt);
    std::wstring ev;
    auto jt = jv.m.find(json_key);
    if (oc != opts.end()) dst = oc->second;
    else if (GetEnvW(env_name, ev)) dst = ev;
    else if (jt != jv.m.end()) dst = jt->second.s;
    else dst = macro_val;
}

// -----------------------------------------------------------------------------
// Win32 只读校验与哈希：--selftest 只走 ValidatePeHeader，不写任何文件。
// -----------------------------------------------------------------------------
static bool ReadAt(HANDLE h, LONGLONG off, void* dst, DWORD len) {
    LARGE_INTEGER li{}; li.QuadPart = off;
    if (!SetFilePointerEx(h, li, nullptr, FILE_BEGIN)) return false;
    DWORD got = 0;
    return ReadFile(h, dst, len, &got, nullptr) && got == len;
}
static int ValidatePeHeader(const std::wstring& path, uint32_t& timestamp, std::string& err) {
    // 只读检查：MZ → e_lfanew 边界 → "PE\0\0" → COFF 头 → OptionalHeader 魔数。
    // TimeDateStamp 位于 e_lfanew + 8，本函数不修改文件，也不改该字段。
    ScopedFile fh;
    fh.h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (fh.h == INVALID_HANDLE_VALUE) return MapWin32Error(GetLastError(), "CreateFileW", err);
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(fh.h, &size) || size.QuadPart < 64) { err = "E_VERIFY: file too small for PE header"; return 3; }
    IMAGE_DOS_HEADER dos{};
    if (!ReadAt(fh.h, 0, &dos, sizeof(dos)) || dos.e_magic != IMAGE_DOS_SIGNATURE) { err = "E_VERIFY: MZ signature missing"; return 3; }
    if (dos.e_lfanew < 0x40 || static_cast<unsigned long long>(dos.e_lfanew) + 24ULL > static_cast<unsigned long long>(size.QuadPart)) {
        err = "E_VERIFY: e_lfanew out of range"; return 3;
    }
    DWORD nt_sig = 0; IMAGE_FILE_HEADER coff{};
    if (!ReadAt(fh.h, dos.e_lfanew, &nt_sig, 4) || !ReadAt(fh.h, dos.e_lfanew + 4, &coff, sizeof(coff))) {
        err = "E_VERIFY: cannot read COFF header"; return 3;
    }
    if (nt_sig != IMAGE_NT_SIGNATURE) { err = "E_VERIFY: PE\\0\\0 signature missing"; return 3; }
    if (coff.SizeOfOptionalHeader < 2 ||
        static_cast<unsigned long long>(dos.e_lfanew) + 24ULL + coff.SizeOfOptionalHeader > static_cast<unsigned long long>(size.QuadPart)) {
        err = "E_VERIFY: optional header truncated"; return 3;
    }
    uint16_t magic = 0;
    if (!ReadAt(fh.h, dos.e_lfanew + 24, &magic, 2) ||
        (magic != IMAGE_NT_OPTIONAL_HDR32_MAGIC && magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)) {
        err = "E_VERIFY: unknown optional header magic"; return 3;
    }
    timestamp = coff.TimeDateStamp;
    return 0;
}
static int ReadFileBytes(const std::wstring& path, size_t max_bytes, std::vector<unsigned char>& out,
                         std::string& err, const char* api) {
    ScopedFile fh;
    fh.h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (fh.h == INVALID_HANDLE_VALUE) return MapWin32Error(GetLastError(), api, err);
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(fh.h, &sz)) return MapWin32Error(GetLastError(), "GetFileSizeEx", err);
    if (sz.QuadPart < 0 || static_cast<unsigned long long>(sz.QuadPart) > max_bytes) { err = "E_VERIFY: file exceeds size limit"; return 3; }
    out.resize(static_cast<size_t>(sz.QuadPart));
    for (size_t off = 0; off < out.size();) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - off, 1 << 20)), got = 0;
        if (!ReadFile(fh.h, out.data() + off, want, &got, nullptr)) return MapWin32Error(GetLastError(), "ReadFile", err);
        if (got == 0) { err = "E_VERIFY: unexpected EOF"; return 3; }
        off += got;
    }
    return 0;
}
static int GetFileTimes(const std::wstring& path, FILETIME& c, FILETIME& a, FILETIME& w, std::string& err) {
    ScopedFile fh;
    fh.h = CreateFileW(path.c_str(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (fh.h == INVALID_HANDLE_VALUE) return MapWin32Error(GetLastError(), "CreateFileW(times)", err);
    if (!GetFileTime(fh.h, &c, &a, &w)) return MapWin32Error(GetLastError(), "GetFileTime", err);
    return 0;
}
static int SetFileTimes(const std::wstring& path, const FILETIME& c, const FILETIME& a, const FILETIME& w, std::string& err) {
    // SetFileTime 三个参数分别设置创建/访问/写入时间；句柄需要 FILE_WRITE_ATTRIBUTES。
    ScopedFile fh;
    fh.h = CreateFileW(path.c_str(), FILE_WRITE_ATTRIBUTES, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (fh.h == INVALID_HANDLE_VALUE) return MapWin32Error(GetLastError(), "CreateFileW(times)", err);
    if (!SetFileTime(fh.h, &c, &a, &w)) return MapWin32Error(GetLastError(), "SetFileTime", err);
    return 0;
}
static int Sha256File(const std::wstring& path, std::string& hex) {
    // bcrypt.dll 计算 SHA-256，用于备份核对与前后哈希对照。
    struct Ctx {
        BCRYPT_ALG_HANDLE alg = nullptr; BCRYPT_HASH_HANDLE hash = nullptr;
        ~Ctx() { if (hash) BCryptDestroyHash(hash); if (alg) BCryptCloseAlgorithmProvider(alg, 0); }
    } ctx;
    hex.clear();
    if (BCryptOpenAlgorithmProvider(&ctx.alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0 ||
        BCryptCreateHash(ctx.alg, &ctx.hash, nullptr, 0, nullptr, 0, 0) < 0) return 3;
    ScopedFile fh;
    fh.h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (fh.h == INVALID_HANDLE_VALUE) { std::string tmp; return MapWin32Error(GetLastError(), "CreateFileW(hash)", tmp); }
    unsigned char buf[65536];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(fh.h, buf, sizeof(buf), &got, nullptr)) return 3;
        if (got == 0) break;
        if (BCryptHashData(ctx.hash, buf, got, 0) < 0) return 3;
    }
    unsigned char digest[32] = {}; ULONG written = 0;
    if (BCryptFinishHash(ctx.hash, digest, sizeof(digest), 0) < 0) return 3;
    static const char kHex[] = "0123456789abcdef";
    for (unsigned char b : digest) { hex.push_back(kHex[(b >> 4) & 0xF]); hex.push_back(kHex[b & 0xF]); }
    return 0;
}

// -----------------------------------------------------------------------------
// RT_VERSION：VS_VERSION_INFO 二进制构建器。每个块以
// wLength(2)+wValueLength(2)+wType(2)+szKey(UTF-16LE+NUL) 起始，随后 4 字节对齐放
// Value 与子块；wLength 为从本块起点到末尾的总字节数（相对根块起点对齐）。
// -----------------------------------------------------------------------------
class VerBuf {
public:
    std::vector<unsigned char> b;
    void U16(uint16_t v) { b.push_back(v & 0xFF); b.push_back((v >> 8) & 0xFF); }
    void U32(uint32_t v) { for (int k = 0; k < 4; ++k) b.push_back((v >> (8 * k)) & 0xFF); }
    void Align4() { while (b.size() % 4) b.push_back(0); }
    void Wstr(const std::wstring& s) { for (wchar_t c : s) U16(static_cast<uint16_t>(c)); U16(0); }
    void Bytes(const void* p, size_t n) {
        const unsigned char* q = static_cast<const unsigned char*>(p);
        b.insert(b.end(), q, q + n);
    }
    size_t Begin(uint16_t value_len, uint16_t type, const wchar_t* key) {
        Align4(); size_t start = b.size();
        U16(0); U16(value_len); U16(type); Wstr(std::wstring(key)); Align4();
        return start;
    }
    void End(size_t start) {
        size_t len = b.size() - start; // 超限截断为 0xFFFF，调用方用根块长度校验发现
        uint16_t v = (len > 0xFFFF) ? 0xFFFF : static_cast<uint16_t>(len);
        b[start] = v & 0xFF; b[start + 1] = (v >> 8) & 0xFF;
    }
};
static std::vector<unsigned char> BuildVersionBlob(const std::wstring& desc,
                                                    const std::wstring& name,
                                                    const std::wstring& version_text,
                                                    const uint16_t ver[4], uint16_t lang_id) {
    // VS_FIXEDFILEINFO：dwFileVersionMS/LS 与 dwProductVersionMS/LS 按 (hi<<16)|lo 拼 4 个 WORD。
    VS_FIXEDFILEINFO ffi{};
    ffi.dwSignature = kVsSignature;
    ffi.dwStrucVersion = 0x00010000;
    ffi.dwFileVersionMS = (static_cast<DWORD>(ver[0]) << 16) | ver[1];
    ffi.dwFileVersionLS = (static_cast<DWORD>(ver[2]) << 16) | ver[3];
    ffi.dwProductVersionMS = ffi.dwFileVersionMS;
    ffi.dwProductVersionLS = ffi.dwFileVersionLS;
    ffi.dwFileFlagsMask = 0x3F; ffi.dwFileFlags = 0;
    ffi.dwFileOS = VOS_NT_WINDOWS32; ffi.dwFileType = VFT_APP; ffi.dwFileSubtype = VFT2_UNKNOWN;
    ffi.dwFileDateMS = 0; ffi.dwFileDateLS = 0; // 不伪造编译日期

    VerBuf v;
    size_t root = v.Begin(static_cast<uint16_t>(sizeof(ffi)), 0, L"VS_VERSION_INFO");
    v.Bytes(&ffi, sizeof(ffi)); // 52 字节，天然 4 字节对齐
    wchar_t table_key[16] = {};
    std::swprintf(table_key, 16, L"%04X04B0", static_cast<unsigned>(lang_id)); // 如 040904B0
    size_t sfi = v.Begin(0, 1, L"StringFileInfo");
    size_t st = v.Begin(0, 1, table_key);
    struct Pair { const wchar_t* key; std::wstring val; };
    std::vector<Pair> strings = {
        { L"CompanyName", L"CSKF Lab" }, { L"FileDescription", desc },
        { L"FileVersion", version_text }, { L"InternalName", name },
        { L"OriginalFilename", name }, { L"LegalCopyright", L"CSKF Lab self-made test sample" },
        { L"ProductVersion", version_text }
    };
    for (const auto& p : strings) {
        // 字符串块 wValueLength 含结尾 NUL，wType=1 表示文本。
        size_t e = v.Begin(static_cast<uint16_t>((p.val.size() + 1) * sizeof(wchar_t)), 1, p.key);
        v.Wstr(p.val); v.End(e);
    }
    v.End(st); v.End(sfi);
    size_t vfi = v.Begin(0, 1, L"VarFileInfo");
    size_t var = v.Begin(4, 0, L"Translation"); // 低 16 位 LANGID，高 16 位代码页，须与 StringTable 键一致
    v.U32((static_cast<uint32_t>(kCodePageUtf16) << 16) | lang_id);
    v.End(var); v.End(vfi); v.End(root);
    return v.b;
}

// -----------------------------------------------------------------------------
// RT_MANIFEST：最小自备宿主清单（UTF-8 无 BOM，asInvoker + Windows 10/11 兼容项）
// -----------------------------------------------------------------------------
static std::vector<unsigned char> BuildDefaultManifest() {
    const char* xml =
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>\r\n"
        "<assembly xmlns=\"urn:schemas-microsoft-com:asm.v1\" manifestVersion=\"1.0\">\r\n"
        "  <assemblyIdentity version=\"10.0.0.0\" processorArchitecture=\"amd64\""
        " name=\"CSKF.Lab.SelfMade\" type=\"win32\"/>\r\n"
        "  <trustInfo xmlns=\"urn:schemas-microsoft-com:asm.v3\">\r\n"
        "    <security><requestedPrivileges>\r\n"
        "      <requestedExecutionLevel level=\"asInvoker\" uiAccess=\"false\"/>\r\n"
        "    </requestedPrivileges></security>\r\n"
        "  </trustInfo>\r\n"
        "  <compatibility xmlns=\"urn:schemas-microsoft-com:compatibility.v1\">\r\n"
        "    <application>\r\n"
        "      <supportedOS Id=\"{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}\"/>\r\n"
        "    </application>\r\n"
        "  </compatibility>\r\n"
        "</assembly>\r\n";
    return std::vector<unsigned char>(xml, xml + std::strlen(xml));
}
static bool CheckManifestXml(const std::vector<unsigned char>& blob) {
    // 基本结构检查，不替代 Windows 清单解析器；语法错误会在启动时产生 SideBySide 事件。
    size_t off = (blob.size() >= 3 && blob[0] == 0xEF && blob[1] == 0xBB && blob[2] == 0xBF) ? 3 : 0;
    if (blob.size() <= off) return false;
    std::string text(reinterpret_cast<const char*>(blob.data() + off), blob.size() - off);
    return text.find("<assembly") != std::string::npos && text.find("</assembly>") != std::string::npos;
}

// -----------------------------------------------------------------------------
// RT_ICON / RT_GROUP_ICON：ICONDIR(6B)+ICONDIRENTRY(16B) → 逐项 RT_ICON +
// GRPICONDIRENTRY(前 12B + nID 2B) 组目录；nID 必须与成员 RT_ICON 的 ID 对应。
// -----------------------------------------------------------------------------
static int ParseIco(const std::vector<unsigned char>& ico,
                    std::vector<std::pair<uint16_t, std::vector<unsigned char>>>& pieces,
                    std::vector<unsigned char>& group, std::string& err) {
    auto rd16 = [](const unsigned char* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); };
    auto rd32 = [](const unsigned char* p) {
        return static_cast<uint32_t>(p[0]) | (static_cast<uint32_t>(p[1]) << 8) |
               (static_cast<uint32_t>(p[2]) << 16) | (static_cast<uint32_t>(p[3]) << 24);
    };
    auto wr16 = [](std::vector<unsigned char>& out, uint16_t v) { out.push_back(v & 0xFF); out.push_back((v >> 8) & 0xFF); };
    if (ico.size() < 6 || rd16(&ico[0]) != 0 || rd16(&ico[2]) != 1) { err = "E_VERIFY: invalid ICONDIR header"; return 3; }
    uint16_t count = rd16(&ico[4]);
    if (count == 0 || count > 255 || 6ULL + 16ULL * count > ico.size()) { err = "E_VERIFY: invalid ICONDIRENTRYCount"; return 3; }
    group = { 0, 0, 1, 0 }; wr16(group, count);
    for (uint16_t i = 0; i < count; ++i) {
        const unsigned char* e = &ico[6 + 16 * i];
        uint32_t n = rd32(e + 8), off = rd32(e + 12);
        if (n == 0 || static_cast<uint64_t>(off) + n > ico.size()) { err = "E_VERIFY: ICONDIRENTRY offset/size out of range"; return 3; }
        uint16_t id = static_cast<uint16_t>(i + 1);
        pieces.push_back({ id, std::vector<unsigned char>(ico.begin() + off, ico.begin() + off + n) });
        group.insert(group.end(), e, e + 12); wr16(group, id); // 组目录 nID 指向 RT_ICON
    }
    return 0;
}

// 资源更新事务：bDeleteExistingResources=FALSE 保留宿主原有资源，只覆盖指定项。
static int UpdatePeResources(const Config& cfg, const std::wstring& target,
                             const std::wstring& target_base, std::string& resource_type, std::string& err) {
    ScopedResource rh;
    rh.h = BeginUpdateResourceW(target.c_str(), FALSE);
    if (!rh.h) return MapWin32Error(GetLastError(), "BeginUpdateResourceW", err);
    const WORD lang = static_cast<WORD>(cfg.lang_id); // LANGID 经 MAKEINTRESOURCEW 传入
    BOOL ok = FALSE;
    const char* api = "UpdateResourceW";
    if (cfg.mode == L"version") {
        std::wstring stem = target_base, desc = target_base + L" (CSKF self-made)";
        size_t dot = stem.find_last_of(L'.');
        if (dot != std::wstring::npos) stem = stem.substr(0, dot);
        std::vector<unsigned char> blob = BuildVersionBlob(desc, stem, cfg.version, cfg.ver, cfg.lang_id);
        uint16_t root_len = blob.size() >= 2 ? static_cast<uint16_t>(blob[0] | (blob[1] << 8)) : 0;
        if (blob.size() < 4 || blob.size() > 0xFFFF || (blob.size() % 4) != 0 || root_len != blob.size()) {
            err = "E_VERIFY: VS_VERSION_INFO size invalid"; return 3;
        }
        // RT_VERSION 名称通常为 MAKEINTRESOURCEW(1)，语言须与 StringTable/Translation 一致。
        ok = UpdateResourceW(rh.h, RT_VERSION, MAKEINTRESOURCEW(1), lang, blob.data(), static_cast<DWORD>(blob.size()));
        resource_type = "RT_VERSION";
    } else if (cfg.mode == L"manifest") {
        std::vector<unsigned char> blob;
        if (!cfg.manifest_file.empty()) {
            int r = ReadFileBytes(cfg.manifest_file, kMaxManifestBytes, blob, err, "ReadFile(manifest)");
            if (r != 0) return r;
            if (!CheckManifestXml(blob)) { err = "E_VERIFY: manifest XML lacks <assembly>"; return 3; }
        } else blob = BuildDefaultManifest();
        // ID 1=CREATEPROCESS_MANIFEST_RESOURCE_ID，ID 2=ISOLATIONAWARE_MANIFEST_RESOURCE_ID。
        ok = UpdateResourceW(rh.h, RT_MANIFEST, MAKEINTRESOURCEW(cfg.manifest_id), lang, blob.data(), static_cast<DWORD>(blob.size()));
        resource_type = "RT_MANIFEST";
    } else {
        std::vector<unsigned char> ico;
        int r = ReadFileBytes(cfg.icon_file, kMaxIconBytes, ico, err, "ReadFile(icon)");
        if (r != 0) return r;
        std::vector<std::pair<uint16_t, std::vector<unsigned char>>> pieces;
        std::vector<unsigned char> group;
        r = ParseIco(ico, pieces, group, err);
        if (r != 0) return r;
        for (const auto& p : pieces) {
            ok = UpdateResourceW(rh.h, RT_ICON, MAKEINTRESOURCEW(p.first), lang,
                                 const_cast<unsigned char*>(p.second.data()), static_cast<DWORD>(p.second.size()));
            if (!ok) { api = "UpdateResourceW(RT_ICON)"; break; }
        }
        if (ok) {
            ok = UpdateResourceW(rh.h, RT_GROUP_ICON, MAKEINTRESOURCEW(cfg.group_id), lang,
                                 group.data(), static_cast<DWORD>(group.size()));
            api = "UpdateResourceW(RT_GROUP_ICON)";
        }
        resource_type = "RT_ICON+RT_GROUP_ICON";
    }
    if (!ok) return MapWin32Error(GetLastError(), api, err);
    // fDiscard=FALSE 提交并关闭句柄；提交后句柄失效，返回 FALSE 由外层从备份恢复。
    if (!EndUpdateResourceW(rh.h, FALSE)) {
        DWORD e = GetLastError();
        rh.h = nullptr; // 句柄已失效，RAII 不再调用 TRUE
        return MapWin32Error(e, "EndUpdateResourceW", err);
    }
    rh.h = nullptr;
    return 0;
}
static int RestoreFromBackup(const std::wstring& target, const std::wstring& backup,
                             const FILETIME& c, const FILETIME& a, const FILETIME& w,
                             DWORD orig_attr, const std::string& expect_hash, std::string& err) {
    // 失败回滚：备份覆盖目标 → 恢复三时间戳与属性 → 复验 SHA-256 与原件一致。
    if (orig_attr != INVALID_FILE_ATTRIBUTES && (orig_attr & FILE_ATTRIBUTE_READONLY))
        (void)SetFileAttributesW(target.c_str(), orig_attr & ~FILE_ATTRIBUTE_READONLY);
    if (!CopyFileW(backup.c_str(), target.c_str(), FALSE))
        return MapWin32Error(GetLastError(), "CopyFileW(rollback)", err);
    if (orig_attr != INVALID_FILE_ATTRIBUTES) (void)SetFileAttributesW(target.c_str(), orig_attr);
    int r = SetFileTimes(target, c, a, w, err);
    if (r != 0) return r;
    std::string now;
    if (Sha256File(target, now) != 0 || now != expect_hash) { err = "E_VERIFY: rollback hash mismatch"; return 3; }
    return 0;
}

int wmain(int argc, wchar_t** argv) {
    std::map<std::wstring, std::wstring> opts;
    std::string err;
    int rc = ParseCli(argc, argv, opts, err);
    if (rc != 0) { Emit("ERROR", "config.load", 1, "command line parsing failed", err.c_str()); return 1; }

    // 配置入口路径按 --config > CSKF_CONFIG > 编译默认 ./cskf.json 解析。
    std::wstring env_config, config_path = CSKF_CONFIG_DEFAULT;
    if (GetEnvW(L"CSKF_CONFIG", env_config)) config_path = env_config;
    if (opts.count(L"--config")) config_path = opts[L"--config"];
    JObj jv;
    rc = LoadConfig(config_path, opts.count(L"--config") > 0, jv, err);
    if (rc != 0) { Emit("ERROR", "config.load", rc, "config file loading failed", err.c_str()); return rc; }
    if (jv.unknown > 0) Emit("WARN", "config.load", 0, "unknown JSON fields ignored (values not logged)");

    Config cfg;
    std::wstring lang_s, manifest_id_s, group_id_s;
    Merge(opts, L"--target-exe", L"CSKF_TARGET_EXE", L"target_exe", CSKF_TARGET_EXE_DEFAULT, jv, cfg.target_exe);
    Merge(opts, L"--mode", L"CSKF_MODE", L"mode", CSKF_MODE_DEFAULT, jv, cfg.mode);
    Merge(opts, L"--version", L"CSKF_VERSION", L"version", CSKF_VERSION_DEFAULT, jv, cfg.version);
    Merge(opts, L"--lang-id", L"CSKF_LANG_ID", L"lang_id", CSKF_LANG_ID_DEFAULT, jv, lang_s);
    Merge(opts, L"--timestamp-utc", L"CSKF_TIMESTAMP_UTC", L"timestamp_utc", CSKF_TIMESTAMP_UTC_DEFAULT, jv, cfg.timestamp_utc);
    Merge(opts, L"--manifest-id", L"CSKF_MANIFEST_ID", L"manifest_id", CSKF_MANIFEST_ID_DEFAULT, jv, manifest_id_s);
    Merge(opts, L"--manifest-file", L"CSKF_MANIFEST_FILE", L"manifest_file", CSKF_MANIFEST_FILE_DEFAULT, jv, cfg.manifest_file);
    Merge(opts, L"--icon-file", L"CSKF_ICON_FILE", L"icon_file", CSKF_ICON_FILE_DEFAULT, jv, cfg.icon_file);
    Merge(opts, L"--group-id", L"CSKF_GROUP_ID", L"group_id", CSKF_GROUP_ID_DEFAULT, jv, group_id_s);
    LogExtra ex; ex.mode = ToUtf8(cfg.mode); ex.has_backup = true;

    // 合并后统一校验：不合法按 E_ARG(1) 退出，不触碰目标文件。
    bool num_ok = ParseUint16(lang_s, cfg.lang_id) && cfg.lang_id != 0 &&
                  ParseUint16(manifest_id_s, cfg.manifest_id) && (cfg.manifest_id == 1 || cfg.manifest_id == 2) &&
                  ParseUint16(group_id_s, cfg.group_id) && cfg.group_id != 0 && ParseVersion(cfg.version, cfg.ver);
    FILETIME target_ft{};
    bool ts_ok = cfg.timestamp_utc.empty() || ParseTimestampUtc(cfg.timestamp_utc, target_ft);
    // 已知字段类型校验：字符串字段不得为数字，数字字段不得为字符串（D02 第 3.2 节 E_VERIFY）。
    static const std::wstring kNumKeys[] = { L"lang_id", L"manifest_id", L"group_id" };
    static const std::wstring kStrKeys[] = { L"target_exe", L"mode", L"version", L"timestamp_utc", L"manifest_file", L"icon_file" };
    for (const auto& kv : jv.m) {
        bool is_num = std::find(std::begin(kNumKeys), std::end(kNumKeys), kv.first) != std::end(kNumKeys);
        bool is_str = std::find(std::begin(kStrKeys), std::end(kStrKeys), kv.first) != std::end(kStrKeys);
        if ((is_num && !kv.second.is_num) || (is_str && kv.second.is_num)) {
            Emit("ERROR", "config.load", 3, "JSON field type mismatch", "E_VERIFY: field type mismatch", ex);
            return 3;
        }
    }
    if (!IsValidPath(cfg.target_exe) || !num_ok || !ts_ok ||
        (cfg.mode != L"version" && cfg.mode != L"manifest" && cfg.mode != L"icon") ||
        (cfg.mode == L"icon" && !IsValidPath(cfg.icon_file)) ||
        (!cfg.manifest_file.empty() && !IsValidPath(cfg.manifest_file))) {
        Emit("ERROR", "config.load", 1, "invalid merged configuration",
             "E_ARG: target_exe/mode/version/lang_id/timestamp_utc/icon_file/manifest_file invalid", ex);
        return 1;
    }

    // --selftest：只校验输入文件存在与 PE 头，不写文件、不建备份、不调用资源 API。
    uint32_t pe_ts = 0;
    rc = ValidatePeHeader(cfg.target_exe, pe_ts, err);
    ex.has_pe_ts = (rc == 0); ex.pe_ts = pe_ts;
    if (opts.count(L"--selftest")) {
        if (rc == 0) Emit("INFO", "selftest.pe", 0, "PE header valid (read-only)", nullptr, ex);
        else Emit("ERROR", "selftest.pe", rc, "PE header validation failed", err.c_str(), ex);
        return rc;
    }
    if (rc != 0) { Emit("ERROR", "pe.header", rc, "target PE header validation failed", err.c_str(), ex); return rc; }
    Emit("INFO", "pe.header", 0, "target PE header valid", nullptr, ex);

    // 操作前保存三时间戳、文件属性与 SHA-256 基线。
    FILETIME orig_c{}, orig_a{}, orig_w{};
    rc = GetFileTimes(cfg.target_exe, orig_c, orig_a, orig_w, err);
    if (rc != 0) { Emit("ERROR", "pe.header", rc, "cannot read original file times", err.c_str(), ex); return rc; }
    DWORD orig_attr = GetFileAttributesW(cfg.target_exe.c_str());
    std::string hash_before;
    if (Sha256File(cfg.target_exe, hash_before) != 0) {
        Emit("ERROR", "pe.hash", 3, "cannot hash original file", "E_VERIFY: SHA-256 failed", ex);
        return 3;
    }
    ex.sha256_before = hash_before;

    // 备份位于目标同目录，后缀 .cskf-bak；已存在则拒绝覆盖，保护先前基线。
    std::wstring backup = cfg.target_exe + L".cskf-bak";
    if (GetFileAttributesW(backup.c_str()) != INVALID_FILE_ATTRIBUTES) {
        Emit("ERROR", "pe.backup", 3, "backup file already exists", "E_VERIFY: backup already exists, refuse to overwrite", ex);
        return 3;
    }
    if (!CopyFileW(cfg.target_exe.c_str(), backup.c_str(), TRUE)) {
        rc = MapWin32Error(GetLastError(), "CopyFileW(backup)", err);
        Emit("ERROR", "pe.backup", rc, "backup creation failed", err.c_str(), ex);
        return rc;
    }
    std::string backup_hash;
    if (Sha256File(backup, backup_hash) != 0 || backup_hash != hash_before) {
        (void)DeleteFileW(backup.c_str()); // 只删除本程序刚创建且校验失败的备份
        Emit("ERROR", "pe.backup", 3, "backup hash mismatch, target untouched", "E_VERIFY: backup hash mismatch", ex);
        return 3;
    }
    ex.backup_created = true;
    Emit("INFO", "pe.backup", 0, "backup created and hash-verified");

    size_t slash = cfg.target_exe.find_last_of(L"\\/");
    std::wstring target_base = (slash == std::wstring::npos) ? cfg.target_exe : cfg.target_exe.substr(slash + 1);
    std::string resource_type;
    rc = UpdatePeResources(cfg, cfg.target_exe, target_base, resource_type, err);
    ex.resource_type = resource_type;
    if (rc == 0) Emit("INFO", "pe.resource", 0, "resources committed (EndUpdateResourceW fDiscard=FALSE)", nullptr, ex);
    else Emit("ERROR", "pe.resource", rc, "resource update failed", err.c_str(), ex);

    // SetFileTime 必须在 EndUpdateResourceW 之后：资源提交会把写入时间改成当前时间。
    if (rc == 0 && !cfg.timestamp_utc.empty()) {
        rc = SetFileTimes(cfg.target_exe, target_ft, target_ft, target_ft, err);
        if (rc == 0) Emit("INFO", "pe.timestamp", 0, "creation/access/write times set from UTC FILETIME", nullptr, ex);
        else Emit("ERROR", "pe.timestamp", rc, "SetFileTime failed", err.c_str(), ex);
    }
    std::string hash_after;
    uint32_t pe_ts_after = 0;
    if (rc == 0) {
        rc = Sha256File(cfg.target_exe, hash_after);
        if (rc == 0) rc = ValidatePeHeader(cfg.target_exe, pe_ts_after, err);
        if (rc != 0) Emit("ERROR", "pe.hash", rc, "post-change verification failed", err.c_str(), ex);
    }
    if (rc == 0) {
        ex.sha256_after = hash_after; // 前后哈希对照供离线判读与检测规则验证
        if (hash_before == hash_after) Emit("WARN", "pe.hash", 0, "post-change hash equals original hash", nullptr, ex);
        Emit("INFO", "pe.done", 0, "PE metadata update completed; Authenticode signature invalidated if previously signed", nullptr, ex);
        return 0;
    }
    // 统一回滚：用备份恢复目标内容、三时间戳与属性，并复验哈希。
    std::string rb_err;
    int rb = RestoreFromBackup(cfg.target_exe, backup, orig_c, orig_a, orig_w, orig_attr, hash_before, rb_err);
    if (rb != 0) {
        Emit("ERROR", "pe.rollback", rb, "rollback failed; inspect backup manually", rb_err.c_str(), ex);
        return rb;
    }
    Emit("ERROR", "pe.rollback", rc, "rolled back from backup; original hash restored", err.c_str(), ex);
    return rc;
}
```
条件：仅在已授权隔离测试机的自建 Demo 宿主或自备 PE 上使用；`--selftest` 只读校验输入文件存在与 PE 头，不做任何写入；`icon` 模式须提供自备 `.ico`；签名须在修整完成后由 R-C2X-51 的自签流程执行，签后不得再改文件。  
检测/噪声：Sysmon 11 记录备份 `<TARGET_EXE>.cskf-bak` 与目标文件落地；Sysmon 7 记录宿主加载时 `Hashes`、`Signed`、`SignatureStatus` 与原签名基线不一致；`Get-AuthenticodeSignature`、`WinVerifyTrust` 与静态扫描可见资源哈希、校验和、版本字段和文件时间戳与 PE `TimeDateStamp` 矛盾；`stderr` 的 `pe.done` 输出前后 SHA-256 对照，日志不提交入库。  
构建：MSVC 19.3x + Windows SDK 10.0.22621，`cl /nologo /EHsc /std:c++17 /W3 /DUNICODE /D_UNICODE /Fe:cskf_pe_meta.exe cskf_pe_meta.cpp`；只读校验 `cskf_pe_meta.exe --selftest --target-exe "<TARGET_EXE>"`（依赖版本以 `cl` 输出为准，只提交源码不提交二进制）。

## 预期行为与失败分支

| 场景 | 预期行为 | 退出码/短码与判读 |
| --- | --- | --- |
| 默认 `version` 模式 | 校验 PE 头、建备份、写入 `RT_VERSION`（`VS_FIXEDFILEINFO` + `StringFileInfo` + `VarFileInfo`），提交并输出前后 SHA-256；保留 `<TARGET_EXE>.cskf-bak` | 0 / `E_OK`；`pe.done` 含 `sha256_before`/`sha256_after`/`pe_timedatestamp`，原签名失效 |
| `manifest` 模式 | 写入 `RT_MANIFEST`（默认 `asInvoker` 清单或自备 XML）；未指定 `--timestamp-utc` 时仅资源字节改变，写入时间由系统更新 | 0 / `E_OK`；`dumpbin /resources` 可见 `RT_MANIFEST`，宿主启动行为随执行级别与 `supportedOS` 变化 |
| `icon` 模式 | 按 `.ico` 条目逐项写 `RT_ICON`，再写 `RT_GROUP_ICON` 组目录；组目录 `nID` 与成员 ID 一一对应 | 0 / `E_OK`；缺组目录或成员缺失时图标显示异常，静态扫描可见图标资源哈希变化 |
| 指定 `--timestamp-utc` | `SetFileTime` 在提交之后设置创建/访问/写入三个 UTC 时间戳；PE 头 `TimeDateStamp` 保持不变 | 0 / `E_OK`；文件系统时间与 PE 头编译时间形成可判读矛盾 |
| `--selftest` | 只读校验 `<TARGET_EXE>` 存在与 PE 头（MZ、`e_lfanew`、`PE\0\0`、OptionalHeader 魔数），输出 `selftest.pe` | 0 / `E_OK` 或 1 / `E_NOT_FOUND`、3 / `E_VERIFY`、4 / `E_PERM`；不建备份、不写文件 |
| 备份已存在或备份哈希不一致 | 拒绝覆盖旧备份；备份校验失败时删除刚创建的残缺备份，目标文件不变 | 3 / `E_VERIFY`；`pe.backup` 记录失败原因，保护先前基线 |
| `UpdateResourceW` / `EndUpdateResourceW` / `SetFileTime` 失败 | RAII 以 `EndUpdateResourceW(h, TRUE)` 丢弃未提交事务，随后从备份恢复内容、三时间戳与属性并复验哈希 | 3 / `E_VERIFY`（参数/格式类）或 4 / `E_PERM`（访问被拒/占用）；`pe.rollback` 记原始失败与回滚结果 |
| 回滚后哈希不一致 | 备份与目标哈希复验不符，标记为需人工检查，不宣称恢复成功 | 3 / `E_VERIFY`；保留 `.cskf-bak` 供离线比对，不自动删除 |
| JSON 非法、BOM、重复键、字段类型不符 | 配置阶段退出，不触碰目标文件 | 3 / `E_JSON` 或 `E_VERIFY`；显式 `--config` 不存在为 1 / `E_ARG` |
| 前后哈希相同 | 写入的资源字节与原资源完全一致，仍报成功但给 `WARN` | 0 / `E_OK`；`pe.hash` 的 `WARN` 表明本次未产生字节变化，需调整版本字段或清单内容 |

## 对应检测观测

观测前按 [D07 第 5.1 节](宿主清单与触发点.md) 在隔离测试机核对 Sysmon 配置（事件 7 `ImageLoad` 默认关闭，需显式启用）与审计策略；事件通道 `Microsoft-Windows-Sysmon/Operational` 时间戳为 UTC。

| 事件/数据源 | 关注字段 | 判读与误报条件 |
| --- | --- | --- |
| PE 元数据与资源哈希不一致 | 文件 SHA-256（`Get-FileHash`）、`dumpbin /resources`、`dumpbin /headers` 的 `CheckSum`、版本资源 `FileVersion`/`ProductVersion` 与 `VS_FIXEDFILEINFO` 二进制字段 | 文件哈希及资源目录哈希相对基线变化，`CheckSum` 未重算而失效；版本字符串与 `dwFileVersionMS/LS` 不一致或出现多个 `RT_VERSION` 语言项时判为人为修整。合法软件升级也会改版本资源，需结合签名状态与基线判断 |
| 签名失效 | `Get-AuthenticodeSignature` 的 `Status`、`StatusMessage`、`SignerCertificate`；`WinVerifyTrust`（`WINTRUST_ACTION_GENERIC_VERIFY_V2`）返回码；Sysmon 7 的 `Signed`、`Signature`、`SignatureStatus`、`Hashes`、`OriginalFileName` | `WinVerifyTrust` 只有返回 `0` 才可视为受信，其余按失败处理；资源修改后出现哈希不匹配类状态或 `NotSigned`，且 Sysmon 7 与宿主加载基线不一致。具体状态值随 Windows 版本及目录签名情况变化，须在隔离机核对；Sysmon 7 签名字段异步生成，可能为 `Unavailable`，须结合哈希与 `Get-AuthenticodeSignature` 补判 |
| 文件时间戳与 PE `TimeDateStamp` 矛盾 | NTFS `CreationTimeUtc`、`LastWriteTimeUtc`、`LastAccessTimeUtc`；PE 头 COFF `TimeDateStamp`（`e_lfanew + 8`，Unix 纪元秒） | `SetFileTime` 只改文件系统时间，不改 `TimeDateStamp`；两者相差远超正常构建与分发间隔，或 `LastWriteTimeUtc` 早于 `CreationTimeUtc` 时形成线索。`LastAccessTimeUtc` 受默认关闭实时更新、杀软扫描与备份影响，不宜单独作判据 |
| Sysmon 11（File created）与 Sysmon 1 / Security 4688 | Sysmon 11：`TargetFilename`、`Image`、`Hashes`；Sysmon 1：`Image`、`CommandLine`、`ParentImage`、`Hashes`、`ProcessGuid`；4688：`New Process Name`、`Process Command Line` | 备份 `<TARGET_EXE>.cskf-bak` 与目标 PE 落地到自建测试目录，可作为修整动作的时间锚点；4688 命令行需开启「Include command line in process creation events」否则为空。若把 `stderr` 重定向到 `<LOG_FILE>`，日志文件落地也产生 11，属预期噪声 |
| 静态扫描 | YARA/PE 解析器对资源表、`VS_VERSION_INFO`、清单 XML、`CheckSum` 与时间戳字段的扫描；`signtool verify /pa`（需 Windows SDK 签名工具） | 资源表与签名摘要不匹配、清单执行级别变化、时间字段与 PE 头矛盾共同构成静态线索；合法重打包、自签测试与开发构建会产生同类噪声，不能单条定性。相关机制与规则方向见 [PE 格式与加载器检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 与 [模块化Sysmon检测配置-olafhartong/README.md](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)（含 [7_image_load/include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml)） |
| ATT&CK 技术映射 | T1027.001（Obfuscated Files or Information: Binary Padding）、T1027（Obfuscated Files or Information） | 修改资源与时间戳会改变文件哈希和静态元数据，与 T1027.001「改变磁盘表示、影响基于哈希与静态特征的检测」直接相关；库内已有 [AtomicRedTeam T1027.001](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1027.001/T1027.001.md)、[T1027 混淆与编码载荷测试注释](../../../../检测响应/免杀与终端规避/T1027-混淆与编码载荷测试注释.md) 与 [免杀与终端规避 README](../../../../检测响应/免杀与终端规避/README.md)。库内 Windows 白加黑检测映射与规则文件尚未入库，位置：写卡时回填 |

## 清理与回滚

本卡不改动注册表、服务、计划任务、证书与系统安全配置；程序自身在失败时已完成备份回滚，手动清理范围限于自备文件：

1. 成功运行后保留 `<TARGET_EXE>.cskf-bak` 直到复验完成：核对 `Get-AuthenticodeSignature`、资源表与前后哈希记录；若需回到修改前状态，关闭占用目标 PE 的进程后用备份覆盖 `<TARGET_EXE>`，再用备份的 `CreationTimeUtc`/`LastWriteTimeUtc` 恢复时间戳，最后核对 SHA-256 与修改前一致。
2. 确认无需回滚后，删除 `<TARGET_EXE>.cskf-bak`、编译产物 `cskf_pe_meta.exe`、源码副本 `cskf_pe_meta.cpp`、重定向生成的 `<LOG_FILE>` 与 `./cskf.json`；不保留测试 PE 二进制与自签私钥。
3. 若已按 R-C2X-51 用自签测试证书重签，清理时一并卸载仅装在该隔离测试机上的自建测试根证书并复验签名存储，再按 [D07 第 5.3 节](宿主清单与触发点.md) 核对测试目录无残留。
4. 复验：重新运行 `cskf_pe_meta.exe --selftest --target-exe "<TARGET_EXE>"` 确认目标 PE 头可读；核对 Sysmon 11 不再出现新的备份落地记录。若清理不彻底或宿主行为异常，直接恢复实验前虚拟机快照。

## 来源与许可

### 库内文件与官方文档

- [宿主清单与触发点（R-C2X-D07）](宿主清单与触发点.md)：宿主来源判据、签名与目录权限检查表、事件字段速记、官方文档核对表；版本 R-C2X-D07，取得日期 2026-12-22，许可 MIT（项目补写）。
- [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)：占位符四层注入、JSON Lines 字段、退出码 0–4 与依赖基线；版本 R-C2X-D02，取得日期 2026-12-22，许可 MIT（项目补写）。
- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」节、[写作规范](../../../../../项目文档/写作规范.md)：卡头、代码单元、收尾四节与详尽注释要求；取得日期 2026-12-22，许可 MIT（项目补写）。
- [Windows 端点攻防代码卡 README](../README.md) `白加黑/` 节：R-C2X-50 与 R-C2X-51 规划路径和依赖关系；取得日期 2026-12-22，许可 MIT（项目补写）。
- Microsoft Learn 官方文档（经 [D07 第 6 节](宿主清单与触发点.md) 于 2026-12-22 核对，取得日期 2026-12-22，许可与条款以对应 URL 为准）：`https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-beginupdateresourcew`、`https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-updateresourcew`、`https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-endupdateresourcew`、`https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfiletime`、`https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust`、`https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-authenticodesignature`、`https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon`、`https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events`。上述资源更新与 `SetFileTime` API URL 本次未单独联网核对，版本与参数细节：写卡时回填。
- 版本资源结构（`VS_VERSION_INFO`、`VS_FIXEDFILEINFO`、`StringFileInfo`、`VarFileInfo`）与清单（`requestedExecutionLevel`、`compatibility`、`supportedOS`）依据 Windows SDK 头文件与 Microsoft 官方文档惯例核对，具体文档 URL 与版本：写卡时回填。

### 本卡出处

来源：《自备 PE 资源、版本信息与时间戳修整（R-C2X-50）》（发布者：CyberSecurityKnowledgeFramework 项目），原始地址：库内 `知识库/Windows/Windows端点攻防/代码卡/白加黑/PE资源与时间戳修整.md`；版本：R-C2X-50 首次撰写，无上游版本；取得日期：2026-12-22；许可：MIT（项目补写）。文中 C++17 源码、JSON 示例与说明文字为项目原创补写，Microsoft 产品名称、API 名、事件编号、ATT&CK 技术编号与 URL 归各自发布方所有，仅作出处标注与事实核对。
