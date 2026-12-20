# LOLDrivers 指标安全边界与样本记录对照

> 对象：LOLDrivers 上游文档 `docs/indicator-safety.md` 与四个驱动 YAML 记录。固定提交 `59c904e1c3f7b6cc4bc600e96950f980a91bd8c5`，许可 Apache-2.0。以下为补写注释，行号以该提交文件为准；上游正文以相对路径保存在本专题 `上游原文/LOLDrivers/`，未改写其内容。

## 1. 读取顺序与注释目标

四个 YAML 分别对应本专题服务/驱动链中的典型类型：Dell `dbutil_2_3.sys`（文档命令给 CVE-2021-21551 的权限提升驱动）、`RTCore64.sys`（EDRSandblast 使用的任意内核读写驱动）、`procexp.Sys`（用于进程保护级别绕过研究的 Process Explorer 驱动）和 `zam64.sys`（资源中关联 Terminator 的驱动）。注释关注两类问题：

1. YAML 中一个样本记录同时放有原始文件哈希、Authenticode 哈希、文件名、公司、Import hash、RichPE 哈希、HVCI 结果等字段，哪些字段可以进入自动检测，哪些只能作为研究线索；
2. `docs/indicator-safety.md` 的离线校验器对 Sigma、YARA、Sysmon、WDAC 的输入约束，以及这些约束能证明什么、遗漏什么。

## 2. `docs/indicator-safety.md` 逐段拆解

### 2.1 离线门禁与“只静态读字节”（`:3-28`）

- `:3-5` 说明合并 catalog、生成器、依赖、工作流或检测改动前运行完整门禁，校验风险指标、解析器错误、过期生成文件与公开副本一致性。
- `:7-20` 列出校验命令：建 Python 3.11 虚拟环境、安装固定依赖、`git lfs pull`、`validate.py`、单元测试、`validate-safety.py`、YARA 规则校验、网站构建与校验。这里的依赖与验证均属于上游项目自身的 CI 门禁，不是本专题的待执行脚本。
- `:22-28` 是安全边界声明：安装依赖并检出后离线运行；对驱动字节做静态读取，文档写明“never execute a driver, compile or install a Windows policy, deploy anything”；依赖版本固定为 pySigma、plyara、yara-python、PyYAML、jsonschema、cryptography；检测生成不读取实时外部 feed、公共后缀列表、当前日期或证书信任服务。

本专题只阅读并摘注这段说明，未安装其依赖、未运行上述命令、未读取或执行驱动样本。

### 2.2 字段语义与导出契约（`:30-53`）

这一节把 catalog 字段分成标识/元数据、标签、哈希、版本信息、签名信息、研究证据与文档链接。对本专题检测设计最重要的几组如下（摘要基于表中语义，不复制整表）：

| 字段组 | 文档赋予的用途 | 检测设计边界 |
| --- | --- | --- |
| `Id`、`Category`、`Verified`、`Author`、`Created` 等 | 条目身份与管理元数据 | 不当作运行时可观测字段 |
| `Tags` | 目录标签；具体驱动的可行 hunting selector 来自具体文件名标签，通用名被排除 | 所有标签不应直接扩成阻断表达式 |
| `KnownVulnerableSamples` 的原始 MD5/SHA1/SHA256 | 原始文件哈希，可进入 hash feed、Sigma、Sysmon、YARA、ClamAV | 适合按文件字节精确匹配 |
| `Authentihash` | 去掉 Authenticode 签名内容后的哈希，WDAC deny 规则用 SHA1/SHA256 | 与原始文件哈希不同，按不同规则类型分别使用 |
| `PageHash` | 页面哈希研究字段，当前无记录，文档声明不推导 | 不据此构造规则 |
| `Imphash`、`RichPEHeaderHash` | 研究用途，文档排除在独立规则外 | 仅作相似性/研究线索 |
| `Filename`、`OriginalFilename`、`InternalName`、`FileVersion`、`Product`、`Company` 等 | ResearchEvidence 类元数据，多个样本可复用 | 字段可受样本或版本影响，文档禁止自动阻断 |
| `Publisher`、`Signature` | 签名证据 | 文档说明不从该组直接生成 WDAC deny |
| `TBS`、`Thumbprint` | 证书与指纹信息，含义不同 | 二者按不同字段用途处理 |
| `Commands`、`Resources`、`Detection[]` | 文档命令、参考链接、检测链接的容器 | 不是自动可执行 selector |
| `LoadsDespiteHVCI` | 样本级 HVCI 结果 | 仅对同一批确切哈希做筛选，不外推到同名驱动或其他样本 |

表中 `Detection[]` 的链接指向检测文件（例如 YARA、Sigma、Sysmon 配置），但 YAML 中的 URL 本身只是索引证据，规则内容要另行取得和校验。

