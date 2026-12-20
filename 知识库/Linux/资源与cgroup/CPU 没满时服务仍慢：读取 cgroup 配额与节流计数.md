# cgroup CPU 配额与节流

```bash
# 路径由管理员从服务归属确认；服务重建 cgroup 后累计计数可能重置。
cg=/sys/fs/cgroup/system.slice/demo.service
# 两列为每个周期允许消耗的 CPU 时间和周期长度，单位都为微秒。
cat "$cg/cpu.max"
# usage_usec、user_usec、system_usec 是累计 CPU 时间；启用 CPU controller 后才有相应节流统计。
cat "$cg/cpu.stat"
```

例如 cpu.max 为 50000 100000，表示每 100 ms 周期可消耗总计 50 ms CPU 时间，约为半个 CPU 的带宽；多个线程共享预算，并行执行可能更早耗尽配额。max 100000 表示本层不设带宽限制，仍可能受祖先限制。cpu.weight 是与活跃兄弟竞争时的相对份额，不能代替硬配额。

对同一个 cgroup 采样两次，计算 nr_throttled、nr_periods、throttled_usec 的增量，再看节流是否发生在延迟窗口内。这些指标不能直接换算成每个请求损失的时间。还要检查祖先配额、CPU 亲和性和调度类别；这里的解释适用于普通公平调度任务，不能直接套用到实时调度。

来源：[Linux 6.12 cgroup v2 — CPU Interface Files](https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html#cpu-interface-files)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用，需要 cgroup v2 cpu controller 和 coreutils/cat。说明依据 Linux 6.12 文档，限定普通公平调度服务；Ubuntu 24.04 / Debian 12 启用统一层级后，可读取实际存在的字段。比较时须使用稳定的 cgroup 路径和两个相邻时间窗的样本。

命令只读配额和计数，不设置 CPU 限制或发起负载。预期取得 CPU 带宽配置和累计节流字段，供时间窗相关分析；本次未实测。

## 本地参考原文

- Linux控制组第二版：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux控制组第二版/原文.html`；许可未核实，未公开分发。
