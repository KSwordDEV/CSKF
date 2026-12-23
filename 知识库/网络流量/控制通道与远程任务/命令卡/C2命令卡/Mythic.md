# Mythic 容器化 C2 服务端（R-C2-02）

- 服务：Mythic 服务端部署、mythic-cli 管理与 agent/profile 安装 ｜ 端口：`<UI_PORT>`、`<RABBITMQ_PORT>`、`<AGENT_CALLBACK_PORT>` ｜ 动作：按官方文档核对源码获取、依赖准备、mythic-cli 初始化与启停、agent/profile 安装、日志与状态检查，并说明 P2P 配置边界 ｜ 工具：`git`、`make`、`docker`、`docker compose`、`mythic-cli`、`journalctl` ｜ 适用系统与版本：官方 Docker Compose 部署环境，Mythic 4.x；本卡未在本地部署，按官方文档与实际 CLI 帮助核对 ｜ 前提：仅在专用隔离主机和授权演练中部署；准备独立 Docker 主机、足够磁盘与内存、专用网络与管理员口令；不得公开暴露管理端口，不得把 `.env`、数据库或 C2 配置提交仓库 ｜ 占位符：`<MYTHIC_DIR>`、`<AGENT_REPO_URL>`、`<PROFILE_REPO_URL>`、`<BRANCH>`、`<CONTAINER_NAME>`、`<AGENT_NAME>`、`<PROFILE_NAME>`、`<MYTHIC_URL>`、`<ADMIN_USER>`、`<ADMIN_PASSWORD>`、`<UI_PORT>`、`<CALLBACK_PORT>` ｜ 证据状态：文档核对

## 服务端源码与 CLI 准备

`git clone https://github.com/its-a-feature/Mythic.git <MYTHIC_DIR>`
条件：仅从官方仓库获取并在隔离主机保存时使用；下载前确认目标目录不与现有部署或共享目录冲突。
作用：按官方安装文档保存 Mythic 源码；源码仓库采用 BSD-3-Clause 许可，部署前应核对当前分支与发布说明。
`docker version && docker compose version`
条件：安装依赖前核对 Docker 引擎与 Compose 插件可用性时使用；官方文档要求可用的 Docker 与 Compose 环境。
作用：确认容器运行时与 Compose 版本满足文档要求；若命令不存在或 daemon 不可连接，应先完成运行环境准备。
`cd <MYTHIC_DIR> && sudo make`
条件：在核对源码、依赖与管理员权限后执行；官方文档说明该步骤生成并安装 `mythic-cli`，不要在共享宿主机上未经确认直接构建。
作用：构建 Mythic 管理命令；完成后可在源码目录调用 `mythic-cli`，后续服务端生命周期由该 CLI 管理。

## 启停与服务状态

`sudo ./mythic-cli start`
条件：首次启动前确认隔离主机端口未被占用且具备管理员权限；首次启动会生成 `.env` 等配置，需立即核对文件权限并妥善保管。
作用：按官方文档启动 Mythic 服务容器与数据库；首次运行应等待初始化完成，再核对服务状态和日志。
`sudo ./mythic-cli status`
条件：启动或重启后核对服务容器状态时使用；首次执行前可能尚未生成全部配置，按文档先完成初始化。
作用：查看 Mythic 各容器与配置状态；确认管理界面与数据库处于运行状态后，再访问本地管理入口。
`sudo ./mythic-cli logs <CONTAINER_NAME>`
条件：排查某个服务容器启动失败、数据库连接或初始化问题时使用；日志可能含敏感配置，不要直接粘贴到公共工单或仓库。
作用：查看指定容器日志；应结合容器名称和状态定位问题，不要把日志中的口令、令牌或回调地址公开。
`sudo ./mythic-cli stop`
条件：演练结束并完成证据保全后停止整套服务时使用；停止前确认没有其他操作员正在使用该实例。
作用：停止 Mythic 容器栈并释放服务端口；停止后应检查容器与网络是否仍有残留。
`sudo ./mythic-cli restart`
条件：修改配置或容器异常后需要重启服务时使用；重启前通知同组操作员，避免中断正在进行的任务或收集。
作用：重启 Mythic 服务容器；重启后重新执行 `status` 并核对日志和界面是否恢复。

## agent、C2 profile 与 P2P 边界

