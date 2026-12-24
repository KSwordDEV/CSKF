# DPAPI 与浏览器凭据加密

本专题拆解 Windows DPAPI 的两级密钥结构（用户/机器主密钥 → 会话密钥 → 数据 BLOB）、Chromium 系浏览器如何借 DPAPI 保护自身状态密钥并把凭据与 Cookie 落到 SQLite 里（`v10` 与 `v20` 两代封装），以及 Linux 侧 keyring 与 `encrypted` 键类型在“密钥不落盘、只在内核内存”这一前提下的存取路径。目标是把“文件在哪、哪个字节是什么、需要哪把钥匙、拿不到时错在哪”讲清楚，便于判断某条凭据获取路径在给定版本与权限下成立还是不成立。

内容全部来自公开文档与公开源码的静态阅读、文件格式对照和 SHA-256 校验；未编译任何上游工程，未在任何主机上调用 `CryptProtectData`/`CryptUnprotectData`，未运行 SharpDPAPI、Chromium 或任何凭据读取工具，未采集 Sysmon/ETW/auditd 遥测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：保护链三级派生、DPAPI BLOB 与主密钥文件字节布局、prekey 的五条来源、域备份密钥、`CRYPTPROTECT_LOCAL_MACHINE`/`CRYPTPROTECT_SYSTEM`、Chromium `v10`/`v20` 提供者与 `Encryptor` 封装、浏览器 SQLite 落盘形态、Linux keyring 与 `encrypted` 键类型、版本差异、失败现象、检测盲区、常见误解 |
| [拆解注释/01-DPAPI主密钥派生与BLOB解析.md](拆解注释/01-DPAPI主密钥派生与BLOB解析.md) | `DescribeDPAPIBlob`、`GetDomainKey`/`GetMasterKey`、`DecryptMasterKey`/`DecryptMasterKeyWithSha`、`DerivePreKey`、`DecryptAes256HmacSha512`、`IsValidHMAC` 的逐段偏移注释 |
| [拆解注释/02-Chromium密钥提供者与Encryptor封装.md](拆解注释/02-Chromium密钥提供者与Encryptor封装.md) | `DPAPIKeyProvider::GetKeyInternal`、`Encryptor::Key::Encrypt/Decrypt`、`Encryptor::DecryptData` 的 tag 轮询、`AppBoundEncryptionProviderWin` 的 `v20` 分支逐函数注释 |
| [拆解注释/03-Linux-keyring与encrypted键类型.md](拆解注释/03-Linux-keyring与encrypted键类型.md) | `keyctl` 分派、`join_session_keyring`、`search_nested_keyrings`、`keyring_read` 与 `encrypted` 键类型的 `datablob_parse`/`cbc(aes)` 主密钥包装算法对照 |
| [检测映射.md](检测映射.md) | Windows 审计与 Sysmon 观测点、Chromium 与凭据文件访问的可见性缺口、ETW/AMSI 边界、auditd 与 eBPF 钩子、Sigma/YARA/Suricata 方向、覆盖条件与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 五个来源的地址、固定提交、许可、选取与排除范围、取得与校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 归档的 51 个上游文件（含随附 `LICENSE`/`COPYING`）的 SHA-256，可用 `sha256sum -c` 核对 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 节，建立“登录凭据 → prekey → 主密钥 → 会话密钥 → BLOB”的链条，并记住 BLOB 与主密钥文件里每个长度字段的位置；
2. 读第 4～6 节，理解同一个 BLOB 在“本机用户、域用户、域备份私钥、RPC 代解、SYSTEM 上下文”五种前提下为什么需要不同的钥匙，以及 `0x20000000` 标志与 `LOCAL_MACHINE` 的区别；
3. 读第 7～10 节与 [拆解注释/02-Chromium密钥提供者与Encryptor封装.md](拆解注释/02-Chromium密钥提供者与Encryptor封装.md)，把 `os_crypt.encrypted_key`（`v10`）与 `os_crypt.app_bound_encrypted_key`（`v20`）的差别落到“谁持有明文密钥、谁能解”上；
4. 读第 11 节与 [拆解注释/03-Linux-keyring与encrypted键类型.md](拆解注释/03-Linux-keyring与encrypted键类型.md)，对照 Linux 侧“密钥只在内核内存、`logon` 键不可读、`encrypted` 键仍要一把主密钥”的取舍；
5. 读第 12～15 节与 [检测映射.md](检测映射.md)，按“版本差异 → 失败现象 → 观测点 → 盲区”核对某条路径在目标环境是否可能被看到；
6. 需要复核源码时查 `上游原文/`，需要核对许可与未归档仓库时查 [来源说明](../../../参考资料/来源说明/红队与对抗/DPAPI与浏览器凭据.md)。

## 证据状态

- 全部结论来自静态阅读：Microsoft Learn 的 DPAPI/CNG DPAPI 文档、Chromium `components/os_crypt`（`async` 接口，已替代旧 `sync` 实现）与 `chrome/browser/os_crypt` 源码、Linux `security/keys` 源码与 `Documentation/security/keys/core.rst`、SharpDPAPI 源码。
- **未**在 Windows 上编译或运行任何示例，**未**调用 `CryptProtectData`/`CryptUnprotectData`/`CryptProtectMemory`，**未**运行 SharpDPAPI 或 SharpChrome，**未**打开真实浏览器配置目录，**未**在其上验证任何解密结果。
- 事件 ID、审计子类别与字段名来自公开文档与源码推理，未在目标 Windows 版本或发行版上开启审计核对；本机无实测，落地前需按 [检测映射.md](检测映射.md) 的隔离验证设计逐项确认。
- 行号均对应 `上游原文/README.md` 中固定的提交，随上游变动会漂移；引用时以“文件 + 行号 + 该行原文片段”三者对齐，不单独依赖行号。

## 来源与许可

- 复制全文并保留许可：`MicrosoftDocs/sdk-api`（文档 CC BY 4.0，代码 MIT）、`MicrosoftDocs/win32`（同上）、`chromium/chromium`（BSD-3-Clause）、`torvalds/linux` 的 `security/keys`（GPL-2.0 WITH Linux-syscall-note，`COPYING` 随附）、`GhostPack/SharpDPAPI`（BSD-3-Clause）。
- 未复制正文、仅登记：无（本专题选定的五个来源均有明确许可）。
- 取得日期均为 2026-12-20；固定提交、选取范围与排除项见 [上游原文/README.md](上游原文/README.md)，许可依据与校验清单见 [来源说明](../../../参考资料/来源说明/红队与对抗/DPAPI与浏览器凭据.md)。

## 相邻目录

- 上级：[凭据获取与身份攻击](../README.md)
- 同目录：[浏览器与密码管理器凭据-T1555.003-005.md](../浏览器与密码管理器凭据-T1555.003-005.md)（凭据位置与 TTP 视角）、[SAM与LSA机密-T1003.002-004.md](../SAM与LSA机密-T1003.002-004.md)（`DPAPI_SYSTEM` 所在的 LSA 机密）、[LSASS保护与凭据读取](../LSASS保护与凭据读取/机制与源码拆解.md)、[Kerberos攻击族](../Kerberos攻击族/)
- 横向：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)、[免杀与终端规避](../../../检测响应/免杀与终端规避/README.md)
- 检测规则与日志：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 审计证据](../../../检测响应/Windows审计证据/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
