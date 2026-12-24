# AIS 与 NMEA 只读解码命令卡

服务/对象：海事 AIS（161.975/162.025 MHz）只读接收、NMEA 0183 语句流与 NMEA 2000（PGN）只读解码 ｜ 端口：串口 `<SERIAL_DEV>`（如 `/dev/ttyUSB0`）、Linux socketCAN `<CAN_IF>`（如 `can0`，仅内核 `listen-only`）；本地文件输入输出，不开外发网络服务 ｜ 动作：枚举 SDR 设备、录制短时受限 IQ、离线解码 AIS AIVDM/AIVDO 与 JSON、用 pynmea2 校验 NMEA 0183 XOR 校验和、用 canboat `analyzer` 离线解析 CAN 日志中的 PGN 与 Fast Packet ｜ 工具：`AIS-catcher`（`v0.71` 源码核对）、`rtl_sdr`、`canboat` `analyzer`（`v9.2.0` 源码核对）、Python 3.10+ 与 `pynmea2`（`1.18.0`） ｜ 适用系统与版本：Linux x86-64/aarch64；AIS-catcher v0.71（支持 `-r`/`-ga` 文件输入与 socketCAN `-i` 只读输入）；canboat v9.2.0；pynmea2 1.18.0 ｜ 前提：获得海上 VHF 接收授权；SDR 为纯接收；CAN 接口先配置为 `listen-only`（`ip link set can0 type can listen-only on`，需管理员权限执行一次且只改本地接口模式，不改变总线通信）；**严禁 `-I`（向 socketCAN 推送 NMEA2000）、严禁 `-X`（外发社区源）与 `-P`/`-u`/`-H` 外部转发**；所有 `<...>` 占位符已替换 ｜ 占位符：`<OUT_DIR>`、`<IQ_FILE>`、`<SAMPLE_RATE>`、`<GAIN_DB>`、`<DURATION_S>`、`<SAMPLES>`、`<SERIAL_DEV>`、`<CAN_IF>`、`<LOG_FILE>`、`<CAN_LOG>`、`<OWN_MMSI>` ｜ 证据状态：文档核对

## 参数依据与边界说明

- `AIS-catcher` `Usage.cpp`（归档 [Usage.cpp](../上游原文/AIS-catcher/Source/Application/Usage.cpp)）：`-l` 列出可用设备并退出（L90），`-L` 列出支持的 SDR 型号并退出（L91）；`-r` 从 IQ 文件或标准输入 `.` 读取，简写展开为 `-r -ga FORMAT <fmt> FILE <name>`（L92），RAW 格式参数语法为 `-ga RAW file: FILE [filename] FORMAT [CF32/CS16/CU8/CS8]`（L101）；`-s` 设置采样率 Hz（L74），`-a` 调谐器带宽 Hz（L49），`-p` 频偏 PPM（L71），`-T` 限时自动终止秒数（L76）；`-o` 输出模式 `1=NMEA only, 2=NMEA+, 3=NMEA+ in JSON, 4=JSON Sparse, 5=JSON Full`（L69）；`-M T D` 类元数据附加项（`T` NMEA 时间戳、`D` 解码信号功率与 ppm，L66）；`-f` 把 NMEA 行写入文件（L56）；`-q` 屏幕静默（L73）；`-O MMSI` 设置接收机自身 MMSI（L70，影响输出中 `O`/`M` 标记，见 `Message.cpp` L639）；`-i` 从 socketCAN 读 NMEA2000（L63）。
- `rtl_sdr` 参数 `-f`（Hz）、`-s`（采样率）、`-g`（增益 dB）、`-n`（采样点数）、输出文件名，同 [SDR接收.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/SDR接收.md) 与 [频谱监测.md](../../../../射频检测卡/频谱监测.md)。频点参数示例：AIS 1 = `161975000` Hz（161.975 MHz），AIS 2 = `162025000` Hz（162.025 MHz），两信道中心 162.0 MHz（`162000000` Hz）可同时落入 2.4 MS/s 实时带宽内。
- canboat `analyzer` 读取 CAN 日志并解码 PGN；`analyzer.c` L678–688 定义 CSV 输出表头含 `Sequence #`、`PGN`、`Name`、`Remote Address`、`Size` 等列（离线字段核对以实际输出首行表头为准）；fast packet 重组错误与 ISO-TP 序号越界错误在 stderr 打 `logError`（`analyzer.c` L1002、L1032、L1221）。不同发行版 `analyzer` 二进制名或调用包装脚本可能为 `analyzer` 或需从源码构建，运行前先执行 `analyzer --help 2>&1 | head -n 30` 或查看所在目录确认输入文件格式（actisense/ candump 等格式以 `--help` 为准）。

