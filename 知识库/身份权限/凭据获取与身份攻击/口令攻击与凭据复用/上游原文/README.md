# 上游原文说明

本目录保存「口令攻击与凭据复用」专题直接引用的上游原文与源码片段，作为 [机制与源码拆解](../机制与源码拆解.md) 与 [拆解注释](../拆解注释/README.md) 的核对基准。所有材料均为静态文本，未在本机编译、运行或测试。

## 来源与固定版本

| 本地子目录 | 上游仓库 / 文档 | 发布者 | 固定提交 / 版本 | 许可 | 许可文件 |
| --- | --- | --- | --- | --- | --- |
| `hashcat/` | <https://github.com/hashcat/hashcat> | hashcat 项目（MIT） | `beaf467cc8486d450404e5b58bc976684529ec35` | MIT | `hashcat/docs/license.txt` |
| `hashcat-utils/` | <https://github.com/hashcat/hashcat-utils> | hashcat 项目 | `854e7d90f5e1393e9b2d53bcb94819ce1b3790bb` | MIT | `hashcat-utils/docs/license.txt` |
| `MicrosoftDocs-win32/` | <https://github.com/MicrosoftDocs/win32> | Microsoft（MicrosoftDocs） | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0；代码示例 MIT | `MicrosoftDocs-win32/LICENSE`、`LICENSE-CODE` |
| `rfc/` | <https://www.rfc-editor.org/rfc/rfc4757.txt> | IETF / Microsoft Corporation | RFC 4757（Informational，2006-12） | 文头声明 `Distribution of this memo is unlimited`；版权 IETF Trust (2006) | 文头许可声明（无独立 LICENSE 文件） |

取得日期统一记为 **2026-12-20**。GitHub 材料按上述提交从 `raw.githubusercontent.com` 取原始文件；RFC 4757 从 RFC Editor 取纯文本。提交均为上游当时远端 `HEAD`，未在本次归档中切换分支。

## 收录范围

### hashcat

`docs/`：许可、README、示例哈希表、mask/token 说明、规则说明、攻击顺序、攻击模式帮助与 hash recipe 说明。

`src/modules/`：模式 1000、1100、2100、5500、5600、7500、13100、18200、19800 的模块源文件。`OpenCL/`：对应的 `m01000_a0-optimized.cl`、`m01100_a0-optimized.cl`、`m02100-pure.cl`、`m05500_a0-pure.cl`、`m05600_a0-pure.cl`、`m07500_a0-pure.cl`、`m13100_a0-pure.cl`、`m18200_a0-pure.cl`、`m19800-pure.cl`。

未复制：其他 hash 模式模块与内核、`include/` 公共头、`tools/`、`docs/license_libs/` 第三方库许可、`.git`、构建产物、二进制与测试运行脚本。全部所选文件单件小于 5 MB（最大为 `hashcat/docs/hashcat-example-hashes.md`，486,285 字节）。

### hashcat-utils

`README.md`、`docs/license.txt`，以及 `src/` 中 `ntlmv1.py`、`ntlmv1-to-4000.sh`、`mschapv2_to_4000.sh`、`generate-rules.c`、`combinator3.c` 五个与 NetNTLM 转换、规则生成和三词表组合直接相关的文件。

未复制：其余 `src/` 工具、`Makefile`、`tests/`、`.git`、可执行文件与生成数据。

### MicrosoftDocs-win32

只取 `desktop-src/SecAuthN/` 下四篇 Markdown：`microsoft-ntlm.md`、`msv1-0-authentication-package.md`、`authentication-packages.md`、`kerberos-ssp-ap.md`，用于说明 NTLM 挑战响应、MSV1_0 本地/域/缓存登录、认证包与登录会话的关联、Kerberos SSP 的票据凭据。

未复制：文档站点生成器配置、其他 SecAuthN 页面、页面中引用的图片与媒体（本目录保留 Markdown 的相对图片链接但不随附资源）；文档正文及代码分别依 CC BY 4.0 与 MIT 使用。

### RFC 4757

完整保存 36,562 字节纯文本，用于核对 RC4-HMAC 的 String2Key、key usage、checksum 与加密流程。RFC 4757 属于独立的 IETF 文档，不是 Git 仓库。

## 未在本目录复制的相邻材料

- hashcat wiki 与在线文档页面为可变内容，未按页面归档；本专题涉及的模式、规则、mask 与 recipe 以仓库固定提交中的 `docs/` 为准。
- Microsoft Learn 上的 Credential Guard、LSA Protection、`CachedLogonsCount` 等页面由站点实时发布，未取得可固定提交的副本；相关主题只在来源说明中登记链接。库内已有 [LSASS 保护与凭据读取](../../LSASS保护与凭据读取/机制与源码拆解.md) 等相邻专题的 MicrosoftDocs 归档可交叉参考。
- `[MS-NLMP]`、`[MS-KILE]` 等协议文档 PDF 与更新页面未在此重复下载；本专题的 NTLM 机制以 win32 文档和公开 RFC 为主，完整协议细则需另查 Microsoft Open Specifications。
- Impacket、Mimikatz、Rubeus 等工具源码已在库内其他专题或工具手册中归档，本专题不重复复制，只在正文用相对链接引用。

## 完整性校验

`SHA256SUMS.txt` 记录本目录除本说明 README 与 `SHA256SUMS.txt` 外全部 40 个文件（hashcat 26、hashcat-utils 7、MicrosoftDocs-win32 6、RFC 1）的 SHA-256，采用 GNU `sha256sum` 格式，路径相对于本目录。

校验方式：

```bash
cd 知识库/身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文
sha256sum -c SHA256SUMS.txt
```

校验结果与来源说明见 [来源说明](../../../../参考资料/来源说明/红队与对抗/口令攻击与凭据复用.md)。

<!-- kb-navigation:start -->

- [MicrosoftDocs-win32/](MicrosoftDocs-win32/)
- [hashcat/](hashcat/README.md)
- [hashcat-utils/](hashcat-utils/README.md)
- [rfc/](rfc/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
