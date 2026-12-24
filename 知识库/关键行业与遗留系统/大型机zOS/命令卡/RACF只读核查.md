# RACF 只读核查命令卡（R-DEEP-161）

本卡对应 RED-HANDOFF 条目 `R-DEEP-161`，面向自有或书面授权的 z/OS 系统，提供 RACF 用户、组、资源 profile、ACL 与系统安全选项的只读查询命令。机制与 ACF2/Top Secret 对照见 [RACF与ACF2机制](../身份与访问/RACF与ACF2机制.md)，SMF 审计字段见 [SMF审计检测映射](../检测映射/SMF审计检测映射.md)。证据状态：**文档核对**；未在真实 z/OS 或隔离 z/OS 环境运行，命令语法与关键字按现场版本《Security Server RACF Command Language Reference》核对。

## 1. 标题与范围与卡头

只执行查询类 RACF 命令与只读显示，不执行 `ADDUSER`/`ALTUSER`/`DELUSER`、`PERMIT`、`CONNECT`、`SETROPTS` 修改类选项、不导出在线口令字段、不修改 RACF 数据库。输出含用户、组、资源与权限信息，须导出到受控 `<EVID_DIR>` 并脱敏保存。

服务：z/OS RACF 安全服务器（只读查询） ｜ 端口：—（TSO/E 3270 或授权批处理输入，不开放网络端口） ｜ 动作：查询用户/组属性、资源 profile、ACL 与 SETROPTS 选项 ｜ 工具：TSO/E `LISTUSER`、`LISTGRP`、`LISTDSD`、`RLIST`、`SEARCH`、`SETROPTS LIST` ｜ 适用系统与版本：IBM z/OS（RACF 版本与关键字按现场核对） ｜ 前提：已获授权的审计/只读账号并具备相应 RACF 查询权限，不执行写类命令 ｜ 占位符：`<USER_ID>`、`<GROUP_ID>`、`<CLASS>`、`<PROFILE>`、`<PROFILE_FILTER>`、`<DATASET_NAME>`、`<EVID_DIR>` ｜ 证据状态：文档核对

## 2. 机制与材料拆解

- RACF profile 由「类 + 名称」定位，`LISTUSER`/`LISTGRP` 读取 `USER`/`GROUP` 与 `CONNECT` 信息，`LISTDSD` 读取数据集 profile 与访问列表，`RLIST` 按指定类列出 profile 属性（含 owner、UACC、ACL、审计选项），`SEARCH` 按过滤条件枚举 profile 名。
- `SETROPTS LIST` 输出当前系统安全选项，包括已激活的资源类、通用 profile、`RACLIST` 缓存类、`PROTECTALL` 状态及口令算法/规则选项；只读观察该输出，不执行任何 `SETROPTS` 写选项。
- RACF 管理与会话活动记录进入 SMF（常见 Type 80/81，字段偏移与子类型按现场版本与 RACF 手册核对）；查询动作本身也会产生审计记录，因此需在授权审计窗口内进行，避免与异常检测基线混淆。
- 上游原文未取得：IBM Documentation 在当前环境返回 HTTP 403，IBM z/OS RACF 手册为版权文档，未复制；本节命令按公开手册口径静态核对，不伪造页码或行号。

## 3. 命令单元（同卡连续排布）

`LISTUSER <USER_ID>`
条件：对单个授权审计对象核对用户基本属性时使用，仅需读取用户 profile。
作用：显示用户 ID、姓名、owner、基本属性、默认组与最近登录等概要信息。

`LISTUSER <USER_ID> OMVS`
条件：需要核对 z/OS UNIX 段属性（UID/GID/home 等）时使用。
作用：追加 `OMVS` 段显示 UNIX 身份字段，用于识别 UID=0 等高风险映射；不修改段属性。

`LISTUSER <USER_ID> ALL`
条件：需要查看完整 RACF 用户段（含 TSO、OPERPARM、OMVS、APPLDATA 等）时使用。
作用：输出用户全部段与会话属性；输出可能含组织信息，按敏感材料保管。

