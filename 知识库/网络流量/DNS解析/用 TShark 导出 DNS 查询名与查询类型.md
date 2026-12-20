# 用 TShark 导出 DNS 查询名与查询类型

```bash
# -n 关闭名称解析；-r 读取本地文件；-Y 使用 Wireshark 显示过滤语法。
# dns.flags.response == 0 选择查询；它依赖 DNS dissector 已识别报文。
# -T fields 逐字段导出；header=y 写字段名；默认分隔符为 TAB。
# occurrence=a 保留同包的所有字段实例，默认用逗号聚合，避免静默只取第一个问题。
tshark -n -r trace.pcap -Y 'dns.flags.response == 0' \
  -T fields -E header=y -E occurrence=a \
  -e frame.number -e frame.time_epoch -e ip.src -e ipv6.src \
  -e dns.id -e dns.qry.name -e dns.qry.type
```

`ip.src` 与 `ipv6.src` 分列，普通单层 IP 包通常只填其中一列。`dns.id` 只有事务标识作用，关联响应还需地址、端口和时间范围。一次查询可以有多个 question；扁平字段聚合不能替代完整协议树。采集点若只看到加密 DNS，本例不会给出其中查询名。输出含用户访问线索，分享前筛掉敏感域名。

出处：[TShark manual](https://www.wireshark.org/docs/man-pages/tshark.html)，-Y、-T、-e、-E；[DNS 字段目录](https://www.wireshark.org/docs/dfref/d/dns.html)。部署前可用 `tshark -G fields` 核对本机字段。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 TShark，字段以本机 -G fields 为准。输入是已有、包含可解析明文 DNS 的 PCAP。命令只读文件，标准输出可能含敏感域名。

预期输出包号、时间、源地址及 DNS 问题字段。本次未执行；字段参考页面正文仍需按目标版本确认。

## 本地参考原文

- WiresharkDNS字段参考：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WiresharkDNS字段参考/原文.html`；许可未核实，未公开分发。
- WiresharkTShark命令手册：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WiresharkTShark命令手册/原文.html`；许可未核实，未公开分发。
