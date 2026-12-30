# S7comm 设备识别（R-OT-02）

服务：S7comm/S7comm-plus ｜ 端口：102/tcp（补写另含非标准映射端口 `<PORT>` 与非 IP 的二层 LLC 模式说明） ｜ 动作：读取 CPU 模块、硬件、固件版本与系统名等只读标识；核对 `s7-info` 参数边界与 `s7scan`/`plcscan` 专用扫描 ｜ 工具：`nmap`、`tshark`、`s7scan`（补写静态核对）、`plcscan`（补写静态核对） ｜ 适用系统与版本：S7comm over ISO-on-TCP；nmap 7.99（NSE `s7-info`，原卡实测标注；补写核对 Kali 源包 7.993+dfsg-1kali1 / 上游 nmap 7.993）、tshark 4.6.9；s7scan v1.03（仅 Python 2，上游固定提交核对）、plcscan 0.1（Python 2，meeas 镜像固定提交核对） ｜ 前提：仅授权实验台或隔离仿真环境；默认只读，先评估停机与工艺影响，禁止直接对生产系统操作；s7scan/plcscan 均非 Kali/Debian 默认包且需 Python 2 环境 ｜ 占位符：`<TARGET_IP>`、`<PCAP_FILE>`、`<IFACE>`、`<PORT>` ｜ 证据状态：文档核对（R-KALI-258 补写；原 R-OT-02 段落保留原靶场实测）

## 设备识别

`nmap -Pn -p 102 --script s7-info <TARGET_IP>`
条件：确认 102 端口是否为 S7 并读取模块、硬件、固件与系统名时使用；脚本只发 Setup communication 与 Read SZL 请求。
作用：-p 102 指定 ISO-on-TCP 端口，--script s7-info 读取 SZL 0x0011/0x001c 等只读标识。
`tshark -r <PCAP_FILE> -Y 's7comm' -T fields -e frame.number -e s7comm.header.rosctr -e s7comm.param.func -e _ws.col.Info`
条件：已有抓包时，核对 S7 会话方向与 ROSCTR/功能码时使用。
作用：-Y 只保留 s7comm 报文，提取 rosctr、param.func 与 Info，区分 Job、Userdata 与 Ack_Data。
`tshark -r <PCAP_FILE> -Y 'tpkt && cotp' -T fields -e frame.number -e _ws.col.Info`
条件：需要区分 COTP CR/CC 建立阶段与后续数据阶段时使用。
作用：先过滤连接层 TPKT/COTP，Info 列显示 CR TPDU、CC TPDU 等连接请求与确认。
`tshark -r <PCAP_FILE> -Y 's7comm.param.func==0x00' -T fields -e frame.number -e _ws.col.Info`
条件：需要列出 Userdata 中的 CPU 功能（如 Read SZL）请求时使用。
作用：按 param.func 0x00 过滤 Userdata，Info 列给出 CPU functions 与 SZL ID。
`tshark -r <PCAP_FILE> -Y 's7comm.header.rosctr==3' -T fields -e frame.number -e s7comm.header.rosctr`
条件：需要核对 Ack_Data 响应帧是否成对返回（Setup/Read SZL 的应答）时使用。
作用：按 rosctr 3（Ack_Data）过滤，输出帧号确认响应数量与请求匹配。
## 预期输出与失败分支

- `s7-info` 命中时输出 `Module`、`Basic Hardware`、`Version`、`System Name`、`Module Type` 与 `Plant Identification`；`Version` 形如 `<主>.<次>.<补丁>`。
- 支持 S7comm-plus 的设备若 s7-info 无输出，需注意 s7-info 只覆盖经典 S7comm（TCP 102），PLUS 设备可能同一端口返回不同结构。
- 端口关闭或非 S7 服务：`nmap` 报 `closed`/`filtered`，脚本输出为空；连接被 ACL 重置时无响应。
- 只执行读取类 SZL 请求，不发送写存储区或控制类功能。
## 判读要点

- 模块型号与固件版本用于对照厂商公告与已知漏洞适用性；Plant Identification 为空说明未配置工程名。
- tshark 中 `Ack_Data` 旁若标注 `Malformed Packet`，多为解析器对 SZL 响应字段覆盖不全，需结合原始字节看长度。
- S7 无内建认证（旧型号），读取本身可能泄露工艺信息。
## 对应检测观测

