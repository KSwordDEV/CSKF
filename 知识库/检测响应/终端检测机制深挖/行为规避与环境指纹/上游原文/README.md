# 上游原文说明

本目录保存 A8「行为规避与环境指纹」专题选用的公开来源，取得日期 **2026-12-20**。源码、文档、示例结果均为来源仓库在下列固定提交下的文件副本，除 MITRE ATT&CK 摘录外未改写内容；未克隆 `.git`，未保存二进制、构建产物或超过 5 MB 的单文件。本目录只用于静态阅读和源码分析，没有编译或运行其中程序。

## 来源清单

| 目录 | 仓库与地址 | 固定提交 | 许可依据 | 选取范围 |
| --- | --- | --- | --- | --- |
| `pafish/` | a0rtega/pafish，<https://github.com/a0rtega/pafish> | `b497899ff355ea7b9ecc1f5cd34a9fd1def02aec` | GPL-3.0，原文 [pafish/LICENSE.txt](pafish/LICENSE.txt) | `LICENSE.txt` 与 `pafish/` 下 20 个 `.c/.h`：`main`、`gensandbox`、`rtt`、`cpu`、`vmware`、`vbox`、`sandboxie`、`debuggers`、`common`、`utils`、`types`。用于延时、RTT、CPUID、厂商与资源检查。 |
| `al-khaser/` | LordNoteworthy/al-khaser，<https://github.com/LordNoteworthy/al-khaser> | `a14ba9f014ecba3659e5f939109259ca8c3a04fa` | GPL-2.0，原文 [al-khaser/LICENSE](al-khaser/LICENSE) | 6 个文件：[`TimingAttacks/timing.cpp`](al-khaser/al-khaser/TimingAttacks/timing.cpp)、[`AntiDebug/ParentProcess.cpp`](al-khaser/al-khaser/AntiDebug/ParentProcess.cpp)/`.h`、[`AntiVM/Generic.cpp`](al-khaser/al-khaser/AntiVM/Generic.cpp)/`.h` 与许可。 |
| `VMDE/` | hfiref0x/VMDE，<https://github.com/hfiref0x/VMDE> | `57b1f5851e3a149039e976b8b1f856d3c714e218` | MIT，原文 [VMDE/LICENSE.md](VMDE/LICENSE.md) | [README](VMDE/README.md)、`src/vmde/` 的 `detect.c`、`main.c`、`sup.c`、`sup.h` 与许可。`detect.h` 含占位符式常量，未复制。 |
| `windows-command-line-obfuscation/` | wietze/windows-command-line-obfuscation，<https://github.com/wietze/windows-command-line-obfuscation> | `dd9c29e82ffc8375e97fabb98971c9c19ca01326` | AGPL-3.0，原文 [LICENSE](windows-command-line-obfuscation/LICENSE) | 许可、[README](windows-command-line-obfuscation/README.md)、`analyse_obfuscation/` 四个模块（`run.py`、`helpers.py`、`output_results.py`、`test_process_obfuscation.py`）及 `sample_results/` 的 `at.log`、`netsh.log`、`powershell.log`、`wmic.log` 四份上游历史输出。 |
| `MicrosoftDocs-sdk-api/` | MicrosoftDocs/sdk-api，<https://github.com/MicrosoftDocs/sdk-api> | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC-BY-4.0，原文 [sdkapi-LICENSE](MicrosoftDocs-sdk-api/sdkapi-LICENSE)；代码 MIT，原文 [sdkapi-LICENSE-CODE](MicrosoftDocs-sdk-api/sdkapi-LICENSE-CODE) | 两份许可及 19 篇函数/结构文档（见下）。 |
| `MicrosoftDocs-win32/` | MicrosoftDocs/win32，<https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC-BY-4.0，原文 [win32-LICENSE](MicrosoftDocs-win32/win32-LICENSE) | [desktop-src/SecBP/understanding-pe-signatures.md](MicrosoftDocs-win32/desktop-src/SecBP/understanding-pe-signatures.md) 与许可。 |
| `MITRE-ATTACK-STIX/` | mitre-attack/attack-stix-data，<https://github.com/mitre-attack/attack-stix-data> | `a8db2f52eb933c9c99060c123e088b3326d3a607` | MITRE 自定义许可，原文 [LICENSE.txt](MITRE-ATTACK-STIX/LICENSE.txt)（须保留版权声明与许可；© 2026 The MITRE Corporation） | 许可、上游 [README](MITRE-ATTACK-STIX/README.md)，以及从 Enterprise ATT&CK 20.1 裁剪出的 [enterprise-attack-20.1-selected.json](MITRE-ATTACK-STIX/enterprise-attack-20.1-selected.json)。 |

