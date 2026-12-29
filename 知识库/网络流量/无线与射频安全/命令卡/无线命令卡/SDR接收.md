# SDR 接收与 IQ 采集（R-RF-14，含 R-KALI-097 补写）

- 服务：软件定义无线电接收、窄带音频解调、ISM 解码、IQ 可视化与 IQ 文件采集 ｜ 端口：无 IP 端口（USB SDR 接收机如 RTL2832U，或 SoapySDR 抽象设备；本地 IQ 文件/GNU Radio 流图） ｜ 动作：列举 SDR 设备与驱动、采集原始 IQ、窄带音频实时解调、ISM 协议解码/脉冲分析、离线 IQ 可视化与回放 ｜ 工具：`rtl_sdr`、`rtl_fm`（`rtl-sdr` 2.0.3-1）、`rtl_433`（26.07-1）、`gqrx` 2.17.7、`gnuradio-companion`（GNU Radio）、`inspectrum`（0.4.0-3，GUI）、`SoapySDRUtil`（`soapysdr-tools` 0.8.1-7；RTL-SDR 模块 `soapyrtlsdr` 0.3.3-2） ｜ 适用系统与版本：Linux + 受支持 SDR 接收机（`rtl_sdr`/`rtl_fm` 直连 RTL-SDR；`rtl_433` 支持 RTL-SDR 与 SoapySDR；`SoapySDRUtil` 走 SoapySDR 驱动模块）；本机已核对 `rtl_sdr -h`、`gqrx -l`（2026-12-23，无设备），补写工具按上述 Kali 版本源码/手册核对，未在本机运行射频、解码或 GUI ｜ 前提：仅接收授权频段，不发射；部分频段受无线电管理法规限制；SoapySDR `--find`/`--check` 只做枚举/模块查询，但访问同一 USB 接收机可能与占用它的其他进程冲突；采集 IQ、音频与解码字段可能含传感器地址、温湿度、胎压、门禁/令牌等敏感信息，需按授权范围与最小化原则保存；本卡只写本地文件或 stdout，不默认配置 MQTT/HTTP 外发；USB 带宽/采样率需在接收机能力内 ｜ 占位符：`<CENTER_FREQ_HZ>`、`<SAMPLE_RATE>`、`<GAIN>`、`<NUM_SAMPLES>`、`<IQ_FILE>`、`<PPM_CORRECTION>`、`<CONFIG_FILE>`、`<FLOWGRAPH_FILE>`、`<DEVICE_INDEX>`、`<MODE>`、`<AUDIO_FILE>`、`<DECODER_ID>`、`<TIMEOUT_SEC>`、`<FILE_FORMAT>` ｜ 证据状态：文档核对（含 R-KALI-097 补写）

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

## rtl_fm 窄带音频解调（R-KALI-097 补写）

`rtl_fm` 属于 Kali `rtl-sdr` 2.0.3-1，不是文本频谱查看器：默认把解调后的有符号 16 位样本写到 stdout（省略文件名或文件名写 `-`），不加文件输出直接运行会在终端打出二进制乱码。2.0.3 源码支持的 `-M` 值为 `fm`（默认）、`wbfm`、`am`、`usb`、`lsb`、`raw`，其中 `raw` 输出 2×16 位 IQ 对而非音频，也没有 `nbfm` 参数值；`-M` 传未知字符串时不会报错而是保留默认 `fm`。`-g` 按 dB 数值解析（内部乘以 10 后取最接近的硬件增益）；`-M wbfm` 预设内部 170 kHz 采样并把输出重采样为 32 kHz 音频，若它排在 `-s` 之后会覆盖前面的 `-s`。