## 命令单元（先离线文件与只读枚举）

1. 只读枚举与本地接口核查：

`lsusb 2>/dev/null`  
条件：SDR 已接入本机 USB 口时使用，确认 RTL2832U 等接收芯片已被识别。  
作用：打印 USB 设备列表，不启动射频接收。

`AIS-catcher -L`  
条件：已安装 AIS-catcher 二进制，希望确认本机编译时启用了哪些 SDR 后端（RTLSDR/SOAPYSDR 等，见 `Usage.cpp` L122–150）时使用。  
作用：打印支持的 SDR 类型列表并终止（`L` 在帮助文本中对应 list supported SDR hardware and terminate）。

`AIS-catcher -l`  
条件：需要确认系统当前检测到的具体 SDR 设备索引与序列号时使用。  
作用：列出当前可用设备并退出（`Usage.cpp` L90），不长时间占用接收机。

`ip -details link show <CAN_IF>`  
条件：准备通过 socketCAN 读取船内 NMEA2000 流量前，只读核查 CAN 接口状态与是否开启 `LISTEN-ONLY` 标志时使用。  
作用：显示 CAN 接口的波特率、状态与监听模式标志，防止误在普通模式下让本机 CAN 控制器发送 ACK 影响总线。

2. 受限时长与样本数的 IQ 录制（中心设在 162.0 MHz 覆盖 161.975/162.025 MHz 两信道）：

`rtl_sdr -f 162000000 -s <SAMPLE_RATE> -g <GAIN_DB> -n <SAMPLES> <IQ_FILE>`  
条件：已获海上 VHF 接收授权；`<SAMPLE_RATE>` 取设备稳定的采样率（例如 2400000 或设备支持的邻近值），后续解码 `-s` 必须与录制时完全一致。  
作用：以 162.0 MHz 为中心录制 `CU8`（无符号 8 位 I/Q 交错）格式原始样本到本地文件，供双 AIS 信道离线解码。

3. 用 AIS-catcher 离线回放 IQ 文件输出 NMEA 与 JSON（默认不开网络转发）：

`AIS-catcher -r -ga FORMAT CU8 FILE <IQ_FILE> -s <SAMPLE_RATE> -c AB -o 1`  
条件：已有 `<IQ_FILE>` 且 `-s` 与录制采样率一致；`-c AB` 选择 A/B 两个 AIS 信道（`Usage.cpp` L51）。  
作用：离线解调 AIS 信道并只在标准输出打印 NMEA 0183 `!AIVDM` 语句（`-o 1` 为 NMEA only），不启动网络服务、不外发数据。

`AIS-catcher -r -ga FORMAT CU8 FILE <IQ_FILE> -s <SAMPLE_RATE> -c AB -M T -o 3 -q -f <OUT_DIR>/ais_nmea.txt > <OUT_DIR>/ais_json.jsonl`  
条件：需要同时留存纯 NMEA 文件与 JSON 结构化输出，且已在命令行避开一切 `-P`/`-u`/`-H`/`-X`/`-N` 外发与 Web 参数时使用；`-M T` 附加 NMEA 时间戳元数据（`Usage.cpp` L66）。  
作用：`-q` 抑制屏幕 NMEA（`-o 0` 逻辑），`-f` 把 NMEA 写入 `<OUT_DIR>/ais_nmea.txt`，标准输出重定向收集 `-o 3` 的 JSON 格式结果到 `ais_json.jsonl`；若本机版本 `-q` 与 `-o 3` 组合改变了文件输出，请分开跑两次命令确保不丢数据。

`timeout <DURATION_S> AIS-catcher -d:0 -c AB -T <DURATION_S> -o 1 -f <OUT_DIR>/live_ais_nmea.txt`  
条件：已获实时 AIS 只读接收授权、需要在实时 SDR（设备索引 0，见 `-d:x` L87）上做限时 `<DURATION_S>` 秒观测时使用；频点与设备频率设置若未在配置文件中指定，请改用上面的 `rtl_sdr` 录制加离线回放方式以明确频点。  
作用：双层限时（`timeout` 与程序内 `-T` 自动终止）运行只读接收并把 NMEA 行写盘，避免解码器异常长期驻留。

4. 使用纯 Python XOR 与 pynmea2 做 NMEA 0183 校验的离线单行检查：

