# WPA/WPA2 离线测试（R-RF-04，含 R-KALI-074、R-KALI-089 补写）

- 服务：WPA/WPA2/WPA3 无线链路帧采集与离线口令强度核对 ｜ 端口：无固定 IP 端口（监听无线接口；离线破解不产生网络流量） ｜ 动作：采集 pcapng、转换 hashcat 22000 哈希、aircrack-ng 主入口与 pcapng 转换、核对历史格式边界、使用独立 potfile 离线字典/规则测试与结果核对 ｜ 工具：`hcxdumptool` 7.1.2、`hcxpcapngtool` 7.1.2、`aircrack-ng` 1.7、`hashcat` 7.1.2、`tshark`、`cap2hccapx.bin`（历史对照） ｜ 适用系统与版本：Linux + 支持 monitor 模式的无线接口；hcxdumptool/hcxtools 7.1.2 在 WSL Kali 帮助已核对，hashcat 7.1.2 已核对模式；aircrack-ng 1.7（Kali 1:1.7+git20230807.4bf83f1a-5，帮助/manpage/源码文档核对）；hashcat-utils 1.10（Kali 包 `/usr/lib/hashcat-utils/cap2hccapx.bin`，文档核对）；本机无无线 PHY ｜ 前提：仅限书面授权的自有 AP 与自有客户端；无线抓包会改变接口 MAC/模式/信道并发送管理帧；离线破解是计算消耗，不接触生产网络；WPA3 SAE、802.1X/EAP 和 PMF 场景需单独评估；aircrack-ng 1.7 直接输入仅 `.cap/.pcap`、`.ivs`、`.hccapx`，`.pcapng` 需先转 `.pcap`，`.hc22000` 交 hashcat；potfile、`-l <KEY_FILE>` 与哈希文件按敏感材料管理 ｜ 占位符：`<MON_IFACE>`、`<CAPTURE_FILE>`、`<PCAP_FILE>`、`<BSSID>`、`<SSID>`、`<KEY_FILE>`、`<HASH_FILE>`、`<WORDLIST>`、`<CHANNEL_SPEC>`、`<TIMEOUT_MIN>`、`<ESSID_FILE>`、`<HCCAPX_FILE>`、`<POT>` ｜ 证据状态：文档核对（含 R-KALI-074、R-KALI-089 补写）

## 采集与接口核对

`hcxdumptool -L`
条件：开始采集前，需要列出可用物理无线接口并确认名字时使用。
作用：输出物理接口列表后退出；不发射帧，不会改变接口配置。
`hcxdumptool -I <MON_IFACE>`
条件：需要查看指定接口的驱动、支持模式与能力时使用。
作用：打印接口详细信息后退出；用于核对网卡是否适合 hcxdumptool。
`hcxdumptool -i <MON_IFACE> -w <CAPTURE_FILE> -c <CHANNEL_SPEC> -t 5 --tot=<TIMEOUT_MIN>`
条件：在授权窗口内采集目标 AP 的关联/EAPOL 帧，且确认可以改变接口 MAC、信道和监听模式时使用。
作用：按带频段的信道规范（如 `1a`/`6a`/`36b`）采集并写入 pcapng；`--tot` 设置总运行分钟数，避免无限运行；已有输出文件不会被覆盖，先确认路径不存在或改名。

## 转换与离线验证

