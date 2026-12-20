# 读取进程安全字段

```bash
# 用同一 PID namespace 中已确认属于目标服务的 PID 替换 1234；进程退出或 PID 重用会令快照失效。
pid=1234
# ^ 锚定字段名；冒号防止模糊匹配。只读文件，不访问目标内存。
grep -E '^(Uid|Gid|Groups|NSpid|Cap(Inh|Prm|Eff|Bnd|Amb)|NoNewPrivs|Seccomp|Seccomp_filters):' "/proc/$pid/status"
```

Uid/Gid 的四列依次为 real、effective、saved set、filesystem ID，Groups 列出补充组。NSpid 从挂载当前 procfs 的 PID namespace 视角向内列出编号，因此当前视图未必能显示宿主 PID。

CapEff 是当前权限检查使用的能力位图，CapPrm 是可启用范围，CapInh 参与 exec 继承，CapBnd 限制 exec 时获取的能力，CapAmb 在执行非特权程序时传递。能力属于线程状态，检查多线程进程时，还须读取 /proc/PID/task/TID/status。即便 CapEff=0，进程仍可能通过用户、组权限和已打开的 FD 访问资源。

NoNewPrivs=1 阻止 exec 获得新特权，不会撤销已有权限。Seccomp 的 0/1/2 分别表示未启用、strict 和 filter；Seccomp_filters 是过滤器数量，不是拦截次数。文件读不到时应保留失败原因，可能是 hidepid、ptrace 检查或目标已消失。

来源：[proc_pid_status(5) — DESCRIPTION](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html#DESCRIPTION)；[capabilities(7) — Thread capability sets](https://man7.org/linux/man-pages/man7/capabilities.7.html#DESCRIPTION)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令在 Bash 中运行，依赖 grep 和 procfs，输入为目标 PID，并要求具有读取其 procfs 状态的授权。字段有版本限制：NSpid >=Linux 4.1；CapAmb >=4.3；NoNewPrivs 字段 >=4.10；Seccomp_filters >=5.9。旧内核缺少字段时应按版本解释。

命令只读状态快照，不修改目标进程。预期输出存在且可读的安全字段；字段缺失与访问被拒绝要分别判断。本次未读取 Linux 进程。

## 本地参考原文

- Linux能力权限：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux能力权限/原文.html`；许可未核实，未公开分发。
- Linux进程状态文件：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux进程状态文件/原文.html`；许可未核实，未公开分发。
