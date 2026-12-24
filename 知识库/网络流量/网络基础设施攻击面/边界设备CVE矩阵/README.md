# 边界 SSL-VPN / 防火墙设备 CVE 矩阵（R-AUDIT-35）

范围：面向边界设备的版本—CVE—前提—补丁—检测核对矩阵，覆盖 Cisco ASA/FTD、Fortinet FortiOS/FortiProxy、Citrix NetScaler ADC/Gateway、Ivanti Connect Secure/Policy Secure、Palo Alto PAN-OS GlobalProtect、SonicWall SonicOS/SMA、F5 BIG-IP、VMware vCenter/ESXi。

用途：授权资产的版本核对、暴露面确认与补丁优先级判断；不提供针对第三方部署的利用步骤。任意版本与补丁结论以厂商公告当前版本为准。

## 机制与材料拆解

### 1. 数据口径与字段含义

- [CISA-KEV/README.md](上游原文/CISA-KEV/README.md) 说明该库是 CISA KEV 目录镜像：“This repository is updated whenever the KEV is updated... typically happens weekdays during normal US Eastern business hours”。
- [CISA-KEV/known_exploited_vulnerabilities_schema.json](上游原文/CISA-KEV/known_exploited_vulnerabilities_schema.json) 定义字段：`cveID`（`^CVE-[0-9]{4}-[0-9]{4,19}$`）、`vendorProject`、`product`、`vulnerabilityName`、`dateAdded`、`shortDescription`、`requiredAction`、`dueDate`、`knownRansomwareCampaignUse`、`notes`、`cwes`。
- [CISA-KEV/known_exploited_vulnerabilities.csv](上游原文/CISA-KEV/known_exploited_vulnerabilities.csv) 固定提交共 1867 条，其中八个目标厂商条目 279 条。
- `notes` 常含厂商公告 URL 与 NVD 链接，可用于回溯原始版本矩阵。
- `knownRansomwareCampaignUse` 取值 `Known`/`Unknown` 仅表示勒索活动关联，不等于“已在本环境被利用”。

### 2. 已由官方公告逐项核对的版本—前提—补丁—检测

三份静态 HTML 快照提供了精确版本边界与虚拟补丁/规避条件：

- [文档/PaloAlto-CVE-2024-3400.html](上游原文/文档/PaloAlto-CVE-2024-3400.html)（CVE-2024-3400，PAN-OS GlobalProtect）：
  - 前提原文：“This issue is applicable only to PAN-OS 10.2, PAN-OS 11.0, and PAN-OS 11.1 firewalls configured with GlobalProtect gateway or GlobalProtect portal (or both). Device telemetry does not need to be enabled for PAN-OS firewalls to be exposed to attacks related to this vulnerability.”
  - 受影响 `PAN-OS 11.1`：`11.1.0 < -h3`、`11.1.1 < -h1`、`11.1.2 < -h3`。
  - 受影响 `PAN-OS 11.0`：`11.0.0 < -h3`、`11.0.1 < -h4`、`11.0.2 < -h4`、`11.0.3 < -h10`、`11.0.4 < -h1`。
  - 受影响 `PAN-OS 10.2`：`10.2.0 < -h3`、`10.2.1 < -h2`、`10.2.2 < -h5`、`10.2.3 < -h13`、`10.2.4 < -h16`、`10.2.5 < -h6`、`10.2.6 < -h3`、`10.2.7 < -h8`、`10.2.8 < -h3`、`10.2.9 < -h1`。
  - 修复：`10.2.9-h1`、`11.0.4-h1`、`11.1.2-h3` 及后续 hotfix；Cloud NGFW、Panorama、Prisma Access 不受影响。
  - 检测与响应原文：“These fixes and those listed below completely prevent the initial remote command execution, stopping subsequent post-exploitation or persistence”；公告另提示存在可跨重置与升级存活的持久化技术，疑似受害设备需执行增强出厂重置（EFR）。

- [文档/Fortinet-FG-IR-24-015.html](上游原文/文档/Fortinet-FG-IR-24-015.html)（CVE-2024-21762，FortiOS/FortiProxy `sslvpnd`）：
  - 原文：“A out-of-bounds write vulnerability [CWE-787] in FortiOS and FortiProxy may allow a remote unauthenticated attacker to execute arbitrary code or command via specially crafted HTTP requests.”
  - 规避原文：“Workaround : disable SSL VPN (disable webmode is NOT a valid workaround)”。
  - FortiOS 版本行：`7.4.0–7.4.2 → 7.4.3`、`7.2.0–7.2.6 → 7.2.7`、`7.0.0–7.0.13 → 7.0.14`、`6.4.0–6.4.14 → 6.4.15`、`6.2.0–6.2.15 → 6.2.16`、`6.0.0–6.0.17 → 6.0.18`。
  - FortiProxy 版本行：`7.4.0–7.4.2 → 7.4.3`、`7.2.0–7.2.8 → 7.2.9`、`7.0.0–7.0.14 → 7.0.15`、`2.0.0–2.0.13 → 2.0.14`；1.x 需迁移到修复版本。
  - 检测侧原文：“Virtual Patch named `HTTP.Chunk.Length.Invalid.` is available in FMWP db update 24.020”。