`rtl_fm -h`
条件：需要核对本机 `rtl_fm` 支持的 `-M` 调制名、采样率/输出采样率参数、增益与 squelch 选项时使用。
作用：向 stderr 输出 usage 并以退出码 1 结束（2.0.3 `usage()` 调用 `exit(1)`）；输出帮助包含窄带示例和 SoX `play` 管道格式。
`rtl_fm -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -M <MODE> -g <GAIN> <AUDIO_FILE>`
条件：仅在授权接收频段且本机有可用 RTL-SDR、无其他进程占用设备时使用；需要把实时解调结果写入本地文件而不是直接打印到终端时使用；`<MODE>` 取 `fm`/`am`/`usb`/`lsb` 等音频模式（取 `raw` 时写入的是 IQ 原始对），`<GAIN>` 为 dB 数值；使用 `wbfm` 时不写 `-s` 或确认参数顺序。
作用：持续解调并把样本写入 `<AUDIO_FILE>`，stderr 显示设备/调谐信息及 `Output at ... Hz`，直到 Ctrl-C（`User cancel, exiting...`）后关闭文件；音频模式写出有符号 16 位单声道样本，按对应输出采样率播放或转码；不写 `<AUDIO_FILE>`（或用 `-`）则全部写入 stdout，可被管道消耗。
`rtl_fm -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -M fm -g <GAIN> - | play -t raw -r <SAMPLE_RATE> -es -b 16 -c 1 -V1 -`
条件：已安装 SoX 的 `play` 且需要边接收边听窄带 FM（本命令固定 `-M fm`、未加 `-r` 重采样，音频采样率与 `-s` 相同）时使用；播放速率参数应使用纯 Hz 或 SoX 支持的格式；仅限授权频段与设备空闲。
作用：按上游帮助示例把 `rtl_fm` 的有符号 16 位小端单声道样本经管道送入 `play`（`-es` 有符号 16 位、`-b 16`、`-c 1` 单声道、`-V1` 详细度 1）；持续运行到 Ctrl-C 或信号关闭，终端不直接显示原始二进制。

## rtl_433 ISM 解码（R-KALI-097 补写）

Kali `rtl-433` 26.07-1 同时支持 RTL-SDR 与 SoapySDR（`-d` 设备参数），默认中心频率 433.92 MHz、默认采样率 250 kHz；若 `-f` 高于脉冲检测阈值且采样率仍是默认值，源码会自动把采样率改为 1 MS/s 并打印 `New defaults active...`（显式 `-s` 可设定所需采样率）。程序会先搜索默认 `rtl_433.conf` 再按命令行顺序解析参数（路径见 `rtl_433 -h`），排查行为不符时先核对是否加载了默认配置。本卡只用本地文件/stdout，不使用其 MQTT/HTTP 等网络输出。

`rtl_433 -R help`
条件：在选定 `<DECODER_ID>` 前，需要列出当前版本可用的数字协议号、协议名及哪些默认关闭时使用。
作用：把协议列表打印到 stdout 并以 0 退出；数字编号随版本变化，必须从同一台机器的输出核对。`-R` 的语义为：正整数只启用指定协议（首个正整数同时抑制默认协议集合，可多次 `-R` 增加多个）、负数从默认集合中排除一个、`0` 关闭全部设备解码器；`atoi` 解析非数字会得到 0，不要把非数字字符串传给 `<DECODER_ID>`。
`rtl_433 -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -R <DECODER_ID> -F json -T <TIMEOUT_SEC>`
条件：授权接收特定 ISM 频段且已知目标协议号时使用；`<DECODER_ID>` 为正整数（来自同机 `rtl_433 -R help`），`<TIMEOUT_SEC>` 为正整数秒数，用于限制采样时长；避免与 `rtl_sdr`/`rtl_fm`/其它 `rtl_433` 同时占用同一 USB 接收机。
作用：实时采样并只运行指定解码器，向 stdout 输出 JSON Lines（字段随解码器变化，通常含时间、`model` 与解码字段）；stderr 可能打印 `Use "-F log" if you want any messages, warnings, and errors in the console.` 与诊断信息，管道解析时只取 stdout；到时打印 `Time expired, exiting!` 后退出；启动 SDR 失败时 `start_sdr` 路径退出码为 2。
`rtl_433 -r <IQ_FILE> -s <SAMPLE_RATE> -R <DECODER_ID> -F json`
条件：已有离线 IQ 文件（例如 `rtl_sdr` 生成的无符号 8 位复数 IQ）且不需要占用射频接收机时使用；文件名能带频率/采样率/格式信息，或用 `-s` 指定采样率；扩展名不标准时可用 `-r` 的格式前缀覆盖（先以 `rtl_433 -r help` 核对 `cu8`/`cs16`/`cf32`/`am.s16` 等格式名与冒号写法）。
作用：从文件读取样本并解码到文件结束退出（源码文件循环正常结束走 `exit(0)`）；文件名解析出的采样率优先于 `-s`，未含采样率时回退到 `-s`；默认 `time` 元数据为相对样本时间而非墙上时钟；文件打不开会打印 `Opening file ... failed!` 或格式无效信息但仍可能以 0 退出，必须检查日志与实际 JSON 输出。
`rtl_433 -f <CENTER_FREQ_HZ> -s <SAMPLE_RATE> -R 0 -A -T <TIMEOUT_SEC>`
条件：遇到尚未识别协议的授权 ISM 信号、已知协议号全部不匹配，只需要脉冲宽度/间隔/调制分析时使用；同样需要限制 `<TIMEOUT_SEC>` 时长与频段范围。
作用：`-R 0` 关闭全部设备协议解码器（输出 `Disabling all device decoders.`），`-A` 启用 Pulse Analyzer 输出脉冲分析与解码尝试信息；这是文本分析输出而非设备 JSON 解码，不应把脉冲统计直接当作已解出的设备数据。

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

