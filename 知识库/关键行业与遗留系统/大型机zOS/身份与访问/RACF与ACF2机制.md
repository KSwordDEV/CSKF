# 大型机 z/OS 身份与访问：RACF、ACF2 与 Top Secret 机制拆解（R-DEEP-161）

本文对应 RED-HANDOFF 条目 `R-DEEP-161`，拆解 z/OS 安全服务器（RACF、ACF2、Top Secret）的主体、profile/LOGONID 数据模型、访问判定与审计记录，随后说明 RACF 传统 DES 与 KDFAES 口令散列在 hashcat 中的模式对应。只读操作命令见 [RACF只读核查命令卡](../命令卡/RACF只读核查.md)；SMF 审计字段与留存见 [SMF审计检测映射](../检测映射/SMF审计检测映射.md)。

证据状态：**文档核对**。IBM Documentation 在当前环境返回 HTTP 403，IBM z/OS Security Server 手册受版权保护，未取得上游原文，未复制手册页面；本文按公开手册章节名与命令口径静态核对，版本差异与字段偏移须在写卡时对照现场 z/OS/RACF 手册。hashcat 示例与模式号引用库内已归档的 hashcat 固定提交（MIT，见 [上游原文/README.md](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/README.md)）。未在真实 z/OS、RACF、ACF2 或 Top Secret 环境运行任何命令。

## 1. 范围与安全模型

- z/OS 通过 **SAF（System Authorization Facility）** 把资源访问检查交给已安装的安全服务器；RACF、ACF2、Top Secret 都是 SAF 兼容的安全产品，具体判定与审计由选装产品实现（IBM z/OS《Security Server RACF Security Administrator's Guide》SAF 与 RACF 介绍章节）。
- 安全服务器覆盖三类决策：身份认证（口令、RACF PassTicket、Kerberos/多因子等，按配置）、资源授权（数据集、MVS 命令、TSO、UNIX 文件、FACILITY、APPC 等）、审计（登录、授权检查、管理命令与属性变更）。
- 审计输出进入 SMF（常见 RACF 相关 Type 80/81 等，具体类型、子类型与字段按 z/OS 版本与 SAF 产品核对，见 [SMF审计检测映射](../检测映射/SMF审计检测映射.md)）。
- 适用边界：仅对自有或书面授权的 z/OS 系统做只读查询与离线审计；不执行 `ADDUSER`、`PERMIT`、`SETROPTS` 修改、不导出在线口令散列、不绕过访问控制；口令审计仅针对已授权取得的数据库卸载副本离线进行。

## 2. RACF 数据库、profile 与访问判定

### 2.1 RACF 数据库与 profile 结构

- RACF 数据库是 VSAM KSDS 数据集，保存全部 RACF profile 与属性；站点常见名称为 `SYS1.RACFDB` 或 `SYS1.RACFDS`（以现场 `LISTCAT`/系统手册核对，不在本文假定固定名称）。数据库通常有备份副本与恢复流程，容量、共享与备份属于安全管理范围。
- 每个 profile 由「类（class）+ 名称」定位，常见类包括 `USER`（用户属性）、`GROUP`（组）、`CONNECT`（用户-组连接与组内权限）、`DATASET`（数据集 RACF 或通用数据）；其他类包括 `FACILITY`、`TSO`、`OPERCMDS`、`SURROGAT`、`BPX`（UNIX 相关）、`CSFSERV` 等（类是否激活由 `SETROPTS CLASSACT(...)` 决定）。
- profile 保存的授权信息包括：owner、通用访问权限（UACC）、访问列表（ACL，按用户/组 ID 与访问级别列出）、安全标签/审计选项、条件权限（如 `WHEN(PROGRAM(...))`）以及资源特有属性。
- 访问级别从小到大为 `NONE`、`EXECUTE`、`READ`、`UPDATE`、`CONTROL`、`ALTER`（部分资源类只支持子集）；组内连接权限（`CONNECT ... AUTHORITY(...)`）可限制成员实际获得的最高权限。
- 通用 profile（generic profile，带通配符如 `USER.*`）与离散 profile（discrete profile）共同参与匹配：具体名称通常优先于通配符，匹配与搜索规则受 `SETROPTS GENERIC(class)` 控制；已启用 `RACLIST` 的类会缓存在受保护存储中，变更或导入数据库后通常需要 `SETROPTS RACLIST(class) REFRESH` 才生效（按版本与安装选项核对）。

### 2.2 PERMIT 与 SETROPTS 的作用边界