### 2.3 规则生成与校验边界（`:117-153`）

- `:119-124`：`validate-safety.py` 在临时目录运行真实 `gen-files.py` 并重新生成公开 API，解析输出和已有检测文件；提交的生成字节要与重新生成的 revision 一致，生成前后对源 YAML 做字节指纹校验。该段证明的是上游校验链路的设计，不是本机执行结果。
- `:126-129`（Sigma）：使用 pySigma 条件解析器，检查非空受支持 selector、精确哈希、作用域名称和路径边界；当前只支持单选择契约。
- `:130-135`（YARA）：用 plyara 与本地 libyara 编译。每条规则都必须有完整 raw-file 哈希；改名驱动排除项仍以 AND 连接；五个既有文件名作为兼容别名保留；旧版 VersionInfo/字符串启发式不再独立匹配无关文件、嵌入的驱动片段或内存镜像；只有 Authenticode 哈希的样本没有 raw YARA 规则，由 WDAC 与 Authenticode feed 覆盖。
- `:136-137`（Sysmon）：解析 XML，要求每个生成的事件过滤器包含精确 raw file hash；空事件选择器和仅 import hash 选择器都通不过。
- `:138-150`（WDAC）：生成的 deny 仅使用 Authenticode SHA1/SHA256；基线 `Allow FileName="*"` 是 deny-list 脚手架，不是阻断指标；独立编写的非哈希 signer 规则必须同时满足精确 publisher、精确 file/product 和四段版本边界；通配、缺失上界、反向区间等结构检查不通过；校验器保持作用域与 AND/OR 不变；缺失基线 allow 也不通过，以免 WDAC 默认拦截误伤无关文件。
- `:151-153`（其他 feed）：hash feed、ClamAV 的 `SHA256:size:name`、Lacework 等值过滤器有各自格式解析器与成员校验；坏哈希不会退回用名称或 publisher 代替。

### 2.4 生成文件所有权与快照（`:157-174`）

`:157-164` 使用 `detections/.generated-files.json` 记录所有权；协调过程只移除生成器不再产出、且以前归它所有的文件；未归属文件保留并接受校验，生成器不覆盖已存在的未归属路径；符号链接逃逸会被校验拦下。旧行为（Sigma 生成器删除整个输出目录、YARA 保留已消失规则）已去掉。

`:166-174` 说明独立贡献的旧版 WDAC 策略和下载的 Microsoft 快照按字节保留在 `evidence/policies/`，只有 context-only 扩展；没有给仅含下限的 publisher deny 编造版本上界；活动 WDAC 由 catalog 的 Authenticode 证据重新生成；第三方策略下载留在 `.context/`；摘要解析器不会把带 signer 的 FileAttrib 约束压平成单独的文件名匹配。

### 2.5 证据边界与未覆盖项（`:188-224`）

- `:190-199`：门禁交叉核对与已水合二进制关联的声明 raw 摘要；矛盾哈希不通过；Git LFS pointer 只做 SHA256/size 核对，未提供 SHA1/MD5 时门禁不据此补值；完整引擎控制需要已水合对象。
- `:211-216`：证书一致性不等于链信任、吊销状态、对 PE 的签名验证或样本来源证明；旧记录只有 subject/TBS 元数据，没有嵌入 DER，这些元数据不足以重建或验证实际证书；新提取保留 canonical subject/issuer、DER 和证书指纹，不猜测历史身份。
- `:218-224`：libyara match/compile 和 pySigma 解析有本地测试；Windows WDAC/ConfigCI 编译与执行、Sysmon 安装和事件评估、ClamAV 数据库加载、Lacework 托管查询引擎都没有在该 macOS/Linux 门禁执行。XML/格式/引用检查是保守的离线契约，不是原生 Windows 或托管引擎的认证。版本边界检查只验证结构与引用，生成 WDAC 使用精确 image hash。

## 3. 四个 YAML 的样本记录对照

以下行号均指 `上游原文/LOLDrivers/yaml/` 下对应文件。示例哈希用缩写并注明行号；完整值在原文。

### 3.1 Dell `dbutil_2_3.sys`（`a4eabc75-edf6-4b74-9a24-6a26187adabf.yaml`）

