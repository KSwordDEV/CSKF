# WPA/WPA2 离线测试（R-RF-04）

- 服务：WPA/WPA2/WPA3 无线链路帧采集与离线口令强度核对 ｜ 端口：无固定 IP 端口（监听无线接口；离线破解不产生网络流量） ｜ 动作：采集 pcapng、转换 hashcat 22000 哈希、离线字典/规则测试与结果核对 ｜ 工具：`hcxdumptool` 7.1.2、`hcxpcapngtool` 7.1.2、`hashcat` 7.1.2、`tshark` ｜ 适用系统与版本：Linux + 支持 monitor 模式的无线接口；hcxdumptool/hcxtools 7.1.2 在 WSL Kali 帮助已核对，hashcat 7.1.2 已核对模式；本机无无线 PHY ｜ 前提：仅限书面授权的自有 AP 与自有客户端；无线抓包会改变接口 MAC/模式/信道并发送管理帧；离线破解是计算消耗，不接触生产网络；WPA3 SAE、802.1X/EAP 和 PMF 场景需单独评估 ｜ 占位符：`<MON_IFACE>`、`<CAPTURE_FILE>`、`<HASH_FILE>`、`<WORDLIST>`、`<CHANNEL_SPEC>`、`<TIMEOUT_MIN>`、`<ESSID_FILE>` ｜ 证据状态：文档核对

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
`hashcat -m 22000 <HASH_FILE> <WORDLIST> --show`
条件：需要读取默认 potfile 中已恢复的口令时使用。
作用：显示已恢复结果；结果包含真实口令，按敏感数据保存，不得写入仓库或公开报告。
`tshark -r <CAPTURE_FILE> -Y "eapol" -c 10`
条件：哈希转换结果为 0 或需要确认抓包是否包含 EAPOL 四次握手时使用。
作用：离线列出 EAPOL 帧；若没有 EAPOL，检查目标是否只产生 PMKID、是否使用 WPA3 SAE 或 PMF、是否抓到了正确 BSSID/信道。

## 预期输出与失败分支

hcxdumptool 会主动改变接口模式、虚拟 MAC 并发送帧以促成握手/PMKID，它要求接口不被其他抓包工具同时占用；帮助明确提示不要与 `airmon-ng`、`macchanger` 或并行抓包工具共享同一接口，允许同时使用 tshark/tcpdump 观察时也应先核对版本说明。WPA3-Only/SAE 网络不会产生可被 mode 22000 直接破解的 WPA2 四次握手；WPA2/WPA3 混合模式和 802.1X 企业认证需要不同测试设计，不应把“无哈希”直接判为 AP 安全。离线破解只验证口令强度，不能证明无线配置、客户端隔离或企业认证本身安全。

- `No supported devices found` 或接口不存在：没有无线 PHY、驱动不支持 monitor/注入或接口名错误；先用 `hcxdumptool -L`、`hcxdumptool -I` 与 `iw dev` 核对。
- `interface is in monitor mode` / `interface is in use`：接口已被 `airmon-ng` 或其他抓包占用；按帮助恢复到受支持的初始状态并停止冲突进程，不要并行运行多套抓包工具。
- 输出文件已存在或没有新增内容：hcxdumptool 不会覆盖已有 `<CAPTURE_FILE>`；换新路径并检查磁盘空间/权限。
- `hcxpcapngtool` 输出 0 hashes：抓包中无 EAPOL/PMKID、BSSID/信道不匹配、握手不完整、PMF/SAE 或 ESSID 不匹配；用 `tshark -Y eapol` 与抓包摘要核对。
- `hashcat` 提示设备/OpenCL/CUDA 不可用或 `No devices found`：未配置计算后端或虚拟机无 GPU 直通；改用 CPU/opencl 后端或只记录为文档核对分支。
- `Exhausted`/未恢复：字典未覆盖或口令非该字典范围；不要据此断言口令一定强，也不要扩大字典到无关真实泄露数据。
- 抓到明文口令或哈希：按授权要求脱敏后保存测试记录，禁止将真实 ESSID、MAC、PMKID、EAPOL、口令写入知识库仓库。

## 对应检测观测

- AP/无线控制器：客户端去认证/重关联、EAPOL 握手频次、异常 PMKID/关联请求、WPS/WPA 相关失败日志；WIDS 可检测 hcxdumptool 类主动探测与关联洪泛。
- WIDS/WIPS 与频谱：短时间大量 Probe/Association/Deauth、MAC 变化、固定信道驻留异常；离线 hashcat 阶段没有射频与网络流量，只能由端点 CPU/GPU 与命令审计观察。
- 端点审计：`hcxdumptool`/`hcxpcapngtool`/`hashcat` 进程、命令行、pcapng/hash 文件创建、USB 无线网卡热插拔；EDR/审计日志可关联起止时间。
- 网络流量检测：无线控制器与 AP 日志比 RADIUS/有线交换日志更直接；若同时存在有线抓包，可关联测试机管理接口的异常。
- 数据保护：pcapng、<HASH_FILE>、<ESSID_FILE> 与 potfile 可能含真实 ESSID/MAC/口令；按最小化保存、限制访问并在测试后清理。

## 来源与许可

- 本机工具核对：`hcxdumptool 7.1.2 -h`（`-L`、`-I`、`-w`、`-c` 带 band 的取值、`--tot`、`--exitoneapol` 等）、`hcxpcapngtool 7.1.2 -h`（`-o`、`-E`、`--all`、`--nonce-error-corrections` 等）、`hashcat 7.1.2 --example-hashes` 中 mode `22000`。（2026-12-23，WSL Kali 无无线 PHY）
- 来源文档：hcxdumptool/hcxtools 项目文档与帮助、hashcat WPA/WPA2 mode 22000 文档、IEEE 802.11i/WPA3 公开资料。
- 许可：hcxdumptool/hcxtools 按其上游仓库许可；hashcat 按其上游仓库许可；本卡文字与组织采用 MIT。仅用于授权自有无线网络与隔离靶场。
