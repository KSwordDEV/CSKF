# ligolo-ng 隧道与代理（R-C2-06）

- 服务：ligolo-ng proxy/agent 隧道与 TCP listener 转发 ｜ 端口：`<PROXY_PORT>`、`<LISTEN_PORT>`、`<FORWARD_PORT>` ｜ 动作：初始化 proxy 配置、接入 agent、创建 TUN 隧道、配置 listener 并用 curl 验证转发、核对路由参数与清理 ｜ 工具：`proxy`、`agent`、`screen`、`curl`、`ip`、`ss`、`pgrep` ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），ligolo-ng v0.9.3（proxy 与 agent Linux amd64） ｜ 前提：仅在隔离主机、测试网卡和授权网段演练；proxy 与 agent 使用本次实验端口和自签证书；结束时停止 screen 会话、agent、listener 和 TUN 设备，禁止在共享主机创建持久路由 ｜ 占位符：`<PROXY_BIN>`、`<AGENT_BIN>`、`<PROXY_LISTEN>`、`<PROXY_PORT>`、`<AGENT_CONNECT>`、`<CONFIG_FILE>`、`<CONFIG_DIR>`、`<TUN_NAME>`、`<LISTEN_ADDR>`、`<FORWARD_ADDR>`、`<SCREEN_LOG>`、`<SCREEN_SESSION>`、`<IFNAME>` ｜ 证据状态：靶场实测

## proxy 初始化与准备

`<PROXY_BIN> -h`
条件：核对当前版本命令行参数时使用；不同发行版本参数名可能不同，以本机 `-h` 为准。
作用：输出 proxy 帮助；实测包含 `-laddr`、`-selfcert`、`-config`、`-certfile`、`-keyfile`、`-nobanner`、`-api-laddr` 等参数。
`<AGENT_BIN> -version`
条件：核对待接入 agent 版本与构建信息时使用；确认与 proxy 主版本一致再测试。
作用：输出 ligolo-ng 版本号、提交哈希与构建时间；本地核对 v0.9.3 agent 可执行文件正常。
`<AGENT_BIN> -h`
条件：核对连接、忽略证书、重连与绑定参数时使用；生产或真实授权环境应评估证书校验与重连策略。
作用：输出 agent 参数；实测包含 `-connect`、`-ignore-cert`、`-retry`、`-reconnect`、`-accept-fingerprint`、`-bind`。
`mkdir -p <CONFIG_DIR> && chmod 700 <CONFIG_DIR>`
条件：为交互式 proxy 准备只属于当前用户的配置和 screen 目录时使用；不要把配置目录放在共享可写路径。
作用：创建权限受限的配置目录，供 proxy 首次生成 YAML 配置及保存 interact 日志使用。

## 启动 proxy、agent 与 TUN 隧道

`screen -L -Logfile <SCREEN_LOG> -dmS <SCREEN_SESSION> <PROXY_BIN> -nobanner -selfcert -laddr <PROXY_LISTEN> -config <CONFIG_FILE>`
条件：需要在后台保持交互控制台并留存会话输出时使用；首次运行会在当前工作目录生成配置并询问是否启用 WebUI，选择默认否即可，后续用 `-config` 指向上次生成的文件。
作用：在 screen 中启动自带证书的 proxy；实测首次运行生成配置并等待 WebUI 提示，指定 `-config` 重启后直接显示交互提示符。
`<AGENT_BIN> -connect <AGENT_CONNECT> -ignore-cert`
条件：在隔离测试机运行本次实验 agent 并连接 proxy 时使用；`-ignore-cert` 仅用于自签测试证书，结束后终止 agent 进程。
作用：建立 agent 到 proxy 的控制连接；实测 agent 输出 `Connection established`，proxy 日志出现 `Agent joined` 与会话信息。
`screen -S <SCREEN_SESSION> -X stuff $'session\n\n'`
条件：proxy 已有 agent 加入、需要在交互控制台选择会话时使用；向 screen 发送命令前先用 `hardcopy` 或日志确认当前提示符，避免误发到其他会话。
作用：进入会话选择并选取第一个会话；实测选择后进入会话上下文，可执行 `ifconfig`、`tunnel_start` 等命令。
`screen -S <SCREEN_SESSION> -X stuff $'ifconfig\n'`
条件：确认 agent 主机接口与网段、判断转发和路由目标时使用；只读取 agent 上报的接口信息。
作用：输出 agent 主机接口列表与地址；实测包含回环、以太网与容器网桥接口，便于后续选择测试目标地址。
`screen -S <SCREEN_SESSION> -X stuff $'tunnel_start --tun <TUN_NAME>\n'`
条件：已选中 agent 会话且本机具有创建 TUN 设备的权限时使用；TUN 名称应为本次演练专用，结束后删除。
作用：在 proxy 本机创建点对点 TUN 设备；实测输出 `Starting tunnel`，`ip link show <TUN_NAME>` 可见设备处于 UP 状态。

## listener 转发与验证

