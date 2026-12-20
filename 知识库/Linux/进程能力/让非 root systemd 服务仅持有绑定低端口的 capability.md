# 非 root 服务的低端口权限

以下是已有 demo.service 的 drop-in 内容，程序和 demo 用户必须预先存在。仅适用于确实需要直接绑定低端口、且其网络命名空间仍把该端口视作特权端口的服务。

```ini
[Service]
# 使用专用静态用户；该用户的补充组也须检查，避免从组权限获得无关访问。
User=demo
# 空赋值清除主 unit 和前序 drop-in 累加的集合；随后只保留绑定特权端口这一项。
CapabilityBoundingSet=
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
# BoundingSet 自身不负责给普通用户程序授予能力；ambient 在执行普通程序时传递所需能力。
AmbientCapabilities=
AmbientCapabilities=CAP_NET_BIND_SERVICE
# 阻止后续 exec 通过 setuid/setgid 或文件 capability 获得额外权限；不撤销已有 ambient。
NoNewPrivileges=yes
```

CAP_NET_BIND_SERVICE 只针对 Internet 特权端口，不授予修改路由、防火墙或使用原始套接字的权限。Linux ambient 集合要求内核 >=4.3，对应 systemd 设置自 229 提供。程序实际 bind 到哪个地址，以及是否发起出站连接，不由这段配置控制。

合并前须检查已有 ExecStart：+ 特权前缀会改变限制的适用范围。不要自动执行 daemon-reload 或重启。需要回退时，移除本次 drop-in，并在批准的窗口重新加载和重启服务。

来源：[systemd.exec — CapabilityBoundingSet=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#CapabilityBoundingSet=)、[AmbientCapabilities=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#AmbientCapabilities=)、[NoNewPrivileges=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#NoNewPrivileges=)；[capabilities(7) — Thread capability sets](https://man7.org/linux/man-pages/man7/capabilities.7.html#DESCRIPTION)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

适用于 Linux >=4.3、systemd >=229，以及 Ubuntu 24.04 / Debian 12 的系统服务管理器。须预先创建 demo 服务账户和 unit，并确认服务确实需要低端口，Exec 命令没有 + 特权前缀；将片段作为已有服务的 drop-in 使用。

配置激活后会改变服务 UID 和能力集合，可能使原有管理操作失败。预期服务以 demo 身份运行并只保留所列能力，能否绑定成功仍取决于程序和其他内核策略。本次只提供配置，未部署或实测。

## 本地参考原文

- Linux能力权限：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux能力权限/原文.html`；许可未核实，未公开分发。
- [systemd服务执行环境：全文](../../参考资料/引用原文/systemd服务执行环境/原文正文.md)
