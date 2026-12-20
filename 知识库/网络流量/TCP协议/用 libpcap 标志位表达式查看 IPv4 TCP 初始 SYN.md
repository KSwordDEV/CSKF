# 用 libpcap 标志位表达式查看 IPv4 TCP 初始 SYN

```bash
# ip 明确限定 IPv4；本例不声称 tcp[...] 字节访问覆盖 IPv6 扩展头。
# tcpflags 定位 TCP 标志字节；掩码只检查 SYN 与 ACK 两位。
# 与掩码相与后等于 SYN：要求 SYN=1 且 ACK=0，其余标志位不受约束。
# 单引号让 &、| 和括号直接交给 libpcap，不被 Bash 当管道或后台符号。
tcpdump -nn -r trace.pcap 'ip and tcp and (tcp[tcpflags] & (tcp-syn|tcp-ack) == tcp-syn)'
```

在靠近客户端或双向镜像点观察时可据源地址初步定位发起端。SYN 重传也会匹配；需要结合反向 SYN+ACK、最终 ACK 与后续报文判断建连。若 PCAP 从连接中途开始，缺少 SYN 不能证明没有连接。

出处：[pcap-filter(7)](https://www.tcpdump.org/manpages/pcap-filter.7.html)，arithmetic expressions / tcpflags 与 TCP flags examples。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 tcpdump / libpcap 读取本地 IPv4 TCP PCAP，采集范围需覆盖连接开始。命令只读 PCAP。

预期显示 SYN=1、ACK=0 的匹配包，其中可能包含 SYN 重传。本次未执行。

## 本地参考原文

- pcap流量筛选表达式：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/pcap流量筛选表达式/原文.html`；许可未核实，未公开分发。
