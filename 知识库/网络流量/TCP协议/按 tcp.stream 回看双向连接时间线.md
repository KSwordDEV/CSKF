# 按 tcp.stream 回看双向连接时间线

```bash
# 把 7 换成本次读取同一文件时得到的 tcp.stream 值。
# 筛整条流，保留双向 ACK 和控制包；这里没有用 ip.src 继续缩窄方向。
# sport/dport 帮助看方向；window_size_value 为线上原始 16 位窗口值，未做缩放。
tshark -n -r trace.pcap -Y 'tcp.stream == 7' \
  -T fields -E header=y -e frame.number -e frame.time_relative \
  -e ip.src -e ipv6.src -e tcp.srcport -e tcp.dstport \
  -e tcp.flags -e tcp.seq -e tcp.ack -e tcp.len -e tcp.window_size_value
```

流编号不是跨文件稳定 ID；合并、裁剪或换输入后要重新查。若只抓到一个方向，ACK 与窗口推断会缺证据。原始窗口值需结合握手协商的 Window Scale 才能解释为有效通告窗口。

出处：[TShark manual](https://www.wireshark.org/docs/man-pages/tshark.html)，-Y / -T fields；[Wireshark TCP Analysis](https://www.wireshark.org/docs/wsug_html_chunked/ChAdvTCPAnalysis.html)，双向 sequence / ACK tracking。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 TShark，传入同一份本地 PCAP 和从该文件取得的 tcp.stream 编号。命令只读 PCAP。

预期按文件顺序输出流 7 中所有可见方向的 TCP 摘要字段。本次未执行。

## 本地参考原文

- WiresharkTShark命令手册：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WiresharkTShark命令手册/原文.html`；许可未核实，未公开分发。
- Wireshark的TCP分析：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Wireshark的TCP分析/原文.html`；许可未核实，未公开分发。
