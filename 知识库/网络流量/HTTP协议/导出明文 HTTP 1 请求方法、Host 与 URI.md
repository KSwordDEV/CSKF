# 导出明文 HTTP/1 请求方法、Host 与 URI

```bash
# http.request 只选识别为 HTTP/1 请求的帧；不是 TCP 80 端口过滤。
# occurrence=a 保留同帧多次出现的字段，默认用逗号聚合。
# 方法、Host 和 URI 各占一列；tcp.stream 用来回看连接，frame.number 回看帧。
tshark -n -r trace.pcap -Y 'http.request' \
  -T fields -E header=y -E occurrence=a \
  -e frame.number -e tcp.stream -e http.request.method \
  -e http.host -e http.request.uri
```

HTTP 重组成功后，请求字段可能挂在完成重组的帧上；一帧可承载多个请求，扁平聚合列不保证保留所有字段间对应关系。HTTP/2 与 HTTP/3 使用独立协议字段；本例不解密 TLS，也不导出它们。Host 与 URI 查询串可能含账号和令牌，原始输出只留受控位置。

HTTP 字段名按 RFC 9110 §5.1 不区分大小写，路径和字段值各有自己的比较规则；不能把整条 URI 直接转小写。Host 与 :authority 见 §7.2。出处：[RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#section-5.1)、[HTTP 字段目录](https://www.wireshark.org/docs/dfref/h/http.html)、[TShark -E](https://www.wireshark.org/docs/man-pages/tshark.html)。字段目录正文未成功提取，目标版本需用 `tshark -G fields` 复核。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 TShark，HTTP 字段以本机为准。输入 PCAP 须含明文 HTTP/1，且 TCP 重组可用。命令只读 PCAP，输出可能含敏感 URI。

预期输出 HTTP/1 请求帧对应的字段列；加密流量或其他 HTTP 版本可能没有匹配。本次未执行。

## 本地参考原文

- [HTTP语义RFC9110：全文](../../参考资料/引用原文/HTTP语义RFC9110/原文.html)
- WiresharkTShark命令手册：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WiresharkTShark命令手册/原文.html`；许可未核实，未公开分发。
- Wireshark的HTTP字段参考：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Wireshark的HTTP字段参考/原文.html`；许可未核实，未公开分发。
