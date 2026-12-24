# Burp / Nessus / AWVS 场景卡与证据规范

## 标题与范围

本专题给出 Burp Suite、Tenable Nessus、Acunetix WVS（AWVS，现品牌 Invicti Web + API / Invicti Standard）三类商业 Web 扫描工具在授权测试中的配置、扫描策略与范围限制、结果复核与误报处理、报告字段与证据保存格式。落点服务于「工具场景卡」：一张场景卡描述「一个工具/阶段 × 一个具体动作」，不替代 [Web命令卡](../Web命令卡/README.md) 中的单条命令卡。

三款工具均为商业软件，本专题只核对厂商公开官方文档，未安装、启动或运行任何扫描器，未对任何目标发起请求；证据状态为 `文档核对`。示例主机统一写作 `<TARGET_HOST>`、`<SCOPE_FILE>`、`<REPORT_FILE>`，不使用真实域名、真实凭据或真实目标地址。

## 机制与材料拆解

### 1. Burp Suite：范围、扫描模式与证据视图

- **范围限制**：[Burp-Setting-Target-Scope.html](上游原文/Burp-Setting-Target-Scope.html)「Step 4: Set the target scope」写明在 `Target > Site map` 右键目标节点选择 `Add to scope`，并在弹窗选择 `Yes to exclude out-of-scope traffic`；「Step 5: Filter HTTP history」要求选择 `Show only in-scope items`，此后「out-of-scope traffic is no longer logged in the site map or proxy history」。这给出范围控制的两个可核对点：作用域定义与范围外流量是否停止记录。
- **授权与扫描策略**：[Burp-Running-Your-First-Scan.html](上游原文/Burp-Running-Your-First-Scan.html)「Step 2」明确 `you should only use Burp Scanner against non-production systems. Do not run scans against third-party websites unless you have been authorized to do so by the owner.`；「Step 3: Configure the scan」说明在 `Scan configuration` 选择 `Use a preset scan mode` 与 `Lightweight`（官方称最高 15 分钟、高层概览）；「Step 6」指出问题证据在 `Issues` 标签的 `Advisory`（描述与修复建议）及相邻 `Request and Response` 证据标签中查看。
- **报告导出**：[Burp-Generate-Reports.html](上游原文/Burp-Generate-Reports.html)「Step 1–3」给出从 `Target > Site map` 选择 `Issues > Report issues for this host`，在向导中设定详略程度，并指定带 `.html` 扩展名的文件保存；报告字段与 Host/路径/问题类型的对应关系写卡时核对当前版本。

### 2. Nessus（10.12.x）：扫描类型、结果视图与导出格式

- **扫描类型与调度**：[Nessus-Scans.html](上游原文/Nessus-Scans.html) 的表格列出 `Scan Type`（`Host Discovery`、`Vulnerability`、`Compliance`、`Web Application`、`Attack Surface Discovery`、`Agent`）与 `Schedule`（`On Demand`、`Triggered`、`Disabled`），并说明列表列还包括 `Name`、`Last Scanned`。范围限制通过目标列表与扫描类型共同体现，不能仅凭「On Demand」判断授权范围。
- **结果复核视图**：[Nessus-ScanResults.html](上游原文/Nessus-ScanResults.html) 列出 `Dashboard`、`Scan Summary`、`Hosts`、`Vulnerabilities`（按严重性排序）、`Compliance`、`Remediations`、`Notes` 等视图，并提示可按 VPR Score 排序；复核时须区分「插件判定结果」与「经手工复核的确认项」。
- **导出与证据格式**：[Nessus-ScanReportFormats.html](上游原文/Nessus-ScanReportFormats.html) 写明 `Nessus` 导出为 `.nessus` XML 文件，包含目标列表、用户定义策略与扫描结果，且「Nessus strips the password credentials so they are not exported as plain text in the XML」；另支持用报告模板生成 HTML/PDF 报告，Essentials 档位不支持导出或报告。证据保存应同时保留原始 `.nessus` XML 与可读报告，并记录模板与版本。
- **版本线索**：[Nessus-GettingStarted.html](上游原文/Nessus-GettingStarted.html) 标题为 `Welcome to Tenable Nessus 10.12.x`，页内 `Last updated: December 15, 2026`，并列出 Essentials 免费档位对 5 个 IP 与 30 天延迟插件源的限制。

