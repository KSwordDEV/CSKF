# ADS-B 与 ACARS 只读接收命令卡

服务/对象：航空 ADS-B 1090 MHz 接收与 ACARS VHF 接收（只读，不发射） ｜ 端口：本地回环 Beast/AVR/HTTP 输出 `<LO_PORT>`（默认 `30002`/`30003`/`8080` 等，强制绑定 `127.0.0.1`）；不使用 UDP/TCP 外发地址 ｜ 动作：枚举只读 SDR 设备、录制受限时长的本地 IQ 样本、离线回放解码 DF17/18 与 ACARS 块并导出 JSON/日志供基线核对 ｜ 工具：`rtl_sdr`、`rtl_power`、`dump1090`（`v9.0` 源码核对）、`acarsdec`（`acarsdec-3.7` 源码核对）、`sha256sum`、`python3`（标准库离线核对 JSON） ｜ 适用系统与版本：Linux x86-64/aarch64（Debian/Ubuntu 系），RTL-SDR（RTL2832U + R820T 系列）只读接收硬件；dump1090 基于 `flightsafety/dump1090` v9.0 源码选项核对，acarsdec 基于 `TLeconte/acarsdec` `acarsdec-3.7` 核对 ｜ 前提：已完成射频接收授权审批；SDR 为纯接收配置（未接功率放大器、天线禁止接入任何发射链路）；了解 [SDR接收.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/SDR接收.md) 的 udev 权限与本底噪声标定方法；所有 `<...>` 占位符已替换（未替换前 Bash 会把尖括号当重定向符） ｜ 占位符：`<GAIN_DB>`、`<SAMPLE_RATE>`、`<SAMPLES>`、`<DURATION_S>`、`<FREQ_HZ>`、`<RTL_INDEX>`、`<SDR_SERIAL>`、`<OUT_DIR>`、`<IQ_FILE>` ｜ 证据状态：文档核对

本卡只提供只读接收、本地文件落盘与离线解码命令。严禁使用 `--net-bind-address 0.0.0.0` 向不可信网络开放原始帧输入端口（dump1090 的 `--net-ro-port` 等端口允许外部网络喂入帧，一旦暴露到非回环地址会污染观测数据）；严禁对 1090 MHz 或 ACARS 频率发射任何信号。

## 适用版本与参数依据

- dump1090 `v9.0`：`--gain <db>`（`dump1090.c` L343）、`--no-fix`（L348，关闭 CRC 纠错以保持原始帧身份归属）、`--raw`（L330）、`--quiet`（L336）、`--net`（L387）、`--net-only`（L389）、`--net-bind-address`（L390，帮助文本明确建议私有用 `127.0.0.1`）、`--net-ro-port` 默认 30002（L392）、`--net-sbs-port` 默认 30003（L393）、`--write-json <dir>`（L412）、`--write-json-every <t>`（L414）。本仓库上游归档见 [dump1090.c](../上游原文/dump1090/dump1090.c)。
- acarsdec `acarsdec-3.7`：`-r rtldevice f1 [f2]...` 单位 MHz（`acarsdec.c` L167、L252–255）、`-m` 采样率倍率 160=2 MS/s 或 192=2.4 MS/s（L165、L262–264）、`-g` 增益 dB（L259–261 乘 10 存十分之一 dB）、`-p` PPM（L256–258）、`-o` 输出级别 0–5，其中 `4` 为消息 JSON（L129、L225–227）、`-f` 声音文件输入模式对应 `runSoundfileSample()`（L421）。本仓库上游归档见 [acarsdec.c](../上游原文/acarsdec/acarsdec.c)。注意：不同发行版打包的 dump1090/acarsdec 分支选项可能略有差异，运行前先执行只读的 `--help` 或 `-h` 核对。
- 频点示例：1090 MHz 为 ADS-B Extended Squitter 标准广播频点；ACARS 示例 `131.525`、`131.725`、`131.825` MHz 来自上游帮助文本（L167），具体可用信道以当地无线电管理规定为准。

## 命令单元（先只做环境枚举与离线/本地回环接收）

1. 只读设备枚举与审计前环境快照（不启动接收、不写设备寄存器以外的持久状态）：

`lsusb 2>/dev/null`  
条件：SDR 已用 USB 数据线接入本机，需要确认内核是否识别到 RTL2832U（VID:PID 常为 `0bda:2832`/`0bda:2838`）时使用。  
作用：打印 USB 总线设备列表，帮助确认接收机在线与总线位置，不发送射频或业务数据。

