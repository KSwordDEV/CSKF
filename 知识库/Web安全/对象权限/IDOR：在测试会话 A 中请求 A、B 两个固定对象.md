用 Bash 与 curl 保持测试会话 A 不变，只替换两个已知对象 ID。需要本地实验服务预置固定会话和虚构项目；`toy-a` 只用于夹具，不是生产认证方案。

```bash
# 本地 toy 服务使用预置的演示会话 session=toy-a；仅在此夹具中有意义。
# 101 属于 A；202 属于 B，正文分别含 A-MARKER 与 B-MARKER，无真实个人信息。
curl --silent --show-error -i --cookie 'session=toy-a' 'http://127.0.0.1:8000/projects/101'
# 保持同一 A 会话，只换成已经知道的 B 对象 ID；不进行范围扫描。
curl --silent --show-error -i --cookie 'session=toy-a' 'http://127.0.0.1:8000/projects/202'
# 检查状态与正文；200 登录页、空对象和 B-MARKER 含义不同。
printf '%s\n' '安全预期：101 含 A-MARKER，202 返回 403/404 且不含 B-MARKER。'
```

参考 IDOR vulnerability with direct reference to database objects，代码另写：https://portswigger.net/web-security/access-control/idor#idor-vulnerability-with-direct-reference-to-database-objects 。恢复夹具时删除演示会话。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

两次请求只读本地对象 101、202。若 A 会话收到 B-MARKER，才能确认该夹具发生了跨对象读取；本批未执行。

相关阅读：

- [IDOR 修复：在对象查询中同时约束项目 ID 与当前所有者](IDOR%20修复：在对象查询中同时约束项目%20ID%20与当前所有者.md)

## 本地参考原文

- PortSwigger直接对象引用：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PortSwigger直接对象引用/原文.html`；许可未核实，未公开分发。
