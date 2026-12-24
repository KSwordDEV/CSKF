# JCL 片段注释拆解：JOBLIB、STEPLIB 与 APF 授权边界（R-DEEP-162）

本文对应 RED-HANDOFF 条目 `R-DEEP-162` 的“拆解注释”交付物，逐行注释一个只读审计场景下的 JCL 片段：`JOBLIB` 对后续步骤的库搜索作用、`STEPLIB` 在单个步骤内覆盖/追加库、APF 授权库的读取边界与 `//*` 注释行。机制长文见 [CICS_IMS_JCL_COBOL](../CICS_IMS_JCL_COBOL.md)。

证据状态：**文档核对**。IBM z/OS JCL 与 APF/PROGxx 手册受版权保护且 IBM Documentation 当前返回 HTTP 403，上游原文未取得；以下 JCL 为项目自写的示意骨架，使用占位符，未在真实 z/OS 环境提交运行。

## 1. 范围与前提

- 用途：说明如何阅读一个包含 `JOBLIB`/`STEPLIB` 的作业，核对程序搜索库与 APF 授权列表是否一致；本片段不执行任何写数据集或修改 APF 的操作。
- 前提：仅用于自有或书面授权 z/OS 环境的静态 JCL 审查；查看 APF 列表需授权操作员或只读审计权限；提交任何作业前须经变更审批。
- 占位符：`<JOB_NAME>`、`<ACCOUNT>`、`<JOB_TITLE>`、`<MSGCLASS>`、`<CLASS>`、`<JOBLIB_DSN>`、`<STEPLIB_DSN>`、`<STEPLIB_DSN_2>`、`<PROGRAM_NAME>`、`<PARM>`、`<TICKET_ID>`。
- 只读边界：不修改 `SYS1.PARMLIB`/APF 列表，不把用户可写库加入 APF，不从非授权库加载程序；不提交 `SETPROG` 修改类命令。

## 2. 材料结构：JCL 语句与注释

- JCL 语句以 `//` 开头，`//*` 开头的行为注释语句，整行被解析器忽略、不产生可执行步骤；`/*`（或 `/*<DELIMITER>`）用于结束内嵌 `SYSIN`/`INCLUDE` 数据，与 `//*` 不同。
- `JOB` 语句定义一个作业；`JOBLIB` 语句为作业内所有后续步骤指定程序库搜索路径，直到作业结束，除非某步骤用 `STEPLIB` 覆盖。
- `EXEC PGM=<PROGRAM_NAME>` 指定步骤要加载的程序名；`STEPLIB` DD 语句为该步骤指定程序库；多个 `DD` 行连接成串联，z/OS 按顺序在串联库中查找程序模块。

## 3. 注释片段（示意 JCL）

以下代码块为项目自写的示意 JCL，每行均用 `//*` 单独注释，注释说明放在对应语句上方，保持 JCL 可解析性（注释行以 `//*` 开始，原文语句保持原样即可运行于授权沙箱环境）。