`rtl_sdr -d <SDR_SERIAL> -t 2>&1 | head -n 20`  
条件：系统已安装 rtl-sdr 工具且 `<SDR_SERIAL>` 替换为本机接收机序列号（不知道序列号时先只用 `lsusb` 或设备列表，不要盲目 `-t` 调谐；本命令以 `-t` 仅作示例，若本机 `rtl_sdr` 帮助不支持 `-t` 则跳过此条改用下一条）。  
作用：部分 rtl-sdr 分支用 `-t` 测试调谐器，可能失败退出——失败不影响后续命令，若失败请以 `rtl_sdr 2>&1 | head -n 40` 查看本机支持选项为准。

`rtl_sdr 2>&1 | head -n 40`  
条件：首次在本机运行命令卡前必做的只读帮助核对。  
作用：打印本机 `rtl_sdr` 支持的完整参数表（`-f`、`-s`、`-g`、`-n`、`-d`、`-p` 等），确认录制参数与版本一致。

2. 有限时长频谱占用测量（配合 B-RF-08 噪声底与合规台账口径，不解调内容）：

`mkdir -p <OUT_DIR> && rtl_power -f 1089000000:1091000000:10000 -g <GAIN_DB> -i 1 -e <DURATION_S> <OUT_DIR>/adsb_power.csv`  
条件：已获 1090 MHz 接收与功率监测授权；`<GAIN_DB>` 取固定增益（如手动固定值而非 AGC）以避免 AGC 漂移干扰信号强度基线。  
作用：在 1089–1091 MHz 区间做功率扫描并限时 `<DURATION_S>` 秒写 CSV；只输出能量统计，不解析航空报文，符合 [频谱监测.md](../../../../射频检测卡/频谱监测.md) 的台账格式。

`rtl_power -f 131400000:131900000:1000 -g <GAIN_DB> -i 1 -e <DURATION_S> <OUT_DIR>/acars_band_power.csv`  
条件：需要评估 ACARS 候选信道（如 131.525/131.725/131.825 MHz）带内噪声底与邻道占用、且已获得相应 VHF 频段监测授权时使用。  
作用：对 131.4–131.9 MHz 做 1 kHz 步进功率测量，输出 6 列元数据加功率列的 CSV，供确定接收中心频点与增益。

3. 受限样本量 IQ 录制与离线解码（无硬件或不便长时间占用天线时的首选离线方案）：

`rtl_sdr -f 1090000000 -s <SAMPLE_RATE> -g <GAIN_DB> -n <SAMPLES> <IQ_FILE>`  
条件：已获 1090 MHz 短时录制授权；`<SAMPLE_RATE>` 建议与后续 dump1090 输入采样率一致（例如 2.4 MS/s 或设备稳定支持的采样率），`<SAMPLES>` 限定样本总数以控制文件体积。  
作用：以固定频点与固定增益录制 uint8 I/Q 样本到本地 `<IQ_FILE>`；文件字节数约为样本数 2 倍（1 字节 I + 1 字节 Q），若明显偏小说明被提前中断。

`rtl_sdr -f <FREQ_HZ> -s <SAMPLE_RATE> -g <GAIN_DB> -n <SAMPLES> <IQ_FILE>`  
条件：需要在授权范围内按 ACARS 候选频点录制短时 VHF IQ 样本时使用；`<FREQ_HZ>` 直接填写整数 Hz（例如 131.525 MHz 填写为 `131525000`）。  
作用：以 Hz 为单位调谐到指定 VHF 接收中心频点录制固定样本数 IQ，避免 MHz 与 Hz 单位混用导致扫错频段。

`dump1090 --ifile <IQ_FILE> --no-fix --quiet --write-json <OUT_DIR>/d1090_nofix --write-json-every 1`  
条件：已有 1090 MHz IQ 样本文件且安装了 dump1090；需要不带网络端口监听的后台静默离线解码（注意 dump1090 不加 `--net` 时默认是否写网络取决于编译默认值，首次运行可用 `ss -lntup` 复核无监听端口）。  
作用：从本地文件读取样本，关闭 CRC 错误纠正避免纠错改变 ICAO 归属，并每秒写出 `aircraft.json`/`receiver.json`/`stats.json` 供位置跳变与信号基线离线分析。

