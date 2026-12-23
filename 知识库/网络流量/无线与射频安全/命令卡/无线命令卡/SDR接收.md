# SDR 接收与 IQ 采集（R-RF-14）

- 服务：软件定义无线电接收、频谱查看与 IQ 文件采集 ｜ 端口：无 IP 端口（USB SDR 接收机，如 RTL2832U；本地文件/GNU Radio 流图） ｜ 动作：列举设备、设置中心频率/采样率/增益/ppm，记录原始 IQ 并离线回放 ｜ 工具：`rtl_sdr`（rtl-sdr）、`gqrx` 2.17.7、`gnuradio-companion`（GNU Radio） ｜ 适用系统与版本：Linux + 受支持 SDR USB 接收机；本机核对 `rtl_sdr -h`、`gqrx -l`（无设备时分别输出 `No supported devices found.` 与 `*** NONE ***`） ｜ 前提：仅接收授权频段，不发射；部分频段受无线电管理法规限制；采集 IQ 可能包含通信内容与令牌，需按授权范围与最小化原则保存；USB 带宽/采样率需在接收机能力内 ｜ 占位符：`<CENTER_FREQ_HZ>`、`<SAMPLE_RATE>`、`<GAIN>`、`<NUM_SAMPLES>`、`<IQ_FILE>`、`<PPM_CORRECTION>`、`<CONFIG_FILE>`、`<FLOWGRAPH_FILE>`、`<DEVICE_INDEX>` ｜ 证据状态：文档核对

## RTL-SDR 采集

`rtl_sdr -h`
条件：首次使用或更换 rtl-sdr 版本后，需要确认频率、采样率、增益与采样数参数时使用。
作用：输出帮助；不同版本的增益单位与块大小参数可能不同。
`rtl_sdr -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -n <NUM_SAMPLES> <IQ_FILE>`
条件：接收机已连接且目标频段在授权范围内，需要以默认增益采集固定数量采样时使用。
作用：把中心频率、采样率下的复数 IQ 写入 `<IQ_FILE>`（8-bit unsigned I/Q 原始格式）；本机无设备时输出 `No supported devices found.` 并返回非零。
`rtl_sdr -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -g <GAIN> -n <NUM_SAMPLES> <IQ_FILE>`
条件：目标信号较弱/较强且已确认增益设置不会导致饱和时使用。
作用：指定增益采集；增益过高会出现 ADC 削波（谱上抬升/异常宽带噪声），过低则信噪比不足。
`rtl_sdr -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -p <PPM_CORRECTION> -n <NUM_SAMPLES> <IQ_FILE>`
条件：晶振频偏已知且需要校正中心频率偏差时使用。
作用：按 ppm 校正频率；未标定时 ppm 设置可能使频偏更大，先用已知参考信号或强载波确认。
`rtl_sdr -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -d <DEVICE_INDEX> -n <NUM_SAMPLES> <IQ_FILE>`
条件：连接多个 RTL-SDR 设备，需要指定设备序号或序列号时使用。
作用：选择指定设备采集；`-d` 的值可以是索引或序列号，`rtl_sdr -h` 可确认当前版本支持的设备选择方式。

## 图形与流图回放

`gqrx -l`
条件：需要确认 gqrx 是否检测到可用接收机/配置时使用。
作用：列出配置的设备；本机无设备输出 `*** NONE ***` 并返回 0，表示 GUI 可用但未发现 SDR 设备。
`gqrx -c <CONFIG_FILE>`
条件：已有可复用的 gqrx 配置文件且需要按固定频率/增益/解调模式启动时使用。
作用：加载配置启动图形界面；本机无图形显示环境时不能验证 GUI，需在带显示与 SDR 设备的主机执行。
`gnuradio-companion <FLOWGRAPH_FILE>`
条件：已有受信任的 GRC 流图文件并需要离线编辑/运行 IQ 处理链时使用。
作用：打开 GNU Radio Companion 流图；本机未安装/未验证 GNU Radio，执行前确认依赖模块与文件来源可信。

## 预期输出与失败分支

`rtl_sdr` 采集的是原始 IQ 而不是解调后的音频；离线分析需要按正确的采样率、中心频率与格式（rtl_sdr 默认 8-bit unsigned I/Q）打开，否则频谱反转、频偏或无法解码。中心频率是接收带宽的中点，带宽由采样率决定（例如 2.4 MS/s 覆盖约 2.4 MHz），基带内有效信号应在采样率约一半内；采集前确认目标调制和带宽。增益单位在不同版本/驱动可能是 dB 或 tenths dB，应通过 `rtl_sdr -h` 与氢实际频谱判断是否饱和；ppm 校正只补偿本振偏差，不能修复错误中心频率或采样率。接收活动本身不发射，但可能收到明文通信内容、寻呼、门禁或遥控等隐私/安全敏感信息，只能接收授权频段并最小化保存。

- `No supported devices found.`：未接 RTL-SDR、驱动未安装（DVB 驱动被内核占用）、USB 权限不足或设备非 RTL2832U；检查 `lsusb`、`dmesg` 与 `rtl_test`（若安装）。
- 采集文件为空/立即退出：`-n` 过小、输出路径不可写、频率/采样率超出设备范围或设备被其他进程占用；先运行 `rtl_sdr -h` 与短时间测试。
- 频谱镜像/频偏：中心频率与 IQ 打开方式不匹配、I/Q 顺序错或采样率写错；核对 `-f/-s` 与回放工具设置。
- 信号过强/削波或过弱：`<GAIN>` 不合适、天线/滤波器不匹配或前端过载；降低增益或加衰减/滤波后再采集。
- `gqrx` 启动报显示/音频设备错误：在无 X11/Wayland 或无声卡的会话中 GUI 无法运行；换到有显示的桌面会话或改用命令行 `rtl_sdr` 采集。
- 解码失败/文件无法回放：采样率不够、频段内目标带宽超过 Nyquist、ppm 偏差过大或调制参数错误；结合频谱/瀑布图核对后再录更长样本。
- 误操作发射或超范围采集：立即停止并断开设备；记录时间窗与频段，按授权范围复核。

## 对应检测观测

- 接收机主机：`rtl_sdr`/`gqrx` 进程、USB SDR 热插拔、IQ 文件创建与访问审计；EDR/auditd 可关联时间线。
- 频谱/环境：授权方频谱监测可记录该频段在测试窗口的活动，但被动接收通常不改变目标网络状态；不要用接收日志推断目标响应。
- 合规审计：频率范围、采集时长、文件保存位置与脱敏记录；频谱监测日志与授权单对应。
- 数据保护：IQ 文件可能含通信内容/身份标识，按敏感数据加密或删除；报告中不附原始样本。
- 相邻频段：宽带采样可能接收带外信号，导出/共享前应滤波或只保留授权频段。

## 来源与许可

- 本机工具核对：`rtl_sdr -h`（无设备时 `No supported devices found.`）、`gqrx -l`（2.17.7，无设备输出 `*** NONE ***`）、`gnuradio-companion` 未安装/未验证（2026-12-23，WSL2）。
- 来源文档：osmocom rtl-sdr 帮助/文档、Gqrx 文档、GNU Radio 文档、RTL2832U 采样格式说明。
- 许可：rtl-sdr 为 GPL-2.0；Gqrx 为 GPLv3；GNU Radio 为 GPLv3；本卡文字与组织采用 MIT。仅接收授权频段，不发射。
