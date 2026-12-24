# IBM i 7.4/7.5 对象权限、*PUBLIC/授权列表、adopted authority 与 CL 执行面（R-DEEP-164）

本文解释 IBM i 的对象安全模型（对象类型、限定名与库列表、*PUBLIC 与私有权限、授权列表 `*AUTL`、特殊权限 `*ALLOBJ`/`*SECADM`）、程序 adopted authority 的生效与收束条件，以及从 5250、JDBC/ODBC 与 SQL 存储过程 `QSYS2.QCMDEXC` 进入 CL 命令执行面的前提和差异。目标版本为 IBM i 7.4 / 7.5（兼注页面标注的 7.3 与 7.6 增强条件）。

证据状态：**文档核对**（源码与命令参考条目为 `静态摘录` 级引用，未在真实 IBM i 7.4/7.5 分区执行任何 CL、SQL 或权限变更；IBM 官方 `ibm.com/docs` 在 2026-12-24 直连返回 HTTP 403，具体参数页默认值均标出复核要求）。占位符统一用 `<LIB>`、`<OBJECT>`、`<PGM>`、`<USER>`、`<AUTL>`、`<CMD>`、`<PROFILE_PWD>`；示例只用回环/私网/文档网段。所有命令仅用于隔离授权靶场或经审批的现场只读核对，不改生产对象权限、不授予自身 `*ALLOBJ`。

## 1. 对象模型、库列表与作业定位前提

1. **一切皆对象，按类型区分用法。** IBMi-Book 在 `os.md` 写明：「Anything on IBM i that has a name is considered an object. Each object has its own **object type**」（[os.md L16–22](上游原文/IBMi-Book/docs/core/ibmi/os.md)），列举 `*USRPRF`（用户配置文件）、`*PGM`（程序）、`*LIB`（库）；特殊系统库含 `QSYS`（Essential system objects）与 `QSYS2`（Additional system objects）（同文件 L25–36）。权限检查挂在具体对象类型上，因此核对权限时必须同时核对对象类型（如 `*PGM`、`*LIB`、`*CMD`、`*FILE`、`*DTAARA`），不能只看名称。
2. **库列表决定非限定对象的命中顺序。** `os.md` 说明库列表（library list）是「a list of library references that the system uses to locate objects」，按列表顺序查找直到首个匹配（L38–46），并用「**qualified name**」限定库与对象避免歧义（L48–50）。在 RPG 源码 `DTAARA.rpgle` 中也直接体现限定对象名的内存格式：「object name char(10) + library char(10)」（[DTAARA.rpgle L63–65 注释与赋值](上游原文/OSSILE/code_examples/rpg/DTAARA.rpgle)），并以 `QUSROBJD`（`OBJD0100` 格式）查询 `*DTAARA` 是否存在（原型 L39–44，调用与异常分支 L69–71），不存在时触发 `on-error *all` 再走 `CRTDTAARA`。
3. **作业与调用上下文影响执行。** `os.md` 区分交互式作业与批处理作业（L52–57），并列出 `QBATCH`、`QINTER`、`QSPL` 等子系统（L60–66）。同一个 CL 命令能否在调用点执行，除对象权限外还受命令对象的运行环境属性约束（见第 3 节 `ALLOW`）。

## 2. *PUBLIC、私有权限、授权列表（*AUTL）与特殊权限

1. **权限来源的三层覆盖关系。** 单个用户（含经用户类/组类继承）的私有权限（private authority，由 `GRTOBJAUT` 授予具体 `USER`）、对象绑定的授权列表（`*AUTL`）以及回退的公共权限（`*PUBLIC`）共同决定对象权限判定；`*EXCLUDE` 表示显式排除。`GRTOBJAUT.json`（IBM i 7.4 参考元数据）给出可核对参数值：
   - `OBJ` 支持限定名及特殊值 `*LIBL`、`*CURLIB`；`USER` 支持特殊值 `*PUBLIC`、`*CURRENT`（`USER` 字段 L20–27）；
   - `AUT` 特殊值列表为 `"*USE", "*CHANGE", "*EXCLUDE", "*AUTL", "*OBJOPR", "*OBJEXIST", "*OBJMGT", "*OBJREF", "*ALL"`（[GRTOBJAUT.json `AUT` 数组 L32–42](上游原文/legacy-control-lab/data/ibm74-reference/commands/GRTOBJAUT.json)，其中 `supportsSpecialValues` 列表在 L34–42），`requiresAuthority` 标注为 `*OBJMGT`（L49–51）；`USER` 参数支持 `*PUBLIC` 等特殊值（L18–25）。
