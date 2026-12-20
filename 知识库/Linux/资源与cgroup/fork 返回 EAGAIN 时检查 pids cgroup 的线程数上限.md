# pids controller 与创建线程失败

```bash
# 使用已确认的服务 cgroup；不要为了复现执行 fork bomb。
cg=/sys/fs/cgroup/system.slice/demo.service
# pids.current 按内核 task/TID 计数，含后代，应用的线程也占配额。
cat "$cg/pids.current"
# pids.max 是该层限制；字符串 max 表示本层无限制，祖先仍可能限制。
cat "$cg/pids.max"
# max 事件为由于 pids 限额导致创建失败的累计计数；需取故障窗口增量。
cat "$cg/pids.events"
```

pids controller 通过 fork/clone 拒绝新增 task，错误为 EAGAIN。组织性迁移和下调限制可能让 current 大于 max，不能因此认定内核未执行限制。多个子 cgroup 的创建还可能一起撞到祖先 max；应逐层核对限额与事件。

EAGAIN 也可能来自用户资源限制或全局进程/线程限制，不能只凭错误码归因。事件计数没有增长时，先检查 cgroup 是否仍是目标当前归属、采样是否覆盖故障时间窗，以及能否看到相关祖先。较新内核可能提供 pids.events.local 或 pids_localevents 语义，应查本机版本文档，不能把这里的 6.12 字段解释套到未知版本。

来源：[Linux 6.12 cgroup v2 — PID / PID Interface Files](https://docs.kernel.org/6.12/admin-guide/cgroup-v2.html#pid)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Bash、coreutils/cat 和 cgroup v2 pids controller，输入为服务的 cgroup 路径及 fork/clone 失败时间窗。字段和行为依据 Linux 6.12；Ubuntu 24.04 / Debian 12 的统一层级须确认实际启用的控制器，较新内核的语义需另行复核。

查询只读，不制造新进程压力。预期取得 task 计数、上限和失败事件，供核对 EAGAIN 的发生时间；本次未实际制造创建失败。

## 本地参考原文

- Linux控制组第二版：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux控制组第二版/原文.html`；许可未核实，未公开分发。