### 3. AWVS / Invicti Standard：品牌演进与误报处理定位

- **AWVS 与 Invicti 的关系**：[Acunetix-Website-Security-Scanner.html](上游原文/Acunetix-Website-Security-Scanner.html) 页面标题为 `Invicti Website Security Scanner`，页内注明 `Acunetix is now Invicti Web + API`；[Invicti-Standard-ReleaseNotes.html](上游原文/Invicti-Standard-ReleaseNotes.html) 记录 `Release v26.12.0`（2026-12-10）及 `v26.11.1` 的修复项，其中「Authentication verifiers after system updates」与「Query parameters with quotation marks」说明认证验证器与请求编码错误会直接影响扫描覆盖与误报。
- **未取得部分**：`docs.acunetix.com` 在当前网络下 TLS 握手失败，AWVS 13.x 扫描策略、认证配置、报告字段的逐项原文**未取得**；具体界面字段写卡时核对本地授权安装或可访问的官方手册，不据此推断。

### 4. 场景卡字段与配置核对表

| 工具 | 场景卡粒度（一卡一动作） | 配置与范围字段 | 结果/证据字段 |
| --- | --- | --- | --- |
| Burp Suite | 例如「设置 Target Scope 并排除范围外流量」「以 Lightweight 预设发起首次扫描」「按主机导出 HTML 报告」 | `Target > Site map` 作用域节点、`Show only in-scope items`、扫描预设（`Lightweight`）、`Scan configuration`、认证会话配置 | `Dashboard` 任务状态、`Issues` 列表、`Advisory` 描述与修复建议、`Request`/`Response` 证据、导出文件名与 `.html` 扩展名 |
| Nessus | 例如「按授权目标创建 Host Discovery/Vulnerability 扫描」「按视图复核扫描结果」「导出 `.nessus` XML 与模板报告」 | `Name`、`Scan Type`、`Schedule`（`On Demand`/`Triggered`/`Disabled`）、目标列表、插件/策略、凭据（导出时被剥离） | `Dashboard`/`Scan Summary`、`Hosts`、`Vulnerabilities`、`Compliance`、`Remediations`、`Notes`、`.nessus` XML、HTML/PDF 报告模板 |
| AWVS / Invicti | 例如「核对目标组与排除列表」「核对认证验证器状态」「导出扫描问题证据」 | 目标组、排除列表、扫描策略、认证验证器；v26.11.1 修复记录表明系统更新后验证器可能消失并导致认证扫描失败 | 问题清单与详情、认证验证器状态、导出文件；AWVS 13.x 具体字段名写卡时核对 |

三款工具的共同边界：范围定义必须先于扫描启动；预设模式与插件/检查集版本须随结果一并保存；认证态失效与范围外跳转会同时造成漏报与越界风险。

### 5. 误报复核与证据链流程

1. **源头判定**：从 `Advisory`、插件说明或问题详情确认检查逻辑依据（版本横幅、响应头、反射参数、报错文本等），区分「实证型」与「推断型」结论。
2. **最小复现**：保留触发问题的原始请求与响应，去掉会话令牌与真实凭据后作为证据；必要时按授权在隔离环境重放确认。
3. **边界排除**：核对是否为 WAF 自定义页、CDN 错误页、负载均衡健康检查、扫描器专用 UA 触发的差异化响应，或认证验证器失效导致的未登录视图。
4. **结论分级**：每条发现标「已确认 / 待复核 / 误报」，误报记录触发条件与排除理由，不以删除记录代替复核。
5. **版本记录**：记录扫描器版本、预设/策略名、插件或检查集版本与扫描时间；Invicti Standard v26.11.1 与 v26.12.0 的修复项说明同一目标在不同版本可能得到不同结果。

## 检测观测与核对清单