2. **数据权限与对象权限分开。** `authority.commands.json` 中 `CHGAUT` 参数含 `OBJ`（pathName，IFS 路径）与 `DTAAUT`（data authority），示例 `CHGAUT OBJ('/claims/claimmst.sym') DTAAUT(*RX)`（[authority.commands.json `CHGAUT` 条目](上游原文/legacy-control-lab/data/command-catalog/authority.commands.json)），说明 IFS 路径上的数据权限调整走 `CHGAUT`，与传统库对象的 `GRTOBJAUT` 对象权限面不同。`GRTOBJAUT` 的 `AUT(*AUTL)` 在 7.4 参考 JSON 中表示按对象所绑授权列表处理/查看的关联值，现场语义以 `GRTOBJAUT` 手册为准（写卡时核对）。
3. **对象级授权列表 `*AUTL` 的只读核对。** 本批参考 JSON 未收录 `DSPAUTL` 独立 JSON，但 `authority.commands.json` 收录了 `ADDAUTLE`、`CRTAUTL`、`CHGAUTL`、`DLTAUTL` 等授权列表维护命令，且库内 [IBM_i基线.md](../检查卡/IBM_i基线.md) 与 [QAUDJRN检测映射.md](../检测映射/QAUDJRN检测映射.md) 已给出 `DSPAUTL AUTL(<AUTL>)`、`DSPOBJAUT` 与 `DSPUSRPRF` 的只读核对单元。只读核对输出用于确认授权列表成员及 `*PUBLIC` 权限；`DSPOBJAUT.json` 标注 `USER` 支持 `*PUBLIC`/`USER`、requires `*OBJEXIST` 且 `mutatesState: false`（[DSPOBJAUT.json](上游原文/legacy-control-lab/data/ibm74-reference/commands/DSPOBJAUT.json)）。
4. **特殊权限的放大作用与仿真边界。** 在 `legacy-control-lab` 的仿真权限判定 `authorityCheck.ts` 中，`sessionHasSpecialAuthority` 先执行 `if (held.has("*ALLOBJ")) return true;`（[authorityCheck.ts L30–37](上游原文/legacy-control-lab/src/ibmi-runtime/authorityCheck.ts)），并为 `*OBJEXIST`/`*OBJMGT` 等维护别名映射（L26–29）。**注意该文件属于合成仿真逻辑**：它用来展示「持有 `*ALLOBJ` 的账号跳过单项权限检查」这一模型特征，但其 `AUTHORITY_ALIASES` 具体映射表不是 IBM 官方权限矩阵；真实 IBM i 上 `*ALLOBJ`、`*SECADM`、`*JOBCTL`、`*SAVSYS`、`*SPLCTL`、`*IOSYSCFG`、`*AUDIT` 等系统特殊权限的精确定义以 IBM i Security 手册核对（写卡时核对），不能照搬仿真别名表。`legacy-control-lab/NOTICE` 也明确声明该项目与 IBM 无隶属关系。
5. **`LMTCPB(*YES)` 与最小权限边界。** `authorityCheck.ts` 维护 `LIMITED_ESCAPE_COMMANDS`（`EDTOBJAUT`、`GRTOBJAUT`、`RVKOBJAUT`、`CHGAUT`、`CHGUSRPRF`、`CRTUSRPRF`、`DLTUSRPRF`，L6–14），当 profile `limitCapabilities === "*YES"`（`LMTCPB` 对应字段，L49–53）时拒绝并生成 `CPF9902` 消息、`entryType: "AF"` 审计记录与作业日志（L85–103），权限不足时构造 `CPF2209 - Not authorized to command. Special authority ... required.`（L44–45）。同样地，`CPF2209`/`CPF9902` 文案在仿真器中为字符串常量，现场真实消息文本与 QAUDJRN 条目格式以 IBM 消息文件和审计手册核对；`LMTCPB` 本身不是限制远程命令或 SQL 注入的充分条件，需配合 `*PUBLIC` 收敛与对象权限最小化。

