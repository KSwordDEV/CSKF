# 上游原文：投递格式与恶意附件

本目录保存 E2 专题选定的四组上游文件（固定提交、原路径、未改正文），用于支撑 [机制与源码拆解](../机制与源码拆解.md) 与 [检测映射](../检测映射.md)。许可不明或未取到明确再分发许可的研究仅登记 URL，未复制正文，见 [来源说明](../../../../../参考资料/来源说明/红队与对抗/投递格式与恶意附件.md)。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件与上游路径 |
|---|---|---|---|---|
| `attack-stix-data/` | [mitre-attack/attack-stix-data](https://github.com/mitre-attack/attack-stix-data) | `a8db2f52eb933c9c99060c123e088b3326d3a607`（2026-11-05） | `LICENSE.txt`：MITRE ATT&CK 使用许可（非独占、免版税，保留版权与许可声明） | `LICENSE.txt`、`README.md`；`derived/attack-patterns-selected.json` 为按 `external_id` 派生的 22 个 `attack-pattern` 小文件（上游源文件 `enterprise-attack/enterprise-attack.json` 55,277,605 字节，超 5 MB 未复制），说明见 `derived/抽取说明.md` |
| `microsoft-win32/` | [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11） | 文档 `LICENSE`：CC BY 4.0；代码 `LICENSE-CODE`：MIT | `README.md`、`LICENSE`、`LICENSE-CODE`；`desktop-src/shell/links.md`（Shell Links，316 行，含 `CreateLink`/`ResolveIt` C++ 示例）、`shelllinkobject-object.md`、`shelllinkobject-arguments.md`、`shelllinkobject-path.md`、`shelllinkobject-resolve.md`、`shelllinkobject-workingdirectory.md`、`shelllinkobject-description.md`、`shelllinkobject-seticonlocation.md`、`desktop-src/lwef/internet-shortcuts.md`、`desktop-src/CIMWin32Prov/win32-shortcutfile.md` |
| `microsoft-windowsserverdocs/` | [MicrosoftDocs/windowsserverdocs](https://github.com/MicrosoftDocs/windowsserverdocs) | `2bba87e96cb3fca7eecb177c4a75686160c4742d`（2026-12-18） | 文档 `LICENSE`：CC BY 4.0；代码 `LICENSE-CODE`：MIT | `README.md`、`LICENSE`、`LICENSE-CODE`；`WindowsServerDocs/administration/windows-commands/msdt.md`（55 行，命令行参考，写明 MSDT 已弃用） |
| `microsoft-sdk-api/` | [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c`（2026-10-09） | 文档 `LICENSE`：CC BY 4.0；代码 `LICENSE-CODE`：MIT | `README.md`、`LICENSE`、`LICENSE-CODE`；`sdk-api-src/content/shobjidl_core/nn-shobjidl_core-ishelllinkw.md`（IShellLinkW 接口）及 9 篇方法页：`nf-shobjidl_core-ishelllinkw-resolve.md`、`-seticonlocation.md`、`-setidlist.md`、`-setarguments.md`、`-setpath.md`、`-setworkingdirectory.md`、`-setdescription.md`、`-getpath.md`、`-getarguments.md` |

## 库内已存的相关来源（不重复复制）

- [MITRE ATT&CK 选编目录](../../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/)：库内已存 T1027、T1566 等原始 HTML 与网页转换稿（2026-12-20 在线抓取，未绑定提交）；本批以固定提交的 STIX 派生对象为主。
- [PayloadsAllTheThings 选编](../../../../../参考资料/引用原文/公开文章与工具选编/PayloadsAllTheThings/HTML Smuggling.md)：含 `HTML Smuggling.md`、`Initial Access.md`、`Office - Attacks.md`（提交 `46208ca8`，MIT）。
- [PE 格式与加载器专题](../../../../../检测响应/内存与执行环境/PE格式与加载器/README.md)：同仓库同提交的 Win32 API 文档副本带 LICENSE；本批按 LNK/Shell Link 主题另选路径，未复制二进制或构建产物。
- Atomic Red Team 测试定义：上游提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（MIT）包含 T1204、T1566 相关原子测试；本目录未复制 atomic-red-team 文件，库内测试片段见下一条专题注释。
- [初始访问与多阶段利用专题](../../README.md)：已有钓鱼与用户执行测试片段拆解、ClickFix/RunMRU、LNK、ISO 的测试定义注释。

## 排除范围

- `attack-stix-data` 的 `enterprise-attack/enterprise-attack.json`（55,277,605 字节）及各领域全量 JSON、`index.json` 等索引与历史版本：超过单文件 5 MB 上限，不入库；只保存派生抽取与说明。
- 各 MicrosoftDocs 仓库的其它页面、二进制、测试数据与 `.git`；`win32-shortcutfile.md` 等已选页中未选用的关联页。
- Microsoft Learn 在线页（HTA `ms536496`、`[MS-ONE]` 概览、OneNote 扩展名阻止页、NVD、微软安全响应中心公告、Sigma 规则页等）：页面未显示明确的再分发许可，只登记 URL；未复制正文。
- 公开研究（HTML smuggling、QakBot OneNote、ClickFix、ISO/IMG、Follina 分析）：许可不明，仅登记 URL。

## 校验

在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`。清单覆盖本目录全部上游文件（含派生 JSON 与抽取说明），不含 `README.md` 与 `SHA256SUMS.txt` 自身。校验日期 2026-12-21（取得日期按 UTC 记为 2026-12-20）。

<!-- kb-navigation:start -->

- [attack-stix-data/](attack-stix-data/README.md)
- [microsoft-sdk-api/](microsoft-sdk-api/README.md)
- [microsoft-win32/](microsoft-win32/README.md)
- [microsoft-windowsserverdocs/](microsoft-windowsserverdocs/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