| 环节 | 信号与日志/事件字段 | 误报边界与核对动作 |
| --- | --- | --- |
| 范围控制 | Burp `Target > Site map` 的 in-scope 列表与 HTTP history 过滤；Nessus 扫描 `Name`/`Scan Type`/目标列表；Invicti 目标组与排除列表 | 范围外流量可能仍由浏览器或代理产生；是否在代理历史中落盘取决于 Burp 的排除选项，须以配置项核对而非仅看过滤视图。 |
| 扫描行为 | 请求速率、并发、认证会话状态、 crawler 覆盖路径、`Scan configuration` 预设模式与插件/检查集版本 | 限速、WAF 拦截、登录态失效会造成漏报；扫描器 UA/指纹会被应用差异化响应，产生仅对扫描器成立的假阳性。 |
| 结果复核 | Burp `Advisory` + `Request/Response`；Nessus `Vulnerabilities`/`Hosts`/`Remediations` 与 `.nessus` XML；Invicti 问题详情与认证验证器状态 | 版本号横幅、默认页面、通用响应头最易误报；须以最小可复现请求与响应字节核对，标注「已确认 / 待复核 / 误报」。 |
| 证据保存 | 原始请求/响应、时间戳、工具版本、策略或预设名、插件/检查集版本、目标与范围授权编号、报告模板 | 只保存截图不足以复核；导出文件需确认是否剥离凭据（Nessus `.nessus` 已明确剥离口令），且不得在报告中写入真实凭据。 |

报告字段建议（自写模板，按授权要求调整）：授权编号与范围、工具与版本、策略/预设/插件集、扫描起止时间、目标清单、问题 ID 与严重性、请求与响应证据引用、复核结论与理由、误报处理记录、复测建议、证据文件 SHA-256。

ATT&CK ID：工具配置与证据规范不属于具体攻击技术，写卡时核对（不预填 ID）。

核对清单（文档核对动作，未执行扫描）：
1. 每次扫描前核对书面授权、目标清单与排除项，禁止对第三方部署发起未授权扫描。
2. 记录工具版本、预设模式、插件/检查集版本与认证前提，保证结果可复现。
3. 对每条高/中危发现核对原始请求响应字节，区分工具推断与手工确认。
4. 误报登记注明触发条件与排除理由，不直接删除历史记录。
5. 导出文件与报告分开归档，核对导出格式是否包含凭据字段。

### 证据保存格式模板（自写）

```text
<ENGAGEMENT_ID>/
  authorization.md           # 授权编号、目标清单、时间窗、允许/禁止动作、数据处置约定
  config/
    <TOOL>-<VERSION>-preset.txt   # 工具版本、预设/策略名、插件集或检查集版本、范围与排除项
  evidence/
    <ISSUE_ID>-request.txt    # 最小复现请求，脱敏后保存
    <ISSUE_ID>-response.txt   # 对应响应，含状态码与关键头
    <ISSUE_ID>-review.md      # 复核结论、误报理由、复测建议
  exports/
    <REPORT_FILE>.nessus / .html / .pdf   # 原始导出与可读报告分存
  SHA256SUMS.txt              # 所有证据文件的 SHA-256
```

占位符 `<ENGAGEMENT_ID>`、`<TOOL>`、`<VERSION>`、`<ISSUE_ID>`、`<REPORT_FILE>` 按授权任务替换；文件名与目录中不写真实目标域名、真实用户或真实凭据。

## 来源与许可

- 来源文档：PortSwigger Burp Suite 官方文档 3 页（[Setting the target scope](上游原文/Burp-Setting-Target-Scope.html)、[Running your first scan](上游原文/Burp-Running-Your-First-Scan.html)、[Generate reports](上游原文/Burp-Generate-Reports.html)）；Tenable Nessus 10.12.x User Guide 4 页（[GettingStarted](上游原文/Nessus-GettingStarted.html)、[Scans](上游原文/Nessus-Scans.html)、[ScanResults](上游原文/Nessus-ScanResults.html)、[ScanReportFormats](上游原文/Nessus-ScanReportFormats.html)，页内 `Last updated: December 15, 2026`）；Acunetix / Invicti 2 页（[Website Security Scanner](上游原文/Acunetix-Website-Security-Scanner.html)、[Invicti Standard release notes](上游原文/Invicti-Standard-ReleaseNotes.html)，页内 `Release v26.12.0`）。
- 取得时间：2026-12-24；原始 URL、抓取结果与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 适用条件：商业工具文档版权归各厂商，**独立归档，不并入自写 MIT 内容**；本专题自写模板与核对清单采用 MIT。仅用于授权范围内的测试与教学，不代表厂商最新界面。
- 证据状态：`文档核对`。仅核对抓取的官方公开 HTML 页面，未安装或运行三款工具，未执行扫描或导出；AWVS 13.x 具体字段与 Burp/Nessus 界面版本差异写卡时核对。
