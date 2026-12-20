# 拆解注释：ATT&CK 投递与诱饵相关技术对象（派生抽取）

范围：[attack-patterns-selected.json](../上游原文/attack-stix-data/derived/attack-patterns-selected.json)（1,470 行），来源于 mitre-attack/attack-stix-data 提交 `a8db2f52eb933c9c99060c123e088b3326d3a607`；派生方式见 [抽取说明](../上游原文/attack-stix-data/derived/抽取说明.md)。引用片段保留原行号并截取字段；注释为本人补写。此文件为技术定义文本，不是本机实测。

## 0. 文件包装与字段（L1-L20）

```json
1  {
2    "type": "bundle",
3    "id": "bundle--61d00ff1-0cc7-56af-a557-3d51cab71fe0",
4    "spec_version": "2.1",
5    "objects": [
6      {
7        "type": "attack-pattern",
8        "spec_version": "2.1",
9        "id": "attack-pattern--b3d682b6-98f2-4fb0-aa3b-b4df007ca70a",
...
17          "external_id": "T1027"
```

- L2-L5：顶层 bundle 是本次派生新包装；`objects` 中每个对象的字段保持源文件原样。`spec_version` 为 2.1。
- L7-L9、L17：每个对象用 `external_id` 对应 ATT&CK 编号；引用技术时应同时引 `external_id`、行号与固定提交，以避免版本漂移。

## 1. T1027.006 HTML Smuggling（L143-L206）

```json
153          "external_id": "T1027.006"
180      "name": "HTML Smuggling",
181      "description": "Adversaries may smuggle data and files past content filters by hiding malicious payloads inside of seemingly benign HTML files. HTML documents can store large binary objects known as JavaScript Blobs ... Data may also be stored in Data URLs ... HTML5 also introduced a download attribute that may be used to initiate file downloads ...
201      "x_mitre_platforms": [
202        "Linux",
203        "macOS",
204        "Windows"
```

- L180-L181 的完整描述列出三条机制：JavaScript `Blob` 保存原始字节、`Data URLs` 在文档内嵌 MIME 数据、HTML5 `download` 属性触发下载；并指出安全控件可能把内容当作 `text/plain`/`text/html` 等良性 MIME 类型，因而识别不到隐藏的文件。
- 原文还点名 `msSaveBlob` 这类浏览器函数可让 JS 在受害者机器上生成并落盘恶意文件。这些是 ATT&CK 汇总的来源报告描述（引用 Menlo Security 2020、MSTIC NOBELIUM 2021、Outflank 2018、NCC Group 2017）；库内 `external_references` 字段（L149-L174）保留这些来源链接，但本库未复制其正文。
- L201-L204：平台为 Linux/macOS/Windows，说明这是浏览器侧（客户端）通用技术，检测点应在浏览器/下载路径而非仅 Windows 进程。
- 结构要点（据 L181 的机制描述，本库未执行）：文件内容以编码/Base64 或字节数组放入脚本，页面加载时不产生附件特征；用户交互后由脚本还原字节并触发浏览器下载，下载结果才成为磁盘文件。因此邮件/网关在“链接页 HTML 到达”时与“最终二进制落盘”时看到的对象不同。

## 2. T1027.012 LNK Icon Smuggling（L375-L410）

```json
384          "external_id": "T1027.012"
401      "name": "LNK Icon Smuggling",
402      "description": "Adversaries may smuggle commands to download malicious payloads past content filters by hiding them within otherwise seemingly benign windows shortcut files. Windows shortcut files (.LNK) include many metadata fields, including an icon location field (also known as the `IconEnvironmentDataBlock`) ... payloads referenced via external URLs within the LNK icon location field may be downloaded ... invoked by Command and Scripting Interpreter / System Binary Proxy Execution arguments within the target path field of the LNK ...
```