- [文档/Broadcom-VMSA-2024-38812-38813.html](上游原文/文档/Broadcom-VMSA-2024-38812-38813.html)（VMSA-2024-0019.3，vCenter Server）：
  - 公告明确“the vCenter patches released on September 17, 2024 did not fully address CVE-2024-38812”，不得仅按初版补丁判定修复。
  - 响应矩阵：`vCenter 8.0 → 8.0 U3d`（或 `8.0 U2e`）、`vCenter 7.0 → 7.0 U3t`；VCF 5.x/4.x 使用异步补丁（KB88287）。
  - 两 CVE 均注明 “Workarounds: None”；CVE-2024-38812 为 DCERPC 堆溢出（CWE-122），CVE-2024-38813 为特权检查缺失导致 root 提权（CWE-250/273）。

### 3. 版本—CVE—前提—补丁—检测矩阵（节选，按厂商）

填写口径：“前提/补丁”仅填入 KEV 或上述公告明确写出的事实；未取得公告原文的条目标「写卡时核对」，不得凭经验补全版本号。检测方法一律为日志、配置与签名核对，不含主动利用命令。

| 厂商 / 产品 | CVE（KEV 事实） | 前提与影响（已核对） | 补丁 / 缓解 | 检测观测起点 |
| --- | --- | --- | --- | --- |
| Cisco ASA / FTD | CVE-2024-20353、CVE-2024-20359、CVE-2023-20269、CVE-2020-3452 | KEV 记为 WebVPN DoS（CWE-835）、本地管理员提权至 root（CWE-94）、未授权暴力枚举/clientless SSL VPN 会话（CWE-288）、HTTP URL 目录穿越只读文件读取（CWE-20） | 写卡时核对（对应 `cisco-sa-asaftd-*` 公告版本矩阵） | WebVPN/HTTP 访问日志异常循环、管理员会话与文件读取路径；精确字段写卡时核对 |
| Fortinet FortiOS / FortiProxy | CVE-2024-21762、CVE-2023-27997 | 未认证 HTTP 请求触发 `sslvpnd` 越界写（CWE-787）/ SSL-VPN 堆溢出（CWE-122）；CVE-2024-21762 公告明确“disable webmode is NOT a valid workaround” | FG-IR-24-015：7.4.3/7.2.7/7.0.14/6.4.15/6.2.16/6.0.18 及以上；关闭 SSL VPN 可规避 | FMWP 虚拟补丁 `HTTP.Chunk.Length.Invalid.`（db 24.020）；SSL-VPN 请求异常与崩溃记录 |
| Citrix NetScaler ADC / Gateway | CVE-2023-4966 | KEV 原文：“sensitive information disclosure when configured as a Gateway (VPN virtual server, ICA Proxy, CVPN, RDP Proxy) or AAA virtual server”（CWE-119） | 写卡时核对（公告 CTX579459 需 JS 页面，静态快照未取到正文） | Gateway/AAA 虚拟服务器会话异常；具体日志字段写卡时核对 |
| Ivanti Connect Secure / Policy Secure | CVE-2023-46805 + CVE-2024-21887、CVE-2025-0282 | KEV 记为 Web 组件认证绕过（CWE-287）与命令注入（CWE-77）链式利用；CVE-2025-0282 为未认证栈溢出 RCE（CWE-121），`knownRansomwareCampaignUse=Known` | 写卡时核对（Ivanti 官方 KB 页面需 JS，静态快照未取到正文） | 认证绕过与 Web 管理命令执行审计；按厂商完整性检查工具核对 |
| Palo Alto PAN-OS GlobalProtect | CVE-2024-3400、CVE-2024-0012、CVE-2026-0257 | CVE-2024-3400 仅影响启用 GlobalProtect gateway/portal 的 10.2/11.0/11.1（CWE-20/77）；CVE-2024-0012 为管理面认证绕过（CWE-306）；CVE-2026-0257 为认证绕过建立未授权 VPN（CWE-565） | CVE-2024-3400：10.2.9-h1 / 11.0.4-h1 / 11.1.2-h3 及以上，并核查 EFR；其余写卡时核对 | Threat Prevention 签名与 GlobalProtect/管理面会话、文件创建记录；字段写卡时核对 |
| SonicWall SonicOS / SMA | CVE-2024-40766、CVE-2024-53704、CVE-2021-20016 | KEV 记为 SonicOS 访问控制不当（CWE-284）、SSLVPN 认证不当（CWE-287）、SMA100 SQL 注入导致凭据读取（CWE-89），前两项 `Known` | 写卡时核对（PSIRT 页面握手失败，静态快照未取到） | SSLVPN 登录来源、异常账户与设备崩溃记录；字段写卡时核对 |
| F5 BIG-IP | CVE-2022-1388 | KEV 记为关键功能缺少认证（CWE-306），可 RCE、增删文件或禁用服务，`Known` | 写卡时核对（myF5 页面需 JS，静态快照未取到） | 管理接口 iControl REST 认证与配置变更审计；字段写卡时核对 |
| VMware vCenter / ESXi | CVE-2024-38812、CVE-2024-38813、CVE-2024-37085、CVE-2025-22225 | VMSA-2024-0019.3：DCERPC 堆溢出与 root 提权、`Workarounds: None`；CVE-2024-37085 为 AD 组重建绕过（CWE-305）；CVE-2025-22225 为 VMX 沙箱逃逸任意内核写（CWE-123） | vCenter 8.0 U3d / 8.0 U2e / 7.0 U3t；VCF 异步补丁 KB88287；ESXi 其余写卡时核对 | vCenter DCERPC 与权限变更日志、ESXi AD 组与 VMX 异常；字段写卡时核对 |

