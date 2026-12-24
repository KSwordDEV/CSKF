# 上游原文归档说明：IBM i TN5250 与外围入口只读服务核对

本目录保存 [5250与外围入口.md](../5250与外围入口.md) 引用与核对的客户端源码、Nmap 服务探针与脚本、端口映射表及许可原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线核对。

- 版权与分发边界：`JTOpen` 为 IBM Public License 1.0，`nmap` 为 Nmap Public Source License 0.95（NPSL-0.95），`tn5250` `lib5250` 为 GNU Lesser General Public License 2.1（源文件头注明 2.1 or later）；`mcp-server-db2i` 与 `legacy-control-lab` 为 MIT。非 MIT 上游**独立归档，不并入自写 MIT 内容**，保留原许可文本与版权头。
- 证据状态：`文档核对`（未在本机或生产 IBM i 上运行 Nmap/NSE、tn5250、JTOpen 或 ODBC/JDBC 客户端；`legacy-control-lab` 为合成仿真运行时，不是 IBM 官方实现）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定分支与 commit | 许可与许可文件 | 源文件/文档数（不含许可） |
| --- | --- | --- | --- | --- |
| `JTOpen/` | IBM/JTOpen，<https://github.com/IBM/JTOpen> | 分支 `main`，commit `a8335e4f1901eea20f557e43cd3369bcb792b1b2` | IBM Public License 1.0（`JTOpen/LICENSE.md`） | 2 |
| `mcp-server-db2i/` | Strom-Capital/mcp-server-db2i，<https://github.com/Strom-Capital/mcp-server-db2i> | 分支 `main`，commit `2274bf25619ca67605479b25677ec054e0569ad0` | MIT（`mcp-server-db2i/LICENSE`） | 2 |
| `nmap/` | nmap/nmap，<https://github.com/nmap/nmap> | 分支 `master`，commit `690fc637e4e232837432caa43e2b92abdd1786ee` | Nmap Public Source License 0.95（`nmap/LICENSE`） | 6 |
| `tn5250/` | tn5250/tn5250，<https://github.com/tn5250/tn5250> | 分支 `main`，commit `b8448fecd2825bc8e1aa3361371844fb8f25697d` | LGPL-2.1（源文件头为 2.1 or later；`tn5250/COPYING`） | 3 |
| `legacy-control-lab/` | jtflack-grc/legacy-control-lab，<https://github.com/jtflack-grc/legacy-control-lab> | 分支 `main`，commit `083543578f58f8ff5176f409505afeba6b339c2d` | MIT（`legacy-control-lab/LICENSE`） | 2 |

## 各文件说明

