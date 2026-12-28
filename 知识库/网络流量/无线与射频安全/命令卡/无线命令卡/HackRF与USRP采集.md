# HackRF 与 USRP 设备枚举、IQ 录制和授权回放（R-KALI-106）

服务：HackRF One、USRP（UHD）与 SoapySDR 设备发现、IQ 采集与授权回放 ｜ 端口：无固定 IP 端口（HackRF 走 USB；USRP 走 USB、网络或嵌入配置） ｜ 动作：设备与驱动能力查询、8 位 IQ 录制、授权隔离环境 IQ 回放/CW 发射 ｜ 工具：`hackrf_info`、`hackrf_transfer`、`uhd_find_devices`、`SoapySDRUtil` ｜ 适用系统与版本：Linux（Kali）；HackRF 工具源码核对至提交 `6166455a`，UHD 文档 4.11.x，SoapySDRUtil 0.8.x ｜ 前提：仅自有设备、屏蔽环境或获书面授权的频谱测试；接收前确认频段许可与范围，`-t`/`-c` 会发射射频，仅限法定授权与屏蔽环境；未确认前不要开启 `-p 1` 天线供电 ｜ 占位符：`<FREQ_HZ>`、`<SAMPLE_RATE_HZ>`、`<IQ_FILE>`、`<SAMPLES>`、`<GAIN_DB>`、`<LNA_GAIN_DB>`、`<SERIAL>`、`<TYPE>`、`<AMPLITUDE>`、`<ARGS>` ｜ 证据状态：文档核对

## 设备与驱动枚举

`hackrf_info`
条件：确认 HackRF 是否连接并读取序列号、板型与固件版本时使用；只做 USB 查询，不发射射频。
作用：枚举 HackRF 并打印 `hackrf_info version`、`libhackrf version`、`Serial number`、`Board ID Number`、`Firmware Version`、`Part ID Number`、`Hardware Revision`、支持的平台与自检结果；无设备时打印 `No HackRF boards found.` 并以非 0 退出。
`uhd_find_devices`
条件：确认 USRP/UHD 设备是否通过 USB、网络或嵌入配置可见时使用；只做发现，不发射射频。
作用：列出 UHD 发现的设备地址（`serial`、`type`、`addr`、`name` 等）并按 `serial` 合并输出；无设备时输出 `No UHD Devices Found` 并以非 0 退出。
`uhd_find_devices --args="type=<TYPE>,serial=<SERIAL>"`
条件：多台 USRP 或网络发现范围较大时，需要按系列或序列号定向发现设备时使用；`<TYPE>` 如 `b200`、`x300`、`n3xx`，`<SERIAL>` 取设备标签或前一步输出。
作用：`--args` 传入 UHD 设备地址键值对缩小搜索范围；参数格式见 Ettus UHD 设备识别文档。
`SoapySDRUtil --find="driver=hackrf"`
条件：安装 SoapySDR 与 SoapyHackRF 模块后，确认 HackRF 是否能被 SoapySDR 识别时使用。
作用：`--find` 枚举匹配 `driver=hackrf` 的设备并打印 `driver`、`label`、`serial` 等参数；无匹配时输出 `No devices found!` 并以退出码 1 结束。
`SoapySDRUtil --find="driver=uhd"`
条件：安装 SoapyUHD 模块后，确认 USRP 是否能被 SoapySDR 识别时使用。
作用：枚举匹配 `driver=uhd` 的设备并打印地址参数；与 `uhd_find_devices` 结果对照，可区分问题在 UHD 层还是 SoapyUHD 插件层。
`SoapySDRUtil --probe="driver=hackrf"`
条件：需要查看 HackRF 的频率范围、采样率、增益级、流格式与天线能力时使用；只查询能力，不录制也不发射。
作用：`--probe` 打开设备并输出 Device identification、RX/TX Channel、Full freq range、Sample rates、Gain stages 与 Antennas 等信息；无法打开设备时输出 `Error probing device:` 并以非 0 退出。

## IQ 录制

