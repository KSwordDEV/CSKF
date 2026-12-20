# 筛出 Wireshark TCP 重传分析标记并保留序号

```bash
# TCP 分析应保持启用；这三个字段是 dissector 推导结果，非线上 TCP 头字段。
# 显式并列普通、快速和伪重传分类，避免只匹配某一类。
# stream 仅在同一输入文件/解析运行内定位流；包号回指原始帧。
# seq、ack 与 len 供查看序号覆盖及反向 ACK；默认常为相对序号。
tshark -n -r trace.pcap \
  -Y 'tcp.analysis.retransmission || tcp.analysis.fast_retransmission || tcp.analysis.spurious_retransmission' \
  -T fields -E header=y -e frame.number -e frame.time_relative \
  -e tcp.stream -e tcp.seq -e tcp.ack -e tcp.len
```

Wireshark 按文件中的包顺序、已见序号及时间推导分类；Out-Of-Order 等条件会优先覆盖普通 Retransmission 分类。SPAN 重复、乱序、抓包从中途开始、丢包及主机 offload 都会改变可见证据。请回看同流前后包和另一采集点，不能用这些标记的数量直接计算链路丢包率。

出处：[Wireshark Advanced TCP Analysis](https://www.wireshark.org/docs/wsug_html_chunked/ChAdvTCPAnalysis.html)，TCP Retransmission / Fast Retransmission / Spurious Retransmission / Out-Of-Order；[RFC 9293 §3.8.1](https://www.rfc-editor.org/rfc/rfc9293.html#section-3.8.1)，协议重传定时器与分析器启发式需分别理解。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 TShark，并启用 TCP sequence analysis。输入为本地 TCP PCAP，尽量保留双向和连接起始流量。命令只读 PCAP。

预期列出命中分析标记的帧及其流、序号和长度。本次未执行，分析标记也不能单独证实实际丢包。

## 本地参考原文

- TCP协议规范RFC9293：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/TCP协议规范RFC9293/原文.html`；许可未核实，未公开分发。
- Wireshark的TCP分析：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Wireshark的TCP分析/原文.html`；许可未核实，未公开分发。
