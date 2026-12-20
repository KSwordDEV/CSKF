# 分享 Zeek 连接日志前按允许字段生成最小副本

```bash
# 输入为 JSON conn.log；输出路径与输入不同，防止重定向先清空原件。
# 允许清单主动构造新对象：IP、端口、ts、uid、tunnel_parents 和未知新增字段均不复制。
# 只保留协议、识别服务、状态和双向包数，供讨论基础连接现象。
# > 会新建或覆盖 conn-share.jsonl；原 conn.log 保持不变。
jq -c '{proto, service, conn_state, orig_pkts, resp_pkts}' \
  conn.log > conn-share.jsonl
```

这一步是字段最小化，不能保证不可重新识别；服务类型和包数仍可能与其他证据关联。跨传感器关联、DNS、HTTP、notice 等日志需各自设计允许清单；不能因 conn.log 已处理就一起发布原始 PCAP 或其他日志。分享前逐条抽查值并核对组织规则；若问题只需统计，可进一步按状态聚合并去掉逐连接记录。

出处：[Zeek conn.log 字段](https://docs.zeek.org/en/current/logs/conn.html)；[Conn::Info](https://docs.zeek.org/en/current/scripts/base/protocols/conn/main.zeek.html#type-Conn::Info)。字段允许清单与命令为库内原创；Zeek 官方文档用于说明字段，不为此清单提供匿名化保证。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 jq 读取已有 JSON conn.log，适合只需分享基本字段的情况。命令只读原日志，会生成或覆盖字段最小化副本。

预期副本每条记录只含五个允许键。本次未执行，也没有匿名化认证结论。

## 本地参考原文

- [Zeek连接日志：全文](../../参考资料/引用原文/Zeek连接日志/原文.html)
- Zeek连接协议脚本：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Zeek连接协议脚本/原文.html`；许可未核实，未公开分发。