- 网络层：Suricata 自定义规则与整数条件语法参见 [Suricata 规则语法与测试导读](../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)。
- 抓包与字段提取参见 [tshark读取](../../协议命令卡/tshark读取.md) 与 [tshark字段提取](../../协议命令卡/tshark字段提取.md)。
- 设备侧访问日志（若有集成的 PLC EWS 审计）可按来源 IP 与 SZL 请求核对。
## 相关

- [Modbus.md](Modbus.md)、[IEC104.md](IEC104.md)、[PLC管理面.md](PLC管理面.md)、[OT检测.md](OT检测.md)。
- [协议命令卡索引](../../协议命令卡/README.md)。
## S7/PLC 专用扫描与 NSE 补写（R-KALI-258）

`nmap -Pn -sV -p 102 <TARGET_IP>`
条件：授权隔离实验台上希望用一次版本探测同时触发默认 102 端口的 S7 识别、且不显式写脚本名时使用；对不响应 ICMP 探测的 PLC 实验端点 `-Pn` 可跳过主机发现把目标视为在线后直接探测 TCP 端口。
作用：`s7-info.nse` 的 `categories` 为 `{"discovery", "version"}`（**不在 `default` 分类**），裸 `nmap -p 102` 不带 `-sV` 或 `--script` 不会自动跑它；加 `-sV` 后 `nse_main.lua` 会把 `version` 分类加入脚本规则，配合 NmapOps 默认版本强度 7（`--version-intensity` 未改时初值为 7）满足 `shortport.version_port_or_service(102, "iso-tsap", "tcp")` 的强度 ≥7 要求（默认 rarity 7），同时端口须匹配 102/tcp（或服务名 `iso-tsap`）且状态为 open/open|filtered 并不在 service-probes 排除表内。若改用 `--version-light`（强度降为 2）则经 `version` 分类调用会被 portrule 拦下；而显式按名写 `--script s7-info` 时 `l_get_version_intensity` 对按名选中脚本恒返回最大强度 9，所以不加 `-sV` 也能通过 portrule（原卡基础单元即靠此机制运行）；分类调用时也可显式用 `--script-args script-intensity=7` 指定强度。
`nmap -Pn -p <PORT> --script "+s7-info" <TARGET_IP>`
条件：授权仿真环境把经典 S7comm 服务映射到非标准 TCP 端口 `<PORT>`（非 102）且确认端点仍按 COTP + S7 Setup 握手时使用；`+` 用双引号包住可清晰传入 `--script` 规则名。
作用：`nse_main.lua` 解析 `--script` 规则时，名称前缀 `+` 会去掉 `+` 匹配脚本并把 `forced_to_run` 设为 true，执行协程内判断 `if forced or rule(...)` 直接跳过 `portrule`（不加 `+` 时非 102 且未识别为 `iso-tsap` 的端口会被 `port_or_service` 拒绝）。但强制运行只绕过“是否调用脚本”的过滤，脚本 action 内 COTP CR 包的目的 TSAP 仍**硬编码先试 0x0102、失败后换 socket 再试 0x0200**（源码第 192–194 行固定字节串），不支持自定义 rack/slot TSAP 参数；端点若挂在其他 TSAP 下仍返回 nil 无输出。
`python2 s7scan.py --tcp --ports 102 --timeout 5 --no-log <TARGET_IP>`
条件：仅在离线隔离实验台、已从上游固定提交 `87a7aeeb3c932491745dfded2577d221083f87df` 自行取得仓库、备妥 Python 2 与 scapy 环境并把当前目录切到该仓库根目录（源码 `from protocols import s7, cotp, s01fd, ether` 依赖仓库自带 `protocols/` 包）时使用；Kali 与 Debian 默认源均无 `s7scan` 包（`https://www.kali.org/tools/s7scan/` 与 `https://pkg.kali.org/pkg/s7scan` 均返回 404），不能假定 `apt install s7scan` 可装。
作用：上游 `klsecservices/s7scan`（Kaspersky 研究团队）README 与代码明确**仅支持 Python 2**（启动横幅 `s7scan v1.03 [Python 2]`，代码使用 `raw_input` 与 Python 2 专有的 `.encode('hex')`）。清单候选 `s7scan -i <IFACE>` 不成立：`s7scan.py` 的 `argparse` 解析器**没有 `-i` 短选项**（未知选项报 `unrecognized arguments: -i` 退出码 2），`--iface` 仅用于 `--llc` 二层模式，TCP 扫描必须给 `--tcp`（不给 `--tcp` 或 `--llc` 只打印 `Select at least one protocol to scan (LLC/TCP)` 与帮助后正常 return，**进程退出码为 0**）。TCP 模式对每个位置 IPv4 或 CIDR（展开时排除首尾地址）与每个 `--ports` 端口（逗号分隔，默认 `"102"`）循环 `range(0x0100, 0x0200)` 共 **256 个目的 TSAP**：TCP 拒绝/主机不可达异常（`ConnectionRefusedException`/`UnreachableHostException` 继承 `Exception` 而非 `COTP_Exception`）会传到外层触发 `break` 提前停止 TSAP 遍历；但若端口开放且对 COTP 报文不回而超时（`socket.timeout` 走 `continue`），会继续试完剩余 TSAP，对单端口最多产生 256 次连接尝试。`--timeout` 默认 0 在校验阶段被改为 TCP 1 秒（LLC 10 秒），本例显式给 5 秒避免慢速仿真端点被 1 秒超时漏掉。连上后先读 SZL 列表（Read SZL list），再按设备支持的 SZL 过滤读取 `0x0011`（模块标识）、`0x001C`（组件标识）、`0x0232`（保护/读写权限信息）、`0x0037`（以太网参数），比 `s7-info.nse` 多出保护设置与网络配置。`--no-log` 把日志目录置 None（`self.logfile=None`，日志与 pickle 落盘函数均有非空判断）避免在 `./s7scan_YYYYMMDD_HHMM` 建 `scan_log.txt` 与 `plc_data.dat`，也避免目录已存在旧文件时触发 `raw_input` 交互式覆盖询问卡住无人值守运行；扫描结果直接输出到 stdout。
`python2 s7scan.py --llc --iface <IFACE> --no-log`
条件：授权二层隔离实验网络（与目标 PLC 同一二层广播域，中间无三层路由，因为 LLC 是非 IP 的二层协议）需要按 MAC 枚举西门子 PLC 时使用；`<IFACE>` 填 Linux 接口名（如 eth0），运行账号需有原始帧套接字权限，仍需 Python 2 + scapy。
作用：`--llc` 模式校验强制要求 `--iface <IFACE>` 非空且 `get_if_hwaddr` 能取到 MAC（否则打印提示并 return，退出码同样为 0）。不给位置地址时 `scan_llc` 先向 `ff:ff:ff:ff:ff:ff` 发广播枚举帧（LLC/SNAP 承载 `s01fd type=0x0500`，收集 5 秒内 `type=0x0501` 应答的源 MAC），再对每个 MAC 遍历 `0x0100`–`0x01ff` 共 256 个 TSAP 做连接与 SZL 读取；若给了位置参数，LLC 模式下位置参数按 **MAC 地址** 校验（必须 5 个冒号、每段 2 位十六进制，传 IPv4 会报 `incorrect target MAC address` 后返回 0）——不要把 `<TARGET_IP>` 当 LLC 位置参数。LLC 与 TCP 不能互相替代：标准工业以太网 S7 设备识别一般优先用 `--tcp` 走 102/tcp。
`python2 plcscan.py --ports 102 --src-tsap 0x100 --dst-tsap 0x102 --timeout 3 <TARGET_IP>`
条件：授权隔离仿真台中已按 GPL-3.0 上游镜像 `meeas/plcscan` 固定提交 `c3ade101195fb9a8b67eb7b906a61f4329b5e18c` 自备 Python 2 环境、需要只扫 S7comm 102 端口并收窄 TSAP 尝试次数时使用；`plcscan` 同样不在 Kali/Debian 默认源（`https://www.kali.org/tools/plcscan/` 与 `https://pkg.kali.org/pkg/plcscan` 均 404），脚本入口是 `python2 plcscan.py`（Python 2 `print` 语句语法），并不存在免安装即有的 `plcscan` 系统命令。
作用：清单候选 `plcscan <TARGET_IP>` 有两处隐患：一是默认 `--ports` 为 `"102,502"`，不加 `--ports 102` 会**同时探测 Modbus/TCP 502 与 S7 102**（且对自定义非 102/502 端口代码先跑 `modbus.Scan` 再跑 `s7.Scan`）；二是 S7 `Scan` 默认源 TSAP `0x100,0x200` 与目的 TSAP `0x102,0x200,0x201` 做最多 2×3 组 TSAP 爆破式配对（`BruteTsap`），本例显式收窄到单组 `--src-tsap 0x100 --dst-tsap 0x102`（参数用逗号分隔列表，元素按 `int(n.strip(), 0)` 解析，支持十六进制 `0x` 或十进制）减少连接次数。COTP 连通后 `GetIdentity` 读取 SZL `0x11`（Module、Basic Hardware、Basic Firmware）与 `0x1c`（PLC 名、模块名、Plant identification、版权、序列号、模块类型等组件标识字段，失败后最多尝试 2 轮）；位置参数支持单个 IP、CIDR 或 `IP:端口`（后者直接覆盖 `--ports` 对该地址生效），`--timeout` 为建连超时秒数（浮点，默认 1）。**分叉陷阱**：常见的 Python 3 分支 `andyjsmith/plcscan`（提交 `0af5989c15c1acddca39ad8cd6482d50144f87a2`，GPL-3.0）README 首句写明 `S7 protocol was removed`，源码只 import `modbus` 且主循环只调 `modbus.Scan`——拿 Python 3 版跑 102 端口只会发 Modbus 请求，不能用于 S7 识别。
`nmap -Pn -p 102 --script s7-info --script-args s7-info.szl=0x001c <TARGET_IP>`
条件：核对清单候选写法中 `--script-args s7-info.szl=0x001c` 实际行为时使用（仅在已授权仿真台 102 端口测试）；需要理解它与原卡基础单元输出完全相同的原因。
作用：nmap 7.993 的 `s7-info.nse` 全文**没有任何 `nmap.registry.args` 或 `stdnse.get_script_args` 调用**，不支持 `s7-info.szl` 或任何脚本参数；Nmap 对未被任何所选脚本读取的 `--script-args` 不会报错退出，因此该参数被静默忽略，结果等价于 `nmap -Pn -p 102 --script s7-info <TARGET_IP>`。源码硬编码顺序实际为：发 COTP CR（目的 TSAP `0x0102`，第 6 字节非 `0xd0` 确认则关旧 socket 新建连接再发目的 TSAP `0x0200` 的 CR）→ `ROSCTR_Setup`（S7 Setup communication）→ `Read_SZL` 包（尾字节 `00110001`，只校验应答第 8 字节为 `0x32`）→ `first_SZL_Request`（**十六进制串与 `Read_SZL` 完全相同，即把 SZL `0x0011` 再发一次**，本次要求读到 125 字节解析 Module、Basic Hardware 与三段 Version）→ `second_SZL_Request`（SZL `0x001c`，读到 180 字节解析 System Name、Module Type、Serial Number、Plant Identification、Copyright 并删除值为空串的键）。也就是说一次运行会发 **3 次 Read SZL（两次 `0x0011`、一次 `0x001c`）**，并不是只查 `0x001c`，也无法通过该参数改查 `0x0232` 等其他 SZL。

