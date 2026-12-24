# 上游原文：OWASP MASVS 与 MASTG（iOS 应用包、签名与网络）

本目录保存 iOS 应用包结构、签名、越狱环境、ATS/证书固定、Keychain 与 MASVS 对照所依据的 OWASP 官方仓库原文副本。所有文件按原仓库相对路径保存，未改动内容，仅用于固定提交离线核对条款与行号。

## 来源与固定信息

| 项目 | 仓库 URL | 提交 | 许可（SPDX） | 取得日期 |
| --- | --- | --- | --- | --- |
| OWASP MASVS | <https://github.com/OWASP/owasp-masvs> | `d582eb11914de7b0fd8d6e86a82fe71689c40c74` | `CC-BY-SA-4.0`（见 `owasp-masvs/License.md`） | 2026-12-24 |
| OWASP MASTG | <https://github.com/OWASP/mastg> | `eecafaded7676668c97a999b657908ffa3a95836` | `CC-BY-SA-4.0`（见 `mastg/License.md`） | 2026-12-24 |

两个项目均为 **CC-BY-SA-4.0** 非 MIT 许可，**独立归档，不并入自写 MIT 内容**；许可证全文与原文署名随目录保留。再次分发须遵守 CC-BY-SA-4.0 的署名与相同方式共享条款。

## 文件说明

`owasp-masvs/`（6 个源文件 + 许可）：

| 相对路径 | 用途 |
| --- | --- |
| `License.md` | CC-BY-SA-4.0 许可全文 |
| `OWASP_MASVS.yaml` | MASVS 全部控制组与控制条款（`MASVS-STORAGE`、`NETWORK`、`AUTH`、`CODE`、`RESILIENCE` 等）的官方结构化定义 |
| `controls/MASVS-NETWORK-1.md` | 网络流量使用当前最佳实践（TLS） |
| `controls/MASVS-NETWORK-2.md` | 对开发者控制的所有远端端点执行身份固定（证书/公钥固定） |
| `controls/MASVS-RESILIENCE-1.md` | 校验平台完整性（越狱/被篡改环境检测） |
| `controls/MASVS-RESILIENCE-2.md` | 防篡改机制（签名/完整性） |
| `Document/11-MASVS-RESILIENCE.md` | MASVS-RESILIENCE 说明与适用边界 |

`mastg/`（6 个源文件 + 许可）：

| 相对路径 | 用途 |
| --- | --- |
| `License.md` | CC-BY-SA-4.0 许可全文 |
| `Document/0x06a-Platform-Overview.md` | iOS 安全架构、IPA 目录结构与 Payload、代码签名三要素、沙箱与 FairPlay |
| `Document/0x06b-iOS-Security-Testing.md` | 测试环境、真机/模拟器、越狱原理与 tethered/semi-tethered/semi-untethered/untethered 分类 |
| `knowledge/ios/MASVS-NETWORK/MASTG-KNOW-0071.md` | ATS 默认信任评估、最低 TLS 要求、例外键、适用范围与 `nscurl` |
| `knowledge/ios/MASVS-NETWORK/MASTG-KNOW-0072.md` | 服务器信任评估、`NSPinnedDomains`、手动 pinning 与第三方库边界 |
| `knowledge/ios/MASVS-CODE/MASTG-KNOW-0058.md` | 应用与动态库签名要求、`_CodeSignature/CodeResources`、`dlopen` 校验与 Team ID |
| `knowledge/ios/MASVS-AUTH/MASTG-KNOW-0057.md` | Keychain Services、`SecAccessControl`、`kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly` |

选取范围说明：只保留与 IPA/签名、越狱、ATS、证书固定、Keychain 和 MASVS 条款直接相关的文档与知识条目；未复制 MASTG/TEST 用例全集、图片、示例应用与二进制。越狱检测的三类检查（文件、越权写入、协议处理器）未单独复制 `MASTG-KNOW-0084.md`，正文只按已归档的 `0x06b` 与 MASVS-RESILIENCE-1 说明通用机制，具体检测项标「写卡时核对」。

## 校验

`SHA256SUMS.txt` 为本目录全部 14 个上游文件（不含本 README 与 `SHA256SUMS.txt`）的 SHA-256，路径相对本目录。复验方式（在 `上游原文/` 目录下）：

```text
# Git Bash / Linux
sha256sum -c SHA256SUMS.txt

# 仅 Python 的 Windows 环境
python -c "import hashlib,pathlib; root=pathlib.Path('.'); lines=[l.split('  ',1) for l in pathlib.Path('SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()]; bad=[p for h,p in lines if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]; print(len(lines),'files; mismatches:',len(bad))"
```

生成时间为 2026-12-24；未编译/运行任何 iOS 应用、越狱工具或检测脚本。