- 身份与引用：`Id` 为 `a4eabc75-edf6-4b74-9a24-6a26187adabf`（`:1`）、标签 `dbutil_2_3.sys:2-3`、`Verified: 'TRUE':4`、`Author` 字段在 `:5`、创建 `2023-01-09:6`、`MitreID: T1068:7`、`Category: vulnerable driver:8`。
- 文档命令与参考：`Commands:9-15` 是创建服务并启动的文档字符串；`Resources:16-19` 指向 physmem_drivers、SentinelOne 与 Dell 公告；`Detection: []:20`。
- 样本记录从 `KnownVulnerableSamples:24` 开始。第一样本字段顺序为 `Authentihash:25-28`、`Filename: dbutil_2_3.sys:36`、`InternalName: '' :56`、原始 `MD5:57`、`OriginalFilename: '' :60`、`Product: '' :61`、`Publisher: Dell Inc.:63`、原始 `SHA1:68`、原始 `SHA256:69`、`Imphash:187`、`LoadsDespiteHVCI: 'FALSE':188`。
- 哈希分离：该样本的 Authentihash SHA256 以 `fe4270a6...` 开头（`:28`），而原始文件 SHA256 以 `0296e2ce...` 开头（`:69`）。两者不同，说明同一 PE 在去除签名前后哈希不同。EDRSandblast `DriverDBUtil.c:9` 注释引用的是原始文件哈希 `0296e2ce...`，这是匹配驱动文件、而非 WDAC Authenticode 规则的场景。
- 字段空值与元数据：`InternalName`、`OriginalFilename`、`Product` 空，`Company` 为空（`:29`），但 `Publisher` 为 Dell（`:63`）。这直观显示了为何单独用文件属性或 company 做阻断会遗漏或漂移。

### 3.2 `RTCore64.sys`（`275c80c5-a67c-4536-b29e-4e481242cb01.yaml`）

- 条目：`Tags: RTCore64.sys:2-3`、`Verified: 'TRUE':4`、`Author: Nasreddine Bencherchali:5`、`Created: '2023-05-06':6`、`MitreID: T1068:7`、`Category: vulnerable driver:8`。
- 文档命令与资源：`Commands:9-15`；`Resources:16-18` 包含内部研究链接与 Microsoft 的 `VulnerableDriver:Win32/Rtcore64` 描述页；`Detection: []:19`。
- 第一样本：`Filename: RTCore64.sys:24`、原始 `MD5:25`、`SHA1:26`、`SHA256:27`（`03e05814...`）；`Authentihash:28-31`（SHA256 `b8eb26b6...`）；`Description: '':32`；`Imphash:190`；`LoadsDespiteHVCI: 'FALSE':191`。
- 与本专题的对应：EDRSandblast 的 `DriverRTCore.c` 用这个驱动的 IOCTL 做任意读/写，YAML 的 `Commands` 只描述服务创建/启动方式，可供识别该驱动以服务方式加载后的系统事实；YAML 本身不含 IOCTL 结构或调用代码。

### 3.3 `procexp.Sys`（`0567c6c4-282f-406f-9369-7f876b899c25.yaml`）

- 条目：`Tags: procexp.Sys:2-3`、作者 `Nasreddine Bencherchali:5`、`Created: '2023-05-06':6`、`MitreID: T1068:7`、`Category: vulnerable driver:8`。
- 文档链接：`Commands:9-15`；`Resources:16-24` 包含 waawaa 的 PPL 绕过文章（`:19`）、Yaxser/Backstab 仓库中 `resources/PROCEXP.sys`（`:22`）与 Sophos 关于 Aukill EDR killer 的报道（`:23`）；`Detection:25-105` 为多个 YARA 签名和 Sysmon 配置链接。
- 第一样本从 `KnownVulnerableSamples:109` 开始：`Filename: procexp.Sys:110`、原始 `MD5:111`、`SHA1:112`、`SHA256:113`（`075de997...`）；`Authentihash:114-117`（SHA256 `c5732937...`）；`Description: Process Explorer:118`、`Company: Sysinternals - www.sysinternals.com:119`、`InternalName: procexp.sys:120`、`OriginalFilename: procexp.Sys:121`、`FileVersion: '16.32':122`、`Product: Process Explorer:123`；`Imphash:268`；`LoadsDespiteHVCI: 'FALSE':269`。
- 解释：Process Explorer 的合法签名元数据（Sysinternals、公司、版本）并不排除该驱动在特定版本/接口下被公开研究用于 PPL/保护绕过。检测侧因此把“签名合法”和“行为/接口可被滥用”分开处理；YAML 的 `Resources` 与 `Detection` 指向的是公开研究与规则，不是驱动合法性的结论。

### 3.4 `zam64.sys`（`e5f12b82-8d07-474e-9587-8c7b3714d60c.yaml`）