### sdk-api 选入的 19 篇文档

路径均在 `sdk-api-src/content/` 下，文件名保留上游的 `nf-`/`ns-` 前缀：

- `fileapi/`：`nf-fileapi-getdiskfreespaceexw.md`。
- `processthreadsapi/`：`nf-processthreadsapi-createprocessw.md`、`nf-processthreadsapi-updateprocthreadattribute.md`。
- `synchapi/`：`nf-synchapi-sleep.md`、`nf-synchapi-waitforsingleobject.md`、`nf-synchapi-waitformultipleobjects.md`。
- `sysinfoapi/`：`nf-sysinfoapi-getsystemfirmwaretable.md`、`nf-sysinfoapi-getsysteminfo.md`、`nf-sysinfoapi-gettickcount.md`、`nf-sysinfoapi-gettickcount64.md`、`nf-sysinfoapi-globalmemorystatusex.md`。
- `threadpoollegacyapiset/`：`nf-threadpoollegacyapiset-createtimerqueuetimer.md`。
- `winbase/`：`nf-winbase-queryfullprocessimagenamew.md`、`ns-winbase-startupinfoexw.md`。
- `wintrust/`：`nf-wintrust-winverifytrust.md`、`ns-wintrust-wintrust_data.md`。
- `winuser/`：`nf-winuser-getcursorpos.md`、`nf-winuser-getlastinputinfo.md`、`nf-winuser-getsystemmetrics.md`。

### ATT&CK 摘录范围

`enterprise-attack-20.1-selected.json` 是从上游 20.1 版的 Enterprise ATT&CK STIX bundle 中筛选出的派生文件，不是上游原文件：保留 15 个 `attack-pattern` 对象及 9 个相关 `relationship`，对象字段未改写，bundle 外层 `id` 为筛选后生成。覆盖 T1204（含 .001/.002/.003）、T1497（含 .001/.002/.003）、T1027（含 .010）、T1134（含 .004）、T1553（含 .005）与 T1036。未保存完整 ATT&CK 数据集。MITRE 许可要求复制时保留其版权声明与许可，本目录保留原 `LICENSE.txt` 并在正文注明来源。

## 排除范围与许可说明

- 各仓库只保留上表列出的相关文件；其余功能模块、测试语料、构建脚本、二进制、`.git` 和历史版本未归档。`detect.h` 因含非实际值的占位符常量而未复制。
- 开源代码按各自许可使用：pafish 为 GPL-3.0、al-khaser 为 GPL-2.0、VMDE 为 MIT、命令行混淆工具为 AGPL-3.0；再分发或修改需遵守对应条款。Microsoft 文档为 CC-BY-4.0（署名）；示例代码许可为 MIT。MITRE ATT&CK 按其自定义许可保留声明与许可。知识库自写正文采用 MIT，不改变原文许可。
- pafish 的 `rtt.c`、VMDE 的 `detect.c` 等包含钩子、反调试或设备访问代码；命令行工具的样例结果会列出真实程序接口形式。这里仅保存作静态研读，未在本工作区执行，也未在本机验证其输出。

## 校验

[SHA256SUMS.txt](SHA256SUMS.txt) 对七个来源目录下保存的 69 个文件记录 SHA-256（不包含本说明与清单自身）。清单由以下命令生成，路径相对于本目录，按 NUL 分隔并以字节序排序：

```bash
find . -type f ! -name SHA256SUMS.txt -printf '%P\0' | sort -z | xargs -0 sha256sum > SHA256SUMS.txt
```

校验时在本目录运行 `sha256sum -c SHA256SUMS.txt`，69 项均须输出 `OK`。

## 出处与取得日期

- 取得日期：2026-12-20。
- 上游仓库、固定提交与许可见上表；每个文件的哈希见 [SHA256SUMS.txt](SHA256SUMS.txt)。

<!-- kb-navigation:start -->

- [MITRE-ATTACK-STIX/](MITRE-ATTACK-STIX/README.md)
- [MicrosoftDocs-sdk-api/](MicrosoftDocs-sdk-api/)
- [MicrosoftDocs-win32/](MicrosoftDocs-win32/)
- [VMDE/](VMDE/README.md)
- [al-khaser/](al-khaser/)
- [pafish/](pafish/)
- [windows-command-line-obfuscation/](windows-command-line-obfuscation/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