- `PERMIT` 修改 profile 的 ACL：基本形式为 `PERMIT <profile> CLASS(<class>) ID(<user/group>) ACCESS(<level>)`，`DELETE` 用于删除条目；该命令是写类操作，本文与只读命令卡均不执行，只用于解释 `RLIST`/`LISTDSD` 输出中的 ACL 来源。
- `SETROPTS` 是系统级安全选项入口：`CLASSACT` 激活资源类、`GENERIC` 启用通用 profile、`RACLIST` 启用类缓存、`PROTECTALL` 控制无 profile 资源的默认拒绝/警告行为、`PASSWORD(...)` 控制口令规则与加密算法、`LOGOPTIONS` 与 `AUDIT` 控制日志且影响 SMF 记录量。只读核查使用 `SETROPTS LIST` 导出当前选项，与基线比较。
- 用户特权属性：`SPECIAL`（通常可绕过多数 RACF 资源授权检查）、`OPERATIONS`（绕过部分资源检查）、`AUDITOR`（管理审计相关操作）、`ROAUDIT`（只读审计属性）；组属性与 `CONNECT` 权限同样影响最终授权。UNIX 侧的 `BPX.SUPERUSER` 等 FACILITY profile 可授予等价 root 能力，属于高敏感配置。
- 认证与授权判定链：用户发起访问 → SAF 调用安全服务器 → 在相应资源类查找 profile（离散/通用）→ 若找不到则按 `PROTECTALL` 行为决定拒绝或警告记录 → 找到则比较 owner/UACC/ACL/组权限与用户特权 → 返回允许/拒绝并视审计选项写入 SMF。
- RACF 数据库卸载工具 `IRRDBU00` 可在授权批处理中把 profile 导出为可读文件供审计与基线比对；卸载文件含用户、组、资源与权限信息，需按敏感数据保管，不在在线系统上直接修改数据库。

### 2.3 口令散列：DES 与 KDFAES

