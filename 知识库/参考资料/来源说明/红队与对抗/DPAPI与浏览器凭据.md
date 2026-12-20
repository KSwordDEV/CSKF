# DPAPI 与浏览器凭据加密：上游来源、许可与校验

本说明对应专题 [DPAPI与浏览器凭据](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/README.md)，记录该专题归档的上游来源、固定提交、许可依据、选定与排除范围，以及校验清单。取得日期均为 2026-12-20。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/chromium/chromium> | The Chromium Authors | `e90d7c0d8bdb18644ca2f503fc8f09901d54034d` | BSD 3-Clause，`LICENSE` 原文已保留（首行 `Copyright 2015 The Chromium Authors`） | [上游原文/chromium-os_crypt](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文/chromium-os_crypt/) | `components/os_crypt/README.md`、`async/README.md`、`async/common/encryptor.{cc,h}`、`async/browser/` 下 `dpapi_key_provider.{cc,h}`、`freedesktop_secret_key_provider.{cc,h}`、`secret_portal_key_provider.cc`、`key_provider.h`、`os_crypt_async.{cc,h}`、`os_crypt_win.{cc,h}`，以及 `chrome/browser/os_crypt/app_bound_encryption_provider_win.{cc,h}` 与仓库根 `LICENSE`（共 17 个文件）；未保存仓库其余内容 |
| <https://github.com/torvalds/linux> | Linux 内核社区 | `1e61db4fe7c354e8414e0ea90424301678ab0d41` | GPL-2.0 WITH Linux-syscall-note，`COPYING` 原文已保留 | [上游原文/linux-keys](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文/linux-keys/) | `Documentation/security/keys/core.rst`、`security/keys/` 下 `keyctl.c`、`keyring.c`、`process_keys.c`、`encrypted-keys/encrypted.c`，以及仓库根 `COPYING`（共 6 个文件）；未保存内核其余部分 |
| <https://github.com/MicrosoftDocs/sdk-api> | Microsoft | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0，`LICENSE`（文档）与 `LICENSE-CODE`（MIT）原文已保留 | [上游原文/MicrosoftDocs-sdk-api-dpapi](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文/MicrosoftDocs-sdk-api-dpapi/) | `sdk-api-src/content/dpapi/` 下 `nf-dpapi-cryptprotectdata.md`、`nf-dpapi-cryptunprotectdata.md`、`nf-dpapi-cryptprotectmemory.md`、`nf-dpapi-cryptunprotectmemory.md`、`ns-dpapi-crypt_integer_blob.md`、`ns-dpapi-cryptprotect_promptstruct.md`，加 `LICENSE`、`LICENSE-CODE`（共 8 个文件） |
| <https://github.com/MicrosoftDocs/win32> | Microsoft | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0，`LICENSE` 与 `LICENSE-CODE` 原文已保留 | [上游原文/MicrosoftDocs-win32-cng-dpapi](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文/MicrosoftDocs-win32-cng-dpapi/) | `desktop-src/SecCNG/` 下 `cng-dpapi.md`、`cng-dpapi-backup-keys-on-ad-domain-controllers.md`、`protected-data-format.md`、`protection-descriptors.md`、`protection-providers.md`，加 `LICENSE`、`LICENSE-CODE`（共 7 个文件；该目录名大小写敏感，写成小写 `seccng` 会 404） |
| <https://github.com/GhostPack/SharpDPAPI> | GhostPack（主作者 @harmj0y；本项目源自 @gentilkiwi 的 Mimikatz，SharpChrome 部分改编自 @djhohnstein 的实现） | `4428263fe85bb1fde1640b6208d11dff6db4fb55` | BSD 3-Clause，`LICENSE` 原文已保留（首行 `SharpDPAPI is provided under the 3-clause BSD license below.`） | [上游原文/SharpDPAPI](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文/SharpDPAPI/) | `README.md`、`LICENSE`、`lib/Dpapi.cs`、`lib/Crypto.cs`、`lib/Backup.cs`、`Commands/{Masterkeys,Credentials,Backupkey}.cs`，以及 `SharpChrome/lib/Chrome.cs`、`SharpChrome/Commands/{Logins,Cookies,Statekeys}.cs`（共 12 个文件）；未保存 csproj/sln、`SQLite/csharp-sqlite-src/` 与编译产物 |

说明：

- 五个来源的 `LICENSE` / `COPYING` / `LICENSE-CODE` 均原样保留，未作任何改动。
- 本库对上游源码的改动**只有另页中文注释**（`拆解注释/`），归档副本本身逐字节保持原样；SHA-256 清单可用于验证这一点。
- SharpDPAPI 的 BSD-3-Clause 允许再分发与修改，本库保留版权声明与许可全文，未移除源码头部注释。
- Chromium 采用 BSD 3-Clause；归档只取 `os_crypt` 相关目录，未保存仓库其余内容。
- Linux 内核为 GPL-2.0（含 syscall note），归档只取文档与 `security/keys` 的少量源文件，用于静态对照，未在本库内分发衍生的内核二进制。
- 选取原则：只取与「主密钥派生、BLOB 结构、Chromium 密钥提供者与封装、Linux key 子系统语义与 encrypted 键」直接相关的文件；构建脚本、测试数据、i18n、示例与二进制一律排除。

## 二、仅登记来源、未复制正文的条目