`python3 -c "import sys,operator,functools; ls=[(i,l.strip()) for i,l in enumerate(open(sys.argv[1]),1) if l.strip().startswith('!')]; r=[(i,s.split('*')[0],s.split('*',1)[1]) for i,s in ls if '*' in s]; bad=[i for i,b,c in r if not (len(c)>=2 and all(ch in '0123456789abcdefABCDEF' for ch in c[:2]) and functools.reduce(operator.xor,map(ord,b[1:]),0)==int(c[:2],16))] + [i for i,s in ls if '*' not in s]; print('xor_bad_count',len(bad),'total_bang_lines',len(ls),'sample_lines',bad[:20])" <OUT_DIR>/ais_nmea.txt`  
条件：`<OUT_DIR>/ais_nmea.txt` 为 AIS-catcher 解码输出的文本文件，命令按行尾参数读取文件，无需任何第三方库。  
作用：用标准库逐字节 XOR 复核 `!` 语句星号前全部字符（与 `nmea.py` L86–87 及 `AIS-catcher` `NMEA.cpp` L459 算法一致），输出失败总数与前 20 个失败行号；`!AIVDM` 无校验和或两位校验和非法也计入失败。

`python3 -c 'import pynmea2; print(pynmea2.parse("$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47", check=True))'`  
条件：本地已安装 pynmea2 1.18.0（或将克隆的 pynmea2 包目录加入 PYTHONPATH）；此条先用公开的 GGA 校验样例自检环境是否就绪，确认无误后再把最后一个字符串参数换成从日志读出的 `$` 语句变量。  
作用：调用 `pynmea2.parse(..., check=True)` 验证指定语句的 XOR 校验和并输出解析后的 `GPGGA` 对象字符串；若换成自定义语句后抛 `ChecksumError` 即说明星号后校验值与内容不符。注意 pynmea2 正则主要面向 `$` 头语句（`nmea.py` L46 仅把 `\$` 设为可选，未显式匹配 `!` 头），因此 `!AIVDM` 的严格校验优先用上一条纯 XOR 命令。

5. NMEA 2000 只读解码（canboat analyzer 离线日志解析与 socketCAN 只读监听）：

`analyzer --help 2>&1 | head -n 40`  
条件：首次使用本机 canboat `analyzer` 时必做，以确认二进制参数与支持的 CAN 日志文件格式（candump/Actisense 等）。  
作用：打印本机 analyzer 用法与输出格式开关，避免把不适配格式的日志直接喂入导致静默解析为空。

`analyzer <CAN_LOG> > <OUT_DIR>/nmea2000_pgn.txt 2> <OUT_DIR>/nmea2000_errors.log`  
条件：`<CAN_LOG>` 为本机 `analyzer --help` 支持的只读 CAN 抓包文本文件格式；若 analyzer 需要格式参数，先按 `--help` 输出补上。  
作用：把 CAN 帧解析成 PGN 文本行写标准输出，把 fast packet incomplete、ISO-TP 序号越界等错误日志（`analyzer.c` L1002、L1221）单独收集到 stderr 文件。

`timeout <DURATION_S> AIS-catcher -i <CAN_IF> -o 3 -q > <OUT_DIR>/nmea2000_ais.jsonl`  
条件：`<CAN_IF>` 已通过 `ip -details link show` 确认处于 `LISTEN-ONLY` 或物理隔离的单向镜像环境，且只加 `-i` 读取参数、**绝不加 `-I`** 时使用。  
作用：从 Linux socketCAN 只读接收 NMEA2000 消息并由 AIS-catcher 内部按 PGN 解析为 JSON（`-o 3`），限时退出后落盘供 PGN 127250/129026/129029 异常核对。

6. 哈希固定（取证保全）：

`sha256sum <IQ_FILE> <OUT_DIR>/ais_nmea.txt <OUT_DIR>/nmea2000_errors.log > <OUT_DIR>/SHA256SUMS.ais.txt`  
条件：解码与审计批次结束、准备做基线与告警核对之前执行；若某中间文件未生成，先去掉该行对应文件名再执行以免报错中断。  
作用：为原始 IQ、NMEA 文本与 CAN 解析错误日志生成 SHA-256 清单，防止后续分析脚本改写原件。

## 预期输出与失败分支

