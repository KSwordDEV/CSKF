# systemd 系统调用过滤

```ini
[Service]
# 防止通过其他 ABI 调用未被预期覆盖的接口；只支持本机 ABI 的服务才使用。
SystemCallArchitectures=native
# 无 ~ 前缀表示允许列表；@system-service 是 systemd 定义的常见服务调用集合，随 systemd 版本演变。
# 空赋值先清除之前的过滤配置；这是配置设计示例，合并时须重新审查原有策略。
SystemCallFilter=
SystemCallFilter=@system-service
# 被过滤的调用返回 EPERM，便于应用显式处理；默认的终止行为被此项改变。
SystemCallErrorNumber=EPERM
# 阻止 exec 引入额外权限；不保证所有获准系统调用都无危险。
NoNewPrivileges=yes
```

依赖 mount、内核模块、特定调试接口或其他未列调用的应用可能出现新错误。部署前，应在同版本 Sandbox 中检查启动、正常请求、退出和升级路径；native 也可能使 64 位宿主上的 32 位 helper 失效。

用 systemd-analyze syscall-filter @system-service 查看本机允许集合。systemd-analyze security 给出的是静态分数，不能证明进程已启用过滤；/proc/PID/status 中的 Seccomp=2 也不能说明具体允许了哪些调用。需要回退时，只撤销本次过滤 drop-in，并在安排好的窗口重启。

来源：[systemd.exec — SystemCallFilter=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#SystemCallFilter=)、[SystemCallErrorNumber=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#SystemCallErrorNumber=)、[SystemCallArchitectures=](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#SystemCallArchitectures=)；[proc_pid_status(5) — Seccomp](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html#DESCRIPTION)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

示例以 systemd >=247 为基线，面向 Ubuntu 24.04 / Debian 12 的普通后台服务。Linux 须启用 CONFIG_SECCOMP、CONFIG_SECCOMP_FILTER，CPU 架构和 systemd 构建也须支持 seccomp；另需准备同版本回归环境。

激活后，预期兼容的服务只能使用允许集合内的系统调用，其他调用返回 EPERM。这可能改变应用的错误处理路径。本次未部署配置、运行服务或验证兼容性。

## 本地参考原文

- [systemd服务执行环境：全文](../../参考资料/引用原文/systemd服务执行环境/原文正文.md)
- Linux进程状态文件：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux进程状态文件/原文.html`；许可未核实，未公开分发。
