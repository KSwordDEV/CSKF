# 读取 Zeek conn.log 的方向、字节与缺口字段

```bash
# 输入必须是 JSON conn.log；默认 TSV 日志不能直接交给 jq。
# 带点的键是单个 JSON 键，须用 .["id.orig_h"] 取值，不能写 .id.orig_h。
# 起始端/响应端是 Zeek 对该连接的方向判定，不等于永久的内网/外网角色。
jq -c '{uid, orig_h: .["id.orig_h"], resp_h: .["id.resp_h"],
  proto, service, conn_state, orig_bytes, resp_bytes,
  orig_ip_bytes, resp_ip_bytes, missed_bytes, history}' conn.log
```

`orig_bytes/resp_bytes` 是载荷字节；TCP 值从序号推得，可能不精确。`orig_ip_bytes/resp_ip_bytes` 是对应方向 IP 层字节口径，不能直接与载荷字节相减来估计重传。`missed_bytes` 表示内容缺口，非零常会使协议分析受影响；零值不能证明采集无丢包。`history` 大写通常表示发起方向，小写表示响应方向，`t` 表示重传载荷，`g` 表示内容缺口。S0 表示看见连接尝试且未见回复，应结合双向可见性解释。

出处：[conn.log](https://docs.zeek.org/en/current/logs/conn.html)；[Conn::Info 字段](https://docs.zeek.org/en/current/scripts/base/protocols/conn/main.zeek.html#type-Conn::Info)，orig_bytes / conn_state / missed_bytes / history。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 jq 读取已有 Zeek JSON conn.log，字段说明参考 Zeek 9.0.2。查询只读日志，输出含地址与 uid，应受控保存。

预期每行输出连接方向、字节、状态和缺口字段。本次未运行查询。

## 本地参考原文

- [Zeek连接日志：全文](../../参考资料/引用原文/Zeek连接日志/原文.html)
- Zeek连接协议脚本：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Zeek连接协议脚本/原文.html`；许可未核实，未公开分发。
