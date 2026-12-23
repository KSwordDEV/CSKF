# Cobalt Strike 公开资料与操作线索（R-C2-15）

- 服务：Cobalt Strike Team Server、Beacon 会话与日志核对 ｜ 端口：`<TEAM_SERVER_PORT>`、`<BEACON_CALLBACK_PORT>`、`<SMB_PIPE_PORT>` ｜ 动作：按官方公开资料核对 Team Server 启动参数、Malleable C2 profile 使用方式、Beacon 常用命令、BOF 执行与日志字段，不提供破解或盗版 ｜ 工具：`teamserver`、`cobaltstrike` 客户端、Beacon 控制台、`ls`、`grep`、`tail` ｜ 适用系统与版本：Cobalt Strike 官方商业版本；本卡未安装商业软件，按 HelpSystems 官方手册与公开博客核对（不同版本命令可能变化） ｜ 前提：必须持有有效商业许可并在授权隔离环境使用；不得下载、分发或演示盗版和破解版本；启动参数中的口令与日期不得提交仓库；日志含敏感操作记录，应脱敏保存 ｜ 占位符：`<TEAM_SERVER_IP>`、`<TEAM_SERVER_PASSWORD>`、`<MALLEABLE_C2_PROFILE>`、`<KILL_DATE>`、`<BEACON_SESSION_ID>`、`<BOF_FILE>`、`<BOF_ARGS>`、`<TARGET_HOST>`、`<CS_LOGS_DIR>`、`<UPLOAD_FILE>`、`<DOMAIN>`、`<PIPE_NAME>`、`<LOCAL_PORT>`、`<TARGET_PORT>`、`<ENV_NAME>`、`<ENV_VALUE>` ｜ 证据状态：文档核对

## Team Server 启动与 profile

`./teamserver <TEAM_SERVER_IP> <TEAM_SERVER_PASSWORD> <MALLEABLE_C2_PROFILE> <KILL_DATE>`
条件：按官方手册在持有商业许可的隔离主机启动 Team Server 时使用；口令和 `YYYY-MM-DD` 格式的 kill date 仅填写本次演练值，不要使用公开示例或真实生产口令。
作用：启动 Team Server 并加载指定 Malleable C2 profile；官方文档说明 profile 必须在启动时指定，一个 Team Server 实例只能加载一个 profile。
`./teamserver <TEAM_SERVER_IP> <TEAM_SERVER_PASSWORD>`
条件：仅验证不需要自定义 profile 的基础启动方式时使用；实际演练前确认 kill date 与授权期限，避免长期运行。
作用：使用默认配置启动服务端并按提示交互；启动前应核对版本、监听地址与防火墙边界，不要直接暴露在公网。
`./cobaltstrike`
条件：在操作员隔离主机启动图形客户端并连接已授权 Team Server 时使用；连接地址和账号密码不写入卡片或命令历史。
作用：打开 Cobalt Strike 客户端界面，按弹窗输入 Team Server 地址、端口、用户和启动口令；图形界面上的 `Help > Malleable C2 Profile` 仅用于只读查看当前 profile。
`ls -l <MALLEABLE_C2_PROFILE>`
条件：启动前核对 profile 文件存在并可读时使用；profile 中可能含自定义域名、路径和注入选项，不要提交真实运营配置。
作用：确认 profile 路径与权限；profile 控制 HTTP/HTTPS/DNS 等传输、注入与后渗透配置，Beacon 的进程注入行为受其中的 `process-inject` 等配置约束。

## Beacon 常用命令与 BOF

`help`
条件：进入 Beacon 会话后核对当前版本实际支持的内部命令与语法时使用；不同版本命令集合有差异，以本机 `help` 输出为准。
作用：列出 Beacon 命令；官方公开命令示例包括 `cd`、`cp`、`download`、`drives`、`exit`、`getprivs`、`getuid`、`inline-execute`、`jobkill`、`kill`、`link`、`ls`、`make_token`、`mkdir`、`mv`、`ps`、`pwd`、`rev2self`、`rm`、`rportfwd`、`rportfwd_local`、`setenv`、`socks`、`steal_token`、`token_store`、`unlink`、`upload`。
`getuid`
条件：仅对授权靶机会话核对当前令牌身份时使用；读取结果用于权限和操作边界判断。
作用：输出当前 Beacon 进程使用的用户身份与权限信息，帮助操作员确认是否处于预期账户上下文。
`inline-execute <BOF_FILE> <BOF_ARGS>`
条件：在已获授权的 Beacon 会话内执行自行编译并审计过的 C BOF 时使用；BOF 只能是本次演练产物，不得运行来源不明的 `.o` 文件。
作用：在 Beacon 会话内加载并执行 BOF；官方文档说明该命令用于内存内执行 C 编译的 Beacon Object File，执行行为和内存权限受 profile 配置影响。
`link <TARGET_HOST>`
条件：在已取得目标会话且授权测试内网 SMB/TCP peer-to-peer 连接时使用；参数与管线名以当前版本 Beacon `help link` 输出为准。
作用：尝试建立 Beacon 到目标主机的链式连接；官方资料说明 Beacon 支持 HTTP/HTTPS/DNS egress 以及 SMB/TCP 的 peer-to-peer 父链/子链。
`rportfwd <LOCAL_PORT> <TARGET_HOST> <TARGET_PORT>`
条件：仅在隔离内网验证受限端口转发时使用；转发范围应符合授权网段，结束后停止并核对监听。
作用：在 Beacon 上创建反向端口转发规则；具体参数与版本支持情况以 Beacon `help rportfwd` 为准，不要将转发暴露到非授权网络。
`setenv <ENV_NAME> <ENV_VALUE>`
条件：仅设置当前 Beacon 会话后续任务需要的临时环境变量时使用；不要写入真实凭据或长期有效令牌。
作用：在 Beacon 会话内设置环境变量，供后续进程创建或命令执行使用；结束后恢复或退出会话。