## 专用扫描器补写失败分支与安全边界（R-KALI-258）

- **退出码不可单独当成功判据**：`s7scan.py` 的参数/目标/端口/超时/日志目录校验或覆盖确认失败都走 `validate_user_args` 返回 `False` → `main` 打印帮助后 return，**退出码为 0**；只有 argparse 自身语法错误（未知选项 `-i`、缺选项值）退出码为 2，运行期未捕获异常退出码为 1。自动化调用 `s7scan` 必须检查输出中是否出现 `TCP/IP network scan started` / `LLC network scan started` 与完成标志，不能只看退出码。`plcscan.py` 无目标时打印 `No targets to scan` 后 `exit()`（正常退出码 0）；单个端口 TCP `connect` 失败只静默 `continue`，最后照样打印 `Scan complete`，不能据此断定目标有 S7 服务。
- **`s7-info.nse` 失败与异常分支（源码静态核对）**：① `send_receive` 发送失败返回字符串 `"Error Sending S7COMM"`、接收不足或超时返回 `"Error Reading S7COMM"`（普通字符串非 nil）；socket connect 失败、两次 COTP 第 6 字节均非 `0xd0`、Setup 或前置 SZL 应答第 8 字节非 `0x32` 时 `action` 直接 `return nil`（干净无脚本输出，此时才对应原卡“脚本输出为空”；提前 return 的几处未显式 `sock:close()`）。② **非典型应答可触发 Lua 运行时错误**：`parse_response` 在第 8 字节非 `0x32` 或应答小于 125 字节时返回 `nil` 赋给 `output`；紧接着若第二次 SZL 应答为合法 `0x32`，`second_parse_response` 会向 `nil` 的 `output` 写入 `"System Name"`（抛索引 nil 错误）；若 `second_parse_response` 也返回 `nil`，`action` 第 265 行 `#output` 对 nil 取长度再抛运行时错误。非西门子实现或残缺仿真端点可能因此以 NSE 脚本错误结束，用 `-d` 与 tshark 抓包排查，而不是当成端口关闭。③ **Lua `#` 长度细节**：`stdnse.output_table()` 使用字符串键，`#output` 对没有连续整数键的映射表返回 0，因此第 265–267 行 `if #output > 0 then set_nmap(...)` 通常不进入，`set_nmap` 里手动改 `port.version.product = "Siemens S7 PLC"` 常不生效；但函数末尾 `return output` 返回的非空字段表仍会作为 `s7-info` 结果正常显示。
- **经典 S7comm 与 S7comm-Plus / 固件差异边界**：`s7-info.nse` 与 `meeas/plcscan` 都固定经典 S7comm over ISO-on-TCP（固定 TSAP 集）；`s7scan` 虽遍历 256 个 TSAP，报文层同样基于经典 S7comm 而非 S7comm-Plus 专有加密会话。对 S7-1200/1500 或固件启用更强访问保护/S7comm-Plus 的设备，COTP 与 Setup 可能成功但部分 SZL 返回空或不支持（此时 `s7scan` 会打印 `SZL ... is not supported by this module`），不能反推“端口非 S7”或“无保护配置”；S7comm-Plus 专有会话内通信也不能用这套经典 SZL 读取覆盖。
- **OT 安全与第三方供应链边界**：上述命令均不发送写 DB、Force 或 PLC Stop/Start 控制功能码（S7 读取本身多为只读），但 OT 风险也来自连接频率与通信负载：多 TSAP 轮询与网段级并发可能对老旧 PLC 通信模块造成压力或触发安全设备告警；`nmap` 调用不要叠加 `-T5`、`--min-rate` 等高速率参数。只在书面授权隔离实验台或数字孪生仿真环境运行，先评估停机与工艺影响（联动核对同目录 [安全边界.md](安全边界.md)、[PLC管理面.md](PLC管理面.md)）。两个专用扫描器都不是 Kali 官方仓库审计打包的软件：`s7scan` 仓库根目录未附标准 LICENSE 文件（GitHub 元数据 license 为 null，README 仅含免责与版权提示），本卡只引用命令参数事实而不复制其源码；使用前在隔离离线虚拟机固定提交审阅源码，不要直接在生产运维终端运行仓库内 `dist/` 下的预编译二进制。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 nmap 7.991、TShark 4.6.9 与本地 S7comm 仿真端点靶场实测。
- R-KALI-258 补写来源（取得 2026-12-29，仅静态核对未运行）：Kali 源包 `nmap` `7.993+dfsg-1kali1`（上游版本 7.993，`nmap_orig.tar.xz` 本地核对 SHA-256 `a155c71b32752f352aecabd276686e8fe52f79ee9fb72935e9140df4b91ca866`，`nmap.dsc` <https://http.kali.org/kali/pool/main/n/nmap/>）中 `scripts/s7-info.nse`（许可 Same as Nmap，见 <https://nmap.org/book/man-legal.html>；文档页 <https://nmap.org/nsedoc/scripts/s7-info.html>）、`nselib/shortport.lua`（`version_port_or_service`）、`nse_main.lua`（`forced_to_run` 与 `version` 分类注入）、`nse_nmaplib.cc`（`l_get_version_intensity` 按名选中返回 9）、`NmapOps.cc`（默认 `version_intensity = 7`）、`nmap-service-probes`；Kali/Debian 包可用性核查 <https://www.kali.org/tools/s7scan/>、<https://pkg.kali.org/pkg/s7scan>、<https://www.kali.org/tools/plcscan/>、<https://pkg.kali.org/pkg/plcscan>（2026-12-29 均 HTTP 404）；`s7scan` 上游 `klsecservices/s7scan` 固定提交 `87a7aeeb3c932491745dfded2577d221083f87df`（<https://github.com/klsecservices/s7scan/tree/87a7aeeb3c932491745dfded2577d221083f87df>，README、`s7scan.py`、`protocols/s7.py`、`protocols/cotp.py`，仓库无根 LICENSE 文件仅 README 免责声明）；`plcscan` 镜像 `meeas/plcscan` 固定提交 `c3ade101195fb9a8b67eb7b906a61f4329b5e18c`（<https://github.com/meeas/plcscan/tree/c3ade101195fb9a8b67eb7b906a61f4329b5e18c>，GPL-3.0，`plcscan.py`、`s7.py`、`modbus.py`）与 Python 3 分叉 `andyjsmith/plcscan` 固定提交 `0af5989c15c1acddca39ad8cd6482d50144f87a2`（<https://github.com/andyjsmith/plcscan/tree/0af5989c15c1acddca39ad8cd6482d50144f87a2>，GPL-3.0，已移除 S7）；补写文字 MIT。
