# SDL 与控制框架：SSDF、CIS v8、CSF 2.0、ISO 27001 与等保 2.0 对照检查卡

适用系统与版本：Microsoft SDL（实践集按现行 Microsoft Learn 核对）、NIST SSDF SP 800-218（v1.1，PO/PS/PW/RV 四类实践）、CIS Controls v8（18 项）、NIST CSF 2.0（GV/ID/PR/DE/RS/RC 六类）、ISO/IEC 27001:2022 附录 A（93 项控制）、GB/T 22239-2019（等保 2.0 安全通用要求与扩展要求）；命令示例为 `oscap` 与只读字段检查 ｜ 权限与前提：只读读取本地基准文件 `<XCCDF_FILE>`、策略文件 `<POLICY_FILE>` 与扫描结果 `<RESULTS_XML>`；`oscap` 评估在本机离线文件执行，不连接生产资产、不自动修复 ｜ 完整命令：见 `## 完整命令`（`oscap --version`、离线 XCCDF 评估、结果统计） ｜ 预期输出或字段样例：映射矩阵行、`rule-result` 的 `pass`/`fail`/`notapplicable` 与 `idref` 合成样例 ｜ 失败或空结果判据：`oscap` 缺少所需 datastream/profile、`notapplicable` 比例异常或映射表缺控制归属时判为“证据不足”，不得直接判为合规 ｜ 对应事件与日志字段：控制证据以配置审计记录与 `<LOG_PATH>` 为主，样本字段含 `control_id`、`rule_id`、`result`、`timestamp`、`asset_id`；`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：Microsoft SDL、NIST SP 800-218/CSF 2.0、CIS Controls v8、ISO/IEC 27001:2022、GB/T 22239-2019 与库内 `defense/sdl.rst`、OpenSCAP 拆解（原文许可各从原出处；本卡项目补写，MIT）；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应 `B-DEEP-168`，给出开发安全生命周期与主流控制框架之间的对照口径及可核查的证据字段。机制背景见 [Web 安全学习笔记 defense/sdl.rst](../../Web安全/机制与测试教程/Web安全学习笔记/source/defense/sdl.rst)；基准扫描工具链见 [OpenSCAP 合规扫描与基准评估机制与源码拆解](../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/机制与源码拆解.md)。各框架版本号与条款编号以发布方现行文本核对，本卡矩阵用于定位，不替代正式合规审计结论。

## 适用系统与版本

- **Microsoft SDL**：把安全实践嵌入需求、设计、实现、验证、发布与响应阶段，典型实践包括培训、安全标准与度量、威胁建模、批准工具清单、静态分析（SAST）、动态分析（DAST）、渗透测试、发布评审与事件响应准备；实践清单以 Microsoft Learn 现行页面为准。
- **NIST SSDF SP 800-218 v1.1**：四类实践 **PO（Prepare the Organization）**、**PS（Protect the Software）**、**PW（Produce Well-Secured Software）**、**RV（Respond to Vulnerabilities）**，下分具体任务（如 PO.1/PO.3、PS.1/PS.2、PW.4/PW.7、RV.1/RV.2）；实践中把“组织准备—软件保护—安全产出—漏洞响应”串成闭环。
- **CIS Controls v8**：18 项控制，按企业资产与人员到防御工程的递进组织；与 SDL 交叉集中在控制 6（访问控制）、8（漏洞管理）、9（日志与监控）、10（恶意软件防御）、12（网络基础设施）、16（应用软件安全）等。
- **NIST CSF 2.0**：六大功能 **GV（Govern）**、**ID（Identify）**、**PR（Protect）**、**DE（Detect）**、**RS（Respond）**、**RC（Recover）**，相较 1.1 将治理独立为功能；适合作为管理层与运营层的共同语言。
- **ISO/IEC 27001:2022**：附录 A 93 项控制，归为组织、人员、物理、技术四类主题；要求以 ISMS 风险处置与适用性声明（SoA）决定控制取舍。
- **等保 2.0（GB/T 22239-2019）**：安全通用要求含安全物理环境、通信网络、区域边界、计算环境、安全管理制度/机构/人员/建设/运维等；另有云计算、移动互联、物联网、工业控制扩展要求，定级与测评口径以现行标准与主管部门要求核对。

## 权限与前提

- 只读取 `<XCCDF_FILE>`、`<POLICY_FILE>`、`<RESULTS_XML>` 与本地策略；`oscap xccdf eval` 在本机离线评估，默认不修改系统。
- 占位符：`<XCCDF_FILE>`、`<PROFILE>`、`<RESULTS_XML>`、`<REPORT_HTML>`、`<POLICY_FILE>`、`<LOG_PATH>`、`<CONTROL_ID>`、`<RULE_ID>`、`<ASSET_ID>`、`<EVENT_ID>`。示例值使用合成 ID 与文档网段，不写真实资产或评测结论。

## 控制对照矩阵（定位用）

| SDL / SSDF 任务族 | CIS Controls v8 | NIST CSF 2.0 | ISO/IEC 27001:2022 附录 A | 等保 2.0 对应方向 | 证据与核对字段 |
| --- | --- | --- | --- | --- | --- |
| 培训与安全标准（PO.1/PO.3） | 控制 1/2/3（资产与清单治理相关） | GV.RM、GV.RR、ID.AM | 5.3、5.10、6.3、8.3 | 安全管理制度、安全管理机构、人员安全管理 | 培训记录、标准版本号、审批人与生效日期 |
| 威胁建模与设计要求（PW.1/PW.2） | 控制 16（应用软件安全） | ID.RA、PR.DS | 8.8、8.25、8.27 | 安全设计与安全开发、安全区域边界 | 威胁模型文件与评审记录（链到 `B-DEEP-167`） |
| 批准工具与供应链（PS.1/PS.2/PS.3） | 控制 2、4、15 | ID.SC、PR.PS | 5.19–5.23、8.19 | 安全建设管理、外包与产品选型 | 工具白名单、SBOM、签名与来源核验记录 |
| SAST/DAST 与安全测试（PW.4/PW.7/PW.8） | 控制 16、10 | PR.PS、ID.RA | 8.25、8.28、8.29 | 安全开发、上线前检测与验收 | 扫描任务号、规则集版本、缺陷闭环单 |
| 日志与监控（PO.3/PS.6 相关运营接口） | 控制 8、9、13 | DE.AE、DE.CM | 5.24、5.25、8.12、8.15 | 安全运维、集中审计与入侵防范 | `<LOG_PATH>`、`rule_id`、`result`、`timestamp` |
| 配置基线与漏洞响应（RV.1/RV.2） | 控制 4、5、7、11 | ID.VM、RS.MA、RS.CO | 5.14、5.15、8.8、8.13 | 安全计算环境、漏洞与事件处置 | 基线扫描结果与修复时效、例外审批 |
| 恢复与连续性（RV 与运营接口） | 控制 11（数据备份） | RC.RP、RC.CO | 5.29、5.30、8.13 | 备份恢复、应急预案与演练 | 备份校验与演练记录（链到 `B-DEEP-170`） |

矩阵使用约束：不同版本框架的条款编号会修订，引用具体条款前必须核对官方现行文本；同一控制项在两框架中名称相近不等于证据等价，测评证据以目标标准的评估对象与判定口径为准。

## 完整命令

1. 核对本机 OpenSCAP 版本与可用 XCCDF 配置文件（只读）：

```bash
oscap --version
oscap xccdf list profiles <XCCDF_FILE> | head -n 20
```

2. 离线评估指定 profile，输出机器可读结果与可读报告（`<RESULTS_XML>` 与 `<REPORT_HTML>` 为自建输出路径，不修改被测资产）：

```bash
oscap xccdf eval --profile <PROFILE> \
  --results <RESULTS_XML> --report <REPORT_HTML> <XCCDF_FILE>
