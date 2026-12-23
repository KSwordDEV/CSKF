# Sliver 服务端与会话（R-C2-01）

- 服务：Sliver C2 服务端、mTLS listener 与 implant 会话 ｜ 端口：`<LPORT>` ｜ 动作：核对服务端版本、启动交互控制台、创建 mTLS listener、生成 Linux implant、观察会话接入与退出 ｜ 工具：`sliver-server`、`sliver-client`、`ss`、`ps`、`curl` ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），Sliver v1.7.9；服务端与生成物均为 Linux amd64 ｜ 前提：仅在自建隔离主机与授权网段演练；使用独立监听端口与测试二进制，结束后停止 listener、清理工具进程与生成文件；不得把生成物、证书、真实主机名或运行日志提交仓库 ｜ 占位符：`<SLIVER_SERVER>`、`<SLIVER_CLIENT>`、`<LHOST>`、`<LPORT>`、`<IMPLANT_PATH>`、`<SESSION_ID>`、`<JOB_ID>`、`<CONFIG_DIR>` ｜ 证据状态：靶场实测

## 版本与控制台

`<SLIVER_SERVER> version`
条件：核对服务端二进制版本与编译信息时使用；只对本次下载并校验来源的 Sliver 发行文件执行。
作用：输出服务端版本、编译时间和提交前缀；本地核对 v1.7.9 服务端二进制可正常启动，不需要连接外部 C2 主机。
`<SLIVER_SERVER>`
条件：在隔离终端启动服务端交互控制台时使用；首次运行会在配置目录解包资源与初始化数据库，避免在共享目录执行。
作用：进入 Sliver 交互控制台，提示符下可创建 listener、生成 implant 与查看会话；首次启动实测出现资源解包与初始化输出，再次启动直接进入控制台。
`<SLIVER_CLIENT> --help`
条件：核对客户端入口与连接参数时使用；本卡未启动远程客户端连接，仅保留帮助核对分支。
作用：列出客户端连接与配置参数，便于与交互控制台内建命令区分。
`exit`
条件：控制台任务完成、已停止本次 listener 和会话后退出时使用；退出前记录任务与会话状态。
作用：关闭当前 Sliver 控制台；服务端进程和数据库保留在本地演练目录，按收尾卡清理。

## mTLS listener 与 implant 生成

`mtls --help`
条件：需要确认当前版本 mTLS listener 参数名与默认端口时使用；不同版本参数可能变化，以本机帮助输出为准。
作用：输出 `mtls [flags]` 用法；实测包含 `-L, --lhost` 与 `-l, --lport`，默认端口为 `8888`。
`mtls --lport <LPORT> --lhost <LHOST>`
条件：仅对本次隔离演练网卡的本地地址启动 listener 时使用；端口应空闲，监听范围不要暴露到非授权网络。
作用：创建 mTLS listener job；实测控制台输出 `Successfully started job #1`，端口已被占用时会返回 `AlreadyExists` 相关错误。
`jobs`
条件：创建 listener 后核对 job 编号、传输类型、端口和状态时使用；用于后续停止对应 listener 或识别端口冲突。
作用：列出当前 job 表；实测可看到 mTLS 类型、监听端口与编号，作为后续清理的依据。
`generate --mtls <LHOST>:<LPORT> --os linux --arch amd64 --skip-symbols --save <IMPLANT_PATH>`
条件：只为隔离靶场生成 Linux amd64 implant 时使用；`<IMPLANT_PATH>` 应为独立测试路径，`--skip-symbols` 可缩短构建与产物大小；生成物仅用于授权环境。
作用：编译并保存 mTLS implant；实测输出 `Build completed` 与 `Implant saved to`，生成文件较大且需要等待编译完成。
`generate --help`
条件：需要核对 HTTP、DNS、WireGuard、TCP pivot 等其他传输参数时使用；本卡不逐一生成其他协议载荷。
作用：列出生成标志与别名，实测包含 `--mtls`、`--http`、`--dns`、`--wg`、`--tcp-pivot`、`--named-pipe`、`--os`、`--arch`、`--save`、`--skip-symbols`、`--format` 等。
`<IMPLANT_PATH>`
条件：只在隔离主机或受控测试机运行刚生成的 implant 时使用；运行前确认 listener 可达、目标主机属于授权范围，结束后终止该测试进程。
作用：启动生成的客户端并回连 mTLS listener；实测运行后控制台自动出现新会话，会话信息包含系统、架构、传输、远端地址、主机名和用户名。