`hackrf_transfer -r <IQ_FILE> -f <FREQ_HZ> -s <SAMPLE_RATE_HZ> -g <GAIN_DB> -l <LNA_GAIN_DB> -n <SAMPLES>`
条件：在授权频段内录制 8 位有符号 IQ 样本时使用；`-n` 限制总样本数，避免无限录制并控制磁盘占用。
作用：`-r` 接收并写入 IQ 文件（`-` 为 stdout）；`-f` 设中心频率（支持 1–6000 MHz，默认 900 MHz，`-F` 才可强制超范围）；`-s` 设采样率（支持 2–20 MHz，默认 10 MHz）；`-l` 为 RX LNA（IF）增益 0–40 dB、8 dB 步进（默认 8）；`-g` 为 RX VGA（基带）增益 0–62 dB、2 dB 步进（默认 20）；`-n` 限制样本数。
`hackrf_transfer -r <IQ_FILE> -f <FREQ_HZ> -s <SAMPLE_RATE_HZ> -n <SAMPLES> -B`
条件：需要确认实际传输速率并检查接收缓冲 overrun 时使用；`-B` 不改变采样参数。
作用：`-B` 额外输出 buffer 统计（M0/M4 字节数、overrun/underrun 次数与最长短缺）；接收时若持续出现 overrun，应降低采样率或检查 USB 总线。
`hackrf_transfer -w -f <FREQ_HZ> -s <SAMPLE_RATE_HZ> -n <SAMPLES> -d <SERIAL>`
条件：需要生成带 WAV 头、供 SDR# 兼容工具读取的 IQ 文件时使用；多台 HackRF 用 `-d` 选择序列号。
作用：`-w` 写入 WAV 头并自动生成以 `HackRF_` 开头、包含 UTC 时间戳与 kHz 频率的 `_IQ.wav` 文件名；源码说明该格式面向 SDR# 兼容，不保证其他软件可读。

## 授权隔离环境下的回放与 CW 发射

`hackrf_transfer -t <IQ_FILE> -f <FREQ_HZ> -s <SAMPLE_RATE_HZ> -x <GAIN_DB> -a 1`
条件：仅在屏蔽箱、授权试验环境或明确许可的频段内回放自有 IQ 文件时使用；`-t` 会实际发射射频，禁止对未授权目标或公共频段发射。
作用：`-t` 从 IQ 文件发射；`-x` 设 TX VGA（IF）增益 0–47 dB、1 dB 步进（默认 0）；`-a 1` 启用 RF 放大器（默认关闭）；`-R` 可循环重复文件（默认单次）。
`hackrf_transfer -c <AMPLITUDE> -f <FREQ_HZ> -x <GAIN_DB>`
条件：仅在屏蔽箱或授权试验环境需要固定频率 CW 载波测试接收链路时使用；`-c` 会持续发射载波。
作用：`-c` 以 0–127 的 DC 幅度进入 CW 信号源模式，`-f` 设频率，`-x` 设 TX 增益；`-c` 不需要输入文件，且 `-t`/`-c`/`-r`/`-w` 只能四选一。

## 预期输出与失败分支

- `hackrf_info` 有设备时输出 `Found HackRF`、`Serial number`、`Board ID Number`、`Firmware Version`、`Part ID Number` 等；无设备时输出 `No HackRF boards found.` 并退出非 0。若提示同一 USB 总线上还有其他设备，高采样率可能出现传输问题。
- `hackrf_transfer` 在 stderr 输出 `call hackrf_set_sample_rate(...)`、`call hackrf_set_freq(...)`、`Stop with Ctrl-C`、每秒 `MB / sec = MB/second, average power ... dBfs`，结束时输出 `Exiting...`、`hackrf_close() done`、`hackrf_exit() done`；一秒钟没有传输任何字节时提示 `Couldn't transfer any bytes for one second.` 并以失败退出。
- 参数错误：频率或采样率超出支持范围提示 `argument error: freq_hz should be between ...` 或 `sample_rate_hz should be between ...`（除非 `-F` 强制）；同时指定多个模式提示 `specify only one of: -t, -c, -r, -w`；未指定模式提示 `specify one of: -t, -c, -r, -w`；`-t` 文件不存在提示 `Failed to open file:`；`-c` 幅度超过 127 提示 argument error。
- 增益步进提示：`lna_gain (-l) must be a multiple of 8` 或 `vga_gain (-g) must be a multiple of 2`；按合法步进重设，不要忽略提示直接采信增益值。
- `uhd_find_devices` 找不到设备时输出 `No UHD Devices Found` 并以 1 退出；网络型 USRP 还需检查网络连通、防火墙与 UHD 镜像/固件版本匹配。
- `SoapySDRUtil --find` 找不到匹配设备时输出 `No devices found! <ARGS>` 并以 1 退出；`--probe` 打开失败输出 `Error probing device:` 并以非 0 退出；驱动模块缺失时先用 `SoapySDRUtil --check=hackrf` 或 `--info` 核对（模块缺失返回 `MISSING!`，退出 1）。