`dump1090 --ifile <IQ_FILE> --fix --raw --quiet --write-json <OUT_DIR>/d1090_fix`  
条件：需要将纠错开启的结果与 `--no-fix` 结果做差分比对，评估弱信号纠错是否引入地址误归属时使用。  
作用：开启 CRC 单/双比特纠错并输出 `--raw` 原始十六进制行；差分结果中只在一侧出现的 ICAO24 需要标记为「纠错敏感样本」而非确认目标。

`dump1090 --net-only --net-bind-address 127.0.0.1 --net-ro-port 30002 --write-json <OUT_DIR>/d1090_net`  
条件：仅在隔离台架需要接收本机回环上的 Beast/AVR 测试流时使用；禁止把 `127.0.0.1` 改为 `0.0.0.0` 或局域网地址。  
作用：只监听回环地址的 30002 端口等默认端口，避免局域网任意主机向接收进程投喂伪造 Mode S 帧。

4. ACARS 实时只读解码（限时自动退出由外部 `timeout` 控制）与离线格式核对：

`timeout <DURATION_S> acarsdec -r <RTL_INDEX> 131.525 -m 160 -g <GAIN_DB> -o 4 > <OUT_DIR>/acars_131525.jsonl`  
条件：已获得 ACARS 信道只读接收授权；`<RTL_INDEX>` 为 0 开始的设备序号，`<GAIN_DB>` 先用适中固定增益（如 30–40 dB 区间测试后再固定），命令中的 `<DURATION_S>` 为整数秒。  
作用：按上游示例频率 131.525 MHz、采样倍率 160（2 MS/s）启动纯接收解码，`-o 4` 输出消息 JSON 到本地文件；`timeout` 到期自动终止进程防止遗忘常开。

`timeout <DURATION_S> acarsdec -r <RTL_INDEX> 131.525 131.725 131.825 -m 192 -g <GAIN_DB> -o 1 > <OUT_DIR>/acars_multi.txt`  
条件：三个频点已确认落在同一 2.4 MS/s 瞬时带宽内（131.525–131.825 MHz 跨度 0.3 MHz，满足多信道同采条件），且需要多信道并行观察时使用。  
作用：按上游 `acarsdec.c` L167 示例同时接收三个 VHF 频率并以每行一消息格式输出，便于核对奇偶错数与信道字段。

5. 原始输出哈希固定与离线字段摘要（全部本地回环/文件操作）：

`sha256sum <IQ_FILE> <OUT_DIR>/acars_131525.jsonl > <OUT_DIR>/SHA256SUMS.reception.txt`  
条件：短时接收结束、进入离线基线分析前执行，确保证据文件未被后续覆盖或修改。  
作用：生成 I/Q 原件与解码日志的 SHA-256 清单，便于跨会话复现和审计链核对（对应取证方法见 [跨载具日志与时间线.md](../../../检测取证/跨载具日志与时间线.md)）。

`python3 -c "import json,collections; p='<OUT_DIR>/d1090_nofix/aircraft.json'; d=json.load(open(p)); print('now',d.get('now'),'count',len(d.get('aircraft',[]))); print(collections.Counter(a.get('type') for a in d.get('aircraft',[])))"`  
条件：dump1090 已写出 `aircraft.json`；若文件名/结构随分支不同，先 `python3 -m json.tool` 查看文件内容。  
作用：读取 `now` 与 `aircraft` 数量，按 `type` 字段（`adsb_icao`、`adsb_other`、`tisb_icao` 等）统计来源类别，避免把 TIS-B/ADS-R 重播或 `adsb_other` 与机载 `adsb_icao` 混作同一信任等级。

## 预期输出与失败分支

