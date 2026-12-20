# 用 osquery 关联 TCP 监听端口与进程路径

```sql
-- osquery 5.12.1/Linux；只读当前可见套接字和进程。
-- protocol=6 对应 TCP；port>0 排除没有传输层端口的记录。
SELECT l.address, l.port, l.pid, p.path, p.cmdline
FROM listening_ports AS l
-- LEFT JOIN 保留进程在采集期间退出、或进程详情不可读的端口记录。
LEFT JOIN processes AS p ON p.pid = l.pid
WHERE l.protocol = 6 AND l.port > 0
ORDER BY l.port, l.address, l.pid;
```

0.0.0.0/:: 表示绑定通配地址；对外可达性还取决于网络命名空间、路由、防火墙和转发规则。读取范围受运行账户和 /proc 挂载限制影响；这是快照查询，无法还原已退出的监听者。

官方依据：[5.12.1 listening_ports 表定义](https://github.com/osquery/osquery/blob/5.12.1/specs/listening_ports.table)、[同版本 processes 表定义](https://github.com/osquery/osquery/blob/5.12.1/specs/processes.table)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

查询用于 Linux 上的 osquery 5.12.1，读取当前主机表，范围受执行权限约束。SELECT 只返回只读快照。

预期返回 TCP 监听地址、端口、PID，以及可取得的路径和参数。本次未执行 SQL。

## 本地参考原文

- [osquery512监听端口表定义：全文](../../参考资料/引用原文/osquery512监听端口表定义/原文.txt)
- osquery进程表：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/osquery进程表/原文.table`；许可未核实，未公开分发。