`hcxpcapngtool -o <HASH_FILE> -E <ESSID_FILE> <CAPTURE_FILE>`
条件：已有采集的 `.pcapng`/`.pcap`，需要提取 ESSID 词表并转换为 hashcat 22000 格式时使用。
作用：写出 WPA-PBKDF2-PMKID+EAPOL 哈希文件与 ESSID 候选列表；该工具只读取抓包，不访问无线网络。
`hcxpcapngtool --all -o <HASH_FILE> <CAPTURE_FILE>`
条件：默认只保留最佳哈希，需要保留全部可用 EAPOL/PMKID 候选做排查时使用。
作用：转换所有可能哈希；可能增加不可破解或重复项，后续可用 hcxhashtool 过滤，普通测试优先不用 `--all`。
`wc -l <HASH_FILE>`
条件：转换完成后，需要确认哈希文件是否有内容以及行数时使用。
作用：输出行数；0 行表示没有可用握手/PMKID，应回到抓包链路核对，而不是继续跑字典。
`hashcat -m 22000 -a 0 <HASH_FILE> <WORDLIST>`
条件：已确认哈希文件非空、已获得授权字典并准备离线强度核对时使用。
作用：以字典模式测试 WPA/WPA2 口令；不发送任何无线帧，CPU/GPU 资源消耗高，需记录哈希文件名与测试时间。
`hashcat -m 22000 <HASH_FILE> --show`
条件：需要读取默认 potfile 中已恢复的口令时使用；`--show` 只需哈希文件，不要再附加字典参数。
作用：显示已恢复结果；结果包含真实口令，按敏感数据保存，不得写入仓库或公开报告。
`tshark -r <CAPTURE_FILE> -Y "eapol" -c 10`
条件：哈希转换结果为 0 或需要确认抓包是否包含 EAPOL 四次握手时使用。
作用：离线列出 EAPOL 帧；若没有 EAPOL，检查目标是否只产生 PMKID、是否使用 WPA3 SAE 或 PMF、是否抓到了正确 BSSID/信道。

## 模式边界与历史转换（R-KALI-074 补写）

以下命令与模式号按 hashcat 官方 WPA 文档、模式表、hashcat-utils 文档与 Kali 包路径核对，未在本机重新执行（文档核对）；只处理授权自有网络的抓包，`.hccapx`、哈希文件与 potfile 按敏感材料保存。

`/usr/lib/hashcat-utils/cap2hccapx.bin <CAPTURE_FILE> <HCCAPX_FILE>`
条件：仅用于核对历史 `.cap -> .hccapx` 流程或兼容旧资料时使用；hashcat-utils 包（Kali 1.10）把该二进制放在 `/usr/lib/hashcat-utils/cap2hccapx.bin`，默认不在 `PATH`；新测试直接用 `hcxpcapngtool -o <HASH_FILE>` 生成 22000 文本哈希。
作用：把旧 `.cap/.pcap` 转换为二进制 HCPX 的 `.hccapx`，供已弃用的 2500/2501/16800/16801 模式使用；当前 hashcat 拒绝这些旧模式并提示改用 22000；`.hccapx` 不能直接转换为 22000 输入，旧抓包应回到原始 `.cap/.pcapng` 用 `hcxpcapngtool` 转换，不要用 `--deprecated-check-disable` 作为新流程。
`hashcat -m 22000 -a 0 <HASH_FILE> <WORDLIST> --potfile-path <POT>`
条件：需要把本次 WPA 口令恢复结果写入独立 potfile、避免与其它 hashcat 任务混用时使用；`<POT>` 路径所在目录须可读写。
作用：`-m 22000` 为 WPA-PBKDF2-PMKID+EAPOL（测试 WPA/WPA2 PSK，8–63 字符），是 2500（EAPOL）与 16800（PMKID）的统一替代；`-a 0` 字典模式读取 `<WORDLIST>`；`--potfile-path <POT>` 覆盖默认 potfile，后续查询须带同一路径；命中结果包含真实口令，按敏感数据保护。

## aircrack-ng 主入口与输入格式（R-KALI-089 补写）

以下命令按 aircrack-ng 1.7 帮助、`aircrack-ng(1)` manpage、源码与 Kali 工具页核对，未在本机重新执行（文档核对）；只处理授权自有网络的抓包，`.pcap/.hccapx` 与 `-l <KEY_FILE>` 结果按敏感材料保存。aircrack-ng 1.7 直接输入格式为 `.cap/.pcap`、`.ivs` 或 `.hccapx`（manpage 与源码格式检测），**不支持** `.pcapng` 与 `.hc22000` 文本哈希；候选行的 `.pcapng`/`.hc22000` 直读分支不成立，分别走下方 `tshark` 转换与 `hashcat -m 22000`。