- `lsusb`：预期含 `ID 0bda:2838 Realtek Semiconductor Corp. RTL2838UHIDIR` 或类似 `0bda:2832` 行；无该输出说明 USB 未识别或线材为仅供电线，后续 `rtl_sdr`/`acarsdec` 会报找不到设备（`rc!=0`）。
- `rtl_power`：生成非空 CSV 且无 `rtlsdr_read` 报错；若出现大量 `samples dropped` 或频率整体底噪异常升高，降低 `<GAIN_DB>` 重测并检查 USB 供电/延长线质量。
- `rtl_sdr` 录制：正常退出码 0 或 `timeout` 的 124（被限时终止属预期），IQ 文件大小约等于 `<SAMPLES> * 2` 字节；若为 0 字节通常是输出路径无写权限或调谐器被占用（另一进程持有设备）。
- `dump1090`：`aircraft.json` 中 `now` 为递增 Unix 时间，`aircraft` 中每项 `rssi` 为负数（dBFS，`README-json.md` L90）；若 `aircraft` 恒为空数组但 `messages` 持续增长，检查天线频段（1090 MHz 天线而非 433 MHz 天线）、增益是否过载或频段是否选错。开启 `--fix` 后消息数多于 `--no-fix` 属正常纠错现象。
- `acarsdec -o 4`：预期每行一条 JSON 对象，常见键含 `freq`、`label`、`txt`/`msg` 类字段及错误计数（具体字段名以本机 `-o 4` 首行 JSON 键名为准；`acars.c` L156 内部 `blk->err` 记录奇偶错误数）。若 stderr 频繁出现 `parity error(s)` 或 `crc error`（`acars.c` L153–167），说明信噪比不足或频偏 PPM 偏大，可加 `-p <PPM>` 微调频偏。
- 退出码参考：`timeout` 正常到时退出码 124；命令未安装或参数拼写错误为 127/1；`acarsdec` 设备打不开会立即非零退出并输出设备初始化错误。

## 检测观测链接

解码后的 JSONL、`aircraft.json` 与频谱 CSV 字段（`lat`/`lon`、`seen_pos`、`seen`、`messages`、`rssi`、`rc`、`type`；ACARS 的 `freq`/错误计数/时间戳）送入 [检测映射.md](../检测映射.md) 的位置跳变、重复 ICAO24 冲突、信号强度基线与 ACARS 错误率异常规则。频谱层未备案信号先按 [频谱监测.md](../../../../射频检测卡/频谱监测.md) 的噪声底与合规频段白名单核对。

## BLUE 统一字段索引（检索入口）

适用系统与版本：Linux x86-64/aarch64，dump1090 v9.0 / acarsdec acarsdec-3.7 / RTL-SDR ｜ 权限与前提：射频接收书面授权、纯接收 SDR、udev 设备权限、仅绑定 `127.0.0.1` ｜ 完整命令：见上文「命令单元」与「适用版本与参数依据」 ｜ 预期输出或字段样例：见上文「预期输出与失败分支」（`aircraft.json` 的 `now`/`aircraft`/`rssi`/`type`，ACARS `-o 4` JSON 行）｜ 失败或空结果判据：见上文「预期输出与失败分支」（USB 无 `0bda:2832/2838`、IQ 0 字节、`aircraft` 恒空、退出码非 0 或 124）｜ 对应事件与日志字段：`lat`/`lon`/`seen_pos`/`seen`/`messages`/`rssi`/`rc`/`type`、`freq`、奇偶/CRC 错误计数 ｜ 来源与许可：见下文「来源与许可」（GPL-2.0+ / LGPL-2.0 上游独立归档，补写 MIT）｜ 证据状态：`文档核对`

本卡仅做被动接收、本地回环与离线解码，不发射射频、不向外部网络暴露原始帧输入端口；观测字段与规则判据的对应关系见 [检测映射.md](../检测映射.md)。

## 来源与许可

- 命令参数来源：dump1090 `v9.0`（commit `a80ba8f82a74c90a29619ddbc10909c561198541`）`dump1090.c` L330–416、L343–349、L387–396，`mode_s.c` L282–338、L520–584，`README-json.md` L35–90，许可以及独立归档说明见 [上游原文/dump1090/COPYING](../上游原文/dump1090/COPYING) 与 [上游原文/README.md](../上游原文/README.md)；GPL-2.0-or-later 上游独立归档，不并入自写 MIT 内容。
- ACARS 参数来源：acarsdec `acarsdec-3.7`（commit `9edcce08838634c9452c6c9e2453136ee20a6ea8`）`acarsdec.c` L129、L165、L167、L225–261、L421，`acars.c` L92、L153–167，许可为 LGPL-2.0（见 [上游原文/acarsdec/README.md](../上游原文/acarsdec/README.md) 与源码头部声明），独立归档。
- 通用射频工具与合规方法：rtl-sdr `rtl_sdr`/`rtl_power` 通用参数（参照 [SDR接收.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/SDR接收.md) 与 [频谱监测.md](../../../../射频检测卡/频谱监测.md)，RTL-SDR 为 GPL-2.0+）。
- 取得时间：**2026-12-24**。本卡补写部分许可 MIT（项目自写）。适用条件：仅获授权的只读接收站点、纯接收 SDR、本地回环或离线文件处理；未在本机连接 SDR 硬件实测，证据状态为 `文档核对`。