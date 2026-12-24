# z/OS 事务与作业：CICS、IMS、DB2、JCL 与 COBOL 调用边界拆解（R-DEEP-162）

本文对应 RED-HANDOFF 条目 `R-DEEP-162`，拆解 z/OS 上层事务与批处理中与安全边界直接相关的对象：CICS 的 TRANSID 与 COMMAREA、IMS MPP 的消息处理与 PCB、DB2 for z/OS 授权与 `SYSIBMADM` 视图、JCL 的 JOBLIB/STEPLIB 与 APF 授权，以及 COBOL 程序之间的调用边界。附只读命令卡段与 [JCL片段注释](拆解注释/JCL片段注释.md)。

证据状态：**文档核对**。IBM Documentation 在当前环境返回 HTTP 403，IBM z/OS、CICS TS、IMS、DB2 手册为版权文档，上游原文未取得；本文按公开手册口径静态核对，未在真实大型机或隔离 z/OS 环境运行事务、SQL 或 JCL。DB2 注入与系统视图的中文速查见库内 [DB2 Injection](<../../../Web安全/漏洞机制与输入边界/Web漏洞载荷与边界示例/SQL Injection/DB2 Injection.md>)；SMF 审计字段见 [SMF审计检测映射](../检测映射/SMF审计检测映射.md)。

## 1. 范围与适用边界

- 适用：自有或书面授权 z/OS 系统上的 CICS 事务与 COMMAREA、IMS MPP、DB2 授权视图、JCL 作业库与 APF 配置、COBOL/CICS/IMS/DB2 程序边界的只读核查与机制理解。
- 不执行：不提交修改类事务、不执行 SQL `GRANT`/`REVOKE`/`INSERT`/`UPDATE`/`DELETE`、不修改 CSD/IMS 定义、不提交写类 JCL、不修改 APF 列表或 `SYS1.PARMLIB`。
- 数据边界：查询结果可能含事务名、程序名、数据集名、授权 ID 与计划名，导出到受控 `<EVID_DIR>` 并脱敏；不在报告中复述真实用户、数据集或系统标识。
- 停止条件：只读查询触发安全告警、影响在线事务响应、发现无权限对象或需要修改系统定义才能继续时停止并记录为缺口。

## 2. 机制与材料拆解

### 2.1 CICS：TRANSID、程序与 COMMAREA

- CICS Transaction Server 中，4 字符事务标识（TRANSID）通过资源定义（现代 CICS 以 CSD 中的 TRANSACTION 定义为主）绑定到程序（PROGRAM）及运行属性；终端输入或 `START`/`RETURN TRANSID` 触发事务，资源定义决定了可执行程序、安全选项与是否可传递数据。
- `COMMAREA`（Communication Area）是 CICS 在程序之间、事务之间与伪会话（pseudo-conversational）之间传递内存的机制：`EXEC CICS LINK`、`XCTL`、`RETURN TRANSID`、`START TRANSID FROM(...)` 都会携带数据块；COBOL 程序中通过 `DFHCOMMAREA` 与特殊寄存器 `EIBCALEN` 判断长度（`EIBCALEN=0` 表示未传入）。
- 安全含义：COMMAREA 是原始字节区而非结构化安全边界，CICS 不保证调用方已校验字段；伪会话把终端输入写入 COMMAREA 再返回下一次交互，程序必须按 `EIBCALEN` 与字段长度校验后再用于数据库访问、文件操作或 `CALL`，否则可能形成长度/越界或逻辑越权。CICS 命令级接口的授权由事务安全（TRANSEC）、资源安全（RESSEC）与命令安全（CMDSEC）等系统选项及 SAF/RACF 资源类 profile 共同决定；具体类名与 profile 规则随 CICS TS 版本和安装定义核对。
- 只读核查：以授权操作员身份使用 `CEMT INQ TRANSACTION(<TRANSID>)`、`CEMT INQ PROGRAM(<PROGRAM>)` 等查询定义，不在线修改事务/程序定义；与 SMF 日志、CICS 审计输出关联分析。

### 2.2 IMS：MPP、PCB 与消息处理

- IMS/DC（或 IMS Transaction Manager）的消息处理程序（MPP，Message Processing Program）由事务代码（transaction code）经调度进入，按 DL/I 调用读取输入消息（`GU`）、写入输出消息（`ISRT`）并访问数据库。
- IMS 应用通过 PSB（Program Specification Block）取得一个或多个 PCB（Program Communication Block）；PCB 定义可访问的数据库/段与处理选项（`PROCOPT`，如读、插入、替换、删除组合），是数据库访问的边界：程序拿到哪些 PCB、PCB 的 `PROCOPT` 与敏感段授权决定其数据面能力。
- 安全：IMS 事务、命令与数据库资源通过 SAF/安全服务器资源类与 profile 控制，类名、事务授权与 `TR`/`DB` 等资源定义按 IMS 版本与站点安装核对；MPP 输入字段来自终端或消息队列，必须校验长度与语义后再执行 DL/I 更新。
- 只读核查：在 IMS 主终端使用 `/DIS` 类显示命令查看数据库、程序与事务状态（具体语法与显示码按现场 IMS 手册核对），不执行 `/STA`、`/STO`、`/MOD` 等修改命令。