## 会话核对与清理

`sessions`
条件：核对当前会话列表、会话编号与传输类型时使用；发现不属于本次演练的会话时应先确认来源再操作。
作用：输出会话表；实测包含会话 ID、传输 `mtls`、远端地址、主机名、用户名、操作系统与架构，客户端断开后控制台出现 `Lost session` 提示。
`jobs`
条件：确认 listener 是否仍在运行、是否有遗留任务时使用；收尾前应逐个核对 job 编号。
作用：再次查看 job 表；若 listener 仍在运行，应先停止对应 job，再关闭服务端控制台，避免遗留监听。
`ss -ltnp | grep -E ':<LPORT>'`
条件：退出控制台或停止 listener 后核对端口是否释放时使用；只检查本次演练端口。
作用：确认本机不再监听 mTLS 端口；有残留监听时回到控制台或进程列表定位本次启动的服务端并处理。
`pgrep -af 'sliver-server|sliver-client'`
条件：收尾阶段核对本次 Sliver 进程是否残留时使用；按实际启动路径核对命令行，不要误杀其他用户进程。
作用：列出 Sliver 相关进程；无输出表示本次服务端与客户端均已退出。

## 预期输出与失败分支

- 版本核对应输出版本号与编译信息；文件损坏或架构不匹配时提示无法执行，应重新从官方发布页获取并核对校验值。
- 首次启动控制台出现资源解包和数据库初始化输出属于正常现象；配置目录不可写会初始化失败，应改用本次演练专用可写目录。再次启动若提示数据库或文件被占用，先检查是否有遗留服务端进程。
- 创建 mTLS listener 成功输出 `Successfully started job`；若端口被占用，输出 `AlreadyExists` 或端口使用错误，应执行 `jobs` 核对后停止旧 job 或更换端口。
- `generate` 在编译期间会停留在进行中状态，需等待完成；参数写错、目标系统架构不支持或本机缓存不全时会报错退出。未出现 `Implant saved` 时不要运行不完整产物。
- 运行 implant 后 `sessions` 应出现一条会话；若没有回连，检查 listener 是否运行、地址与端口是否可达、隔离主机时间与防火墙规则。退出测试进程后出现丢会话提示属于正常断开。
- 清理后端口不再监听、无残留进程。若 `ss` 或 `pgrep` 仍有结果，先按命令行确认属于本次演练再处理，禁止扩大清理范围。

## 对应检测观测

- 服务端侧记录 listener 创建、implant 生成、会话加入和断开时间；主机侧核对测试进程命令行、临时二进制哈希与监听端口，收尾方法见 [收尾与销毁](收尾与销毁.md)。
- 网络侧观察 mTLS 长连接、TLS 握手证书与 SNI、复连周期和流量大小；Sliver 的传输层与 Envelope 结构、检测字段见 [Sliver架构与C2配置拆解](../../Sliver架构与C2配置拆解.md)、[Sliver 源码架构](../../Sliver源码架构/README.md) 与 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)。
- mTLS 与自定义证书场景需核对服务端证书指纹、客户端连接源和进程归属；Suricata 与 Zeek 侧可按 TLS 元数据、长连接和会话周期做线索整理，见 [Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- Sliver 官方仓库与发布页：`https://github.com/BishopFox/sliver`（v1.7.9，GPL-3.0）；本卡在 Kali GNU/Linux Rolling WSL2 本地隔离环境使用官方 Linux amd64 服务端与客户端实测，未使用真实目标。
- 命令格式与行为按本机 `sliver-server version`、`mtls --help`、`generate --help`、`jobs`、`sessions` 输出核对；客户端未执行远程连接分支，在卡内标为帮助核对。
- 本文为原创整理，采用 MIT 许可；测试生成物、配置目录、会话日志和证书均未纳入版本库。
