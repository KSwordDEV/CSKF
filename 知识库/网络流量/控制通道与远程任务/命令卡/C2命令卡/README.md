# C2 命令卡

本目录收录 [RED-HANDOFF](../../../../../RED-HANDOFF.md) C2 任务中新增的命令卡，覆盖隧道工具、SSH 隧道、DNS/DoH 通道、隧道协议补全、指纹与观测、指纹与 Profile 预检、主机侧痕迹、收尾与销毁。每张卡遵循统一格式：单行八字段卡头、三行命令单元（命令、条件、作用）、`预期输出与失败分支`、`对应检测观测`、`来源与许可`。

## 证据状态

- 本目录 8 张卡均为 `靶场实测`：在 Kali GNU/Linux Rolling（WSL2，socat 1.8.1.3、chisel 1.13.0-0kali1、OpenSSH_10.6p1、dnsmasq、iodine/iodined 0.7.0、dig 9.20.31、curl 8.22.0、TShark 4.6.9、Suricata 8.0.8、tcpdump 4.99.6、nginx 1.30.4、jq、OpenSSL、Python 3.14、Salesforce JARM 脚本 Version 1.0）的本地授权隔离环境中执行并记录输出。
- 靶场仅使用回环地址、自建 HTTP/TLS/DNS/DoH/DoT/WebSocket/QUIC/sshd 服务和临时证书；停止与清理只作用于本次演练记录进程、监听、TUN 设备、文件与归档。Windows 主机侧命令与 NamedPipe 只读枚举在本机 Windows PowerShell 5.1 环境中执行，Security 日志权限不足分支按实测记录。
- 以下分支在卡内单独标注为 `文档核对` 或未安装对照，未计入对应命令的本地执行结论：frp TOML 配置、autossh 重连、Zeek/zeek-cut 命令格式、JA4S/JA4X 解析器输出、云资源与域名清理命令、dnscat2 与 Sliver DNS listener、ptunnel 实际隧道模式、C2 NamedPipe 绑定。卡中命令统一使用 `<...>` 占位符，不包含真实凭据、真实主机名、PID 或运行日志。

## 命令卡索引

| 编号 | 命令卡 | 内容 |
| --- | --- | --- |
| R-C2-05 | [隧道工具.md](隧道工具.md) | socat 正向转发、chisel 服务端/客户端反向与正向转发、SOCKS5、认证失败与 frp 对照 |
| R-C2-07 | [SSH隧道.md](SSH隧道.md) | 自建 sshd、`-L`/`-R`/`-D` 转发、ProxyJump、保活、authorized_keys 限制与日志 |
| R-C2-12 | [指纹与观测.md](指纹与观测.md) | tcpdump/tshark 会话与周期提取、TLS JA3/JA4、Suricata EVE、nginx JSON 日志与 Zeek/JARM 对照 |
| R-C2-23 | [指纹与Profile预检.md](指纹与Profile预检.md) | JARM 主动探测、SNI/证书/JA3S/JA4 预检、CDN 边界、sleep/jitter 分布与 JA4S/JA4X 文档对照 |
| R-C2-13 | [主机侧痕迹.md](主机侧痕迹.md) | Linux 进程/监听/服务/日志/临时文件，Windows 进程/端口/服务/计划任务/启动项/事件日志 |
| R-C2-14 | [收尾与销毁.md](收尾与销毁.md) | PID 核对与停止、残留检查、证据哈希与归档校验、临时证书清理、云/域名清理流程对照 |
| R-C2-09 | [DNS通道.md](DNS通道.md) | dnsmasq 查询日志基线、iodine 本地 DNS 隧道与长标签抓包、DoH JSON/线格式查询、dnscat2/Sliver 文档核对 |
| R-C2-22 | [隧道协议补全.md](隧道协议补全.md) | ICMP 载荷与 ptunnel 用法、DoT ALPN 查询、WebSocket 升级/消息、QUIC/HTTP3 访问与抓包、Windows NamedPipe 只读枚举 |

## 判读要点

- 隧道工具和主机痕迹往往同时出现：先看进程命令行与监听/连接，再核对 `authorized_keys`、临时文件、服务与计划任务，最后用日志与网络观测交叉验证。相关封装和限制见 [Chisel封装与认证配置](../../代码卡/隧道/Chisel封装与认证配置.md)、[反向SSH隧道与重连脚本](../../代码卡/隧道/反向SSH隧道与重连脚本.md) 与 [frp隧道与系统服务封装](../../代码卡/隧道/frp隧道与系统服务封装.md)。
- 网络观测中，周期请求、固定 User-Agent、异常 JA3/JA4 与长连接都只是线索；监控健康检查、软件更新和代理心跳可能产生相似模式，需结合主机进程、授权清单与多个观测面判断。检测规则和字段对照见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md) 与 [Zeek隧道与封装](../../../Zeek日志/Zeek隧道与封装/说明.md)。
- DNS/DoH 与补充协议观测要把名称/查询类型/载荷长度、TLS/QUIC 握手中的 SNI 与 ALPN、端点访问日志和主机进程放在一起看：长随机子域、单一父域密集查询、固定周期 ICMP/WebSocket/QUIC 心跳可能是隧道，也可能来自 CDN、健康检查或实时应用，不能凭单一协议特征定性。相关卡见 [DNS通道.md](DNS通道.md) 与 [隧道协议补全.md](隧道协议补全.md)。
- 收尾阶段只清理本次演练创建的进程、监听、TUN 设备、临时证书、对象与 DNS 记录；证据先脱敏、再生成清单、最后归档校验。云资源与域名删除命令必须核对资源 ID、账号和授权范围，不能直接套用到共享环境。演练停止条件见 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

## 相关入口

- [控制通道与远程任务](../../README.md)
- [网络流量](../../../README.md)
- [代码卡/隧道](../../代码卡/README.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

## 来源与许可

本目录卡片为原创，采用 MIT 许可；各工具版本、来源与许可信息列在对应卡片的 `来源与许可` 小节。公共导航由维护者按 [数据契约](../../../../../项目文档/数据契约.md) 合并，本目录只维护自身索引。