## inspectrum IQ 可视化（R-KALI-097 补写）

Kali `inspectrum` 为 0.4.0-3（Qt GUI），只读映射本地文件做频谱、幅度、频率、相位和游标测量，不连接 SDR 硬件。两个最容易踩错的默认：未知文件后缀默认按 `cf32`（复数 float32）解释，而 `rtl_sdr` 原始采集通常是复数 `u8`（`cu8`）；未显式 `-r` 时采样率取上次 QSettings 值（首次默认 **8,000,000 Hz**，`.cfile` 特殊文件名中的采样率会先覆盖再被 `-r` 覆盖），因此时间轴/频率轴必须核对 Controls 中的采样率。

`inspectrum <IQ_FILE>`
条件：已在带 Qt 显示（X11/Wayland）的桌面会话中，且 `<IQ_FILE>` 的扩展名能对应真实格式、或接受先在界面中核对采样率时使用；只读打开本地受信任文件。
作用：启动 GUI 并打开文件，窗口标题带文件名；按扩展名选适配器（如 `cu8`/`uc8` 为复数无符号 8 位，`cf32`/`cfile`/`fc32` 为复数 float32，`cs16` 为复数 int16，未知扩展名落到 `cf32`）；不传 `-r` 时采样率来自上次 QSettings（默认 8 MHz）或特殊 `.cfile` 文件名，不会自动从普通 IQ 原始文件推断；关闭窗口后命令结束。
`inspectrum -r <SAMPLE_RATE> -f <FILE_FORMAT> <IQ_FILE>`
条件：需要明确按采样率与样本格式打开原始 IQ 时使用；采样率参数是 `-r`/`--rate`（单位 Hz 数值，不是 `-s`），`<FILE_FORMAT>` 取 `--help` 中的值（如 `cu8`/`uc8` 对应 RTL-SDR 原始复数 8 位，`cf32`/`cfile` 对应复数 float32，`cs16` 对应复数 int16，`sigmf-meta`/`sigmf-data` 对应 SigMF）；本机 GUI 未实测，按 0.4.0 源码核对。
作用：先设置格式再打开文件，随后用 `-r` 覆盖采样率并显示 GUI；格式非法/未知时按默认 `cf32` 处理，`-r` 非数字时 stderr 输出 `ERROR: could not parse rate` 并返回 1；文件不存在或无法映射时弹出 GUI 错误对话框 `Inspectrum openFile error`，关闭对话框后程序窗口可能仍然运行而非直接退出。

## SoapySDR 设备发现（R-KALI-097 补写）