- RACF 口令字段有两种算法口径：传统 DES 算法与 KDFAES（更强口令加密算法，随 z/OS 版本引入）；系统可在 `SETROPTS PASSWORD(...)` 中选择算法并把旧散列逐步迁移（具体选项名、混合模式与迁移步骤按现场 z/OS《RACF Security Administrator's Guide》与《RACF Command Language Reference》核对，本文不执行切换）。
- hashcat 公开示例哈希表中给出对应模式与示例格式（固定提交 `beaf467cc8486d450404e5b58bc976684529ec35`，MIT；库内路径 `知识库/身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md`）：
  - 模式 `8500` `RACF`：示例 `$racf$*8481*6095E8FCA59F8E3E`（[hashcat-example-hashes.md L160](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md#L160)）。
  - 模式 `14200` `RACF KDFAES`：示例 `$racf-kdfaes$*USER*E7D7E66D000180000008003200100010*00112233445566778899AABBCCDDEEFF*5390653DEC0316FB5AD56053208056A6`（[L243](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md#L243)）。
  - 模式 `37400` `RACF DES Passphrase`：示例 `HASHCAT*0BB703A26E8B0BC7C4`（[L571](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md#L571)）。
  - 模式 `37500` `RACF KDFAES Passphrase`：示例 `$racf-kdfaes$*HASHCAT*E7D7E66D000140000008003200100010*00112233445566778899AABBCCDDEEFF*B0AA0E1CF87660F27154933C0D403044`（[L572](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md#L572)）。
- 模式选择：`$racf$` 前缀对应 8500，`$racf-kdfaes$` 前缀对应 14200/37500（按是否口令短语与字段形态区分，先用 `hashcat --identify` 或 `--example-hashes -m <N>` 核对）；本库已有 [hashcat 模式选择命令卡](../../../安全开发/密码学基础/命令卡/hashcat模式.md) 说明查询方式，本文只补 RACF 机制与模式对应。
- 只允许对书面授权取得的 RACF 数据库卸载副本中的散列做离线强度核验；不提供在线抓取散列或破解他人口令的步骤。

### 2.4 RACF 只读核对最小清单

- 主体侧：用户清单、默认组、特权属性（`SPECIAL`、`OPERATIONS`、`AUDITOR`、`ROAUDIT`）、`OMVS` 段 UID/GID、组成员与连接权限。
- 资源侧：数据集 profile 的 UACC 与 ACL、高敏感 FACILITY profile（如 `BPX.SUPERUSER`、`BPX.DAEMON`、与 APC/程序控制相关的 FACILITY）、OPERCMDS/TSO 类 profile。
- 选项侧：`SETROPTS LIST` 中的激活类、通用 profile 开关、`RACLIST` 类、`PROTECTALL`、口令算法/规则与审计相关设置。
- 数据库侧：`IRRDBU00` 卸载副本的时间点、备份关系与保管权限；只核对卸载文件中的散列格式分布与强度，不在线导出凭据。
- 输出侧：与批准基线比对，逐项记录「一致/偏离（差异、证据、工单）/未核实（权限或版本原因）」；不直接把基线偏离判为攻击，但特权扩大、`PROTECTALL` 关闭、非授权 `BPX.SUPERUSER` 等应优先复核。

### 2.5 访问级别与常见主体标识速查

| 概念 | 含义 | 核对时注意 |
| --- | --- | --- |
| UACC | profile 的通用访问权限，未在 ACL 中列出的主体按此判定 | UACC 高于 `READ` 的数据集/资源需重点复核 |
| ACL | 按用户/组 ID 列出的个人或组访问条目 | 注意组条目、`PUBLIC`/`&RACUID` 等特殊标识 |
| `SPECIAL`/`OPERATIONS` | 用户级高权限属性，可绕过或放宽资源检查 | 属于高敏感属性，变更应关联审批 |
| `PROTECTALL` | 控制无 profile 资源被访问时的拒绝/警告行为 | 只读核对其当前状态，不现场修改 |

## 3. ACF2：LOGONID 与规则模型

- ACF2（Broadcom CA ACF2 for z/OS）同样接入 SAF；用户身份以 **LOGONID（LID）记录** 为核心，包含 logonid 名、UID、SGID、所属组、口令字段、有效期、来源限制（如终端/作业类别）、TSO/E 与 scope 字段以及管理属性。
- 验证与授权：ACF2 用 LOGONID 确认主体，再按资源规则集（rule set，以 `$KEY` 入口与资源名匹配，规则条目可写 `UID(...)`、`SERVICE(...)`、`LOG`、`ALLOW/PREVENT` 等）判定访问；规则在内存中维护并可写入规则数据库，变更通常经管理命令与规则编译/刷新流程生效（具体子命令与版本差异按现场《CA ACF2 Administrator Guide》核对）。
- 只读核对方式：在授权审计身份下通过 TSO/E 的 ACF 命令环境或 ACF2 报告查看 LOGONID 与规则摘要（例如 `LIST`/`SHOW` 类只读查询，具体操作数与面板路径随版本核对），只导出脱敏摘要；不执行 `SET LID` 的变更类子命令、不刷新或保存规则。
- 审计：ACF2 的登录、授权与规则变更记录进入自身日志与 SMF（类型/字段按安装配置核对），与 [SMF审计检测映射](../检测映射/SMF审计检测映射.md) 共用关联思路。RACF 与 ACF2 不并存于同一 SAF 实例时，常见映射把 RACF `USER`/`GROUP` 对应到 ACF2 LOGONID/组；迁移或并行期须双份核对权限，避免只看一套。

## 4. Top Secret：ACID、权限与分区

- Top Secret（Broadcom CA Top Secret）用 **ACID（Accessor ID）** 表示用户或管理主体，用 `TSS` 命令处理器与报表进行管理；资源授权通过 profile/ownership/permission 记录表达，支持按部门、区域或资源类划分管理范围（Top Secret 的「分区/区域」术语与具体管理范围按版本与站点文档核对，本文不假定唯一命令形态）。
- 只读核对：优先使用授权导出的 Top Secret 报表与 `TSS` 的只读查询命令（如 `TSS LIST(...)` 类，参数与权限按现场手册核对），核对 ACID 属性、特权字段、所属分区/管理范围与资源权限；不执行 `TSS ADD/ALTER/PERMIT/REMOVE` 等写操作。
- 管理边界：Top Secret 审计与 SMF 输出的记录类型、字段与留存须按版本核对；多安全产品环境（如迁移期 RACF 与 Top Secret 并存）要记录每个系统实际生效的安全服务器，不把同一用户在不同分区/系统上的权限混为一谈。

## 4.5 三类安全服务器对照

| 维度 | RACF | ACF2 | Top Secret |
| --- | --- | --- | --- |
| 主体表示 | `USER` profile + `GROUP`/`CONNECT` | LOGONID（LID）记录 | ACID 与权限/所有权记录 |
| 资源授权 | 资源类 profile 的 UACC 与 ACL（`PERMIT` 维护） | `$KEY` 规则集与 UID/SERVICE 等规则条目 | profile/ownership/permission 与分区管理范围 |
| 系统级选项 | `SETROPTS`（类激活、通用、RACLIST、PROTECTALL、PASSWORD 等） | ACF2 参数与规则集选项 | `TSS MODIFY` 类管理选项（只读报表核对） |
| 口令算法 | DES 与 KDFAES，hashcat 8500/14200/37400/37500 | 按 ACF2 版本口令算法与散列格式核对 | 按 Top Secret 版本口令算法核对 |
| 只读入口 | `LISTUSER`/`LISTGRP`/`LISTDSD`/`RLIST`/`SEARCH`/`SETROPTS LIST` | ACF 命令环境与报表的只读查询 | `TSS LIST` 类只读查询与授权报表 |
| 审计去向 | SMF（Type 80/81 等，按版本核对） | ACF2 日志与 SMF（按安装核对） | Top Secret 日志与 SMF（按安装核对） |

上表用于迁移、并行运行或补丁核查时定位“实际生效的是哪套安全服务器与哪类 profile”，避免把 RACF 的 `PERMIT` 语义直接套到 ACF2 规则集或 Top Secret 权限记录上。

## 4.6 常见核对缺口与处置

- 手册版本不一致：同一命令在不同 z/OS 版本的关键字、输出字段或类名可能变化；先记录现场版本与手册编号，再判断差异，不凭记忆补字段。
- 迁移期双份授权：从 RACF 迁往 ACF2/Top Secret 或并存多个 LPAR 时，同一用户在不同安全服务器/分区可能拥有不同权限；核对时按系统与分区分别登记，不能只看一套导出的用户列表。
- 卸载文件与在线数据差异：`IRRDBU00` 或产品报表来自某个时间点的离线副本，核对前记录卸载时间与数据库备份关系；在线新增变更需在下一个审计周期复测。
- 口令散列格式差异：`$racf$`、`$racf-kdfaes$`、口令短语模式与空/占位字段需先用 `--example-hashes` 确认，不把无法识别的散列归入“无弱口令”。
- 权限最小化：只读审计账号本身不应带 `SPECIAL` 或等价管理员属性；若必须临时授予，记录工单与到期时间，结束后复核属性回收。

## 5. 只读核查与检测观测

- 只读查询入口：`LISTUSER`、`LISTGRP`、`LISTDSD`、`RLIST`、`SEARCH`、`SETROPTS LIST`（RACF TSO/E 命令，详见 [RACF只读核查命令卡](../命令卡/RACF只读核查.md)）；ACF2 与 Top Secret 以对应产品的只读列表/报表为准。
- 检测信号：SMF Type 80/81 等安全记录中的登录成功/失败、资源授权允许/拒绝、RACF 管理命令与用户属性变更；非工作时间的特权属性授予（`SPECIAL`/`OPERATIONS`/`AUDITOR`）、新增高权限用户、`PERMIT` 扩大 ACL、`SETROPTS` 关闭保护或修改口令算法/审计选项、数据集 unload 或规则/数据库导出行为；ACF2/Top Secret 的相应管理日志与 SAF 记录。
- 关键字段：`SMFID`/`SYSID`、事件时间、用户 ID、组 ID、资源类/资源名、访问意图与结果码、命令名、终端/来源地址、作业名与步骤名（字段偏移与子类型写卡时按版本核对）。
- 误报边界：批量维护、口令算法迁移、RACF 数据库重组/备份、系统 IPL、安全补丁与审计策略调整会产生大量正常变更事件；应结合变更工单与维护窗口建立白名单；无 SMF 记录时先查类型是否启用与转储覆盖，不能判为“无活动”。
- ATT&CK ID：可对照 `T1078`（Valid Accounts）与 `T1098`（Account Manipulation）方向，具体适用性与子技术编号在写卡时按当前 ATT&CK 版本核对。

## 6. 来源与许可

- 来源：IBM z/OS 公开文档（《Security Server RACF Security Administrator's Guide》《Security Server RACF Command Language Reference》《Security Server RACF Auditor's Guide》《SMF Data Owners and Users Guide》，IBM Documentation <https://www.ibm.com/docs/>）；Broadcom CA ACF2 与 CA Top Secret 管理指南公开口径；库内 hashcat 归档（<https://github.com/hashcat/hashcat>，提交 `beaf467cc8486d450404e5b58bc976684529ec35`，MIT，取得时间 2026-12-20）与 [SMF审计检测映射](../检测映射/SMF审计检测映射.md)。
- 上游原文未取得：IBM Documentation 返回 HTTP 403，IBM/Broadcom 手册为版权文档，未随库复制；本文不伪造手册行号或截图。
- 版本与取得时间：按公开手册口径核对，未绑定具体 z/OS 小版本；hashcat 示例取自上述固定提交；取得时间 2026-12-24。
- 许可：IBM、Broadcom 手册与产品名称归各自权利人所有，按公开引用口径核对；hashcat 归档按 MIT，独立归档；本文补写部分采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 系统的只读审计与口令强度离线核对；不修改 RACF/ACF2/Top Secret 配置、不导出在线凭据、不在未授权环境验证口令；具体命令、字段与版本差异以现场手册核对。
- 证据状态：文档核对。