### 2.3 DB2 for z/OS：授权模型与 SYSIBMADM

- DB2 授权主体可以是 z/OS 安全服务器（RACF/ACF2/Top Secret）用户 ID、组或 DB2 自身授权 ID；对象权限通过 `GRANT`/`REVOKE` 管理，涵盖系统权限、数据库权限、表/视图/计划/包权限与角色。
- 常见授权目录：`SYSIBM.SYSUSERAUTH`（系统级授权）、`SYSCAT.DBAUTH`、`SYSCAT.TABAUTH`、`SYSIBM.SYSTABAUTH`、`SYSIBM.SYSCOLAUTH` 等，以及管理视图 `SYSIBMADM.PRIVILEGES`（按授权 ID 汇总权限）；环境信息可从 `SYSIBMADM.ENV_INST_INFO`、`SYSIBMADM.ENV_SYS_INFO` 读取。字段名随 DB2 版本核对，库内 [DB2 Injection](<../../../Web安全/漏洞机制与输入边界/Web漏洞载荷与边界示例/SQL Injection/DB2 Injection.md>) 给出常用目录与权限查询速查。
- 连接上下文：TSO/批处理进程、CICS 事务（经 CICS-DB2 附件设施与线程/计划）、IMS 程序分别有不同授权 ID 与计划绑定（`BIND PLAN`/`BIND PACKAGE`）；同一程序在不同上下文运行可能以不同授权 ID 执行，只读核对须记录连接上下文而不只看程序名。
- SQL 注入边界：DB2 for z/OS 上的动态 SQL 若把 COMMAREA/终端输入直接拼接到语句，可能绕过应用层校验；参数化/主机变量与最小权限计划是根本措施。本文与库内 DB2 Injection 只做防御视角和只读核对，不针对真实第三方系统发起注入。

### 2.4 JCL：JOBLIB/STEPLIB 与 APF 授权

- `//JOBLIB DD DSN=<JOBLIB_DSN>,DISP=SHR` 为作业中后续所有步骤提供程序库搜索路径；每个步骤可用 `//STEPLIB DD` 覆盖或追加（多个 `DD` 行构成串联，按顺序搜索）。系统同时按 Linklist/LPA/APF 列表等路径加载模块。
- APF（Authorized Program Facility）列表（由 `SYS1.PARMLIB` 的 APF 参数或 `PROGxx` 的 APF 条目维护）决定哪些库中的程序可进入 APF 授权状态；APF 授权程序可执行常规程序不能做的系统级操作（修改系统数据集、调用特权 SVC 等）。把用户可写库加入 APF 或从 APF 库加载被替换模块会破坏系统边界，是 z/OS 特权提升的经典关注点。
- 安全核对：检查 JCL 中 `JOBLIB`/`STEPLIB` 指向的数据集是否属于批准的应用库、是否为可写/共享的临时库、是否与被 APF 列表授权的库一致；只读显示 APF 列表（如操作员命令 `D PROG,APF`，语法与可用显示按现场版本核对）并与 `SYS1.PARMLIB` 成员比对；不执行 `SETPROG APF,ADD`/`DELETE` 或修改 APF 参数。
- JCL 注释与可读性：`//*` 开头的行是注释语句，不参与执行；`/*` 或 `/*<DELIMITER>` 用于结束内嵌数据（`SYSIN`/`INCLUDE`）。注释常被用来记录作业用途、审批单与数据集来源，审计时应重点关注被注释掉的 `STEPLIB`/`PGM=` 变更与实际执行步骤的差异。逐项注释示例见 [JCL片段注释](拆解注释/JCL片段注释.md)。

### 2.5 COBOL 调用边界