Kali `soapysdr-tools` 0.8.1-7 提供 `SoapySDRUtil`；RTL-SDR 的 Soapy 插件来自独立包 `soapyrtlsdr`（Kali 0.3.3-2）。`--find`/`--check` 的过滤值都是 optional argument，**必须紧接 `=` 写出**（如 `--find="driver=rtlsdr"`、`--check=rtlsdr`），写成空格分开时 `optarg` 为空，会退化为不带过滤的 `--find` 或空驱动查询。`--find` 只枚举驱动注册表中的设备，不能替代射频接收测试；`rtl_433 -d` 也可使用 SoapySDR 查询串，但与直连 RTL-SDR 模式不要并发占用同一设备。

`SoapySDRUtil --find`
条件：需要确认 SoapySDR 当前能否发现任何已安装驱动可见的 SDR 设备时使用。
作用：打印版本 banner 后按 `Found device` 加编号（0 起）分块列出每个设备的 `key = value`（如 `driver`、`label`、`serial`、`hardware` 等键，视驱动而定），退出码 0；没有匹配设备时 stderr 输出 `No devices found! ` 并退出码 1；加 `--sparse` 可输出简化的编号列表。
`SoapySDRUtil --find="driver=rtlsdr"`
条件：已安装 `soapyrtlsdr`（0.3.3-2）且希望只发现 Soapy RTL-SDR 设备时使用；必须保持 `--find=` 等号连写形式；与直连 `rtl_fm`/`rtl_sdr` 进程避免同时占用同一设备。
作用：以 `driver=rtlsdr` 参数调用设备枚举，只输出匹配设备的属性块并返回 0；插件未装、USB 设备不存在或被占用/参数不匹配时可能无匹配项，输出 `No devices found! driver=rtlsdr` 并退出 1；驱动的 `driver` 属性字符串显示以本机 `--find` 输出为准。
`SoapySDRUtil --check=rtlsdr`
条件：在 `SoapySDRUtil --find` 无结果时，需要区分“驱动模块未注册”与“设备未连接/被占用/过滤参数不对”时使用。
作用：输出 `Loading modules... done`，随后 `Checking driver 'rtlsdr'... PRESENT`（退出码 0）或 `Checking driver 'rtlsdr'... MISSING!`（退出码 1，stdout 同样打印结果，不是 stderr）；`PRESENT` 只说明模块已注册，不保证 USB 硬件已插入或可打开，需再配 `--find` 判断。

## 预期输出与失败分支

`rtl_sdr` 采集的是原始 IQ 而不是解调后的音频；离线分析需要按正确的采样率、中心频率与格式（rtl_sdr 默认 8-bit unsigned I/Q，即 `cu8`）打开，否则频谱反转、频偏或无法解码。中心频率是接收带宽的中点，带宽由采样率决定（例如 2.4 MS/s 覆盖约 2.4 MHz），基带内有效信号应在采样率约一半内；采集前确认目标调制和带宽。增益单位在不同版本/驱动可能是 dB 或 tenths dB，应通过 `rtl_sdr -h` 与实际频谱判断是否饱和；`rtl_fm -g` 在本版源码中按 dB 数值再乘 10 解析；ppm 校正只补偿本振偏差，不能修复错误中心频率或采样率。`rtl_fm` 输出是解调样本而非文本（`fm`/`am`/`usb`/`lsb` 为有符号 16 位样本，`wbfm` 输出 32 kHz 音频，`raw` 输出 IQ 对），`rtl_433` 只对匹配的解码器产生事件、`-A` 脉冲分析输出的是脉冲特征而非设备字段；`inspectrum` 只做可视化与游标测量，不是自动解码器。接收活动本身不发射，也不会让单向传感器额外发包，但被动接收会收到明文通信内容、寻呼、传感器遥测、门禁或遥控等隐私/安全敏感信息，只能接收授权频段并最小化保存。