`sudo ./mythic-cli install github <AGENT_REPO_URL>`
条件：在服务端初始化完成后安装指定 agent 时使用；官方文档说明 Mythic 默认不自带全部 agent 与 C2 profiles，必须按需从可信仓库安装。
作用：从 GitHub 仓库安装 agent 包；安装后应在管理界面核对 agent 类型、命令与容器状态，禁止使用来源不明的第三方插件。
`sudo ./mythic-cli install github <PROFILE_REPO_URL> -b <BRANCH> -f`
条件：安装指定分支的 C2 profile 且确认需要强制覆盖时使用；`-f` 会覆盖已有安装，执行前应备份或确认版本变更。
作用：安装或更新 C2 profile；按官方帮助核对参数，不同版本 CLI 参数应以本机 `--help` 为准。
`sudo ./mythic-cli uninstall <AGENT_NAME>`
条件：确认某个 agent 不再使用、且没有活跃任务或依赖它的 payload 时使用；卸载前备份必要的任务记录与配置。
作用：卸载指定 agent 包；卸载后检查 Web UI、容器与相关 profile 是否一致，避免留下失效回调配置。
`sudo ./mythic-cli database reset`
条件：仅在专用演练实例需要彻底清空数据库时使用；该操作会丢失任务、payload 与会话记录，执行前必须确认实例归属并完成证据导出。
作用：重置 Mythic 数据库；共享实例或含未归档证据的实例禁止执行。
`sudo ./mythic-cli --help`
条件：核对当前版本支持的生命周期、安装、日志与数据库子命令时使用；不同版本子命令可能调整。
作用：列出 CLI 子命令与选项；本卡按 4.x 官方文档核对常用参数，未在本地执行部署。

## P2P 与 egress profile 对照（文档核对）

- 官方文档区分 egress 与 P2P：HTTP/HTTPS/WebSocket 等外部回连 profile 属于 egress；SMB、TCP 等用于被控主机间横向连接的 profile 标为 P2P，通过 `link`/`unlink` 等命令管理链接代理。
- P2P Connections 消息使用 `edges` 描述 `source`、`destination`、`metadata`、`action`、`c2_profile`；P2P agent 可向 Mythic 报告 `delegate` 消息，由服务端构图并展示代理关系。
- 部署 P2P 前应核对 profile 的 `is_p2p` 属性、容器网络与端口映射、代理链路依赖和操作员权限；链路拓扑与任务记录应纳入演练证据和检测对照。

## 预期输出与失败分支

- 官方部署流程在 `docker version`、`docker compose version` 正常、源码完整且依赖满足时才能进入 `sudo make`；若 `make` 失败，先核对 Docker 与 Compose 版本、网络访问、磁盘空间和错误日志，不要直接反复覆盖容器。
- `start` 后 `status` 应显示各服务状态；首次启动与后续启动耗时不同，端口冲突、镜像拉取失败、数据库初始化失败都会在 `status` 或 `logs` 中体现。默认 Web UI 管理入口按官方文档使用本地 7443 端口，实际部署应以本次配置与 `status` 输出为准。
- 通过 `.env` 配置的管理员账户仅用于本次隔离实例；忘记口令或配置错误时按官方文档重置或重建，禁止在公共仓库或截图中暴露实际值。
- 安装 agent/profile 失败时核对仓库 URL、分支、网络可达性和版本兼容性；`-f` 覆盖失败可能导致 profile 不一致，应查看容器日志并恢复已验证版本。
- 本卡全部命令与 P2P 说明均为文档核对，未在本地部署 Mythic；实际输出可能因版本、容器运行时和网络环境不同而变化，不把文档预期当作本机实测结果。

## 对应检测观测

- 主机侧观察 Docker 容器与网络创建、`mythic-cli` 进程、服务端口与管理界面访问、配置文件和数据库文件变化；将容器启停与操作员登录、任务生成时间关联。
- 网络侧观察管理端口访问、agent 回调（HTTP/HTTPS/WebSocket）、SMB/TCP P2P 连接与 edge 建立时间；检测映射可参考 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[开源C2框架架构](../../开源C2框架架构/README.md) 与 [Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md)。
- 框架配置与容器化拆解见 [Mythic容器与profile](../../代码卡/framework/Mythic容器与profile.md)；演练结束后按 [收尾与销毁](收尾与销毁.md) 停止容器、保全证据并清理专用资源。

## 来源与许可

- Mythic 官方仓库：`https://github.com/its-a-feature/Mythic`（BSD-3-Clause）；官方文档：`https://docs.mythic-c2.net/`（安装、CLI、C2 profiles、egress vs P2P、linking agents 等页面，4.x 版本）。
- 本卡按官方文档核对命令与概念，未在本地安装 Docker 化 Mythic 服务端，未执行真实 agent 生成或 P2P 链路测试；默认端口与容器行为以目标环境实际配置为准。
- 本文为原创整理，采用 MIT 许可；不包含真实管理员口令、域名、令牌或运行日志。
