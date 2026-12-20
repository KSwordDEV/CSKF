# cgroup v2 内存事件

```bash
# 替换成管理员已确认的服务 cgroup 路径；不要从不可信文本拼接路径。
cg=/sys/fs/cgroup/system.slice/demo.service
# current 的字节数包含后代；high 为回收/节流阈值，max 为硬边界；max 字符串表示未设该层上限。
for field in memory.current memory.high memory.max memory.events memory.events.local; do
  printf '\n%s\n' "$field"
  cat "$cg/$field"
done
```

high 计数增长，说明越过 memory.high 并触发了直接回收或节流；单独越过 high 不会触发 OOM killer，极端情况下用量仍可超出。max 统计逼近或超过硬边界的情形，oom 统计符合其条件的分配失败，oom_kill 则记录属于这个 cgroup 的进程被任意 OOM killer 杀死的次数。因此，oom 增长不一定发生了杀进程，oom_kill 增长也不能单独证明原因是本层 max。

memory.events 默认包含后代事件，memory.events.local 只统计本层；memory_localevents 挂载选项会改变前者的语义。判断当前故障应采样两次，比较同名键的差值，不能直接使用开机以来的累计值。限制逐层生效，必要时还须检查祖先的 high/max。当前用量较低不代表此前没有峰值；读取各文件时数据仍在变化，不能把它们当成原子快照。

来源：[Linux 6.12 cgroup v2 — Memory Interface Files](https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html#memory-interface-files)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令使用 Bash 和 coreutils/cat，要求已挂载 cgroup2，且目标非 root cgroup 已暴露 memory controller。字段语义依据 Linux 6.12；Ubuntu 24.04 默认内核 6.8 / Debian 12 默认 6.1 上应检查文件是否存在及挂载选项，不能套用 cgroup v1 字段。

这是只读查询，不降低内存上限，也不构造内存压力。预期取得限制、用量和累计事件键值；判断增量至少需要两次采样。本次未采样或压测。

## 本地参考原文

- Linux控制组第二版：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux控制组第二版/原文.html`；许可未核实，未公开分发。