- `No supported devices found.`：未接 RTL-SDR、驱动未安装（DVB 驱动被内核占用）、USB 权限不足或设备非 RTL2832U；检查 `lsusb`、`dmesg` 与 `rtl_test`（若安装）。
- 采集文件为空/立即退出：`-n` 过小、输出路径不可写、频率/采样率超出设备范围或设备被其他进程占用；先运行 `rtl_sdr -h` 与短时间测试。
- `rtl_fm` 参数/格式误判：`rtl_fm -h` 返回 1 属正常；漏 `-f` 报 `Please specify a frequency.`；多个 `-f` 未加 `-l` 报 `Please specify a squelch level.  Required for scanning multiple frequencies.`；不写文件名或用 `-` 会输出二进制到 stdout（管道必须接播放器/写文件）；`-M` 只认 `fm`/`wbfm`/`am`/`usb`/`lsb`/`raw`，传 `nbfm` 之类字符串会静默保持默认 `fm`；`-M wbfm` 覆盖排在前面的 `-s`；`raw` 输出 IQ 不是音频。`play` 报参数错误/无声时核对 SoX 安装、音频采样率与格式（`fm` 默认等于 `-s`，`wbfm` 为 32 kHz）。无设备报 `No supported devices found.` 或 `Failed to open rtlsdr device ...` 退出 1。
- `rtl_433` 无 JSON 或协议未启用：`-F json` 下没有匹配解码事件时 stdout 为空属正常，stderr 会提示 `Use "-F log" if you want any messages, warnings, and errors in the console.`；`-R <DECODER_ID>` 超出协议数或对应禁用协议打印 `Protocol number specified (...)` 并退出 1；非数字参数经 `atoi` 变 0，触发 `Disabling all device decoders.`；先用同机 `rtl_433 -R help` 核对编号并检查默认 `rtl_433.conf` 是否加载了额外配置。启动 SDR 失败退出码为 2。
- `rtl_433` 文件回放假成功：`rtl_433 -r` 文件不存在时记录 `Opening file ... failed!`、格式不支持时记录 `Input format invalid ...`，循环结束后仍可能 `exit(0)`；`.bin`/`.iq` 等非标准后缀或缺失采样率时必须按文件格式和 `-s` 显式确认，核对 stderr 日志与实际 JSON 行数。
- `inspectrum` 显示时间/频率不对或弹错：采样率默认取上次 QSettings（首次 8 MHz），不一定等于录制采样率；未知扩展名默认 `cf32`，会把 `cu8` 的 `rtl_sdr` 文件按错字节宽度解释；用 `-r` 而不是 `-s` 指定采样率（非数字报 `ERROR: could not parse rate` 返回 1），用 `-f` 显式指定格式；弹 `Inspectrum openFile error` 时先关闭对话框并确认路径/权限，程序窗口可能仍在；无 X11/Wayland 或缺 Qt 平台插件时 GUI 无法启动，改用离线脚本/命令行处理。
- `SoapySDRUtil` 无结果误判：`--find` 退出 1 且 `No devices found!` 可能是硬件未接、过滤条件不符、驱动模块未安装，或同一设备被 `rtl_sdr`/`rtl_fm`/`rtl_433`/其它 Soapy 客户端占用；先跑 `SoapySDRUtil --check=rtlsdr` 和 `--info` 看模块，`--check` 的 `PRESENT` 仅证明模块加载成功；过滤参数必须用 `--find="..."`/`--check=...` 的等号写法，不要空格分隔。
- 频谱镜像/频偏：中心频率与 IQ 打开方式不匹配、I/Q 顺序错或采样率写错；核对 `-f/-s` 与回放工具设置。
- 信号过强/削波或过弱：`<GAIN>` 不合适、天线/滤波器不匹配或前端过载；降低增益或加衰减/滤波后再采集。
- `gqrx` 启动报显示/音频设备错误：在无 X11/Wayland 或无声卡的会话中 GUI 无法运行；换到有显示的桌面会话或改用命令行 `rtl_sdr` 采集。
- 解码失败/文件无法回放：采样率不够、频段内目标带宽超过 Nyquist、ppm 偏差过大或调制参数错误；结合频谱/瀑布图核对后再录更长样本。
- 误操作发射或超范围采集：立即停止并断开设备；记录时间窗与频段，按授权范围复核。

## 对应检测观测