### 4. 核对流程与证据边界

1. 从资产台账导出 `<DEVICE_IP>`、`<VENDOR>`、`<MODEL>`、`<VERSION>`、`<ENABLED_FEATURE>` 五项，先确认设备是否在八厂商覆盖范围内。
2. 在 [CISA-KEV/known_exploited_vulnerabilities.csv](上游原文/CISA-KEV/known_exploited_vulnerabilities.csv) 按 `vendorProject` 与 `product` 过滤，读出 `cveID`、`shortDescription`、`cwes`、`knownRansomwareCampaignUse`、`notes`。
3. 从 `notes` 取厂商公告 URL，与已归档的三份 HTML 快照对照；命中快照时逐字核对版本行与修复行，不命中则把版本/补丁栏标「写卡时核对」。
4. 核对 `Required Configuration for Exposure` 一类前提（如 GlobalProtect gateway/portal、SSL VPN 启用状态）；前提不成立时记录“配置不适用”，不记“已修复”。
5. 对照设备日志与签名/虚拟补丁命中情况，区分“未打补丁”“已打补丁但存在持久化”“配置不适用”三种结论。
6. 回归条件：设备升级、hotfix 回退、虚拟服务器增删、SSL VPN 开关变化发生后重跑 1–5 步。

### 5. 未取得公告正文条目的处理口径

- 不把 KEV `shortDescription` 中的影响描述推断为具体受影响版本区间。
- 不把 `dueDate` 当作厂商补丁发布日期；`dueDate` 是 CISA 处置期限。
- 不把另一厂商同类型漏洞的版本号套用过来；矩阵中对应单元格统一为「写卡时核对」。
- 上线前由检测侧按当前厂商公告补全后，再拆成设备级命令卡或检测规则。

## 检测观测与核对清单

- 版本盘点：用设备自带 `show version` / 管理面版本页读取主版本与 hotfix，再逐行对照厂商公告；不要以 banner 或端口开放推断补丁级别。
- 资产字段：记录 `<DEVICE_IP>`、`<VENDOR>`、`<MODEL>`、`<VERSION>`、`<ENABLED_FEATURE>`、`<LAST_PATCH_DATE>`。
- 暴露面核对：管理面与 SSL-VPN 是否对非管理网段开放、是否启用 Gateway/Portal/AAA 虚拟服务器、是否启用 webmode；FEATURE 前提不成立时条目不应标为可立即利用。
- 日志与事件字段：优先核对厂商安全公告指名的签名/虚拟补丁（如 FG-IR-24-015 的 `HTTP.Chunk.Length.Invalid.`）、设备认证与配置变更日志、异常进程/计划任务/文件创建记录；具体字段名与 SIEM 映射写卡时核对。
- 误报边界一：CISA KEV 只证明“公开已知被利用”，不代表当前资产存在漏洞。
- 误报边界二：设备补丁回退、热修复命名差异（Palo Alto 公告指出 Azure 市场 `-h` 版本写作额外 `0`，如 `11.1.2-h3` → `11.1.203`）、虚拟服务器配置差异都会造成误判。
- ATT&CK ID：写卡时核对（本批未逐条映射 technique ID，避免在检测映射中写入未核对编号）。

## 来源与许可

- 来源：CISA `kev-data`（https://github.com/cisagov/kev-data），固定提交 `2907ab2297f5f3350e92cc0e1359bcc703371a57`，许可 CC0 1.0（[上游原文/CISA-KEV/LICENSE](上游原文/CISA-KEV/LICENSE)）。
- 来源：Palo Alto Networks `CVE-2024-3400`（https://security.paloaltonetworks.com/CVE-2024-3400）、Fortinet `FG-IR-24-015`（https://fortiguard.fortinet.com/psirt/FG-IR-24-015）、VMware by Broadcom `VMSA-2024-0019.3`（https://support.broadcom.com/web/ecx/support-content-notification/-/external/content/SecurityAdvisories/0/24968）官方 HTML 快照。
- 取得时间：2026-12-24；公告版权归各发布者，独立归档，不并入自写 MIT 内容。
- 适用条件：仅用于授权资产盘点与补丁优先级核对；Citrix、Ivanti、SonicWall、F5、Cisco 公告静态页未取到正文（JS 渲染或 TLS 握手失败），对应版本/补丁栏标「写卡时核对」，需上线前按厂商当前公告补齐。
- 证据状态：静态摘录。