## 3. CL 命令对象、调用方式与运行前提

1. **CL 命令是编译程序的参数化封装。** IBMi-Book `cmd.md` 开篇即写：「Commands are kind of just a thin wrapper over a compiled program」（[cmd.md L3](上游原文/IBMi-Book/docs/core/cl/cmd.md)），并说明 `CMD` 提供「Parameter type and bound enforcing」（L9），通过 `CRTCMD` 创建（L37），调用形式如 `FIZZBUZZ('5')` 等价于 `CALL CLFIZZBUZZ PARM('5')`（L47）。因此执行 CL 命令意味着运行命令处理程序（CPP）及参数校验程序，权限检查、库列表解析与作业环境都属于这条链路。
2. **命令运行环境 `ALLOW` 限制。** JTOpen `Command.java` 定义了 `isAllowedToRun` 对应的常量：`ALLOW_INTERACTIVE_PROGRAM = 1`、`ALLOW_EXEC = 2`（注释明确「allowed to run using QCMDEXC, QCAEXEC, or QCAPCMD (*EXEC)」，L97–100）、`ALLOW_INTERACTIVE_JOB = 3`、`ALLOW_BATCH_JOB = 4`、`ALLOW_BATCH_PROGRAM = 0` 以及 REXX 项（[Command.java L74–118](上游原文/JTOpen/src/main/java/com/ibm/as400/access/Command.java)），并提供 `getWhereAllowedToRun()`（L852–859）。含义是：即使调用者对该 `*CMD` 对象有 `*EXECUTE`（对象操作/执行权限），若命令定义只允许 `*INTERACT` 而当前是非交互远程/批处理作业，仍会被拒绝；反之只面向非交互作业的命令在 5250 交互菜单里调用方式也不同。
3. **JTOpen `CommandCall` 非交互远程命令通道。** `CommandCall` Javadoc 写明它「allows the user to call any non-interactive CL command. Results of the command are returned in a message list」，并注明不用于返回屏幕型结果：「not designed to return interactive (screen-oriented) results, such as from "WRK..." and "DSP..." commands」，推荐改用 API 与 `ProgramCall`（[CommandCall.java L29–35](上游原文/JTOpen/src/main/java/com/ibm/as400/access/CommandCall.java)）。
   - `run(String command)` 参数说明（L734–748）：「If the command is not library qualified, the library list will be used to find the command.」，返回 `true`/`false` 表示成败；内部调用 `impl_.runCommand(...)` 后收集 `messageList_ = impl_.getMessageList()`（L716–718）。异常签名含 `AS400SecurityException` 与 `ErrorCompletingRequestException`（L744）——区分「权限拒绝/安全异常」与「命令业务错误返回 false」。
   - 字节码重载 `run(byte[] command)` 注释说明默认由 Toolbox 把字符串转为 IBM i 格式（EBCDIC）发送（「convert the string to IBM i format (EBCDIC) before sending it」，L751）；若调用方自行构造字节数组，不能依赖自动库列表查找与线程安全检查（L752 提示非 `String` 版本无法自动查线程安全性，需显式 `setThreadSafe`）。
4. **CL 程序直接 `CALL PGM(...)` 与库列表。** `programs.md` 示例用 `CALL PGM(QSYS/QUILNGTX) PARM(&message &length &msgId &qualmsgf &nullErr)` 调用系统 API（[programs.md L59–76](上游原文/IBMi-Book/docs/core/cl/programs.md)），并用 `RTVJOBA ... CURUSER(&username) NBR(&jobnum)` 取当前作业用户（L35–36，注意 `CURUSER` 与初始登录 `USER` 在作业被切换时可能不同，具体属性字段以 RTVJOBA 手册核对）。`QSYS/QUILNGTX` 形式展示斜杠限定库名，与 `QSYS.QCMDEXC` 的点分 SQL 命名形成对照（见下节）。

## 4. Adopted authority（采用权限）机制与收束条件

