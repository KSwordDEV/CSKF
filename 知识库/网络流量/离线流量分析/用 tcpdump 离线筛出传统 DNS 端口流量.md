# 用 tcpdump 离线筛出传统 DNS 端口流量

```bash
# 输入为已有且获准分析的本地 trace.pcap；-r 指定文件，不打开网卡。
# -nn 禁止主机名和服务名解析，避免额外名称查询并保留数值端口。
# -tttt 输出带日期的时间；表达式属于 libpcap/BPF 语法。
# 显式列出 UDP 与 TCP，覆盖两种常见的传统 DNS 传输。
tcpdump -nn -tttt -r trace.pcap '(udp port 53 or tcp port 53)'
```

采集点应能同时看见请求与响应；单边镜像、截断或丢包会影响解释。此条件按端口筛包，可能包含非 DNS 流量，也会漏掉非标准端口 DNS、DoH 和 DoT。`dns.qry.name` 属于 Wireshark 显示字段，不能放进 tcpdump 表达式。分片和隧道会影响端口可见性。

出处：[tcpdump(1)](https://www.tcpdump.org/manpages/tcpdump.1.html)，OPTIONS 中 -r/-n/-nn/-tttt；[pcap-filter(7)](https://www.tcpdump.org/manpages/pcap-filter.7.html)，port、protocol 与布尔运算。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 tcpdump / libpcap 读取本地 trace.pcap，采集点须能看到 TCP/UDP 53。命令只读文件并向终端输出文本，不抓包或发起探测。

预期显示匹配 TCP/UDP 53 的包摘要。本次未执行命令，未分析真实 PCAP。

## 本地参考原文

- [tcpdump抓包命令手册：全文](../../参考资料/引用原文/tcpdump抓包命令手册/原文.html)
- pcap流量筛选表达式：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/pcap流量筛选表达式/原文.html`；许可未核实，未公开分发。