`LISTGRP <GROUP_ID>`
条件：核对单个组属性与成员连接权限时使用。
作用：显示组 owner、组属性、成员列表与连接权限，用于检查组内越权连接。

`SEARCH CLASS(USER) FILTER(<PROFILE_FILTER>)`
条件：需要按名称模式枚举用户 profile（如批量审计或基线核对）时使用。
作用：按过滤条件列出匹配的用户 profile 名，不展开属性；`FILTER` 与 `CLASS` 关键字按现场版本核对。

`SEARCH CLASS(GROUP) FILTER(<PROFILE_FILTER>)`
条件：批量枚举组 profile 时使用。
作用：列出匹配的组 profile 名，供与授权资产清单比对。

`LISTDSD DATASET(<DATASET_NAME>) ALL`
条件：核对单个数据集 profile 的授权、审计与属性时使用。
作用：显示数据集 profile、owner、UACC、ACL、审计选项与安全标签等全部字段。

`RLIST <CLASS> <PROFILE>`
条件：对 `DATASET` 之外的资源类（如 `FACILITY`、`OPERCMDS`、`TSO`）核对 profile 属性时使用。
作用：列出该 profile 的 owner、UACC、ACL、审计选项与资源特有字段；可按现场版本追加 `AUTHUSER` 等关键字显示详细授权。

`SEARCH CLASS(FACILITY) FILTER(<PROFILE_FILTER>)`
条件：核对高敏感 FACILITY profile（如 `BPX.SUPERUSER`、`BPX.DAEMON` 等）时使用。
作用：列出匹配的 FACILITY profile 名，再逐个用 `RLIST FACILITY <PROFILE>` 核对授权主体。

`SETROPTS LIST`
条件：只读导出系统级 RACF 选项用于基线比对时使用。
作用：显示激活类、通用 profile、`RACLIST` 类、`PROTECTALL`、口令算法与审计相关选项；不修改选项。

## 3.1 输出字段与基线比对表

| 输出项 | 来源命令 | 核对基线 | 异常线索 |
| --- | --- | --- | --- |
| 用户基本属性与默认组 | `LISTUSER` | 用户清单与 owner 台账 | 未登记用户、离职未删、默认组为高权限组 |
| 特权属性（`SPECIAL`/`OPERATIONS`/`AUDITOR`/`ROAUDIT`） | `LISTUSER <ID> ALL` | 特权账号审批清单 | 新增或超出审批范围的特权属性 |
| UNIX 段 UID/GID/home | `LISTUSER <ID> OMVS` | UNIX 账号映射表 | UID=0 或共享服务账号映射 |
| 组成员与连接权限 | `LISTGRP` | 组基线 | 成员异常增加、连接权限过高 |
| 数据集 profile 与 ACL | `LISTDSD`/`RLIST DATASET` | 数据集分类与授权矩阵 | UACC=`ALTER`/`UPDATE` 过宽、ACL 含 `PUBLIC`/非授权 ID |
| FACILITY 等高敏 profile | `SEARCH`/`RLIST FACILITY` | 高敏感 FACILITY 基线 | `BPX.SUPERUSER` 等授予非批准用户 |
| 系统安全选项 | `SETROPTS LIST` | 批准的安全参数快照 | `PROTECTALL` 关闭、类未激活、口令/审计选项偏离 |

基线比对结果按「一致/偏离（差异项与证据）/未核实（权限或版本原因）」记录；偏离项需要关联维护工单或审计任务，不能直接判为恶意。

## 4. 预期输出与失败分支