1. **机制拆解（自写综合说明，IBM 手册页待直连复核）。** IBM i 程序对象可配置采用程序属主权限（常见编译/控制参数为 `USEADPAUT(*YES)`，程序所属用户属性 `USRPRF`/`OWNER` 决定属主；具体编译命令参数名与默认值按 IBM 7.4/7.5 命令手册核对，本次 `ibm.com/docs` 返回 403）。当调用人对某个业务对象没有足够私有/`*PUBLIC` 权限时，程序内运行的资源访问会把**调用用户权限与程序属主权限合并评估**（采用属主权限），从而允许普通用户执行被封装在受控程序里的特定业务动作，而不需要直接把敏感库表的 `*CHANGE` 发给每个用户。
2. **本地归档中可核对的锚点。** `legacy-control-lab` 收录了 `DSPPGMADP` 命令条目：`"displayName": "Display Program Adopted Authority"`、`"ibm74Topic": "https://www.ibm.com/docs/en/i/7.4.0?topic=commands-dsppgmadp"`、`"mutatesState": false`（[DSPPGMADP.json](上游原文/legacy-control-lab/data/ibm74-reference/commands/DSPPGMADP.json)），印证系统提供只读查看程序采用权限的命令 `DSPPGMADP`。本文不伪造 `USEADPAUT` 编译默认值或级联采用层数的 IBM 手册原文；**级联程序调用时第二层程序是否继续采用权限（`USEADPAUT` 仅对本程序直接资源访问还是沿调用链传递的细则）与 `QSECURITY` 低安全级别差异，写卡时按 IBM i 7.4/7.5 Security 手册核对**。
3. **风险与收敛要点（补写分析）。**
   - 高特权属主（如属主持有 `*ALLOBJ` 或 `*SECADM`）的程序开启 adopted authority 后，等于把属主的部分能力借给所有能调用该程序的普通用户；若程序又接受外部传入命令串或库/文件名并拼入 `CALL` 或 SQL，调用方就能借属主权限越权执行未预期操作。
   - 调用入口仍受程序对象的执行权限（`*EXECUTE` / `*USE`）约束：即使程序内部采用属主权限，若普通用户没有该 `*PGM` 的执行权，也调不起来；反之若 `*PUBLIC` 对该程序有 `*USE`，则所有用户（含经外围入口进入者）都能触发。
   - 只读核对方式（由授权安全管理员执行）：`DSPPGM PGM(<LIB>/<PGM>)` 查看程序属性与采用权限设置（命令语法按版本手册核对），`DSPPGMADP` 查看采用权限信息，`DSPOBJAUT OBJ(<LIB>/<PGM>) OBJTYPE(*PGM)`（`DSPOBJAUT` 对象类型参数形式以现场手册核对，写卡时核对）核对谁能调用该程序。不要用创建高权限属主程序去「验证」漏洞。

## 5. `QSYS2.QCMDEXC` 与 SQL 到 CL 的执行面

1. **IBM 官方 Support 页面确认的版本与形态。** 归档 `qcmdexc_ibm_support.html`（IBM Support「QSYS2.QCMDEXC()」，页面 Modified date 29 June 2026，UID `ibm11136806`）正文写：
   > 「The QSYS2.QCMDEXC() procedure and scalar function can be used to execute IBM i CL commands.」

   并列出增强记录：「Enhanced with IBM i 7.4 SF99704 Level 13 and IBM i 7.3 SF99703 Level 24: Add the QCMDEXC scalar function」；以及「Enhanced with IBM i 7.6 SF99960 Level 3 and IBM i 7.5 SF99950 Level 12: Added new parameter to the QCMDEXC scalar function to optionally write the CL command to the joblog」（[qcmdexc_ibm_support.html](上游原文/qcmdexc_ibm_support.html)）。
   - **含义拆解**：7.4 SF99704 Level 13 之前只有 `QCMDEXC` **存储过程**形态（`CALL`）；达到该 PTF 级别后另有**标量函数**形态（可在 `SELECT` 中取值调用，返回结果/状态——返回类型与参数顺序未在本 HTML 展开，写卡时核对 `rzajqudfqcmdexc` 页面）。
   - 7.5 SF99950 Level 12（及 7.6 SF99960 Level 3）新增「把 CL 命令写入 joblog 的可选参数」，说明新版本默认是否写入 joblog 有参数开关；审计核对不能假设所有版本所有调用都默认记录完整命令串到 joblog（写卡时核对该参数名与默认值）。
