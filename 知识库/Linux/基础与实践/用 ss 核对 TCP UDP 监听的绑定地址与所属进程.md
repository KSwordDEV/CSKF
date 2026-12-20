# 当前网络命名空间中的监听套接字

```bash
# -l 只显示监听/接收端点；-n 保留数值地址与端口，不解析服务名；-t/-u 选 TCP/UDP；-p 显示可见的进程信息。
# 读取其他用户的进程归属可能需要提升读取权限；无进程字段不能解释成无所属进程。
ss -lntup
# 只查看 TCP 本地端口 8080；sport 是本地/源端口，单引号保护过滤表达式免受 shell 解释。
ss -lntp 'sport = :8080'
```

Local Address:Port 是本地绑定地址；127.0.0.1 和 ::1 限定对应回环地址，0.0.0.0 或 [::] 是相应地址族的通配绑定。IPv6 通配是否同时接受 IPv4 与套接字 IPV6_V6ONLY 等条件有关。UDP 常见状态为 UNCONN，没有 TCP 的 LISTEN 握手语义。

命令默认只查看当前 net namespace。宿主没有显示某容器的监听时，应先核对 /proc/PID/ns/net，不能直接判断容器没有监听。外部能否访问还取决于网络 ACL、防火墙、路由、NAT 和代理，监听清单本身不能证明连通。示例不连接端口，也不修改防火墙。

来源：[ss(8) — OPTIONS，-l/-n/-p/-t/-u；FILTER，sport](https://man7.org/linux/man-pages/man8/ss.8.html#OPTIONS)；[ss(8) — FILTER](https://man7.org/linux/man-pages/man8/ss.8.html#FILTER)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令在 Bash 中使用 Linux iproute2/ss。Ubuntu 24.04 / Debian 12 自带的 ss 支持所列基本参数；网页核对于 2026-12-20，未固定上游提交。输入是当前网络命名空间，也可按本地服务端口筛选。

命令只读套接字清单，不建立连接。预期输出当前 net namespace 的 TCP/UDP 端点及有权读取的进程归属；本次未运行命令或进行扫描。

## 本地参考原文

- Linux套接字查看工具：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux套接字查看工具/原文.html`；许可未核实，未公开分发。