- 成功：命令返回 `ICH70001I`/正常显示输出，`READY` 或批处理作业 `MAXCC=0`；输出含用户 ID、组名、profile 名、ACL 条目、访问级别与 SETROPTS 选项清单。
- 权限不足：返回 `ICH408I` 或资源授权失败信息（如缺少对相关 profile/命令的 `READ` 权限），记录为「未核实」，不要用 `SPECIAL` 账号为绕过限制而扩大范围。
- 无 profile：`LISTUSER`/`LISTDSD` 返回未定义信息时，区分「对象不存在」与「当前类未激活/名称拼写差异」；不能直接判为无授权。
- 语法差异：不同 z/OS 版本对 `SEARCH`、`RLIST` 关键字或批处理输入形式有差异，失败时按现场手册调整并记录版本。
- 异常：发现查询触发安全告警或授权账号被锁定，立即停止并通知安全管理员。

## 4.1 失败处理与留痕要求

- 每条查询记录执行时间、执行账号占位、命令原文、退出码或返回消息、输出文件名；失败消息原样保留供复核，不手工改写为“通过”。
- 无权限或类未激活导致的空结果标记为「未核实」，并在报告中写明所需权限与建议；不得通过切换管理员账号重试以绕过授权边界。
- 输出文件按最小权限保存于 `<EVID_DIR>`，导出前记录文件哈希；对外报告只保留脱敏统计与差异项。
- 批量查询前先核对作业排程与审计窗口，避免与安全事件调查时间线重叠造成噪声。
- 查询结果只证明执行时刻的配置状态；存在异步变更或多 LPAR 共享数据库时，按系统与时间点分别记录，不跨 LPAR 直接合并结论。

## 5. 检测观测与核对清单

- 信号：SMF Type 80/81 等 RACF 安全记录中的登录、命令与授权检查；RACF 管理命令审计记录中 `LISTUSER`/`SEARCH`/`SETROPTS` 等查询；批量 `SEARCH` 枚举产生的高频读取或授权拒绝。
- 字段：`SMFID`/`SYSID`、时间、`UserID`、`RACFGroup`、`resource`/`DataSetName`、`access`/`AccessIntent`、命令名、返回码/原因码、终端/来源地址；具体偏移与子类型写卡时按现场手册核对。
- 误报边界：审计部门例行盘点、迁移期双份核对、RACF 维护窗口会集中执行查询；需用变更单、工单号 `<TICKET_ID>` 与审计账号白名单收敛。查询无输出不等于无 profile，需核对类激活与权限。
- ATT&CK ID：可对照 `T1078`（Valid Accounts）与 `T1098`（Account Manipulation）方向；具体技术/子技术编号与适用性写卡时按当前 ATT&CK 版本核对。
- 证据状态：文档核对。

## 6. 清理与回滚

- 本卡全部为只读查询，不改变 RACF 数据库、profile 或系统选项，无需回滚配置。
- 将查询输出保存到加密的 `<EVID_DIR>`，按审计留存策略保管；对外报告只保留脱敏后的权限摘要与差异，不复述完整用户列表或终端地址。
- 若误执行写类命令，立即停止并联系安全管理员按变更/备份恢复流程处理，保留操作日志与终端会话记录。

## 7. 来源与许可

- 来源：IBM z/OS 公开文档《Security Server RACF Command Language Reference》《Security Server RACF Security Administrator's Guide》《Security Server RACF Auditor's Guide》（IBM Documentation <https://www.ibm.com/docs/>）；库内 [RACF与ACF2机制](../身份与访问/RACF与ACF2机制.md)、[SMF审计检测映射](../检测映射/SMF审计检测映射.md)。
- 版本与取得时间：按公开手册通用口径核对，IBM Documentation 返回 HTTP 403，上游原文未取得；取得时间 2026-12-24。
- 许可：IBM 文档与产品名称归 IBM 所有，按公开引用口径核对；本卡补写内容采用 MIT。
- 适用条件：仅用于自有或书面授权的 z/OS 系统只读审计；禁止修改 RACF 配置、导出在线口令字段或对未授权系统执行查询；命令关键字与字段以现场版本手册核对。
- 证据状态：文档核对。