2. **存储过程的参数签名与命名约定。** JTOpen `JDUtilities.runCommand(Connection connection, String command, boolean SQLNaming)`（[JDUtilities.java L458–489](上游原文/JTOpen/src/main/java/com/ibm/as400/access/JDUtilities.java)）通过 JDBC `Statement.executeUpdate(SQLCommand)` 经数据库宿主服务器调用 QCMDEXC 存储过程：
   - 长度参数格式注释（L464–470）：`precision 15, scale 5 format`，示例串 `"CALL QSYS.QCMDEXC('command-to-run', 000000nnnn.00000)"`，代码把 `command.length()` 补足并拼接 `".00000"`（L468–470）。
   - SQL 命名与系统命名差异（L474–477）：`SQLNaming` 为真时 `CALL QSYS.QCMDEXC('`，否则 `CALL QSYS/QCMDEXC('`。核对权限与审计时，限定符写法不同但指向同一系统存储过程对象。
   - 字符串拼接边界（L479–482）：该工具方法直接拼接 `command` 到单引号内再 `executeUpdate`，调用方若把不可信输入传进命令串且不处理单引号，就会破坏 SQL 字面量边界（与 SQL 注入衔接）。此方法声明抛 `SQLException`，命令失败经 SQL 异常或诊断消息返回。
3. **RPG 与 CLLE 中的传统程序调用形态。** OSSILE 中 `DTAARA.rpgle` 用外部程序原型直接声明：
   ```rpg
   dcl-pr executeCommand extpgm('QCMDEXC');
     command char(100) const;
     length packed(15 : 5) const;
   end-pr;
   ```
   （[DTAARA.rpgle L47–50](上游原文/OSSILE/code_examples/rpg/DTAARA.rpgle)），调用为 `executeCommand(command : %size(command));`（L74）。而 CLLE 程序 `unzipclp.clle` 先拼接 `CALL PGM(MINIUNZ400) PARM(...)` 命令串（`DCL VAR(&CMDSTR) TYPE(*CHAR) LEN(3000)`，L9–10，用 `&Q` 变量保存单引号做参数定界，L11、L33–51），再执行 `CALL PGM(QCMDEXC) PARM(&CMDSTR 300)`（[unzipclp.clle L53–61](上游原文/OSSILE/main/c_zlib/qclsrc/unzipclp.clle)），后跟 `MONMSG MSGID(CPF0000) EXEC(DO)` 捕获错误并发 `CPF9897` 逃逸消息。注意 `PARM(&CMDSTR 300)` 把 300 作为数字字面长度参数传给 QCMDEXC（而缓冲区实际 `LEN(3000)`），长度字段必须与实际传入命令串有效长度匹配，不能随手写固定大数——写卡时核对调用接口对长度与尾随空白的处理。
4. **执行前提汇总（缺一不可，逐项核对）：**
   - **入口可达与登录身份**：经 5250 交互会话、远程命令宿主服务（`CommandCall`）或数据库宿主服务器（ODBC/JDBC/DRDA SQL）建立会话；远程会话以服务账号/登录 profile 身份运行，应用连接池若共用高权限 profile，则所有 SQL 调用共享该 profile 的对象权限。
   - **对象与程序权限**：调用人对 `QSYS/QCMDEXC`（或 `QSYS2.QCMDEXC`）所需权限，以及被执行 CL 命令对应的 `*CMD` 对象执行权、命令操作的目标对象权限（如 `CRT*`/`DLT*`/`GRTOBJAUT` 各自的对象管理与特殊权限要求）。能否 `CALL QSYS2.QCMDEXC` 不等于其中每条 CL 都必然执行成功。
   - **运行环境与库列表**：命令的 `ALLOW` 属性需允许当前作业类型（批处理/交互/非交互远程）；未加库限定的命令与程序名按调用作业库列表解析。`mcp-server-db2i/docs/security.md` 明确指出：「Unqualified function calls are not checked. They resolve through the SQL path, which is the job's library list under the default system naming」（[security.md L248](上游原文/mcp-server-db2i/docs/security.md)）。
   - **非交互限制**：屏幕型 `WRK*`/`DSP*` 面板输出不适合经 `QCMDEXC` 或 `CommandCall` 捕获为文本结果（见第 3 节 JTOpen 说明）；命令链 `DB2 Injection.md` 中 IBM i 段给出的「写 `/tmp/<FILE>` 再经 IFS 读取函数读回」思路之所以存在，正是因为这类调用缺少直接回显通道。衔接库内 [DB2 Injection.md](../../../Web安全/漏洞机制与输入边界/Web漏洞载荷与边界示例/SQL%20Injection/DB2%20Injection.md) 的 IBM i `QSYS2.QCMDEXC` 小节（该文示例含 `/tmp` 输出文件落地与二次读取，生产测试需审批并清理临时文件）。

