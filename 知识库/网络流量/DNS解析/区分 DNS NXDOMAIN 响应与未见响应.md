# 区分 DNS NXDOMAIN 响应与未见响应

```bash
# response == 1 要求报文是响应；rcode == 3 对应 NXDOMAIN。
# frame.number 用于定位原包；qry.name 标出响应所带的问题名。
# 本命令不统计超时，也不把 NOERROR 且无答案的报文混为 NXDOMAIN。
tshark -n -r trace.pcap \
  -Y 'dns.flags.response == 1 && dns.flags.rcode == 3' \
  -T fields -E header=y \
  -e frame.number -e dns.id -e dns.qry.name -e dns.flags.rcode
```

没有输出只表示文件中未解析到匹配响应。单向镜像、过滤掉返回流量、上游缓存和加密传输均可能使响应不可见。查询端与递归解析器之间的采集只能说明该链路上的结果，不能推出所有权威服务器状态。

出处：[DNS 字段目录](https://www.wireshark.org/docs/dfref/d/dns.html)，dns.flags.response / dns.flags.rcode；[Zeek DNS 官方示例](https://docs.zeek.org/en/current/logs/dns.html)，响应码与查询字段。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 TShark 读取已有、包含 DNS 响应的 PCAP。先在本机确认 DNS 字段可用；命令只读 PCAP。

预期只输出明确解析为 NXDOMAIN 的 DNS 响应。本次未执行，尚未发现或确认实际解析故障。

## 本地参考原文

- WiresharkDNS字段参考：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WiresharkDNS字段参考/原文.html`；许可未核实，未公开分发。
- Zeek的DNS日志：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Zeek的DNS日志/原文.html`；许可未核实，未公开分发。