- 接收机主机：`rtl_sdr`/`rtl_fm`/`rtl_433`/`gqrx`/`SoapySDRUtil` 进程、USB SDR 热插拔与设备句柄占用、IQ/音频/JSON 文件创建与访问审计；`inspectrum` 进程及其读取的本地 IQ 文件、QSettings 配置与 GUI 会话；EDR/auditd 可关联时间线。
- 频谱/环境：授权方频谱监测可记录该频段在测试窗口的活动，但被动接收不改变目标发射行为；单向传感器仍按自身周期发包，不要由接收日志推断“被唤醒”或目标响应。
- 网络外发核对：本卡 `rtl_433` 默认 `-F json` 只写 stdout，不建立网络输出；若现场另有配置加载 MQTT/HTTP 输出或 GUI 插件联网，按网络外联日志与配置审计核对目标地址。
- 合规审计：频率范围、采集/解码时长（如 `rtl_433 -T`）、文件保存位置与脱敏记录；频谱监测日志与授权单对应。
- 数据保护：IQ 文件、解调音频和 `rtl_433` 输出字段（设备地址/ID、温湿度、胎压、开关状态等）可能含身份标识与敏感状态，按敏感数据加密或删除；报告中不附原始样本或逐条未脱敏遥测。
- 相邻频段：宽带采样可能接收带外信号，导出/共享前应滤波或只保留授权频段。

## 来源与许可

- 本机工具核对：`rtl_sdr -h`（无设备时 `No supported devices found.`）、`gqrx -l`（2.17.7，无设备输出 `*** NONE ***`）、`gnuradio-companion` 未安装/未验证（2026-12-23，WSL2）；R-KALI-097 补写的 `rtl_fm`/`rtl_433`/`inspectrum`/`SoapySDRUtil` 未在本机执行射频、解码或 GUI。
- 来源文档：osmocom rtl-sdr 帮助/文档、Gqrx 文档、GNU Radio 文档、RTL2832U 采样格式说明。
- 来源（R-KALI-097 补写）：Kali 包版本核对自 `pkg.kali.org`（`rtl-sdr` 2.0.3-1、`rtl-433` 26.07-1、`inspectrum` 0.4.0-3、`soapysdr-tools` 0.8.1-7、`soapyrtlsdr` 0.3.3-2）。固定版本手册/源码：osmocom `rtl-sdr` `v2.0.3` `src/rtl_fm.c`，<https://github.com/osmocom/rtl-sdr/blob/v2.0.3/src/rtl_fm.c>；Debian/Kali `rtl-433` 26.07 源码包（`src/rtl_433.c`、`include/rtl_433.h`、`man/man1/rtl_433.1`、`src/r_api.c`），<https://deb.debian.org/debian/pool/main/r/rtl-433/>、<https://github.com/merbanan/rtl_433>；`inspectrum` `v0.4.0` `src/main.cpp`、`src/mainwindow.cpp`、`src/inputsource.cpp`、`src/inputsource.h`、`src/spectrogramcontrols.cpp`、`README.md`，<https://github.com/miek/inspectrum/tree/v0.4.0>；`SoapySDR` `soapy-sdr-0.8.1` `apps/SoapySDRUtil.cpp` 与 `apps/SoapySDRUtil.1` 及 `SoapyRTLSDR` README，<https://github.com/pothosware/SoapySDR/blob/soapy-sdr-0.8.1/apps/SoapySDRUtil.cpp>、<https://pkg.kali.org/pkg/soapyrtlsdr>；取得 2026-12-29；补写为文档/源码核对，未执行射频采集或解码。
- 许可：rtl-sdr/`rtl_fm` 为 GPL-2.0-or-later；`rtl_433` 为 GPL-2.0-or-later；`inspectrum` 为 GPL-3.0-or-later；`SoapySDRUtil`（SoapySDR 0.8.1）为 BSL-1.0（`soapyrtlsdr` 模块按上游许可，README 标注 MIT）；Gqrx 与 GNU Radio 为 GPL-3.0；本卡文字与组织采用 MIT。仅接收授权频段，不发射。