## 6. 中间层防护与其边界（上游核对）

`mcp-server-db2i` 是一个把 Db2 for i 暴露为工具的 MCP 服务实现，其防护逻辑可作为「应用层包装器不等于数据库/系统权限」的参照：

1. **只读连接与语句层校验叠加。** `security.md` L23 写明只读模式要求「Only SELECT statements are permitted, and the driver connection is opened read only (JDBC `access=read only` for `jt400` and `mapepire`, ODBC `CONNTYPE=2`)」。但 `security.md` L257 紧接着警告：「This does not replace IBM i object authority. A view or alias in an allowed library can still point at another library. Use a user profile that has access only to the libraries in the list.」——白名单库里的视图/别名可能指向库外对象，且只读 SQL 连接挡不住数据库内本来就有的副作用存储过程调用面，必须靠低权限 profile 与对象权限兜底。
2. **针对 `QCMDEXC` 等函数的显式黑名单。** `sqlSecurityValidator.ts` 定义 `IBM_I_DANGEROUS_OPERATIONS = ['QCMDEXC', 'SQL_EXECUTE_IMMEDIATE']`（[L89–92](上游原文/mcp-server-db2i/src/utils/security/sqlSecurityValidator.ts)），`DANGEROUS_FUNCTIONS` 还含 `SYSTEM`、`SQLCMD`、`LOAD_EXTENSION`、`EXEC`、`EVAL` 等（L97–106）；`SIDE_EFFECT_FUNCTION_PREFIXES` 含 `HTTP_`、`IFS_WRITE`、`SEND_EMAIL` 等前缀（L112–124）。
3. **AST 与正则双路匹配的非限定名处理。** 校验器对 AST 函数节点调用 `unqualifiedFunctionName(nodeObj.name)` 后比对（L363–368），注释写明「QSYS2.QCMDEXC is compared as QCMDEXC, not as the whole schema-qualified form」（L364）；另一路正则在把定界标识符去引号后匹配（L153–160 注释举例 `QSYS2."QCMDEXC"` 仍会被识别）。这能挡住简单改名绕过，但黑名单无法穷举所有可间接产生副作用的系统 API、用户自定义函数（UDF）或新系统服务，因此 `security.md` 强调最终仍依赖 object authority 与专用低权限用户（如 L257 及「Give the MCP server a dedicated, low-privilege profile」段）。

## 7. 只读核对清单与检测观测

以下核对命令均不改变权限或对象状态；执行前确认账号仅为获授权的审计/安全核对账号，输出归档前对真实用户名、库名脱敏。

