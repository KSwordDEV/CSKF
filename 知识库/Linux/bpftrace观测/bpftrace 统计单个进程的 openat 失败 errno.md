# 聚合 openat 的失败返回

版本核对提醒：下面保留了原有示例和注释，但 pid 过滤的命名空间解释与[库内迁移指南](bpftrace%20迁移指南：版本相关语法与行为差异/原文.md) 有差异。指南说明 0.24 的 pid/tid 不再默认取初始命名空间值，并提供 pid(init)/tid(init) 保留旧行为。本次未改代码或验证过滤行为；附加前须按实际安装版本确认目标编号，不能仅凭本卡的旧注释填写。

```bash
# 仅用于宿主初始 PID namespace 内获准的 Linux 观测会话；1234 换成目标在该 namespace 中的 TGID。
# pid 来自 bpf_get_current_pid_tgid，不自动转换为观察者的容器 PID；sudo 不改变此映射。
# 容器本地 PID 不能直接用于此过滤；须先核对宿主 TGID 映射，未核对则停止附加。
# -lv 只列探针字段，先确认 sys_exit_openat 确实存在且有 ret 字段；不运行目标程序。
bpftrace -lv 'tracepoint:syscalls:sys_exit_openat'
# -e 传入脚本文本；$1 取末尾 1234，pid 对进程的全部线程生效，不自动追踪后代进程。
# ret<0 是内核返回的负 errno；取负数作为聚合键。count() 用适合并发计数的 map 类型，避免 @x++ 丢更新。
sudo bpftrace -e '
tracepoint:syscalls:sys_exit_openat /pid == $1 && args.ret < 0/ {
  @failed_errno[-args.ret] = count();
}
// interval 在启动后约十秒请求退出；exit 异步处理，最终由运行时输出非空 map。
interval:s:10 { exit(); }
' 1234
```

常见键 2/13 分别对应 ENOENT/EACCES，具体含义仍以目标架构的 errno 定义为准。服务尝试读取可选配置文件时，ENOENT 可能是正常现象。统计只覆盖 openat，不含 open、openat2、io_uring 等路径，因此不是全部文件访问失败次数。

数据在内核按 errno 聚合，不采集路径和文件内容。加载 BPF 会占用资源并带来观测开销；探针缺失、权限受限或附加失败都应保留为错误，不能记成零次。

来源：[bpftrace 0.24 — Arguments / tracepoint](https://bpftrace.org/docs/release_024/language#tracepoint)；[count](https://bpftrace.org/docs/release_024/stdlib#count)、[exit](https://bpftrace.org/docs/release_024/stdlib#exit)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令使用 Bash 和 bpftrace 0.24 的 args.ret 语法，需要 sudo 或获准的 BPF 权限、syscalls tracepoint 及可用的 tracefs。建议在 Linux 6.1/6.8/6.12 上核对，并现场用 -lv 检查字段。Ubuntu 24.04 / Debian 12 的默认包可能更旧，应查已安装版本的文档。

观测会话限定在宿主初始 PID namespace，输入为核对过映射的宿主 TGID 和限时观测授权。不能直接填容器本地 PID，未核对映射时不要附加。命令会加载只读观测 BPF 程序并使用计数 map，退出后释放。

预期约十秒后输出各 errno 的失败次数；没有事件时可能不输出 map。本次未加载 BPF，也未执行探针。

## 本地参考原文

- [bpftrace标准库：全文](../../参考资料/引用原文/bpftrace标准库/原文.html)
- [bpftrace语言参考：全文](../../参考资料/引用原文/bpftrace语言参考/可读原文.md)