```jcl
//<JOB_NAME> JOB (<ACCOUNT>),'<JOB_TITLE>',MSGCLASS=<MSGCLASS>,CLASS=<CLASS>
//* 用途：在授权沙箱中核对某审计程序的库搜索路径；提交前关联工单 <TICKET_ID>。
//* JOB 语句：列出账户、作业标题、输出类与作业类；<ACCOUNT> 与标题均为占位符。
//*
//* JOBLIB：对后续所有步骤生效的程序库搜索路径。
//* 只读审查要点：<JOBLIB_DSN> 必须是批准的应用库，不能是普通用户可写的临时库，
//* 也不能假定它自动获得 APF 授权（APF 由 SYS1.PARMLIB/PROGxx 的 APF 列表决定）。
//JOBLIB   DD DISP=SHR,DSN=<JOBLIB_DSN>
//*
//* STEP1：通过 JOBLIB 路径加载 <PROGRAM_NAME>；PARM 必须来自批准基线。
//STEP1    EXEC PGM=<PROGRAM_NAME>,PARM='<PARM>'
//SYSOUT    DD SYSOUT=*
//SYSPRINT  DD SYSOUT=*
//*
//* STEP2：该步骤用 STEPLIB 覆盖并串联两个库，搜索顺序为 <STEPLIB_DSN>、
//* <STEPLIB_DSN_2>；若同名模块在第一个库命中，后面的库不会被加载。
//* 只读审查要点：核对两个数据集所有者、写权限与 APF 状态；STEPLIB 指向
//* 他人可写库或非批准版本时，即使作业本身只读，也可能加载被替换模块。
//STEP2    EXEC PGM=<PROGRAM_NAME>
//STEPLIB   DD DISP=SHR,DSN=<STEPLIB_DSN>
//         DD DISP=SHR,DSN=<STEPLIB_DSN_2>
//SYSIN     DD *
/* 示例内嵌输入结束标记；实际作业中应替换为批准的数据集或占位数据 */
/*
//*
//* 注释掉的旧配置（不应直接恢复，需与变更单 <TICKET_ID> 比对）：
//* //STEPLIB   DD DISP=SHR,DSN=<OLD_STEPLIB_DSN>
//*
//* 作业结束：SYSOUT 输出按授权审计流程归档到 <EVID_DIR>。
```

## 4. 逐项拆解

- `JOB` 行：作业名与账户参数是审计关联键；只读复核时核对 `<JOB_NAME>` 是否在排程白名单、提交用户是否与预期一致、`CLASS`/`MSGCLASS` 是否审核基线一致。
- `JOBLIB` 行：`DISP=SHR` 只读共享方式分配库，避免排他锁定；静态审查重点是 `DSN` 是否指向批准库、是否位于可被普通用户写入的卷或目录、是否与被 APF 列出的库重名。
- `STEP1` 行：`EXEC PGM=<PROGRAM_NAME>` 与 `PARM='<PARM>'`；`PARM` 常被用于传入口令或运行选项（写卡时核对现场是否禁止在 JCL 明文传口令），只读审查应记录是否出现敏感参数占位而不在文档复述真实值。
- `STEPLIB` 串联：两个 `DD` 行按顺序搜索；审查需确认第一个库不可被非授权用户修改，第二个库只作为备份且同属批准版本；与 APF 列表（`D PROG,APF` 只读显示）比对，确认哪些库是 APF 授权库。
- 内嵌 `SYSIN`：`DD *` 后为内嵌数据，以 `/*` 结束；只读审查检查其中是否包含非授权命令、数据集名或程序调用，不执行内嵌内容。
- `//*` 注释行：解释用途与被替换的旧 `STEPLIB` 配置；注释中的旧库名可能曾具 APF 授权或被删除，恢复前须核对现行 APF 列表与 `SYS1.PARMLIB` 配置，不能仅凭注释判断。
- 与 APF 的边界：`STEPLIB`/`JOBLIB` 本身不会把库变成 APF 授权库；APF 授权由系统 APF 列表决定，若 `JOBLIB` 指向的库已列入 APF，则加载程序的授权状态与普通库不同，审查时应把“库是否在 APF 列表”“库是否可被非授权写”“程序模块是否属于批准版本”三项分开记录。

## 4.1 只读审查记录表

| 审查项 | 记录值（占位符） | 判定 |
| --- | --- | --- |
| 作业提交上下文 | `<JOB_NAME>`、提交用户、作业类、排程窗口 | 在批准排程内 / 偏离（关联工单） |
| `JOBLIB` 数据集 | `<JOBLIB_DSN>`、所有者、写权限、是否 APF | 批准库 / 未批准 / 不可写 / 待核实 |
| `STEPLIB` 串联顺序 | `<STEPLIB_DSN>`、`<STEPLIB_DSN_2>` 顺序与命中模块 | 顺序符合基线 / 同名模块遮蔽 / 待核实 |
| APF 列表一致性 | `D PROG,APF` 输出中对应条目 | 一致 / 多出或缺少条目 / 无权限未核实 |
| `PARM` 与内嵌 `SYSIN` | `PARM='<PARM>'`、内嵌内容摘要 | 无敏感参数 / 含需脱敏参数 / 含非授权内容 |
| 注释与变更单 | `<TICKET_ID>`、注释中旧库名 | 与现行基线一致 / 旧配置不得直接恢复 |
| 输出归档 | `<EVID_DIR>` 路径与加密状态 | 已归档 / 未归档 |