- L402 的三段要点：① `.LNK` 的图标位置字段（`IconEnvironmentDataBlock`）被外链填充，激活后可下载外部载荷；② LNK 目标路径字段中的参数可再通过命令解释器或系统二进制代理执行（T1059/T1218）调用下载的文件；③ 该技术也可在已攻陷主机上用于下载后续载荷。
- 归属线索：L380-L395 的 `external_references` 引用 Unprotect Project “Shortcut Hiding”（2019）与 “Booby Trap Shortcut”（2017）；`created` 为 2023-09-29（L377）。这属于 ATT&CK 的来源报告汇总，库内 win32/sdk-api 文档不描述图标外链解析；不要把两者混为一条已验证事实。
- 与普通 LNK 字段的关系：普通 `.lnk` 保存目标路径、工作目录、参数、显示状态、图标、描述、快捷键（见 [01 注释](01-ShellLink接口字段与解析流程注释.md) 与 links.md L53-L61）。T1027.012 所指的滥用是攻击者把标准字段填成指向外部资源或命令，而非 LNK 文件格式新增字段。

## 3. T1027.017 SVG Smuggling 与其他 T1027 子技术（L55-L58、L583、L654 等）

```json
582      "name": "SVG Smuggling",
583      "description": "Adversaries may smuggle data and files past content filters by hiding malicious payloads inside of seemingly benign SVG files ... SVGs ... can legitimately include <script> tags ...
```

- L583 描述 SVG 是 XML 矢量图，合法包含 `<script>` 标签，可被用来组装/下载载荷、重定向或展示伪造登录/下载界面；可与 HTML Smuggling 结合（HTML 内嵌 SVG）或放在 PDF 等文档中。
- T1027 其它选中子技术（`Compile After Delivery` L115、`Embedded Payloads` L261、`Fileless Storage` L344、`Encrypted/Encoded File` L454、`Compression` L519 等）与本专题的容器/投递相关：压缩可跨归档边界拼接、加密/编码改变字节特征、嵌入载荷把内容放进合法载体。各字段保持原样供查。

## 4. T1204.002 Malicious File 与 T1204.004 Malicious Copy and Paste（ClickFix）

```json
735          "external_id": "T1204.002"
752      "name": "Malicious File",
753      "description": "An adversary may rely upon a user opening a malicious file in order to gain execution ... Adversaries may use several types of files that require a user to execute them, including .doc, .pdf, .xls, .rtf, .scr, .exe, .lnk, .pif, .cpl, .reg, and .iso ..."
```

- L753 明确列出 `.doc`、`.pdf`、`.xls`、`.rtf`、`.scr`、`.exe`、`.lnk`、`.pif`、`.cpl`、`.reg`、`.iso` 等需要用户动作的文件类型，并连接 T1566.001（钓鱼附件）到 T1204.002（用户执行）；本库据此把 ISO/IMG 与 `.lnk` 放在同一“投递载体”讨论，不代表本机测试了 ISO 行为。
- L753 后半段还描述伪装（T1036）与混淆（T1027）、用熟悉命名和“按说明解密后打开”的做法绕过边界；完整文本在库里可读。

```json
843          "external_id": "T1204.004"
880      "name": "Malicious Copy and Paste",
881      "description": "An adversary may rely upon a user copying and pasting code in order to gain execution ... One such strategy is \"ClickFix,\" in which adversaries present users with seemingly helpful solutions—such as prompts to fix errors or complete CAPTCHAs—that instead instruct the user to copy and paste malicious code ... instruct users to open a terminal or the Windows Run Dialog box and execute an arbitrary command ... commands may be obfuscated ..."
```

- L881 明确出现 “ClickFix” 名称；机制是伪造错误/CAPTCHA 提示，诱导用户打开 terminal 或 Windows Run 对话框粘贴命令，且命令可经编码等方式混淆。
- L881 还提到可借钓鱼邮件投递：用户尝试打开附件时看到伪造错误和“可粘贴修复命令”。并说明让用户自己执行有助于绕过邮件过滤、浏览器沙箱等缓解（原文表述，属 ATT&CK 来源描述）。
- 原文的 `external_references`（L845-L874）列出 AhnLab（2024、2025）、ReliaQuest（2024）、Sekoia ClickFake（2025）、CloudSEK（2024）、Proofpoint ClickFix（2024）；本库只保存引用元数据与描述。

