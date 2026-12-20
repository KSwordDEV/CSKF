# 导出 TCP 会话统计表并解释字节口径

```bash
# -q 关闭逐包摘要，保留 -z 请求的统计输出；-n 避免名称解析。
# conv,tcp 按 TCP 会话端点统计；输出为人读的表格，不是 CSV。
# 重定向新建或覆盖 tcp-conversations.txt，原 PCAP 不变。
tshark -n -r trace.pcap -q -z conv,tcp > tcp-conversations.txt
```

表格包含两端地址/端口、双向包与字节统计以及起始时间和持续时间；时间表现受版本及输出设置影响，按表头读取。字节统计采用工具的会话统计口径，会受链路层、封装、重传与截断影响，不等同于去重后的应用有效载荷。SPAN、NAT 前后或负载均衡两侧的采集会看到不同端点与流量范围。若加统计过滤器，应把条件放到 `-z conv,tcp,<filter>` 对应参数中，不应假定 `-Y` 自动限制所有统计 tap。

出处：[TShark manual](https://www.wireshark.org/docs/man-pages/tshark.html)，-q 与 -z conv,type[,filter]。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 TShark 读取本地 PCAP。原 PCAP 只读，统计文本文件会被新建或覆盖。

预期生成供人阅读的 TCP conversation 表格。本次未执行，表格也不能当作实测吞吐结果。

## 本地参考原文

- WiresharkTShark命令手册：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WiresharkTShark命令手册/原文.html`；许可未核实，未公开分发。
