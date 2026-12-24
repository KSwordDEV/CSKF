# C2框架与隐蔽基础设施

本目录为 RED-HANDOFF 扩展研究方向「C2 框架与隐蔽基础设施」等专题的入口与分组索引。各专题说明用于整理机制、核对条件、观测字段与授权环境验证步骤；未归档上游原文的页面，证据状态为文档核对。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [C2 框架架构对照](C2框架架构/README.md)：Sliver、Mythic、Havoc、Caldera、公开 Cobalt Strike/Brute Ratel 资料：teamserver、listener、implant、session、插件与日志差异。
- [Redirector 与流量分导](Redirector与分导/README.md)：nginx/iptables/socat、云函数/CDN/负载均衡；筛选规则、证书、日志、故障排查与停止条件。
- [Profile 与协议伪装](Profile与协议伪装/README.md)：Malleable C2/Beacon 配置、URI/Host/UA/TLS/jitter/sleep/killdate；公开 profile 的差异与检测特征。
- [通信通道与协议](C2通信通道/README.md)：HTTP/HTTPS/HTTP2/WebSocket、DNS/DoH/DoT、ICMP、SMB/NamedPipe、TCP、QUIC、云 API 与 SaaS C2 的可用条件。
- [P2P、链式与出口验证](P2P与出口验证/README.md)：出站策略、代理、DNS/ICMP 可达性、分阶段回连、多级跳板与失败分支。
- [域前置、CDN 与云 C2](云与CDN_C2/README.md)：SNI/Host、证书、CDN/云函数/云存储/协作平台作为通道的限制、日志、成本与检测。
- [隧道与代理链](隧道与代理链/README.md)：ligolo-ng、chisel、frp、ssf、socat、SSH 隧道、Cloudflare Tunnel、SOCKS 与多级 pivot。
- [C2 主机侧 OPSEC](C2主机侧OPSEC/README.md)：进程、内存、服务、文件、注册表与网络连接痕迹；与 EDR/AMSI/ETW 遥测的对应关系。
- [C2 检测与撤离](C2检测与撤离/README.md)：Suricata/Zeek/DNS/代理/EDR 的观测、beacon 特征、kill switch、监听关闭、资源清理与销毁。

<!-- red-candidate-topics:end -->
