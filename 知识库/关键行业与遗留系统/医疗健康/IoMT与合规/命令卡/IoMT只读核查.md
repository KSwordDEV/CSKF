# IoMT 只读资产核查（R-DEEP-171）

服务：临床网/病房网 IoMT 资产与通信面 ｜ 端口：按现场确认（常见 443/tcp、80/tcp、104/tcp、11112/tcp、2575/tcp、161/udp） ｜ 动作：只读核对授权网段邻居表、本机监听与被动抓包通信矩阵，不登录设备、不写配置 ｜ 工具：`ip`、`ss`、`nmap`、`tshark`、`grep`、`sha256sum` ｜ 适用系统与版本：iproute2、nmap 7.x、TShark 4.x、GNU grep/coreutils ｜ 前提：仅隔离授权实验台或已有书面变更许可的时段；`<CLINICAL_CIDR>` 限私网/实验网段；仅 `nmap -sn` 主机发现，禁用端口/版本强探测与凭据测试 ｜ 占位符：`<CLINICAL_CIDR>`、`<PCAP_FILE>`、`<INVENTORY_FILE>`、`<SNAP_FILE>` ｜ 证据状态：文档核对

## 邻居表与本机监听

`ip neigh show`
条件：在本地实验机或网关上核对已解析的二层邻居与接口时使用，不向设备发送额外请求。
作用：列出 `<CLINICAL_CIDR>` 内已缓存的 `IP地址 dev 接口 lladdr MAC 状态`，用于补充资产清单。
`ss -lntup`
条件：核对本机（采集机/接口机）监听端口与对应进程时使用，只读内核套接字表。
作用：-l 仅监听、-n 不解析端口名、-t/-u 覆盖 TCP/UDP、-p 显示进程；不连接外部设备。
`nmap -sn -n <CLINICAL_CIDR>`
条件：仅在已获书面授权的临床网维护窗口或隔离仿真网段做存活主机发现时使用；不扫端口、不探版本。
作用：-sn 只做 ICMP/ARP 主机发现，-n 关闭 DNS 反查，降低对设备的额外负载与噪声。

## 被动抓包与配置基线

`tshark -r <PCAP_FILE> -Y 'ip.addr == <CLINICAL_CIDR>' -T fields -e frame.time_relative -e ip.src -e ip.dst -e _ws.col.Protocol -e tcp.dstport -e udp.dstport | sort -u`
条件：已有授权被动抓包且需整理设备间通信矩阵时使用，不主动发包。
作用：按时间/源/目的/协议/端口去重输出会话线索，用于识别跨区管道与异常外连。
`tshark -r <PCAP_FILE> -Y 'http.request || telnet || ftp || mqtt' -T fields -e ip.src -e ip.dst -e _ws.col.Protocol -e tcp.dstport`
条件：需核对是否存在明文管理或明文遥测协议时使用；抓包可能含 PHI，仅限授权环境查看。
作用：过滤 HTTP/Telnet/FTP/MQTT 报文，输出端点与协议；命中不代表已泄露，需结合载荷与用途核对。
`grep -a -i -E 'default|admin|password|telnet|http://' <INVENTORY_FILE> | cut -c1-160`
条件：核对导出的配置清单中是否残留默认账号/明文服务标记时使用；清单应先去除真实凭据。
作用：只输出命中行前 160 字符，避免直接展示完整配置或密钥；命中项须人工核实而非直接判定漏洞。
`sha256sum <SNAP_FILE>`
条件：保存只读采集快照与配置清单基线时使用。
作用：计算快照 SHA-256，便于后续核对采集材料是否被改动。

## 预期输出与失败分支

- `ip neigh show` 输出 `192.168.<X>.<Y> dev <IFACE> lladdr <MAC> REACHABLE`；无缓存项时输出为空，不代表主机不存在。
- `ss -lntup` 输出 `State ... Local Address:Port ... users:(("<进程>",pid=<编号>,fd=<编号>))`；无匹配监听时无输出。
- `nmap -sn -n` 输出 `Nmap scan report for <TARGET_IP>` 与 `Host is up`；被过滤时可能显示 `Host is down`，不能据此断定设备离线。
- `tshark` 过滤无命中说明抓包时间窗/网段未覆盖目标流量；明文协议命中不等于攻击，需核对设备用途与已登记例外。
- `grep` 无输出表示清单未见这些关键字，不证明设备无默认凭据；`sha256sum` 输出 `<64位十六进制>  <SNAP_FILE>`。

## 禁写操作边界

- 禁止对真实医疗设备尝试默认口令登录、口令爆破、账户锁定测试或会话劫持。
- 禁止发送 DICOM `C-STORE`/`C-MOVE`、HL7 业务写报文、SNMP `set`、固件下发、配置写入、重启或恢复出厂操作。
- 禁止对生产临床网段做端口全扫、漏洞扫描或中间人截获；涉及主动验证时须在隔离授权实验台进行并单独审批。

## 对应检测观测

- 邻居表、监听面与通信矩阵用于建立 [医疗设备风险.md](../医疗设备风险.md) 第 2、4 节基线与分区核对；跨区域异常管道可对照 [测绘与分区.md](../../../../网络流量/IoT与OT安全/工控协议命令卡/测绘与分区.md)。
- 明文协议与默认账号标记应结合变更单核对；ATT&CK ID 写卡时核对。

## 来源与许可

- 项目自行补写，MIT 许可；只读命令参数按各工具通用手册编写，合规与分区口径见 [医疗设备风险.md](../医疗设备风险.md) 与 FDA 官方页面 [上游原文/文档/FDA-cybersecurity-QMS-premarket-2026.html](../上游原文/文档/FDA-cybersecurity-QMS-premarket-2026.html)。
- 取得时间 2026-12-24；证据状态 `文档核对`（命令未在真实临床网执行）。