| 核对目标 | 只读核对方式（IBM i 会话内，或由授权人员导出脱敏副本） | 预期与失败判据 |
| --- | --- | --- |
| `*PUBLIC` 与对象私有权限 | `DSPOBJAUT OBJ(<LIB>/<OBJECT>)`（库对象加对象类型参数按现场语法核对） | 有 `*OBJEXIST` 或相应权限时可读；报权限不足（`CPF*`）则记「未核实（权限不足）」，不申请提权绕过 |
| 用户特殊权限与 `*PUBLIC` 关联 | `DSPUSRPRF USRPRF(<USER>)`（`DSPUSRPRF` 语法见库内 `IBM_i基线.md`） | 核对 `SPECIAL` 特殊权限列表（如 `*ALLOBJ`、`*SECADM`）、所属组与状态；组间接继承单独核对组 profile |
| 授权列表成员 | `DSPAUTL AUTL(<AUTL>)`（见 [IBM_i基线.md](../检查卡/IBM_i基线.md)） | 列出成员与权限；无 `*AUTL` 绑定的对象回到私有与 `*PUBLIC` 核对 |
| 程序采用权限与属主 | `DSPPGM PGM(<LIB>/<PGM>)` 及只读 `DSPPGMADP`（参数按版本核对） | 核对属主是否高权限 profile、是否开启采用权限；参数输出项以 7.4/7.5 手册核对 |
| 系统安全级别与审计级别 | `DSPSYSVAL SYSVAL(QSECURITY)`、`DSPSYSVAL SYSVAL(QAUDLVL)`（`DSPSYSVAL` 参考见 `上游原文` JSON 与 `IBM_i基线.md`） | 与批准基线比对；不要在本核对中执行 `CHGSYSVAL` |
| 版本与 PTF 级别（决定标量函数/joblog 参数） | 核对 7.4 SF99704 Level 13、7.5 SF99950 Level 12 相关 PTF（如 `DSPPTF` 只读查看，具体参数写卡时核对） | 未达级别则 SQL 中只有存储过程形态或无 joblog 开关参数 |

### 检测信号、日志/事件字段与误报边界

- **审计源与前提**：IBM i `QAUDJRN`（前提是 `QAUDJRN` 已创建且系统值 `QAUDLVL` 启用相应审计级别；字段级含义与条目类型代码按现场 IBM i 7.4/7.5 QAUDJRN 手册核对，具体 `<ENTRY_TYPE>` 写卡时核对）。库内 [QAUDJRN检测映射.md](../检测映射/QAUDJRN检测映射.md) 已整理 `*SECADM` 与 `*AUTL` 变更、`CommandString`、`User`、`Profile`、`AuthorizationList` 等归一化字段方向；另可用系统作业日志（joblog，含 `CPF2209` 等权限拒绝消息，消息 ID 按现场消息文件核对）补足未被 QAUDJRN 覆盖的细粒度拒绝。
- **重点观测行为与映射**：
  - 权限与授权列表变更：`GRTOBJAUT`、`RVKOBJAUT`、`CHGAUT`、`ADDAUTLE`/`CRTAUTL` 等对 `*PUBLIC` 放权或把用户加入敏感 `*AUTL`；事件字段取用户 profile、目标对象/库、旧值/新值权限、时间戳。ATT&CK：T1098（Account Manipulation，账户/权限操纵）或写卡时核对具体子技术。
  - 高权限程序采用与调用：普通用户调用属主为 `*ALLOBJ`/`*SECADM` profile 且开启 adopted authority 的程序；结合程序对象权限审计与作业日志中当前作业用户变化观测。ATT&CK：T1078（Valid Accounts）；若确认为利用采用权限绕过控制，T1548（Abuse Elevation Control Mechanism，具体子技术与平台映射写卡时核对）。
  - SQL 调起命令执行：数据库宿主服务器作业（JDBC/ODBC）调用 `QSYS2.QCMDEXC`（过程或标量函数）或系统 `QCMDEXC` 存储过程，紧跟 `QSH`/`QSYS2` 文件写出等非日常命令；字段取数据库连接用户、客户端 IP/应用名、job 名/编号/用户三元组、命令字符串（脱敏后哈希与命令头）、结果消息 ID。ATT&CK：T1059（Command and Scripting Interpreter，CL 无专属子技术时写「子技术写卡时核对」），若经 Web SQL 注入触发则关联 T1190（Exploit Public-Facing Application）。
  - 连续权限拒绝探测：同一 profile 在短时间内多次 `CPF2209` 权限拒绝或 `LMTCPB` 拒绝（仿真器对应 `AF` 条目/CPF9902 模型）。ATT&CK：T1087（Account Discovery，若枚举权限用户）或写卡时核对；单纯 `CPF2209` 只说明被拒，不等同恶意入侵。