- CICS 程序以事务为单位运行：`EXEC CICS LINK`/`XCTL` 在 CICS 地址空间内传递控制与 COMMAREA，`CALL` 调用 COBOL 子程序共享同一地址空间与授权上下文；CICS 事务程序必须使用 CICS 翻译器/预处理器处理 `EXEC CICS` 语句，`DFHCOMMAREA` 是唯一约定的跨程序输入区。
- IMS 程序通过 PCB 访问数据库，批处理 COBOL 可经 DSN 调用等接口访问 DB2；`CALL` 字面量与 `CALL <VAR>` 动态调用还可能加载非预期模块（库搜索路径、`STEPLIB`/`JOBLIB` 与 APF 边界相关），应限制库路径与程序命名。
- COBOL 程序不是安全边界：`PROGRAM-ID`、入口参数数量与 `LINKAGE SECTION` 长度约定不构成强制校验，调用方与被调用方都需验证输入；将 COBOL 解析的终端字段直接拼 SQL、作为 COMMAREA 传给下一事务或写入 JCL/脚本时，应做白名单校验与最小权限。

## 2.6 事务与批处理调用边界对照

| 场景 | 输入/传递机制 | 权限上下文 | 必须核对的控制点 |
| --- | --- | --- | --- |
| CICS 终端事务 | 3270 输入、`COMMAREA`、`START`/`RETURN TRANSID`/`XCTL` | CICS 事务与资源安全 profile、SAF 用户 | 输入长度与字段校验、事务/程序定义、资源类 profile、`EIBCALEN` 使用 |
| CICS 程序链接 | `EXEC CICS LINK`/`XCTL` 与 COMMAREA、COBOL `CALL` | 继承事务运行上下文 | 以 `EIBCALEN`/copybook 长度校验、避免越界与隐式信任 |
| IMS MPP | 消息队列输入、事务代码、PCB/PSB | IMS 事务/命令与数据库资源授权 | 事务码映射、PSB/PCB 的 `PROCOPT` 与敏感段、输入校验 |
| DB2 动态 SQL | COMMAREA/终端字段拼接到 SQL | 连接授权 ID/计划/包权限 | 使用主机变量/参数化、最小权限计划、SQL 拒绝与审计 |
| 批处理 JCL/COBOL | `JOBLIB`/`STEPLIB`、`CALL`、`PGM=` | 作业提交用户与 APF 授权状态 | 库搜索路径、APF 列表、程序版本与作业排程基线 |

这些场景共享同一条判断：事务框架、COBOL 调用或 JCL 库路径都不自动提供输入校验与最小权限，需在入口和边界分别设置校验、授权与审计。

## 3. 只读核查命令卡（节选）

服务：z/OS CICS/IMS/DB2 只读元数据与权限查询 ｜ 端口：—（3270 终端、TSO/E、DB2 SPUFI/批处理、IMS 主终端） ｜ 动作：查询事务/程序定义、DB2 授权与 APF 列表 ｜ 工具：`CEMT INQ`、DB2 `SELECT`（SPUFI/DSNTEP2）、操作员 `D PROG,APF`、IMS `/DIS` ｜ 适用系统与版本：IBM z/OS 及 CICS TS、IMS、DB2 for z/OS（版本按现场核对） ｜ 前提：授权只读账号与审计窗口，不执行修改类操作 ｜ 占位符：`<TRANSID>`、`<PROGRAM>`、`<DB2_SUBSYSTEM>`、`<AUTHID>`、`<PSB>`、`<DBD>`、`<EVID_DIR>` ｜ 证据状态：文档核对

`CEMT INQ TRANSACTION(<TRANSID>)`
条件：在 CICS 区域操作员权限下只读查看指定事务定义。
作用：显示事务绑定的程序、安全属性与状态，核对 TRANSID→PROGRAM 映射是否与基线一致。

`CEMT INQ PROGRAM(<PROGRAM>)`
条件：需要核对程序定义、语言与运行属性时使用。
作用：显示程序定义与状态，不修改或停用程序。

`SELECT DISTINCT GRANTEE FROM SYSIBM.SYSUSERAUTH;`
条件：通过 DB2 SPUFI/DSNTEP2 以只读账号执行，只查系统授权目录。
作用：列出具有系统级权限的授权 ID，用于高权限主体盘点；连接上下文与权限字段随版本核对。

`SELECT * FROM SYSIBMADM.PRIVILEGES;`
条件：需要汇总授权 ID 的对象权限时执行，结果较大时分页/加过滤条件。
作用：从管理视图查看权限摘要，与 `SYSCAT.DBAUTH`/`SYSCAT.TABAUTH` 交叉核对；只读查询不改授权。

`D PROG,APF`
条件：在授权操作员控制台或有权限的 TSO 会话中只读显示当前 APF 列表。
作用：列出 APF 授权库条目的数据集与状态，供与 `SYS1.PARMLIB` 配置和 JCL 中的 `STEPLIB`/`JOBLIB` 比对；命令语法按现场版本核对。

IMS `/DIS` 类显示命令（如查看数据库 `<DBD>`、程序 `<PSB>` 状态，具体操作数与显示码按现场 IMS 手册核对）
条件：在 IMS 主终端授权范围内只读显示，不执行 `/STA`、`/STO`、`/MOD`。
作用：核对 IMS 资源状态与定义，不修改 IMS 运行状态。

