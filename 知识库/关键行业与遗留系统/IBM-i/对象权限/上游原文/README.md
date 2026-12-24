# 上游原文归档说明：IBM i 对象权限、*PUBLIC/授权列表、adopted authority 与 QCMDEXC

本目录保存 [IBM_i权限与CL执行面.md](../IBM_i权限与CL执行面.md) 引用与核对的源码、命令参考元数据、许可原件与 IBM Support 公开页面 HTML，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线核对。

- 版权与分发边界：`JTOpen` 为 IBM Public License 1.0，`qcmdexc_ibm_support.html` 版权归 IBM；`IBMi-Book`、`legacy-control-lab`、`mcp-server-db2i`、`OSSILE` 为 MIT。非 MIT 上游与 IBM 官方页面**独立归档，不并入自写 MIT 内容**，保留原许可文本与版权头。
- 证据状态：`静态摘录` / `文档核对`（未连接真实 IBM i 分区、未执行 CL 命令或 SQL 调用）。`legacy-control-lab` 是 SQLite 支撑的合成仿真运行时（见其 `NOTICE` 与源文件 `realismLimits` 字段），不是 IBM 官方系统实现。

## 来源 URL、固定版本与许可

| 子目录或文件 | 上游项目与 URL | 固定分支与 commit | 许可与许可文件 | 源文件/文档数（不含许可） |
| --- | --- | --- | --- | --- |
| `IBMi-Book/` | barrettotte/IBMi-Book，<https://github.com/barrettotte/IBMi-Book> | 分支 `master`，commit `c671e9783429824c1c1d2ae14102f34f1f193d58` | MIT（`IBMi-Book/LICENSE`） | 3 |
| `JTOpen/` | IBM/JTOpen，<https://github.com/IBM/JTOpen> | 分支 `main`，commit `a8335e4f1901eea20f557e43cd3369bcb792b1b2` | IBM Public License 1.0（`JTOpen/LICENSE.md`） | 3 |
| `legacy-control-lab/` | jtflack-grc/legacy-control-lab，<https://github.com/jtflack-grc/legacy-control-lab> | 分支 `main`，commit `083543578f58f8ff5176f409505afeba6b339c2d` | MIT（`legacy-control-lab/LICENSE`；另附商标与归属声明 `NOTICE`） | 6 |
| `mcp-server-db2i/` | Strom-Capital/mcp-server-db2i，<https://github.com/Strom-Capital/mcp-server-db2i> | 分支 `main`，commit `2274bf25619ca67605479b25677ec054e0569ad0` | MIT（`mcp-server-db2i/LICENSE`） | 2 |
| `OSSILE/` | OSSILE/OSSILE，<https://github.com/OSSILE/OSSILE> | 分支 `master`，commit `2da15df2bf4a858c857b51a4f8645d5484c85558` | MIT（`OSSILE/LICENSE`） | 2 |
| `qcmdexc_ibm_support.html` | IBM Support「QSYS2.QCMDEXC()」，<https://www.ibm.com/support/pages/qsys2qcmdexc> | 页面标注 Modified date：29 June 2026（UID `ibm11136806`）；抓取日期 2026-12-24 | 版权归 IBM，保留原始 HTML 供离线核对 | 1 |

## 各文件说明