`screen -S <SCREEN_SESSION> -X stuff $'listener_add --addr <LISTEN_ADDR> --to <FORWARD_ADDR> --tcp\n'`
条件：通过 agent 侧暴露一个仅用于本次演练的 TCP 监听并转发到测试服务时使用；地址与端口不能与生产服务冲突，结束后停止 listener。
作用：在 agent 侧创建 TCP listener 并转发到指定目标；实测输出 `Listener 0 created on remote agent!`，控制台分配 listener 编号。
`screen -S <SCREEN_SESSION> -X stuff $'listener_list\n'`
条件：核对已创建 listener 的编号、监听地址、转发目标和在线状态时使用。
作用：列出 listener 表；实测显示编号、监听与转发地址、协议及 Online 状态。
`curl -sS http://<LISTEN_ADDR>/`
条件：已将 `<LISTEN_ADDR>` 指向本次测试监听地址，且 `<FORWARD_ADDR>` 后接隔离测试 HTTP 服务时使用；只访问本次演练服务。
作用：验证经 agent listener 到达测试服务的转发链路；实测返回测试服务正文，证明 listener 转发可用。
`screen -S <SCREEN_SESSION> -X stuff $'listener_stop\n'`
条件：转发验证完成并记录结果后停止本次 listener 时使用；该版本 `listener_stop` 无参数，按控制台提示处理编号选择。
作用：停止当前 listener；停止后再次 `listener_list` 应无活动监听，避免遗留转发入口。

## 路由能力与清理

`screen -S <SCREEN_SESSION> -X stuff $'help autoroute\n'`
条件：需要评估多网段自动路由能力时先查看帮助；本卡未执行自动路由和多级级联，仅按本机帮助与官方资料记录。
作用：输出 `autoroute` 用法；实测帮助包含 `autoroute [--interface name]`，用于给已配置接口添加路由。
`screen -S <SCREEN_SESSION> -X stuff $'interface_list\n'`
条件：需要确认路由接口与网段配置时使用；默认示例接口为 pending 状态，未经授权不要添加真实目标网段。
作用：列出代理路由接口；实测存在默认示例接口与 `10.254.0.0/24`、`10.255.0.0/24` 等提示网段，应仅作为说明，不要照搬到生产。
`screen -S <SCREEN_SESSION> -X stuff $'tunnel_stop\n'`
条件：转发和抓包验证完成、准备清理本次 TUN 会话时使用；先停止 listener，再停止 tunnel。
作用：关闭 tunnel；实测输出 `Closing tunnel`，随后可退出会话并清理 screen。
`screen -S <SCREEN_SESSION> -X quit; ip link del <TUN_NAME> 2>/dev/null; pgrep -af 'proxy|agent'`
条件：收尾阶段退出 screen、删除本次命名的 TUN 设备并核对残留进程时使用；只按实际命令行核对本次启动的进程，不扩大匹配范围。
作用：关闭交互会话、移除 TUN 并查看残留；实测清理后 `ip link` 不再出现本次设备，无本次 proxy/agent 进程残留。

## 预期输出与失败分支

- `-h` 与 `-version` 输出应包含版本号与参数表；二进制架构不匹配或下载不完整时无法执行，应重新获取并核对校验值。首次启动 proxy 若等待 WebUI 询问，输入默认否即可继续。
- agent 连接失败时先检查 `<PROXY_LISTEN>` 是否可达、端口是否被防火墙拦截以及是否使用了本次测试证书策略；日志若提示目标拒绝连接，应核对监听地址与端口，不要改为扫描其他主机。
- 选择会话时若一次回车未进入目标会话，可按控制台提示再次确认；不存在 agent 会话时 `session` 无法进入，应先检查 proxy 日志中的 `Agent joined`。
- `tunnel_start` 需要 TUN 权限；权限不足或接口名冲突时会创建失败，应更换 `<TUN_NAME>` 或使用具备网络管理权限的隔离实验环境，不要在生产网卡上添加隧道。
- listener 创建失败常见原因是端口占用或地址格式错误；`curl` 无法通过 listener 访问时应分别核对 listener 状态、转发目标是否监听、agent 到目标的连通性，避免把问题误判为代理已失效。
- 清理后 `pgrep` 应无本次 proxy/agent 进程、`ip link` 应无本次 TUN。若 screen 会话未退出，需先确认会话名再退出；禁止用宽泛进程名误杀其他工具。

## 对应检测观测

- 主机侧观察 TUN 设备创建、网络命名空间路由变化、proxy/agent 进程命令行与临时配置；记录创建和删除时间，便于与网络流量及进程树交叉核对。清理流程参考 [收尾与销毁](收尾与销毁.md) 与 [主机侧痕迹](主机侧痕迹.md)。
- 网络侧观察 agent 到 proxy 的长连接、TLS 握手、周期性心跳、proxy 侧新建 listener 端口以及经转发访问测试服务的流量；检测时把这些连接与会话获取、内网访问时间线关联，而非仅凭单一端口定性。
- 与 Exposed listener、SOCKS/多级代理相关的协议与检测映射见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md) 与 [Zeek隧道与封装](../../../Zeek日志/Zeek隧道与封装/说明.md)。

## 来源与许可

- ligolo-ng 官方仓库与发布页：`https://github.com/nicocha30/ligolo-ng`（v0.9.3，GPL-3.0）；本卡使用官方 Linux amd64 proxy/agent 在 Kali GNU/Linux Rolling WSL2 本地隔离环境实测。
- 单级 listener 转发、TUN 创建与停止在本机验证；`autoroute` 多网段路由、多级级联、证书持久化配置和 WebUI 分支按官方资料与 `help` 输出核对，未在本地执行。
- 本文为原创整理，采用 MIT 许可；测试配置、日志、证书与 TUN 设备已清理，未纳入版本库。
