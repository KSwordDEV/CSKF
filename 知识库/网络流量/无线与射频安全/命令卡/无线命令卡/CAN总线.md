# CAN 总线抓包与受控注入（R-RF-15）

- 服务：CAN 总线帧监听、日志保存与虚拟/台架环境注入验证 ｜ 端口：无 IP 端口（Linux SocketCAN 接口，物理层由 CAN 控制器/收发器提供） ｜ 动作：创建/配置 CAN 接口、抓帧、按十六进制帧发送、回放捕获文件并清理接口 ｜ 工具：`can-utils` 2023.03（`candump`、`cansend`、`canplayer`、`cansniffer`）、`iproute2`（`ip link`） ｜ 适用系统与版本：Linux + SocketCAN；本机 WSL2 内核 6.18 支持 `vcan`，已在隔离虚拟接口验证 `candump`/`cansend` 收发与删除接口；物理 CAN 硬件、bitrate 与 SavvyCAN 未本机实测 ｜ 前提：仅在台架/隔离虚拟总线或经书面授权的离线车辆/设备；禁止连接道路车辆、运行中的生产/安全关键 CAN 总线；注入可能驱动执行器、改变安全状态 ｜ 占位符：`<CAN_IFACE>`、`<CAN_ID>`、`<DATA_HEX>`、`<BITRATE>`、`<REPLAY_FILE>`、`<LOG_FILE>` ｜ 证据状态：靶场实测

## 虚拟与物理接口准备

`ip link add dev <CAN_IFACE> type vcan`
条件：需要在无物理 CAN 硬件的隔离环境创建虚拟 CAN 接口时使用；本机 WSL2 实测成功。
作用：创建名为 `<CAN_IFACE>` 的 vcan 虚拟接口；若提示已存在，先用 `ip link show` 核对，不要重复创建。
`ip link set up <CAN_IFACE>`
条件：vcan 接口或物理 CAN 接口已创建并配置好后，需要启用链路时使用。
作用：将接口置为 UP；vcan 置于 UP 后才可收发帧，物理 CAN 还需先配置 bitrate 并确保总线两端终端电阻。
`ip link set <CAN_IFACE> type can bitrate <BITRATE>`
条件：物理 CAN 控制器存在、已知总线波特率且台架已确认接线/终端电阻时使用；本地无物理 CAN 硬件，按 `iproute2` 文档核对。
作用：设置经典 CAN 波特率（如常见台架值，按 `<BITRATE>` 传入）；bitrate 不匹配会导致错误帧/总线关闭。
`ip link del <CAN_IFACE>`
条件：测试结束或需要清理虚拟接口/回收设备时使用；本机实测删除成功。
作用：删除指定接口并释放套接字绑定；物理接口清理前确认不会影响其他进程或车辆网络。

## 抓帧与日志

`candump <CAN_IFACE>`
条件：接口已 UP 且需要实时显示接收到的 CAN 帧时使用。
作用：按 `接口  帧ID   [DLC]  数据` 格式输出；本机 vcan 实测发送 `<CAN_ID>#<DATA_HEX>` 后收到 `[4] DE AD BE EF`。
`candump -x <CAN_IFACE>`
条件：需要显示扩展帧格式/额外信息以便核对 ID 与数据时使用。
作用：以更详细的扩展格式输出帧；字段格式随 can-utils 版本变化，日志中记录版本。
`candump -n 1 <CAN_IFACE>`
条件：需要只抓取一帧用于快速验证接口连通性时使用。
作用：收到 1 帧后退出；本机 vcan 实测与 `cansend` 配合成功收到测试帧。
`candump <CAN_IFACE> > <LOG_FILE>`
条件：需要保存原始 CAN 帧日志用于后续回放/离线分析时使用。
作用：将 `candump` 输出重定向到日志文件；停止时用 Ctrl-C，检查文件是否完整，日志可能含车辆/设备敏感数据。

## 受控发送与回放

