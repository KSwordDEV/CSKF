# 只读核对 namespace 标识

```bash
# 两个 PID 必须都能由当前 procfs 看见；1 指当前视图的 PID 1，容器中未必是宿主 init。
a=1
b=1234
# 逐类比较；同一轮观察里的 type:[inode] 相同表示共享该类型 namespace。
for ns in user mnt pid net ipc uts cgroup; do
  printf '%s A=' "$ns"
  readlink "/proc/$a/ns/$ns"
  printf '%s B=' "$ns"
  readlink "/proc/$b/ns/$ns"
done
```

两个进程共享 net namespace，只能说明它们共享网络栈视图；mnt、user、pid 等仍要分别比较。namespace 销毁后，inode 可能被重用，跨时间比较时应同时记录进程启动身份和采样时间。

pid 链接表示进程当前所属的 PID namespace，pid_for_children 表示未来子进程所用的视图，两者可能不同。示例不调用 nsenter、setns 或 unshare。读取被拒绝和路径不存在都应记为错误，不能据此判定“已隔离”。

来源：[namespaces(7) — The /proc/pid/ns/ directory](https://man7.org/linux/man-pages/man7/namespaces.7.html#DESCRIPTION)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令使用 Bash、coreutils/readlink 和 procfs，输入为当前视图可见且有权读取 ns 链接的两个 PID。完整列表要求 Linux >=4.6，并启用相应 CONFIG_*_NS；pid_for_children 自 4.12 提供。示例面向 Ubuntu 24.04 / Debian 12。

命令仅读取 namespace 链接，不改变进程所属空间。预期每类输出两份类型及 inode 标识，供同一时点比较；本次未在 Linux 上执行。

## 本地参考原文

- Linux命名空间：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Linux命名空间/原文.html`；许可未核实，未公开分发。