`aircrack-ng -w <WORDLIST> -b <BSSID> -e <SSID> -l <KEY_FILE> <CAPTURE_FILE>`
条件：授权 WPA/WPA2 PSK 抓包（`.cap/.pcap`、旧 `.ivs` 或 `.hccapx`）含完整 EAPOL 握手或 PMKID，需要字典离线核对时使用；`-b <BSSID>` 按 AP MAC 定向、`-e <SSID>` 按网络名定向（WPA 隐藏 SSID 时必须给 `-e`，含空格/引号/特殊字符按官方 FAQ 引用）；先确认抓包为 802.11 链路层；`-l <KEY_FILE>` 会覆盖已有文件，使用新路径；`.pcapng` 先 tshark 转 `.pcap`，`.hc22000` 改用上方 `hashcat -m 22000`。
作用：`-w <WORDLIST>` 指定字典（多个文件逗号分隔，`-` 从 stdin 读入）；`-b`/`-e` 选择目标 AP/ESSID；`-a 2` 可强制 WPA-PSK 模式；`-l <KEY_FILE>` 把找到的密钥写入文件（覆盖同名文件）；`-q` 静默、`-p` CPU 数、`-N`/`-R` 后接会话文件名新建/恢复会话、`-r` 后接 airolib-ng 数据库路径（需编译启用 `HAVE_SQLITE`，不能与 `-w` 同用，也不能配合 `-N`/`-R` 会话保存/恢复）；命中输出 `KEY FOUND! [ ... ]`，未命中不证明口令强；`-I` 后接的 PMKID 字符串仅用于 hashcat -m 16800 格式，不是 22000 文件输入；结果含真实口令，按敏感材料保护。
`tshark -F pcap -r <CAPTURE_FILE> -w <PCAP_FILE>`
条件：`<CAPTURE_FILE>` 为 `.pcapng`（如 hcxdumptool 采集输出）且 aircrack-ng 1.7 报 `Unsupported file format (not a pcap or IVs file).` 时使用；先转成 `.pcap` 再交 aircrack-ng；若输入实际是 `.hc22000` 文本哈希，不要用本命令，直接用 `hashcat -m 22000` 或回到原始抓包；转换后核对抓包仍含目标 BSSID/ESSID 与 EAPOL/PMKID。
作用：`-F pcap` 指定输出 pcap 格式（tshark 默认 pcapng）、`-r <CAPTURE_FILE>` 读入、`-w <PCAP_FILE>` 写出；只做本地格式转换，不接触无线网络；保留 802.11/Radiotap 链路层但可能丢失 pcapng 注释/接口元数据；可用 `tshark -r <PCAP_FILE> -Y "eapol" -c 10` 复核。

## 预期输出与失败分支

hcxdumptool 会主动改变接口模式、虚拟 MAC 并发送帧以促成握手/PMKID，它要求接口不被其他抓包工具同时占用；帮助明确提示不要与 `airmon-ng`、`macchanger` 或并行抓包工具共享同一接口，允许同时使用 tshark/tcpdump 观察时也应先核对版本说明。WPA3-Only/SAE 网络不会产生可被 mode 22000 直接破解的 WPA2 四次握手；WPA2/WPA3 混合模式和 802.1X 企业认证需要不同测试设计，不应把“无哈希”直接判为 AP 安全。离线破解只验证口令强度，不能证明无线配置、客户端隔离或企业认证本身安全。

