# 用 Zeek uid 回查同一连接的 DNS 事务

```bash
# 将占位值换成同一批 conn.log 中选中的 uid，不从另一批日志借用。
# --arg 按字符串传参，不把外部值拼成 jq 程序。
# select 可能返回多条：一个连接可承载多个 DNS 事务。
jq -c --arg uid 'REPLACE_WITH_CONN_UID' '
  select(.uid == $uid) |
  {ts, uid, trans_id, query, qtype_name, rcode_name, answers, rtt}
' dns.log
```

`query` 是问题名，`qtype_name` 是查询类型，`rcode_name` 是响应码名，`answers` 为可用的响应内容；部分记录缺少响应字段。`rtt` 为分析器可计算时的查询响应间隔，不等于任意两条日志时间相减。uid 连接级关联不能单独指定某次 DNS 请求，需结合 trans_id、问题名和时间；跨传感器应另记 sensor 与日志批次。

出处：[Book of Zeek dns.log](https://docs.zeek.org/en/current/logs/dns.html)，示例 JSON 字段；[Quick Start](https://docs.zeek.org/en/current/quickstart.html)，uid 在协议日志与连接日志之间的关联。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中用 jq 读取 JSON dns.log 与 conn.log，uid 必须来自同一传感器的同一日志批次。查询只读日志，输出可能含敏感域名和地址。

预期显示选中连接下零条或多条 DNS 事务。本次未执行；无结果也不能证明没有 DNS 活动。

## 本地参考原文

- [Zeek快速入门：全文](../../参考资料/引用原文/Zeek快速入门/原文.html)
- Zeek的DNS日志：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Zeek的DNS日志/原文.html`；许可未核实，未公开分发。