## 5. T1218.005 Mshta（HTA 执行代理）

```json
1050          "external_id": "T1218.005"
1097      "name": "Mshta",
1098      "description": "Adversaries may abuse mshta.exe to proxy execution of malicious .hta files and Javascript or VBScript through a trusted Windows utility ... Mshta.exe is a utility that executes Microsoft HTML Applications (HTA) files ... HTAs are standalone applications that execute using the same models and technologies of Internet Explorer, but outside of the browser ... Mshta.exe can be used to bypass application control solutions ... Since mshta.exe executes outside of the Internet Explorer's security context, it also bypasses browser security settings ..."
```

- L1098 说明 `mshta.exe` 是执行 `.hta` 的受信任实用程序；HTA 用 Internet Explorer 模型但位于浏览器之外。原文还给出通过 `mshta` 执行内联脚本与从 URL 直接执行 `.hta` 的示例语法（含 `vbscript:` 与 `http[:]//` 混淆写法；本库不运行）。
- 同一描述还提及 `mshta.exe` 可用于绕过不考虑它的应用控制方案，以及绕过 IE 安全上下文。HTA 侧的独立官方文档在线页（Microsoft Learn `ms536496(v=vs.85)`）因许可不明只登记 URL，未复制正文；需要引用 HTA 格式可信应用/安全上下文时以本 ATT&CK 描述为来源报告，并对在线页核对。

## 6. T1566 钓鱼及子技术（附件、链接、服务）

```json
1312      "name": "Spearphishing Attachment",
1313      "description": "Adversaries may send spearphishing emails with a malicious attachment ... relies upon User Execution ... There are many options for the attachment such as Microsoft Office documents, executables, PDFs, or archived files ... The email may also contain instructions on how to decrypt an attachment ... in order to evade email boundary defenses. Adversaries frequently manipulate file extensions and icons ..."
```

- L1313 说明附件型钓鱼依赖用户打开附件/越过保护；附件包括 Office、可执行文件、PDF、压缩归档；邮件正文可能指导解密/绕过保护并伪装扩展名/图标。

```json
1390      "name": "Spearphishing Link",
1391      "description": "... employs the use of links to download malware contained in email, instead of attaching malicious files to the email itself, to avoid defenses that may inspect email attachments ... links ... require the user to actively click or copy and paste a URL into a browser ..."
```

- L1391 说明链接型钓鱼不把恶意文件作为附件，以避开“检查附件”的防线；用户需点击链接或将 URL 粘入浏览器。该描述还提到 IDN 同形字、URL schema 混淆（整数/十六进制主机名、`@` 前文本被丢弃）与同意钓鱼/OAuth 子话题，均在 L1391 全文内。
- 子技术 T1566.003 `Spearphishing via Service`（L1447-L1448）描述通过第三方服务发消息；与邮件网关检测不同，观测面在协作/SaaS 平台，本专题只在来源表中列名，不展开。
- 关联：T1566.001（L1313）与 T1566.002（L1391）对应本专题“附件 vs 链接”两条投递路径；HTML smuggling 属于链接路径中把 HTML 作为下载器的一类，用户点击后由浏览器触发下载。

## 出处与许可

- 上游：mitre-attack/attack-stix-data，提交 `a8db2f52eb933c9c99060c123e088b3326d3a607`，ATT&CK Enterprise v20.1；派生对象与说明见 `上游原文/attack-stix-data/derived/`。
- 许可：MITRE ATT&CK 使用许可（非独占、免版税；保留 “© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.”），全文在 `上游原文/attack-stix-data/LICENSE.txt`。取得日期 2026-12-20（UTC）。