| 归档相对路径 | 原仓库路径 | 选取内容与关键位置 |
| --- | --- | --- |
| `JTOpen/src/main/java/com/ibm/as400/access/PortMapper.java` | `src/main/java/com/ibm/as400/access/PortMapper.java` | `setServicePortsToDefault` 默认端口表（L40–61：8473/8474/8475/8472/8471/446/8470/8476 与 TLS 9473–9480、448）；SSL 服务号 `+8`（L67、L102）；TCP 449 port mapper 查询流程（L169–198） |
| `JTOpen/src/main/java/com/ibm/as400/access/AS400JPing.java` | `src/main/java/com/ibm/as400/access/AS400JPing.java` | 服务存活探测类（L23–34 用法示例），`ALL_SERVICES = 99`（L41），可探测服务枚举说明（L78–89：文件、打印、命令、数据队列、数据库/JDBC、记录级访问、中央、登录服务） |
| `mcp-server-db2i/docs/configuration.md` | `docs/configuration.md` | `DB2I_PORT` 说明（L41：odbc/jt400 连宿主服务器 449/8476/8471 或 TLS 9476/9471，不连 DRDA 446；mapepire 走 SSH），驱动依赖表（L301–305），JDBC/ODBC `SSL`/`SSL=1` 配置示例（L481、L497、L503），ODBC `SSL` 驱动默认只加密密码与 `CONNTYPE` 只读默认值（L590–597） |
| `mcp-server-db2i/README.md` | `README.md` | 项目用途、驱动与只读定位说明（与 `configuration.md` 同源） |
| `nmap/nmap-service-probes` | `nmap-service-probes` | DRDA 匹配规则（L6517、L12504–12506 OS/400 DRDA banner 匹配）与 `Probe TCP drda` 探针（L16194–16198） |
| `nmap/nmap-services` | `nmap/nmap-services` | 端口映射行：`ftp 21/tcp`（L59）、`telnet 23/tcp`（L64）、`http 80/tcp`（L170）、`https 443/tcp`（L801）、`ddm-rdb 446/tcp`（L807）、`ddm-ssl 448/tcp`（L811）、`as-servermap 449/tcp`（L813）、`telnets 992/tcp`（L1819），以及 8470/8471 在 IANA/nmap-services 中的其他服务名映射（L11888、L11890） |
| `nmap/scripts/drda-info.nse` | `scripts/drda-info.nse` | DRDA `EXCSAT` 探针脚本说明（L9–11）、输出示例（L16–21）、`categories = {"safe", "discovery", "version"}`（L27）、`portrule` 默认端口 `{50000,60000,9090,1526,1527}` 与服务名 `drda`/`ibm-db2`（L37–39） |
| `nmap/scripts/ftp-syst.nse` | `scripts/ftp-syst.nse` | FTP `SYST`/`STAT` 命令识别说明（L5–8），`portrule = ftp.portrule`（L65） |
| `nmap/scripts/ftp-anon.nse` | `scripts/ftp-anon.nse` | 匿名登录检查及成功时列根目录行为说明（L9–11），`categories = {"default", "auth", "safe"}`（L37），`portrule = ftp.portrule`（L40） |
| `nmap/scripts/http-title.nse` | `scripts/http-title.nse` | HTTP `<title>` 抓取脚本（用于管理口 HTTP 服务页面标题核对的辅助脚本） |
| `tn5250/README.ssl` | `README.ssl` | SSL/Telnet 服务端配置历史参考：`STRTCPSVR SERVER(*HTTP) HTTPSVR(*ADMIN)`（L31、L101），管理口 `http://as400.example.com:2001`（L34、L104），DCM 应用 ID `QIBM_QTV_TELNET_SERVER`（L44），`NETSTAT *CNN` 与 992 端口核对（L55–58），客户端 `tn5250 ssl:<host>` 与 `+ssl_verify_server ssl_ca_file=...`（L84–87、L116–121）。文中 5769 产品选件号与 V4R5 链接属 OS/400 历史版本语境 |
| `tn5250/lib5250/telnetstr.c` | `lib5250/telnetstr.c` | Telnet 协商串：`DO NEW_ENVIRON`/`DO TERMINAL_TYPE`/`DO END_OF_RECORD`/`DO TRANSMIT_BINARY`（L98–110）、`NEW_ENVIRON` 子协商请求串（L112–119），未指定端口时默认 `"telnet"`（L342–358），`DO` 选项回复 `WILL`/`WONT` 分支（L506–518） |
| `tn5250/lib5250/sslstream.c` | `lib5250/sslstream.c` | `SSL_CTX_new`（L342）、`SSL_set_fd`（L535）、`SSL_connect`（L557），证书校验结果 `SSL_get_verify_result`（L602–608）与 `ssl_verify_server` 开关决定是否中止连接（L609–615） |
| `legacy-control-lab/src/ibmi-runtime/networkService.ts` | `src/ibmi-runtime/networkService.ts` | 仿真链路服务表（L9–12）：`QIBM_QTM` Telnet 23、`QIBM_QFTP` FTP 21、`QIBM_QHTTPSVR` HTTP admin 2001、`QIBM_QNETSVR` NetServer 445；状态查询/更新辅助函数（L14–27，更新函数仅作静态对照，主文档不调用） |
| `legacy-control-lab/data/ibm74-reference/commands/NETSTAT.json` | `data/ibm74-reference/commands/NETSTAT.json` | `NETSTAT` 命令参考元数据：`helpText`「Displays TCP/IP listeners and established connections」（L10），`mutatesState: false`（L12） |

## 已知缺口与排除范围

- IBM 官方 `ibm.com/docs` 在 2026-12-24 直连返回 403 Forbidden，未归档 IBM i 7.4/7.5 官方端口表与 IBM Navigator 产品页 HTML；Navigator 管理口的非默认端口（如现场 HTTPS 端口或反向代理端口）在主文档统一标注「写卡时核对」并给出本地只读核对方式。
- `configuration.md` 内部对 `security.md`、`tools.md` 等相邻页面的相对链接未在本目录收齐（`security.md` 原文已归档于 `../../对象权限/上游原文/mcp-server-db2i/docs/security.md`，本目录其余跨页缺口属上游原件内部链接，不阻断检查）；`nmap` 的 `nselib/ftp.nse`（`ftp.portrule` 实现所在库）与 `drda` 库未复制，已核对 `.nse` 中对 `portrule` 的引用，不对未复制库内部函数行号作断言。
- 排除了 vendor、构建产物、二进制文件与超过 5 MB 的文件；`nmap` 的 6 个文件包含探针/服务表与 4 个 NSE 脚本。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