只读审查只记录上述字段与差异，不把残缺注释或缺失日志当作“安全”；任何对 APF 列表、`STEPLIB` 指向库或模块版本的修改须走正式变更审批并在隔离环境验证。

## 5. 只读核对命令与预期输出

`D PROG,APF`
条件：在授权操作员控制台或有权限的 TSO 会话中只读显示当前 APF 列表，命令语法按现场 z/OS 版本核对。
作用：列出 APF 授权条目的数据集与状态；与 `SYS1.PARMLIB` 的 APF 参数及上述 `JOBLIB`/`STEPLIB` 数据集比对，不执行修改类 `SETPROG`。

`LISTCAT ENTRIES(<STEPLIB_DSN>) ALL`
条件：在 TSO/E 中使用授权只读权限查看数据集目录属性时执行。
作用：显示数据集所有者、属性与关联信息，辅助判断库是否位于非授权可写空间；不修改目录。

预期输出：`D PROG,APF` 输出 APF 条目列表（含数据集名与状态）；`LISTCAT` 输出数据集属性；静态核查表记录每个 `JOBLIB`/`STEPLIB` 数据集的「批准/未批准、可写性、是否 APF」三列结论。失败分支：无权限时返回授权错误/命令拒绝，记录为未核实；APF 列表无输出或格式不符时按现场手册核对，不推断“未启用 APF”。

## 6. 检测观测与核对清单

- 信号：作业提交与步骤执行相关 SMF 记录（如 Type 30 等，字段偏移按版本核对）、程序加载与数据集分配、非排程时段作业、`STEPLIB`/`JOBLIB` 指向非批准库、APF 列表在非变更窗口变化。
- 字段：`JobName`、`StepName`、`UserID`、`PGM=` 程序名、数据集名、`DISP`、返回码/原因码、提交时间与终端/来源；工单号 `<TICKET_ID>`。
- 误报边界：应用发布、库版本切换、灾备演练与计划批处理会产生 `STEPLIB` 变更；需以变更单与排程白名单收敛；无 SMF 采集或转储时不能判为“无作业”。
- ATT&CK ID：可对照 `T1548`（Abuse Elevation Control Mechanism）或 `T1078`（Valid Accounts）方向；具体技术/子技术编号写卡时按当前 ATT&CK 版本核对。
- 证据状态：文档核对。

## 7. 来源与许可

- 来源：IBM z/OS 公开文档（z/OS MVS JCL Reference、JCL User's Guide、z/OS MVS Programming: Authorized Assembler Services Guide、APF/PROGxx 与 `SETPROG`/`D PROG` 操作员命令文档，IBM Documentation <https://www.ibm.com/docs/>）；库内 [CICS_IMS_JCL_COBOL](../CICS_IMS_JCL_COBOL.md) 与 [SMF审计检测映射](../../检测映射/SMF审计检测映射.md)。
- 上游原文未取得：IBM Documentation 返回 HTTP 403，IBM 手册为版权文档，未随库复制；片段为项目自写示意，不伪装为 IBM 原文。
- 版本与取得时间：按公开手册通用口径核对；取得时间 2026-12-24。
- 许可：IBM 文档与产品名称归 IBM 所有；本文片段与注释为项目自写，采用 MIT。
- 适用条件：仅用于自有或书面授权 z/OS 环境的静态 JCL 审查与只读核对；不修改 APF/`SYS1.PARMLIB`，不提交写类作业；命令与关键字以现场版本手册核对。
- 证据状态：文档核对。