| 上游 | 固定提交或版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| <https://learn.microsoft.com/windows/win32/api/dpapi/>（Learn 网页版） | 无 Git 提交，页面随发布滚动更新 | 内容与已归档的 `MicrosoftDocs/sdk-api` 同源，重复 | 正文以归档的 Markdown 为准；网页地址在两处 README 中登记 |
| <https://source.chromium.org/chromium/chromium/src/+/main:components/os_crypt/>（源码浏览界面） | 随主线滚动 | 只读界面，无稳定提交可固定 | 以固定提交的原始文件为准 |
| <https://man7.org/linux/man-pages/man2/keyctl.2.html>、`man7.org` 的 `add_key(2)`、`request_key(2)` | man-pages 项目版本号未固定 | 页面未附可核对的许可声明版本，且语义已由归档的 `core.rst` 覆盖 | 仅在 [机制与源码拆解.md](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/机制与源码拆解.md) 与拆解注释中按系统调用语义描述，不复制正文 |
| `elixir.bootlin.com` 的 Linux 源码浏览器 | 滚动 | 只读界面 | 以固定提交的原始文件为准 |

## 三、取得方式与固定提交的确认

- GitHub REST API 在本轮返回限流（`rate limit exceeded`），因此**未使用** API 取提交号；改用两条互补路径：
  1. `git ls-remote https://github.com/<owner>/<repo> HEAD` 取得默认分支当前提交；
  2. 从 `raw.githubusercontent.com/<owner>/<repo>/<commit>/<path>` 逐文件取内容，与本机副本比对 SHA-256。
- 五个仓库共 50 个归档文件，逐文件比对结果**全部一致**（50/50），说明归档内容确实来自表中提交，而非主线的其他状态。
- 归档时用 `git clone --depth 1` 取工作副本，`git rev-parse HEAD` 记录提交号，随后只复制选定文件，`.git` 目录未进入知识库。
- 未保存任何真实凭据、用户主密钥、Cookie、口令或个人数据；归档内容全部是上游公开源码与文档。

## 四、校验清单

- 清单文件：[上游原文/SHA256SUMS.txt](../../../../知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文/SHA256SUMS.txt)，50 条，路径相对 `上游原文/` 目录，按 `LC_ALL=C` 排序。
- 校验方式（在 `上游原文/` 目录执行）：

```bash
cd 知识库/红队与对抗/凭据获取与身份攻击/DPAPI与浏览器凭据/上游原文
sha256sum -c SHA256SUMS.txt
```

- 本轮实际执行结果：**50 项全部 `OK`，0 项失败**。
- 体量：`上游原文/` 共 52 个文件（50 个上游文件 + `README.md` + `SHA256SUMS.txt`），合计 731,905 字节；其中上游文件合计 718,669 字节，单文件最大为 `SharpDPAPI/lib/Dpapi.cs`（95,761 字节），远小于 5 MB 上限。
- 未包含二进制、构建产物、`.git` 与大于 5 MB 的单文件。

## 五、未执行声明

本专题全部内容为静态阅读、源码文本分析与 SHA-256 校验。没有编译 Chromium 或内核，没有在 Windows 上调用 `CryptProtectData`/`CryptUnprotectData`、没有读取任何主密钥或浏览器 profile、没有运行 SharpDPAPI 或任何上游工具；在 Linux 侧没有执行 `keyctl`/`add_key`/`request_key`。`检测映射.md` 中的观测点、阈值与验证步骤均为依据公开文档与源码推理的设计，没有实测结果；该文件以标签逐条区分「来源报告 / 预期推理 / 本机实测（无）」。

## 六、已知缺口

- **机读 LSA 机密的实现未归档**：SharpDPAPI `machinemasterkeys` 依赖读取 `DPAPI_SYSTEM` 机密，其调用（`Helpers` 中的 LSA 交互）只做了静态阅读，未在正文给出函数级行号结论。
- **Chromium 提权服务侧未归档**：`app_bound_encryption_provider_win.cc` 只包含调用方与被调方接口，真正执行解密的提权服务实现不在 `os_crypt` 目录，未收录；因此 `v20` 密钥的生成细节只能写到接口与失败分支为止。
- **Linux `trusted` 键的 TPM 交互未归档**：`security/keys/trusted-keys/trusted_tpm*.c` 未收录，`trusted:` 前缀背后的密封/解封流程只按文档语义描述。
- **man-pages 未复制**：`keyctl(2)` 等手册页因许可版本无法固定，未复制正文；系统调用语义以归档的 `core.rst` 与源码为准。
- **Windows 审计字段未实测**：`4663` 的 `ObjectName` 是全路径还是仅文件名、`AccessList` 的取值形式，取决于系统版本与审计子类别配置，本专题未在目标环境核对。
- **ETW 细节未核**：与加密相关的 ETW provider 名称、事件 ID 与字段未核对，正文中未给出具体 GUID，避免编造。

## 七、出处与许可（本页）

- 本页为原创说明文字，采用 MIT。
- 引用的上游文件遵循各自许可：BSD 3-Clause（Chromium、SharpDPAPI）、GPL-2.0 WITH Linux-syscall-note（Linux）、CC BY 4.0 + MIT（MicrosoftDocs 文档与代码示例）。
- 取得日期：2026-12-20。固定提交见第一节表格。

