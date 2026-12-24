# 上游原文归档说明（DPAPI 与浏览器凭据）

本目录保存本专题引用的公开原始文件，供核对 [机制与源码拆解.md](../机制与源码拆解.md)、[拆解注释/](../拆解注释/) 与 [检测映射.md](../检测映射.md) 中的行号与字段。**原文与库内补写严格分开**：这里只放上游文件与许可原文，不改写、不加注释；库内注释另存在相邻目录。

统一取得日期：**2026-12-20**。所有文件均从下列仓库的固定提交取得，未使用会变动的分支名。

## 1. 来源、固定提交与许可

| 目录 | 发布者 / 仓库 | 固定提交 | 许可 | 许可原文 |
| --- | --- | --- | --- | --- |
| `chromium-os_crypt/` | Chromium Authors / [chromium/chromium](https://github.com/chromium/chromium) | `e90d7c0d8bdb18644ca2f503fc8f09901d54034d` | BSD 3-Clause（Chromium 项目许可） | `chromium-os_crypt/LICENSE`（取自仓库根 `LICENSE`） |
| `linux-keys/` | Linux 内核社区 / [torvalds/linux](https://github.com/torvalds/linux) | `1e61db4fe7c354e8414e0ea90424301678ab0d41` | GPL-2.0 WITH Linux-syscall-note | `linux-keys/COPYING` |
| `MicrosoftDocs-sdk-api-dpapi/` | Microsoft / [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0；代码示例 MIT | `LICENSE`、`LICENSE-CODE` |
| `MicrosoftDocs-win32-cng-dpapi/` | Microsoft / [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0；代码示例 MIT | `LICENSE`、`LICENSE-CODE` |
| `SharpDPAPI/` | GhostPack / [GhostPack/SharpDPAPI](https://github.com/GhostPack/SharpDPAPI) | `4428263fe85bb1fde1640b6208d11dff6db4fb55` | BSD 3-Clause | `SharpDPAPI/LICENSE` |

共 50 个文件、约 700 KB（718,669 字节）。许可依据说明：

- Chromium：`LICENSE` 首行是 `Copyright 2015 The Chromium Authors`，正文为标准三条款 BSD 文本；该仓库不含逐文件授权，整仓以此为准。
- Linux：`COPYING` 首段写明 `SPDX-License-Identifier: GPL-2.0 WITH Linux-syscall-note`；本专题只做阅读与引用，未把内核源码作为可编译单元分发。
- MicrosoftDocs：文档正文按 `LICENSE`（Creative Commons Attribution 4.0 International）授权，代码示例按 `LICENSE-CODE`（MIT）授权；两者均随目录保存。
- SharpDPAPI：`LICENSE` 首行为 `SharpDPAPI is provided under the 3-clause BSD license below.`。

## 2. 目录与上游路径的对应关系

为便于按主题阅读，本目录按来源重组了子目录，**不是上游的原始路径**。下表给出对应规则，`拆解注释/` 中的路径引用以此为准。

| 本目录路径 | 上游路径 |
| --- | --- |
| `chromium-os_crypt/async/...` | `components/os_crypt/async/...` |
| `chromium-os_crypt/README.md` | `components/os_crypt/README.md` |
| `chromium-os_crypt/chrome/...` | `chrome/browser/os_crypt/...` |
| `chromium-os_crypt/LICENSE` | `LICENSE`（仓库根） |
| `linux-keys/Documentation/security/keys/core.rst` | `Documentation/security/keys/core.rst` |
| `linux-keys/security/keys/...` | `security/keys/...` |
| `linux-keys/COPYING` | `COPYING`（仓库根） |
| `MicrosoftDocs-sdk-api-dpapi/<file>.md` | `sdk-api-src/content/dpapi/<file>.md` |
| `MicrosoftDocs-win32-cng-dpapi/<file>.md` | `desktop-src/SecCNG/<file>.md` |
| `SharpDPAPI/lib/...`、`SharpDPAPI/Commands/...` | 同名路径（仓库内 `SharpDPAPI/` 子项目） |
| `SharpDPAPI/SharpChrome/...` | `SharpChrome/...`（仓库根下的平级子项目） |
| `SharpDPAPI/LICENSE`、`SharpDPAPI/README.md` | 仓库根同名文件 |

## 3. 选取范围

| 主题 | 文件 | 用途 |
| --- | --- | --- |
| DPAPI 官方 API 语义 | `MicrosoftDocs-sdk-api-dpapi/nf-dpapi-cryptprotectdata.md`、`nf-dpapi-cryptunprotectdata.md`、`nf-dpapi-cryptprotectmemory.md`、`nf-dpapi-cryptunprotectmemory.md`、`ns-dpapi-crypt_integer_blob.md`、`ns-dpapi-cryptprotect_promptstruct.md` | flags、可选熵、prompt 结构、审计条件 |
| CNG DPAPI 与域备份密钥 | `MicrosoftDocs-win32-cng-dpapi/cng-dpapi.md`、`cng-dpapi-backup-keys-on-ad-domain-controllers.md`、`protected-data-format.md`、`protection-descriptors.md`、`protection-providers.md` | CMS/ASN.1 信封、`BCKUPKEY_*` 对象与影响范围 |
| Chromium 密钥提供者 | `chromium-os_crypt/async/browser/{dpapi_key_provider,freedesktop_secret_key_provider,secret_portal_key_provider,key_provider,os_crypt_async,os_crypt_win}.{cc,h}`、`chromium-os_crypt/async/README.md` | `v10`/`v11` 标签、失败状态映射、provider 抽象 |
| Chromium 封装与 App-Bound | `chromium-os_crypt/async/common/encryptor.{cc,h}`、`chromium-os_crypt/chrome/app_bound_encryption_provider_win.{cc,h}`、`chromium-os_crypt/README.md` | nonce/IV 布局、`CryptProtectMemory`、`APPB`/`v20` |
| Linux key 子系统 | `linux-keys/Documentation/security/keys/core.rst`、`security/keys/{keyctl,keyring,process_keys}.c`、`security/keys/encrypted-keys/encrypted.c` | 权限与状态机、`logon` 类型、`encrypted` 键格式 |
| 字段偏移落地 | `SharpDPAPI/lib/Dpapi.cs`、`lib/Crypto.cs`、`lib/Backup.cs`、`Commands/{Masterkeys,Credentials,Backupkey}.cs` | BLOB 与主密钥文件的偏移、prekey 派生 |
| 浏览器落盘形态 | `SharpDPAPI/SharpChrome/lib/Chrome.cs`、`SharpChrome/Commands/{Logins,Cookies,Statekeys}.cs` | `Local State`、`logins`/`cookies` 表、`v10` 解密 |

## 4. 未复制与排除

- 二进制、构建产物、`.git` 目录、单文件超过 5 MB 的内容一律不保存（如 Chromium 的 `elevation_service` 二进制与安装包、SharpDPAPI 的 `SQLite/csharp-sqlite-src/` 全量源码）。
- `chrome/elevation_service` 的实现未归档：App-Bound 的路径校验细节只在上游该模块中，本专题据现有文件只描述调用面与常量（见 [机制与源码拆解.md](../机制与源码拆解.md) 第 9 节）。
- SharpDPAPI 的 `Helpers`、`Domain`、`Properties` 未归档：`machinemasterkeys` 依赖运行时提取 LSA 机密，本文不对其字节切分下结论。
- 未保存任何真实凭据、主密钥、浏览器配置、主机名或个人数据；归档内容全部为公开源码与公开文档。

## 5. 校验

`SHA256SUMS.txt` 覆盖本目录除自身以外的全部 50 个文件，路径为相对本目录的路径。校验方式：

```bash
cd 知识库/身份权限/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文
sha256sum -c SHA256SUMS.txt
```

记录结果（2026-12-20 生成时执行）：50 条全部 `OK`，0 条失败。

除校验和之外，还逐文件与固定提交的 `raw.githubusercontent.com` 内容做了 SHA-256 比对（同一提交、同一上游路径），50 个文件全部一致，因此行号引用对应的是上文列出的提交，而非仓库当前 HEAD。若上游后续改动，行号会漂移，引用时请以本目录原文为准。

## 6. 与库内文档的对应

| 库内文档 | 主要依据的本目录文件 |
| --- | --- |
| [机制与源码拆解.md](../机制与源码拆解.md) 第 1-6 节 | `SharpDPAPI/lib/Dpapi.cs`、`MicrosoftDocs-*` 的 DPAPI 文档 |
| 第 7-10 节 | `chromium-os_crypt/async/common/encryptor.cc`、`async/browser/dpapi_key_provider.cc`、`chrome/app_bound_encryption_provider_win.cc`、`SharpDPAPI/SharpChrome/lib/Chrome.cs` |
| 第 11 节 | `linux-keys/Documentation/security/keys/core.rst` 与 `linux-keys/security/keys/*.c` |
| [拆解注释/](../拆解注释/) | 同上，逐段对照具体行号 |
| [检测映射.md](../检测映射.md) | 主要是 API 语义与字段结构；日志与事件部分来自公开文档推理，本机无实测 |

<!-- kb-navigation:start -->

- [MicrosoftDocs-sdk-api-dpapi/](MicrosoftDocs-sdk-api-dpapi/)
- [MicrosoftDocs-win32-cng-dpapi/](MicrosoftDocs-win32-cng-dpapi/)
- [SharpDPAPI/](SharpDPAPI/README.md)
- [chromium-os_crypt/](chromium-os_crypt/README.md)
- [linux-keys/](linux-keys/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