- `AIS-catcher -L` / `-l`：打印 SDR 类型或设备列表后退出（0）；未接 SDR 时 `-l` 列表为空仍正常退出。若提示找不到 `librtlsdr` 等动态库，检查依赖包安装。
- IQ 离线解码：`stdout` JSON 行中包含 `mmsi`（`Message.cpp` L188–189）与类型字段；若完全没有输出但 IQ 文件非空，检查：`-s` 采样率是否与录制一致、`FORMAT` 是否与录制格式（RTL-SDR 默认 `CU8`）一致、天线/频点是否覆盖 162.0 MHz、AIS 信道选择 `-c` 是否正确。
- `!AIVDM` XOR 检查：全部通过时输出形如 `xor_bad_count 0 total_bang_lines <N> sample_lines []`；`xor_bad_count > 0` 时按 `sample_lines` 行号回查原文件——串口波特率不匹配或电磁干扰会在行内产生字符替换/丢字符，导致 XOR 失配；若 `!` 或 `*` 整段丢失（无 `*` 字段）也会被判入 `bad`。
- `pynmea2` 使用注意：普通 `$GPGGA`/`$GPRMC` 句可用 `pynmea2.parse(line, check=True)`，若遇到 `ChecksumError` 会打印类似 `checksum does not match: XX != YY`（`nmea.py` L115–116）；若遇到小写 `*ab` 校验和，正则不匹配可能抛 `ParseError` 或返回空，先统一把星号后的两位转大写再判断并记录原始大小写异常事件。对 `!AIVDM` 优先用上面的纯 XOR 校验。
- canboat `analyzer`：输出文件出现 PGN `127250`、`129026`、`129029` 行；stderr 若大量出现 `Received incomplete fast packet PGN 129029 from source <N>`（`analyzer.c` L1002），说明 CAN 丢帧、过滤规则漏了后续帧或总线负载过高，而不是定位数据本身跳变。
- 失败退出码：`timeout` 到点退出码 124 为预期；命令不存在返回 127；CAN 接口未 `up` 时 socketCAN 打开失败返回非零并提示网络设备不可达。

## 检测观测链接

校验失败行号、`Message.cpp` 的质量标记（`MESSAGE_QUALITY_CHECKSUM`、`MESSAGE_QUALITY_UNDERSIZED`、`MESSAGE_QUALITY_OVERSIZED`）、`mmsi` 冲突、位置跳变与 NMEA2000 PGN 源地址/序号异常统一送入 [检测映射.md](../检测映射.md)。跨设备时间对齐见 [跨载具日志与时间线.md](../../../检测取证/跨载具日志与时间线.md)。

## BLUE 统一字段索引（检索入口）

适用系统与版本：Linux x86-64/aarch64，AIS-catcher v0.71 / canboat v9.2.0 / pynmea2 1.18.0 ｜ 权限与前提：海上 VHF 接收授权、纯接收 SDR、socketCAN 内核 `listen-only`、串口读权限，严禁 `-I` 注入与外部转发 ｜ 完整命令：见上文「命令单元」与「参数依据与边界说明」 ｜ 预期输出或字段样例：见上文「预期输出与失败分支」（`mmsi` JSON 字段、`xor_bad_count 0`、PGN `127250`/`129026`/`129029` CSV 行）｜ 失败或空结果判据：见上文「预期输出与失败分支」（IQ 非空但无输出、`xor_bad_count > 0`、`ChecksumError`、Fast Packet incomplete、退出码非 0 或 124）｜ 对应事件与日志字段：`mmsi`、`MESSAGE_QUALITY_CHECKSUM`/`UNDERSIZED`/`OVERSIZED`、NMEA 校验和失配行、PGN 源地址与重组错误 ｜ 来源与许可：见下文「来源与许可」（GPL-3.0 / Apache-2.0 / MIT 上游独立归档，补写 MIT）｜ 证据状态：`文档核对`

本卡只做只读接收、离线文件解码与本地校验，不向 AIS 频段或船舶总线注入任何语句或帧；字段到规则的映射见 [检测映射.md](../检测映射.md)。

## 来源与许可

- AIS-catcher `v0.71`（commit `a3cb3bf8f30b462dff58c9b874dd9d932b45406a`）：参数依据 `Source/Application/Usage.cpp` L49–101，消息质量位与 `mmsi` 字段依据 `Source/Marine/Message.cpp` L187–190、L442–462，NMEA XOR 与 `O/M` 标记依据 `Source/Marine/NMEA.cpp` L324–328、L374、L459–489、L517 与 `Message.cpp` L621–652；GPL-3.0，上游保留 LICENSE 并独立归档（[LICENSE](../上游原文/AIS-catcher/LICENSE)），不并入自写 MIT 内容。
- canboat `v9.2.0`（commit `5add9cefe5711d3d3ab600ea4b37caa95a17f2f6`）：PGN 表项依据 `analyzer/pgn-generated-data.h` L4030–5094，重组与错误输出依据 `analyzer/analyzer.c` L954–1058、L95–99、L1217–1245，Apache-2.0 短声明见 [LICENSE](../上游原文/canboat/LICENSE)，独立归档。
- pynmea2 `1.18.0`（`Knio/pynmea2`，commit `c546442d1ba38e488f47ef8a190eb5e890260aa2`）：`pynmea2/nmea.py` L46–118，MIT 见 [LICENSE](../上游原文/pynmea2/LICENSE)。
- 取得时间：**2026-12-24**。本卡补写部分许可 MIT（项目自写）。适用条件：仅获授权的只读接收与离线日志/总线镜像分析，未在实船或 SDR 硬件实测，证据状态 `文档核对`。