- **误报与漏报边界**：
  - 授权发布窗口内管理员执行 `GRTOBJAUT`/`CRTAUTL` 属正常变更，需关联变更工单与窗口； nightly 批处理固定调用 `QCMDEXC` 产生稳定基线，不宜只按「出现 `QCMDEXC`」告警。
  - `QCMDEXC` 标量函数在旧 PTF 级别不存在，看到 `FUNCTION QSYS2.QCMDEXC not found` 类 SQL 错误（具体 SQLCODE 写卡时核对）只是版本条件不符，不是权限绕过成功。
  - 若数据库调用使用共用服务 profile，审计里的用户 ID 只能定位到服务 profile，需结合连接来源地址、应用日志会话 ID 与 `QSYS2` 作业上下文关联真实发起人；未开启相应 `QAUDLVL` 或只采集到作业消息队列而未采集 QAUDJRN 时，日志缺失不代表行为未发生。
  - 本批 `authorityCheck.ts` 中仿真器主动写入的 `AF`/`CPF9902` 记录只在 `legacy-control-lab` 模拟运行时存在，不能当成真实 IBM i 分区已产生这些日志的证据。

## 来源与许可

- 来源：IBM Support「QSYS2.QCMDEXC()」，<https://www.ibm.com/support/pages/qsys2qcmdexc>（库内 [qcmdexc_ibm_support.html](上游原文/qcmdexc_ibm_support.html)，UID `ibm11136806`，页面修改日期 2026-06-29）；版权归 IBM，取得 2026-12-24，保留原页离线核对。
- 来源：JTOpen（IBM/JTOpen），<https://github.com/IBM/JTOpen>；版本 commit `a8335e4f1901eea20f557e43cd3369bcb792b1b2`（分支 `main`）；取得 2026-12-24；许可 IBM Public License 1.0；库内归档见 [JTOpen](上游原文/JTOpen) 与 [上游原文 README](上游原文/README.md)。适用条件：用于理解远程非交互 CL 调用、库列表解析与 QCMDEXC 存储过程参数格式，不分发修改版二进制。
- 来源：IBMi-Book（barrettotte/IBMi-Book），<https://github.com/barrettotte/IBMi-Book>；版本 commit `c671e9783429824c1c1d2ae14102f34f1f193d58`（`master`）；取得 2026-12-24；许可 MIT；库内归档 [IBMi-Book](上游原文/IBMi-Book)。适用条件：入门对象/库列表/CL 封装概念参考，作者自述存在跳节（`os.md` L8–13），不作为 IBM 官方完整手册替代。
- 来源：OSSILE（OSSILE/OSSILE），<https://github.com/OSSILE/OSSILE>；版本 commit `2da15df2bf4a858c857b51a4f8645d5484c85558`（`master`）；取得 2026-12-24；许可 MIT；库内归档 [OSSILE](上游原文/OSSILE)。适用条件：RPG/CLLE 中 `QCMDEXC` 程序调用原型与参数传递参考。
- 来源：mcp-server-db2i（Strom-Capital/mcp-server-db2i），<https://github.com/Strom-Capital/mcp-server-db2i>；版本 commit `2274bf25619ca67605479b25677ec054e0569ad0`（`main`）；取得 2026-12-24；许可 MIT；库内归档 [mcp-server-db2i](上游原文/mcp-server-db2i)。适用条件：第三方工具安全校验设计参考，不代表 IBM 原生防护能力。
- 来源：legacy-control-lab（jtflack-grc/legacy-control-lab），<https://github.com/jtflack-grc/legacy-control-lab>；版本 commit `083543578f58f8ff5176f409505afeba6b339c2d`（`main`）；取得 2026-12-24；许可 MIT（另附 `NOTICE` 商标与非隶属声明）；库内归档 [legacy-control-lab](上游原文/legacy-control-lab)。适用条件：其 `data/ibm74-reference` JSON 提供 IBM i 7.4 命令参数参考镜像（`ibm74Topic` 指向 IBM 官方页，直连 403 未取得 HTML），其余运行时代码均为合成仿真实现，本文已逐项标明，不把仿真器权限矩阵或日志代码当作 IBM 原生行为。
- 适用条件总述：全文适用于授权隔离靶场和经书面批准的生产只读核对；adopted authority 的 IBM 手册精确条款、编译参数默认值及未在归档原文中出现的字段/消息格式均要求写卡时核对。自写正文与注释采用 MIT（MITRE 等第三方名称仅作出处标注）；非 MIT 上游材料（IPL-1.0 的 JTOpen）独立归档，不并入自写 MIT 内容。
- 证据状态：`文档核对`。
