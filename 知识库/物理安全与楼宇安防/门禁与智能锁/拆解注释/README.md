# 拆解注释

本目录保存对固定提交上游源码的逐段注释与机制拆解，供对照原文核对字段、分支、常量与失败路径。

## 篇目

| 文件 | 内容 | 证据状态 |
| --- | --- | --- |
| [01-iClass与Seos.md](01-iClass与Seos.md) | Proxmark3 Iceman `hf iclass`/`hf seos`、iClass `hash0(DES(id,K))` 密钥派生与 Cipher 状态机、hashcat 36900/36901 模式；含只读边界与读卡器恢复（R-DEEP-141） | `静态摘录` |

## 上游原文与校验

- 上游文件位于 [../上游原文/](../上游原文/README.md)，按项目拆分：`proxmark3-iclass-26c8edf/`、`hashcat-8d168fa/`；逐文件 SHA-256 见 [../上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- Proxmark3 Iceman 提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`（GPL-3.0）、hashcat 提交 `8d168facaf89fee10992e32f561de8943aedee2b`（MIT）；**独立归档，不并入自写 MIT 内容**。
- 配套只读命令卡：[../命令卡/iClass只读识别.md](../命令卡/iClass只读识别.md)。

## 来源与许可

本目录自写注释采用 MIT；上游源码保留原许可与版权声明。仅用于授权学习、自有卡片只读测试与防御评估；证据状态：`静态摘录`（未编译、未实测）。