```

3. 统计结果分布（`xmlstarlet` 或 Python 标准库读取 `<RESULTS_XML>`；下面用只读 Python 输出计数，不依赖第三方包）：

```bash
python -c "
import sys, xml.etree.ElementTree as ET
from collections import Counter
root = ET.parse(sys.argv[1]).getroot()
ns = {'x': 'http://checklists.nist.gov/xccdf/1.2'}
c = Counter(r.get('result') for r in root.findall('.//x:rule-result', ns))
print(dict(c))
" <RESULTS_XML>
```

4. 在本地策略文件中检索控制归属与例外审批字段（只读）：

```powershell
Select-String -Path '<POLICY_FILE>' -Pattern '<CONTROL_ID>|exception|approver|review_date' |
  Select-Object -First 20 | ForEach-Object { $_.Line }
```

## 预期输出或字段样例

`oscap xccdf list profiles` 样例输出：

```text
xccdf_org.ssgproject.content_profile_standard
xccdf_org.ssgproject.content_profile_cis
```

结果统计样例（合成值）：

```text
{'pass': 142, 'fail': 9, 'notapplicable': 17, 'notchecked': 2}
```

单条结果记录关键字段：`idref="<RULE_ID>"`、`result="fail"`、`time="2026-12-24T..."`、规则对应 `<CONTROL_ID>` 与 `<ASSET_ID>`。

## 失败或空结果判据

| 现象 | 含义与下一步 |
| --- | --- |
| `oscap` 未安装或版本与 datastream 不兼容 | 核对 `oscap --version` 与基准包要求；不能把工具缺失解释为“全部合规”。 |
| `oscap xccdf list profiles` 无输出 | `<XCCDF_FILE>` 不是有效 XCCDF/DS 文件或路径错误；核对文件类型与校验和。 |
| `--profile` 不存在 | 使用上一步列出的实际 profile ID，不猜测名称。 |
| `notapplicable` 或 `notchecked` 比例异常偏高 | 可能基准与系统角色不匹配（如容器主机套用桌面规则）或检查依赖缺失；先审查适用性声明。 |
| `fail` 条目无例外审批记录 | 按变更流程整改或登记有时限的例外与审批人；不能删除失败条目充数。 |
| 映射矩阵中某框架列空缺 | 标为“待核实”，按现行标准补映射，不臆造条款编号。 |

## 对应事件与日志字段

| 来源 | 路径/通道占位符 | 字段 / `<EVENT_ID>` | 用途 |
| --- | --- | --- | --- |
| OpenSCAP 评估结果 | `<RESULTS_XML>` | `idref`（`<RULE_ID>`）、`result`、`time`、`selected`、`weight` | 核对控制规则逐项判定 |
| OpenSCAP 可读报告 | `<REPORT_HTML>` | 规则标题、严重级别、修复参考 | 面向评审与整改分派 |
| 配置与策略基线 | `<POLICY_FILE>`、`<LOG_PATH>` | `<CONTROL_ID>`、`exception`、`approver`、`review_date`、`asset_id` | 核对控制归属与例外时效 |
| 主机审计日志 | `<LOG_PATH>`、`<EVENT_ID>` 写卡时核对 | 4688/5158（Windows 策略变更）、auditd `CONFIG_CHANGE`（Linux） | 关联基线变更与配置漂移 |
| 开发流水线日志 | `<LOG_PATH>` | `build_id`、`sast_tool`、`dast_tool`、`finding_id`、`signoff` | 核对 SDL/SSDF 实践在交付链中的落地证据 |

## 来源与许可

- Microsoft SDL 文档（Microsoft Learn），`https://learn.microsoft.com/`；许可见 Microsoft 文档使用条款。
- NIST SP 800-218 *Secure Software Development Framework (SSDF) Version 1.1*（2022）、NIST CSF 2.0（2024），`https://csrc.nist.gov/`；美国政府作品，引用注明来源。
- CIS Controls v8（CIS，2021），`https://www.cisecurity.org/`；ISO/IEC 27001:2022（ISO/IEC，条款与文本许可以标准出版方为准）；GB/T 22239-2019《信息安全技术 网络安全等级保护基本要求》（国家标准全文公开系统）。
- 库内参考：[defense/sdl.rst](../../Web安全/机制与测试教程/Web安全学习笔记/source/defense/sdl.rst)、[OpenSCAP 合规扫描与基准评估机制与源码拆解](../../安全开发/应用安全工程/安全治理与合规/OpenSCAP合规扫描与基准评估/机制与源码拆解.md)、[ISO 与 NIST 控制映射](../../安全治理与合规/法规与标准/ISO与NIST控制映射.md)。
- 本卡对照矩阵、命令组合与判据为项目补写，MIT；取得 2026-12-24；仅作控制定位与静态核对，不构成认证或测评结论。
