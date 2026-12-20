# 观察 execve 请求入口

版本核对提醒：下面保留了原有示例和注释，但其中对 pid 命名空间的解释与[库内迁移指南](bpftrace%20迁移指南：版本相关语法与行为差异/原文.md) 有差异。指南说明 0.24 的 pid/tid 不再默认取初始命名空间值，并提供 pid(init)/tid(init) 保留旧行为。本次没有改代码或验证差异，使用前须按实际安装版本复核输出 PID 的含义。

```bash
# 仅用于宿主初始 user/PID namespace 内获准的观测会话。
# 先列出字段；必须确认 filename 在此内核的 sys_enter_execve 探针中存在。
bpftrace -lv 'tracepoint:syscalls:sys_enter_execve'
# 1001 换成批准观察的用户在初始 user namespace 中的真实 UID；uid 来自 bpf_get_current_uid_gid。
# uid 不自动按观察者的用户 namespace 重映射，且不是 effective UID；须在宿主侧核对映射，未核对则不附加。
# 输出 pid 为初始 PID namespace 中的 TGID，不是容器本地 PID。
# -e 的脚本用单引号保护 $1；filename 为请求路径，str() 读取有限长度字符串。
sudo bpftrace -e '
tracepoint:syscalls:sys_enter_execve /uid == $1/ {
  printf("pid=%d uid=%d comm=%s file=%s\n", pid, uid, comm, str(args.filename));
}
// 窗口保持短小，避免长期输出命令路径；退出请求由运行时异步处理。
interval:s:10 { exit(); }
' 1001
```

探针记录的是 execve 调用入口。调用可能因权限不足、文件不存在或格式错误而失败；comm 仍是调用瞬间的旧任务名，file 可能是相对路径，也可能被字符串长度上限裁剪。要确认执行成功，应另取 sched_process_exec 等成功路径事件并核对字段。此处不覆盖 execveat。

示例不读取 argv、envp，但请求路径仍可能含项目名或用户信息，保存和分享时要按观测范围脱敏。printf 异步输出可能丢事件，需检查工具的丢失提示，不能把缺记录解释为没有执行。

来源：[bpftrace 0.24 — Arguments、Command Line Parameters](https://bpftrace.org/docs/release_024/language#arguments)、[tracepoint](https://bpftrace.org/docs/release_024/language#tracepoint)、[exit](https://bpftrace.org/docs/release_024/stdlib#exit)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 bpftrace 0.24，需要获准的 BPF 权限和 syscalls:sys_enter_execve 探针。建议以 Linux 6.x 为观测基线，仍须用 -lv 核对实际字段；发行版自带软件包不一定是 0.24。

示例只用于宿主初始 user/PID namespace。输入是已在宿主侧核对映射的真实 UID 和限时观测授权，不能填 effective UID 或未经映射的容器 UID；未核对映射时不要附加。命令会附加观测程序、输出请求路径，不修改目标进程。

预期在约十秒的窗口内打印指定 UID 的 execve 尝试，但不能据此证明执行成功。本次未运行命令，也未采集真实进程事件。

## 本地参考原文

- [bpftrace语言参考：全文](../../参考资料/引用原文/bpftrace语言参考/可读原文.md)
- [bpftrace标准库：全文](../../参考资料/引用原文/bpftrace标准库/原文.html)