## 日志与证据线索

`ls -l <CS_LOGS_DIR>/beacon_<BEACON_SESSION_ID>.log`
条件：需要核对 Beacon 会话日志是否存在及其大小、修改时间时使用；日志目录与命名以当前 Team Server 版本为准。
作用：定位会话 transcript 文件；官方公开资料说明 Beacon 日志记录会话的 metadata、input、task、checkin、output、indicator 等条目。
`grep -E 'input|task|checkin|output|indicator' <CS_LOGS_DIR>/beacon_<BEACON_SESSION_ID>.log | tail -n 20`
条件：对已定位的本次演练会话日志做摘要检查时使用；日志可能含上传文件 MD5、命令参数和操作员信息，只能脱敏后作为内部证据。
作用：按条目类型抽取最近记录；官方资料指出 `input` 与命令参数、操作员相关，`indicator` 会记录上传文件 MD5 等指标，可用于还原操作时间线。
`grep -RIn '<UPLOAD_FILE>' <CS_LOGS_DIR> 2>/dev/null | head`
条件：需要在本次演练日志中追踪某个测试上传文件哈希或名称时使用；`<UPLOAD_FILE>` 应替换为测试文件名或已知摘要，不要搜索无关业务目录。
作用：在 Team Server 日志中定位涉及该测试文件的任务和指标条目；若日志为压缩或轮转格式，按实际存储方式调整搜索命令。

## 预期输出与失败分支

- Team Server 启动要求有效商业许可、正确 profile 路径、可用端口和合法日期格式；口令不符合要求、端口被占用、profile 语法错误或 kill date 格式错误会启动失败。kill date 到期后 Beacon 拒绝运行并退出，实际演练日期不得晚于授权窗口。
- 客户端无法连接时检查 Team Server 地址、端口、口令与网络边界；客户端与 Team Server 版本不一致可能导致兼容性问题，应使用同版本发行包。
- Beacon 命令必须以当前版本 `help` 为准；命令不存在、参数格式不符或权限不足会在会话输出错误。`inline-execute` 传入损坏 BOF 或架构不匹配文件时会加载失败，应在隔离环境重新编译验证。
- 日志条目为文档核对的字段类型与路径模式，本卡未在本地运行商业软件；实际日志格式、目录和字段键名随版本变化，应以本地实例输出为准。
- 不提供破解、盗版下载、绕过授权或规避许可的方法；资料不足时只保留官方文档中的参数说明，不猜测命令行为。

## 对应检测观测

- 主机侧观察 Team Server 进程、启动命令行、Java 运行时、Beacon 进程链与命名管道；Beacon 日志中的 input、task、checkin、output、indicator 可与主机进程、文件上传和网络连接关联。
- 网络侧观察 Malleable C2 profile 对应的 HTTP/HTTPS/DNS 请求特征、Beacon 周期与抖动、SMB/TCP 链式连接、端口转发与 SOCKS 代理流量；检测侧可参考 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 和 [Malleable-C2-jQuery-profile注释](../../C2流量与协议特征/拆解注释/Malleable-C2-jQuery-profile注释.md)。
- 日志条目类型与 Team Server 日志留痕说明来自官方公开博客，演练中应把 Team Server、操作员终端与网络传感器时间统一校时，并按 [收尾与销毁](收尾与销毁.md) 保全脱敏证据。

## 来源与许可

- Cobalt Strike 为 HelpSystems / Fortra 商业软件，官方文档与公开资料包括：`https://www.cobaltstrike.com/help-opsec`、`https://hstechdocs.helpsystems.com/manuals/cobaltstrike/current/userguide/content/topics/welcome_starting-cs-team-server.htm`、`.../running-commands.htm`、`.../malleable-c2_main.htm` 以及官方博客 `https://www.cobaltstrike.com/blog/who-let-the-logs-out-woof`。
- 官方 Malleable C2 profile 示例仓库：`https://github.com/Cobalt-Strike/Malleable-C2-Profiles`；使用须遵守商业许可与授权范围，本卡未下载或运行商业软件。
- 本文为原创整理，采用 MIT 许可；不含真实口令、域名、上传文件或运行日志。