## 判读要点

- HackRF One 为半双工，接收与发射不能同时进行；`hackrf_transfer` 只允许 `-r`、`-w`、`-t`、`-c` 四选一。`-r`/`-w` 只接收不发包；`-t`/`-c` 会发射射频，必须限定在屏蔽或授权频段，测试结束立即停止并记录频率、增益与时长。
- `-f` 常规范围 1–6000 MHz，`-s` 常规范围 2–20 MHz；`-F` 强制超范围可能超出射频前端指标，不作为常规用法；`-a 1` 与 `-p 1` 分别控制 RF 放大与天线端口供电，未确认硬件与天线条件时保持默认关闭，避免损坏前端或扩大干扰。
- `uhd_find_devices` 只负责 UHD 发现，`SoapySDRUtil` 负责 SoapySDR 抽象层；`--find` 为设备枚举，`--probe` 为能力查询，`--check` 为驱动模块存在性检查，三者用途不同。SoapySDR 本身不含硬件驱动，需要对应 SoapyHackRF/SoapyUHD 模块。
- IQ 捕获文件可能含真实无线通信、身份标识与业务数据；仅保留任务所需片段，按敏感数据限制访问、脱敏并清理，不提交到仓库或公开报告。被动接收不产生射频发射，不应仅凭使用 SDR 接收就判定为攻击行为。

## 对应检测观测

- 射频与频谱合规：`hackrf_transfer -t`/`-c` 在授权频段外发射可被授权频谱监测/接收机发现；记录发射频率、带宽、功率、天线、起止时间与授权范围，优先在屏蔽环境核对。`-r`/`-w` 只接收，不产生射频信号。
- 端点与 USB 审计：`hackrf_info`/`hackrf_transfer`/`uhd_find_devices`/`SoapySDRUtil` 进程与命令行、HackRF/USRP USB 设备接入事件、USB 总线争用提示、IQ/WAV 大文件创建与删除；EDR/审计日志可关联起止时间和操作账号。
- 设备与驱动错误：`hackrf_transfer` 的 overrun/underrun 统计、`hackrf_info` 的固件/硬件版本与自检结果、`SoapySDRUtil --check` 的驱动缺失提示，可用于区分环境故障与操作问题，不直接等同于射频干扰。
- 数据保护：IQ 文件、发射日志与设备序列号按最小化保存；证据文件记录哈希与取得时间，分析后清理可再生副本；不写入真实信号内容或凭据。

## 相关

- [SDR接收.md](SDR接收.md)、[检测观测.md](检测观测.md)、[无线命令卡索引](README.md)、[无线与射频安全总览](../../README.md)。
- 命令卡格式与边界见 [数据契约](../../../../../项目文档/数据契约.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：HackRF 工具源码 `host/hackrf-tools/src/hackrf_transfer.c` 与 `hackrf_info.c`（Great Scott Gadgets），<https://github.com/greatscottgadgets/hackrf>，固定提交 `6166455ade2685559d2472e8ec8e178f5279bd14`；取得 2026-12-26；许可 GPL-2.0-or-later（仅核对参数、范围、输出与退出行为，未复制代码）。
- 来源：HackRF Tools 文档，<https://hackrf.readthedocs.io/en/latest/hackrf_tools.html>；取得 2026-12-26；核对 8-bit signed quadrature IQ 文件说明与工具用途。
- 来源：UHD 文档 Device Identification（Ettus Research），<https://uhd.readthedocs.io/en/latest/page_identification.html>；版本 4.11.x；取得 2026-12-26；核对 `uhd_find_devices` 与 `--args` 键值。
- 来源：SoapySDRUtil 手册页，<https://manpages.ubuntu.com/manpages/noble/man1/SoapySDRUtil.1.html>；版本 SoapySDR 0.8.x；取得 2026-12-26；核对 `--find`/`--probe`/`--check`/`--info` 与退出码；源码核对 <https://github.com/pothosware/SoapySDR> 提交 `756886fdae059444f26b9ac03a166af402a61df0`。
- 证据状态：文档核对；未连接 HackRF/USRP 硬件，未执行 IQ 录制、发射或 SoapySDR 实测。