- 条目：三个标签 `zam64.sys`、`zamguard32.sys`、`zamguard64.sys:2-5`；`Verified: 'TRUE':6`；`Author` 字段在 `:7`；`Created: '2023-01-09':8`；`MitreID: T1068:9`、`CVE: CVE-2018-5713:10-11`、`Category: vulnerable driver:12`。
- 文档命令与资源：`Commands:13-19`；`Resources:20-25` 包含 ZeroMemoryEx/Terminator（`:25`）；`Detection:26-36` 列出 yara_signature、sigma_hash、sigma_names、sysmon_hash_detect、sysmon_hash_block 五类链接。
- 第一样本：`Filename: zam64.sys:41`、原始 `MD5:42`、`SHA1:43`、`SHA256:44`；`Authentihash:45-48`（SHA256 `1997b721...`）；`Description: ZAM:49`、`Company: Zemana Ltd.:50`、`ProductVersion: 2.18.371:55`；`Imphash:293`；`LoadsDespiteHVCI: 'TRUE':294`。
- 解释：该样本被标为在 HVCI 下仍可加载（文档字段 `LoadsDespiteHVCI: 'TRUE'`）。这个值只对该条记录及样本哈希成立，不意味着所有 `zam64.sys` 版本或所有 HVCI 配置都同样加载；检测和策略设计需同时依赖哈希、服务加载路径、HVCI/策略状态与驱动接口行为。

### 3.5 对照表的横向结论

1. **哈希分层**：raw file hash（`:69`、`:27`、`:113`、`:44`）与 Authentihash（`:28`、`:31`、`:117`、`:48`）在同一 YAML 内成对出现且通常不同；Sigma/Sysmon/YARA 按文档走 raw file hash，WDAC deny 走 Authenticode SHA1/SHA256。
2. **元数据只作线索**：`Publisher: Dell Inc.`、`Company: Sysinternals`、`ProductVersion: 2.18.371` 等可能正确但不足以区分被滥用版本或恶意改名副本；文件名标签是 hunting selector，不是阻断充分条件。
3. **HVCI 结果为样本级**：四个第一样本的 `LoadsDespiteHVCI` 分别为 FALSE/FALSE/FALSE/TRUE（`:188`、`:191`、`:269`、`:294`）；该字段仅筛选同一批确切哈希，不据单个样本外推到整套产品目录。
4. **空 Detection 与外部引用的差异**：DBUtil 和 RTCore 的 `Detection:[]` 表示条目没有附检测文件；procexp 与 zam64 有外链。无论是否有外链，都不表示本专题已验证或已运行这些规则。

## 4. 对 A9 检测设计的映射

| LOLDrivers 文档结论 | A9 的观测落点 | 设计含义 |
| --- | --- | --- |
| Sysmon 过滤器必须包含精确 raw hash（`indicator-safety.md:136-137`） | Sysmon Event ID 6/7 驱动加载事件、驱动文件名和 hash | 驱动加载事件适合精确文件识别；名称单独用会更易漂移 |
| Sigma 需精确哈希与路径边界（`:126-129`） | 服务创建/启动相关 Windows 审计或 Sysmon ProcessCreate | 以服务名/路径为主的规则需有哈希或明确边界；服务名可随机化 |
| YARA raw 哈希、Authentihash-only 不生成 YARA（`:130-135`） | 文件扫描/取证镜像 | 内存镜像或剥离签名场景不套用 raw YARA；需要单独签名或内存规则 |
| WDAC deny 仅 Authenticode SHA1/SHA256（`:138-150`） | App Control event、策略 blocked event | 策略阻止的是签名/哈希维度；不替代对已加载驱动内存行为的观测 |
| HVCI 样本级（`:30-53`、YAML `LoadsDespiteHVCI`） | HVCI/System Guard 状态与驱动加载事件关联 | 需采集 HVCI 状态和样本级结果，避免以单一产品目录作为“全部被禁”的断言 |
| 未测 Windows WDAC/Sysmon 引擎（`:218-224`） | 本专题检测映射 | 这些是预期推理，不是本机实测 |

## 5. 未执行与待验证项

- 本专题只静态阅读上游文档与 YAML，未运行 `bin/validate-safety.py`、`gen-files.py` 或任何上游脚本，未安装依赖，未编译或加载驱动，未在 Windows 上验证 WDAC/ConfigSysmon/YARA 结果。
- 未拉取 `detections/` 目录中的实际规则文件或 `drivers/` 二进制；本注释中的规则方向来自文档描述与 YAML `Detection[]` 的链接文本。若后续需要逐条规则审阅，应在同一固定提交下单独收集对应文件并做许可与 SHA-256 登记。
- 未对 `LoadsDespiteHVCI` 做复现实验；四个样本的取值仅按 YAML 记录转述。

## 6. 出处、版本与许可

- 上游：magicsword-io/LOLDrivers，固定提交 `59c904e1c3f7b6cc4bc600e96950f980a91bd8c5`，取得日期 2026-12-20。
- 选取文件：`docs/indicator-safety.md`、`README.md`、`LICENSE`，以及上述四个 YAML（路径见本专题 `上游原文/README.md`）。
- 许可：Apache License 2.0（上游 `LICENSE` 随附于 `上游原文/LOLDrivers/LICENSE`）。本注释为补写，原文未改动。
- 引用行号均按固定提交下文件计算。