`cansend <CAN_IFACE> <CAN_ID>#<DATA_HEX>`
条件：仅在隔离台架/虚拟接口或明确授权的设备上，需要对目标帧做单帧测试时使用；本机 vcan 用 `<CAN_ID>#<DATA_HEX>` 实测。
作用：发送单个 CAN 数据帧；`<DATA_HEX>` 为偶数长度十六进制字节，注入可能触发执行器或安全逻辑，执行前确认总线无安全关键影响。
`cansniffer <CAN_IFACE>`
条件：物理或虚拟接口已 UP，需要观察变化中的数据字节并发现活跃帧时使用；本地仅核对帮助未做交互实测。
作用：以交互表显示变化的 CAN 帧/字节；页面可能刷新频繁，注意只观察而不发送。
`canplayer -I <REPLAY_FILE>`
条件：已有捕获的 CAN 日志且只在隔离台架回放时使用；本地未执行回放，按 can-utils 帮助核对参数。
作用：从日志回放 CAN 帧到接口；回放会重新驱动总线，需确认记录来源与目标台架一致，并限制次数/时长。
`canplayer -I <REPLAY_FILE> -t`
条件：需要按时间间隔或带时间戳方式回放（具体含义以本机 `canplayer -h` 为准）时使用。
作用：按时间戳/时间间隔回放；不同 can-utils 版本选项语义可能变化，执行前核对 `canplayer -h`，不要把回放用于未授权总线。

## 预期输出与失败分支

CAN 是广播式差分总线，没有内建认证；任何节点发送的帧都可能被其他节点接受，因此单帧测试就能改变状态或触发执行器，风险高于普通网络抓包。虚拟 `vcan` 只验证 SocketCAN 的收发/日志/回放工具链，不能代表物理 CAN 位定时、终端电阻、仲裁、错误帧、总线关闭或汽车网关过滤。物理接口需先确认控制器驱动、bitrate、收发器与总线隔离；`candump` 中的帧 ID 与数据在不同帧格式（标准/扩展/远程帧）下解析不同，`<CAN_ID>#<DATA_HEX>` 只适用于标准数据帧，扩展帧和 CAN FD 需使用对应语法并在台架核对。不要把 SavvyCAN/OpenPilot 等工具直接接道路车辆或生产 PLC/CAN 网络；安全关键系统测试应在台架或硬件在环环境。

- `RTNETLINK answers: Operation not permitted`/`Operation not supported`：内核无 vcan 模块/未加载或缺少 `CAP_NET_ADMIN`；本机 WSL2 默认支持 vcan，加载模块需 root。
- `Cannot find device "<CAN_IFACE>"`/`Network is down`：接口名错误、未创建或未 `ip link set up`；先 `ip link show` 核对并置 UP。
- 发送成功但 `candump` 无帧：接口不在同一总线/网络命名空间、接收端未监听、vcan 未 UP、过滤或帧类型不一致；确认两端使用同一 `<CAN_IFACE>`。
- `write: No buffer space available`/`ENOBUFS`：发送过快、接口队列满或驱动/总线异常；降低注入频率、停止发送并检查总线状态。
- 物理总线出现错误帧/总线关闭：立即停止发送、断开测试节点；检查 bitrate、终端电阻与是否有其他节点在运行，严禁继续向车辆/生产总线注入。
- `canplayer` 回放报格式/接口错误：日志格式与 canplayer 版本不匹配、接口未配置为对应帧类型或文件损坏；先在 vcan 验证日志。
- `cansniffer` 无输出/界面异常：接口无流量、终端不支持交互或权限不足；改用 `candump` 先确认有帧。

## 对应检测观测

- 总线侧：错误帧/总线关闭计数、BusOff 事件、仲裁丢失、异常 ID 频率与新增 ID；物理 CAN 抓包器（如 SavvyCAN 等）可对比正常基线。
- 网关/ECU：诊断故障码（DTC）、执行器状态变化、模式切换或安全相关信号异常；台架测试应记录基线帧与注入帧差异。
- 端点主机：`ip link add ... type vcan`、`cansend`/`canplayer`/`candump` 进程、CAN 接口创建/删除与日志文件；EDR/auditd 可关联时间窗。
- 物理隔离：台架电源/急停/执行器断开状态、测试人员记录；车辆测试需有安全员与复原点。
- 数据保护：CAN 日志可能含车速、门锁、诊断与密钥协商帧；按授权要求脱敏并限制保存。

## 来源与许可

- 本机靶场实测：WSL2 Linux 内核 6.18 + can-utils 2023.03，root 下创建 vcan、`ip link set up`、`candump -n 1` + `cansend` 收发 `<CAN_ID>#<DATA_HEX>`、`ip link del` 清理成功（2026-12-23，虚拟接口隔离测试）。
- 来源文档：can-utils 2023.03 帮助（`candump`/`cansend`/`canplayer`/`cansniffer`）、Linux SocketCAN 文档、`iproute2` CAN link 文档、SavvyCAN 上游文档（未本机实测）。
- 许可：can-utils 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于隔离台架/授权离线设备，禁止用于道路车辆或生产安全关键总线。