- `No supported devices found` 或接口不存在：没有无线 PHY、驱动不支持 monitor/注入或接口名错误；先用 `hcxdumptool -L`、`hcxdumptool -I` 与 `iw dev` 核对。
- `interface is in monitor mode` / `interface is in use`：接口已被 `airmon-ng` 或其他抓包占用；按帮助恢复到受支持的初始状态并停止冲突进程，不要并行运行多套抓包工具。
- 输出文件已存在或没有新增内容：hcxdumptool 不会覆盖已有 `<CAPTURE_FILE>`；换新路径并检查磁盘空间/权限。
- `hcxpcapngtool` 输出 0 hashes：抓包中无 EAPOL/PMKID、BSSID/信道不匹配、握手不完整、PMF/SAE 或 ESSID 不匹配；用 `tshark -Y eapol` 与抓包摘要核对。
- `hashcat` 提示设备/OpenCL/CUDA 不可用或 `No devices found`：未配置计算后端或虚拟机无 GPU 直通；改用 CPU/opencl 后端或只记录为文档核对分支。
- `Exhausted`/未恢复：字典未覆盖或口令非该字典范围；不要据此断言口令一定强，也不要扩大字典到无关真实泄露数据。
- 抓到明文口令或哈希：按授权要求脱敏后保存测试记录，禁止将真实 ESSID、MAC、PMKID、EAPOL、口令写入知识库仓库。
- `cap2hccapx.bin: No such file or directory`：先核对 `hashcat-utils` 是否安装（`ls /usr/lib/hashcat-utils/cap2hccapx.bin`），该二进制默认位于此目录而非 `PATH`；需要时安装 `hashcat-utils` 或写绝对路径；旧 `.hccapx` 仅作历史对照，不用于 22000。
- `-m 2500`/`-m 16800` 被 hashcat 拒绝并提示改用 22000：当前 hashcat 已弃用旧模式；回到原始抓包用 `hcxpcapngtool -o <HASH_FILE>` 生成 WPA* 文本哈希后再用 `-m 22000`；`.hccapx` 不能直接转成 22000，`--deprecated-check-disable` 不能解决格式升级。
- 模式号辨析：`-m 2200` 是 **EncFS (AES)**，不是 WPA 也不是 bcrypt；`-m 3200` 是 bcrypt；`-m 22000` 是 WPA-PBKDF2-PMKID+EAPOL，`-m 22001` 是 WPA-PMK-PMKID+EAPOL（候选为 64 位十六进制 PMK）。把 WPA 哈希喂给 `-m 2200` 会导致格式不匹配/无法加载，不要沿用旧资料里的错误编号。
- `--potfile-path <POT>` 报无法创建/读取或无命中：确认 `<POT>` 目录存在且可写、路径没有拼错；破解与 `--show` 查询必须使用同一个 `--potfile-path`，否则默认 potfile 中看不到独立 pot 的结果；`--show` 只跟哈希文件，不需要再加 `<WORDLIST>`。
- `aircrack-ng` 输入格式报 `Unsupported file format (not a pcap or IVs file).`：1.7 只直接读 `.cap/.pcap`、`.ivs` 与 `.hccapx`；`.pcapng` 先用 `tshark -F pcap -r <CAPTURE_FILE> -w <PCAP_FILE>` 转换再喂给 aircrack-ng；`.hc22000` 是 hashcat 22000 文本哈希，不能传给 aircrack-ng，直接用 `hashcat -m 22000` 或从原始抓包重转；`.hccapx` 可被 1.7 读取但属旧格式，仅作兼容核对。报 `This file is not a regular 802.11 (wireless) capture.` 说明链路层不是 802.11/Prism/Radiotap/PPI，不能用于无线握手核对。
- `aircrack-ng` 目标与结果：多 AP 或隐藏 SSID 抓包必须用 `-b <BSSID>`/`-e <SSID>` 唯一定位（隐藏 SSID 缺 `-e` 可能无法核对）；`-l <KEY_FILE>` 会覆盖同名文件，命中输出 `KEY FOUND! [ ... ]` 与 `tshark` 复核前不要把结果文件当只读证据；`-r` 不能与 `-w` 同用；`-N`/`-R` 会话文件含进度与候选信息；`-I` 的 PMKID 串是 hashcat -m 16800 格式，不是 22000；未命中/`KEY NOT FOUND` 只说明该字典/抓包未覆盖，不代表口令强。
- `tshark` 转换失败：确认本机安装 wireshark/tshark、`-F pcap` 受当前版本支持（tshark 默认输出 pcapng，`-F pcap` 指定 pcap）、输入路径存在且非空；`-w <PCAP_FILE>` 会覆盖同名输出，选新路径；转换后仍无 EAPOL/PMKID 时回到抓包来源核对（是否抓到目标握手、信道/BSSID/PMKID、WPA3 SAE/PMF 等），转换本身不会补出未采集的帧。

## 对应检测观测