| 归档相对路径 | 原仓库路径或原始 URL | 选取内容与关键位置 |
| --- | --- | --- |
| `IBMi-Book/docs/core/ibmi/os.md` | `docs/core/ibmi/os.md` | IBM i Object（`*USRPRF`/`*PGM`/`*LIB`，L16–22）、Library 与 QSYS/QSYS2（L25–36）、Library List 顺序查找与限定名（L38–50）、Job/Subsystem（L52–66） |
| `IBMi-Book/docs/core/cl/cmd.md` | `docs/core/cl/cmd.md` | CL 命令是编译程序的薄封装（L3），`CMD` 参数类型与边界强制（L9），`CRTCMD` 与命令调用示例（L37–47） |
| `IBMi-Book/docs/core/cl/programs.md` | `docs/core/cl/programs.md` | `RTVJOBA`/`RTVNETA` CL 程序示例（L24–48）、`CALL PGM(QSYS/QUILNGTX) PARM(...)` 调用系统 API（L59–76） |
| `JTOpen/.../CommandCall.java` | `src/main/java/com/ibm/as400/access/CommandCall.java` | 非交互 CL 命令执行类（L29–34 屏幕型命令限制），`run()` 与 `messageList_` 消息收集（L704–731），`run(String command)` 库列表解析说明与 EBCDIC 转换说明（L734–751） |
| `JTOpen/.../Command.java` | `src/main/java/com/ibm/as400/access/Command.java` | 命令 `ALLOW` 运行环境常量 `ALLOW_EXEC=2` 等（L74–118），`getWhereAllowedToRun()`（L852–859），`QCDRCMDI`/`QCDRCMDD` API 调用（L1470、L1649） |
| `JTOpen/.../JDUtilities.java` | `src/main/java/com/ibm/as400/access/JDUtilities.java` | `runCommand()`（L458–489）：通过数据库宿主服务器调用 QCMDEXC 存储过程，长度参数 precision 15 scale 5 格式与 `QSYS.QCMDEXC`/`QSYS/QCMDEXC` 命名差异 |
| `legacy-control-lab/data/command-catalog/authority.commands.json` | `data/command-catalog/authority.commands.json` | `ADDAUTLE`/`CHGAUT`/`CHGAUTL`/`CRTAUTL`/`DLTAUTL` 等权限命令目录元数据（含 `requiresAuthority`、`mutatesState` 与合成运行时说明字段） |
| `legacy-control-lab/data/ibm74-reference/commands/GRTOBJAUT.json` | 同名原路径 | IBM i 7.4 `GRTOBJAUT` 参数枚举：`OBJ` 支持 `*LIBL`/`*CURLIB`，`USER` 支持 `*PUBLIC`/`*CURRENT`，`AUT` 支持 `*USE`/`*CHANGE`/`*EXCLUDE`/`*AUTL`/`*OBJOPR` 等；`ibm74Topic` 指向 IBM docs |
| `legacy-control-lab/data/ibm74-reference/commands/DSPOBJAUT.json` | 同名原路径 | `DSPOBJAUT` 参数与 `requiresAuthority: ["*OBJEXIST"]`、`mutatesState: false` |
| `legacy-control-lab/data/ibm74-reference/commands/DSPSYSVAL.json` | 同名原路径 | `DSPSYSVAL` 只读系统值查看命令参考元数据 |
| `legacy-control-lab/data/ibm74-reference/commands/DSPPGMADP.json` | 同名原路径 | `DSPPGMADP`（Display Program Adopted Authority）目录条目，`ibm74Topic` 为 `topic=commands-dsppgmadp`，`mutatesState: false` |
| `legacy-control-lab/src/ibmi-runtime/authorityCheck.ts` | `src/ibmi-runtime/authorityCheck.ts` | 仿真运行时权限判定：`LMTCPB(*YES)` 边界命令集（L6–14）、特殊权限别名与 `*ALLOBJ` 短路（L26–37）、`CPF2209` 消息（L44–45）、`LMTCPB` 判定（L49–53）、拒绝时写入 `AF` 审计条目与 `CPF9902` 作业日志（L85–103） |
| `mcp-server-db2i/docs/security.md` | `docs/security.md` | 只读驱动连接（L23）、禁用 `QCMDEXC`/`SQL_EXECUTE_IMMEDIATE`（L182）、SQL 路径/库列表解析与对象权限关系（L248、L257）、取消 SQL 所需 `*JOBCTL`/`QIBM_DB_SQLADM` 权限段 |
| `mcp-server-db2i/src/utils/security/sqlSecurityValidator.ts` | 同名原路径 | `IBM_I_DANGEROUS_OPERATIONS` 与 `DANGEROUS_FUNCTIONS`（L89–106）、`SIDE_EFFECT_FUNCTION_PREFIXES`（L112–124）、正则与 AST 匹配（L156–163、L356–370，含 `QSYS2.QCMDEXC` 非限定名比对） |
| `OSSILE/code_examples/rpg/DTAARA.rpgle` | `code_examples/rpg/DTAARA.rpgle` | `QUSROBJD`（`OBJD0100`）与 `QCMDEXC` RPG 原型（`command char(100)`、`length packed(15:5)`，L39–49），`executeCommand(command : %size(command))` 调用 |
| `OSSILE/main/c_zlib/qclsrc/unzipclp.clle` | `main/c_zlib/qclsrc/unzipclp.clle` | CLLE 拼接 `CALL PGM(MINIUNZ400) PARM(...)` 命令串并以 `CALL PGM(QCMDEXC) PARM(&CMDSTR 300)` 执行（L9–11、L32–61），`MONMSG MSGID(CPF0000)` 错误分支。文件保留上游 CRLF 换行字节 |
| `qcmdexc_ibm_support.html` | <https://www.ibm.com/support/pages/qsys2qcmdexc> | QSYS2.QCMDEXC() 过程与标量函数说明；7.4 SF99704 Level 13 引入标量函数；7.5 SF99950 Level 12 增加写入 joblog 参数；链接指向 `rzajqprocqcmdexc`/`rzajqudfqcmdexc` |

## 未取得材料与已知缺口

- IBM Documentation 页面 `https://www.ibm.com/docs/en/i/7.4.0?topic=...`（包括上述 JSON 中 `ibm74Topic` 指向的 `GRTOBJAUT`、`DSPOBJAUT`、`DSPPGMADP` 等命令页，以及 adopted authority 主题页）在 2026-12-24 直连 `Invoke-WebRequest` 时返回 HTTP 403 Forbidden，故未归档 HTML；相关命令参数值以 `legacy-control-lab` 的 7.4 参考 JSON 与 JTOpen 源码静态核对，正文已注明适用边界并提示写卡时以 IBM 手册复核。
- `mcp-server-db2i/docs/security.md` 内部对 `custom-tools.md`、`configuration.md`、`http-transport.md`、`docker.md` 等相邻页面的相对链接未在本目录收齐（属上游原件内部跨页链接缺口，不参与本库链接阻断检查）；`sqlSecurityValidator.ts` 运行所需的 AST 解析依赖亦未复制，本文仅做静态引用。
- `JTOpen` 与 `OSSILE` 编译所需的完整源码树未整体复制；每个子项目均只保留不超过 6 个直接相关源/数据文件及许可文件（`legacy-control-lab` 的 `NOTICE` 为商标归属说明一并保留）。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