## 4. 预期输出与失败分支

- 成功：`CEMT INQ` 返回事务/程序定义字段（程序名、状态、安全选项等）；DB2 `SELECT` 返回授权 ID/权限行且 `SQLCODE=0`；`D PROG,APF` 列出 APF 条目；IMS `/DIS` 返回资源状态与显示码。
- 失败：权限不足返回 CICS 安全错误/DB2 `SQLCODE=-551`/`-204` 或操作员命令拒绝；无权限时记录为「未核实」并申请只读授权，不借用高权限账号。
- 空结果：`SYSIBM.SYSUSERAUTH`/`SYSIBMADM.PRIVILEGES` 返回空集可能因过滤条件、角色/组展开或视图权限差异，不直接判为“无授权用户”；需核对连接授权 ID 与目录视图定义。
- 语法/版本差异：`CEMT INQ` 关键字、DB2 视图列名、`D PROG,APF` 输出格式、IMS `/DIS` 操作数随版本变化，须按现场手册核对。
- 停止：查询导致在线事务异常、锁定资源或触发安全告警时立即停止。

## 5. 检测观测与核对清单

- CICS：CICS 事务安全与资源授权告警、SMF 中 CICS 相关记录（具体类型按现场 SMF 配置核对）、事务启动/程序链接异常、COMMAREA 长度错误/异常终止码（如 ASRA/ABEND 类，写卡时核对码值）；终端到事务的异常访问模式。
- IMS：IMS 事务/命令日志、SMF 记录、非法事务码、PSB/PCB 访问拒绝、DL/I 状态码返回；主终端 `/DIS` 与修改命令审计。
- DB2：DB2 审计跟踪（`AUDIT` 跟踪与 SMF 类型 100 等相关记录，按版本核对）、`SQLCODE=-551` 等授权失败事件、非计划 GRANT/REVOKE、非常规时间的大权限查询、动态 SQL 异常。
- JCL/APF：作业日志与 SMF（作业提交、步骤、程序名、数据集分配，如 Type 30 等）、`STEPLIB`/`JOBLIB` 指向非授权或他人可写库、APF 列表非变更窗口变动、从 APF 库加载非基线程序。
- 字段：`JobName`、`StepName`、`UserID`、程序名、事务 ID、数据集名、授权 ID、权限名、`SQLCODE`、返回码/原因码、终端地址、时间；具体字段偏移与记录类型写卡时按现场手册核对。
- 误报边界：维护窗口、版本升级、批量重建授权、计划绑定与数据库重组会产生大量正常操作；需结合变更单与作业排程白名单；日志未启用或转储缺失属覆盖缺口，不等同于未发生。
- ATT&CK ID：可对照 `T1078`（Valid Accounts）、`T1098`（Account Manipulation）及 `T1548`（Abuse Elevation Control Mechanism）方向；具体技术/子技术编号写卡时按当前 ATT&CK 版本核对。
- 证据状态：文档核对。

## 6. 清理与回滚

- 本卡与只读命令不修改 CICS/IMS/DB2/JCL/APF 配置；若误提交写操作，立即停止作业、通知系统管理员并按变更/备份流程回滚。
- 查询输出保存在加密 `<EVID_DIR>`，按审计留存策略保管与销毁；报告中仅保留脱敏摘要与工单号 `<TICKET_ID>`。

## 7. 来源与许可

- 来源：IBM z/OS 公开文档（CICS TS 系统定义/命令参考、IMS 系统管理/操作员命令、DB2 for z/OS 安全与 SQL 参考、z/OS JCL 与 APF/PROGxx 手册，IBM Documentation <https://www.ibm.com/docs/>）；库内 [DB2 Injection](<../../../Web安全/漏洞机制与输入边界/Web漏洞载荷与边界示例/SQL Injection/DB2 Injection.md>)、[SMF审计检测映射](../检测映射/SMF审计检测映射.md)。
- 上游原文未取得：IBM Documentation 返回 HTTP 403，IBM 手册为版权文档，未随库复制；本文不伪造页码、行号或实测输出。
- 版本与取得时间：按公开手册通用口径核对，未绑定具体 z/OS/CICS/IMS/DB2 版本；取得时间 2026-12-24。
- 许可：IBM 文档与产品名称归 IBM 所有，按公开引用口径核对；DB2 Injection 等库内材料保留原来源许可；本文补写内容采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 系统的机制理解与只读核对；不执行修改类事务、SQL 或 JCL；命令语法、字段与视图列名以现场版本手册核对。
- 证据状态：文档核对。