- AP/无线控制器：客户端去认证/重关联、EAPOL 握手频次、异常 PMKID/关联请求、WPS/WPA 相关失败日志；WIDS 可检测 hcxdumptool 类主动探测与关联洪泛。
- WIDS/WIPS 与频谱：短时间大量 Probe/Association/Deauth、MAC 变化、固定信道驻留异常；离线 hashcat 阶段没有射频与网络流量，只能由端点 CPU/GPU 与命令审计观察。
- 端点审计：`hcxdumptool`/`hcxpcapngtool`/`aircrack-ng`/`tshark`/`hashcat` 进程、命令行、pcap/pcapng/hash 文件与 `-l <KEY_FILE>` 密钥文件创建、USB 无线网卡热插拔；EDR/审计日志可关联起止时间；aircrack-ng 与 tshark 转换均为离线处理，不产生射频流量。
- 网络流量检测：无线控制器与 AP 日志比 RADIUS/有线交换日志更直接；若同时存在有线抓包，可关联测试机管理接口的异常。
- 数据保护：pcapng、`<HASH_FILE>`、`<ESSID_FILE>`、`<HCCAPX_FILE>`、`<POT>` 与 potfile 可能含真实 ESSID/MAC/口令；按最小化保存、限制访问并在测试后清理。`cap2hccapx.bin` 与 `hcxpcapngtool` 均只读取本地抓包，不接触无线网络；`--potfile-path` 指定的独立 pot 含恢复出的明文，应按敏感结果保护。

## 来源与许可

- 本机工具核对：`hcxdumptool 7.1.2 -h`（`-L`、`-I`、`-w`、`-c` 带 band 的取值、`--tot`、`--exitoneapol` 等）、`hcxpcapngtool 7.1.2 -h`（`-o`、`-E`、`--all`、`--nonce-error-corrections` 等）、`hashcat 7.1.2 --example-hashes` 中 mode `22000`。（2026-12-23，WSL Kali 无无线 PHY）
- 来源文档：hcxdumptool/hcxtools 项目文档与帮助、hashcat WPA/WPA2 mode 22000 文档、IEEE 802.11i/WPA3 公开资料。
- 许可：hcxdumptool/hcxtools 按其上游仓库许可；hashcat 按其上游仓库许可；本卡文字与组织采用 MIT。仅用于授权自有无线网络与隔离靶场。
- 来源（R-KALI-074 补写）：hashcat wiki `Cracking WPA/WPA2 with hashcat`（22000/22001 与旧模式弃用说明），<https://hashcat.net/wiki/doku.php?id=cracking_wpawpa2>；hashcat wiki `hashcat_utils`（`cap2hccapx` 语法与弃用说明），<https://hashcat.net/wiki/doku.php?id=hashcat_utils>；hashcat example hashes（`2200` EncFS (AES)、`3200` bcrypt、`11600` 7-Zip 等模式表），<https://hashcat.net/wiki/doku.php?id=example_hashes>；Kali `hashcat-utils` 工具页与包文件列表（`/usr/lib/hashcat-utils/cap2hccapx.bin`），<https://www.kali.org/tools/hashcat-utils/>；取得 2026-12-28；补写命令为文档核对，仅核对参数与模式号，未复制源码；各工具许可按上游/发行版。
- 来源（R-KALI-089 补写）：aircrack-ng 1.7 帮助、`manpages/aircrack-ng.1.in` 与源码格式检测/PMKID 处理（输入仅 `.cap/.pcap`、`.ivs`、`.hccapx`；`-b/-e/-w/-l/-r/-I` 等），<https://github.com/aircrack-ng/aircrack-ng>、<https://github.com/aircrack-ng/aircrack-ng/blob/master/manpages/aircrack-ng.1.in>；Kali `aircrack-ng` 工具页（1.7 帮助与版本），<https://www.kali.org/tools/aircrack-ng/>；Kali `aircrack-ng` 包信息（`1:1.7+git20230807.4bf83f1a-5`），<https://pkg.kali.org/pkg/aircrack-ng>；Wireshark `tshark(1)` 手册（`-F pcap` 输出格式与 `-r`/`-w`），<https://www.wireshark.org/docs/man-pages/tshark.html>；取得 2026-12-29；补写命令为文档核对，仅核对参数、输入格式与转换边界，未复制源码；各工具许可按上游/发行版（aircrack-ng GPLv2、tshark/Wireshark GPLv2）。
