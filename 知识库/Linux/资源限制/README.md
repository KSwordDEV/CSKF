# Linux 资源限制：ulimit、cgroup v2 与 systemd 配额

## 标题与范围

本目录整理 Linux 资源边界：进程级 rlimit、cgroup v2 控制器与 systemd 资源属性如何限制 CPU、内存、进程数、文件描述符与文件系统写入。重点在配额与计数器的读法、误配导致的服务拒绝服务，以及审计观测字段。

本文件为专题导览，正文拆解以库内既有材料与公开标准/文档名称为依据，不伪造未取得的上游原文；证据状态为 **文档核对**。

## 机制与材料拆解

### 进程级 rlimit

- `getrlimit(2)`/`setrlimit(2)` 管理 `RLIMIT_NOFILE`、`RLIMIT_NPROC`、`RLIMIT_AS`、`RLIMIT_CORE`、`RLIMIT_CPU` 与 `RLIMIT_FSIZE` 等；soft limit 可由进程提升到 hard limit，hard limit 只有特权进程可提高。
- 查看当前进程：`cat /proc/<PID>/limits`、`prlimit --pid <PID>`；shell 的 `ulimit` 只作用于当前与后续子进程，不改变已运行服务。
- systemd 可通过 `LimitNOFILE=`、`LimitNPROC=` 等 unit 属性设置服务 rlimit，`/etc/security/limits.conf` 经 `pam_limits` 作用于登录会话。

### cgroup v2 控制器

- CPU：`cpu.max`（quota/period，如 `100000 100000` 表示 1 核）、`cpu.weight` 与 `cpu.stat` 的 `nr_throttled`/`throttled_usec`；CPU 未跑满但服务变慢时先看节流计数。
- 内存：`memory.max`、`memory.high`、`memory.current`、`memory.stat`、`memory.events`（`high`、`oom`、`oom_kill`）；区分内存回收压力与真正 OOM 杀进程。
- 进程数：`pids.max` 与 `pids.current`；`fork()` 返回 `EAGAIN` 时检查是否触及 pids cgroup 上限，而非优先怀疑内存。

### systemd 与容器配额

- systemd 的 `CPUQuota=`、`MemoryMax=`、`MemoryHigh=`、`TasksMax=`、`IOReadBandwidthMax=` 会落到对应 cgroup 属性；用 `systemctl show <UNIT>` 与 `systemd-cgtop` 核对实际值。
- 容器运行时（Docker/Podman/containerd）把 `--cpus`、`--memory`、`--pids-limit` 映射到容器 cgroup；宿主审计需同时看容器运行时配置与节点 cgroup 层级。
- 配额不是安全边界本身：同一节点内未被限制的进程仍可争抢资源，DoS 防护需配合 QoS、监控与告警阈值。

## 相关库内材料

- [Linux 资源与 cgroup 实测笔记](../资源与cgroup/README.md)
- [systemd 诊断命令卡](../操作命令卡/systemd诊断.md)
- [Ubuntu 网络与参数加固](../主机加固/Ubuntu网络与参数加固/README.md)
- [Linux 主机权限与内核基线](../安全基线/Linux主机权限与内核基线/README.md)

## 检测观测与核对清单

| 观测源 | 字段/信号 | 误报边界 |
| --- | --- | --- |
| CPU 节流 | `cpu.stat` 的 `nr_throttled`、`throttled_usec`；systemd journal 中服务延迟告警 | 瞬时批处理任务短时节流属预期，需按持续窗口与业务 SLA 判断 |
| 内存压力/OOM | `memory.events` 的 `oom`/`oom_kill`、内核日志 `Out of memory`、`dmesg` 与容器退出码 137 | 节点级内存回收与单容器 OOM 需按 cgroup 路径归属区分 |
| 进程数上限 | `pids.current` 接近 `pids.max`、`fork: Resource temporarily unavailable`、systemd `TasksMax` 告警 | 短时并发构建/扫描会触顶，需结合历史基线与发布窗口 |

核对清单：

- [ ] 对关键服务读取 `/proc/<PID>/limits` 与 `prlimit`，确认 soft/hard 符合容量评估。
- [ ] 读取 cgroup 路径下 `cpu.max`、`cpu.stat`、`memory.max`、`memory.events`、`pids.max`。
- [ ] 用 `systemctl show` 核对 unit 配额与 `TasksMax`，并与运行时 cgroup 值交叉验证。
- [ ] 压测或故障演练前记录基线，演练后核对节流、OOM 与进程数计数器变化。
- [ ] 修改 rlimit/cgroup/systemd 配额后验证新会话与新启动服务，旧进程需重启生效。

## 判定顺序与常见误判

- 用 `ulimit -n` 在交互 shell 修改后认为 systemd 服务已生效，实际服务由 unit 属性或默认值决定。
- 只看 CPU 使用率而不看 `cpu.stat` 节流，把配额耗尽误判为代码性能问题。
- 把 `memory.high` 的回收压力与 `memory.max` 的 OOM 杀进程混为一谈。
- 把 `EAGAIN` 一律归因内存不足，忽略 pids cgroup 上限与线程数。

## 证据与记录建议

- 记录目标版本、操作系统/浏览器/引擎版本、配置来源与取得日期；版本差异标注「写卡时核对」。
- 观测结论区分「文档核对 / 静态摘录 / 来源报告 / 靶场实测」，未实际执行不写实测输出。
- 示例只使用 `<TARGET_IP>`、`<DOMAIN>`、`<PORT>`、`<USER>` 等尖括号占位符与回环/文档网段。
- 外部链接仅作来源定位，不自动抓取；失效来源注明「原文未取得」。
- 同一问题优先链接已有机制正文，避免在多个目录重复同一结论。
- 涉及检测规则时写清日志前提、字段名来源、覆盖范围与误报条件。
- ATT&CK ID 无把握处写「写卡时核对」，不猜编号。
- 本目录若与相邻专题重叠，优先更新机制正文并在审查记录登记，不静默删除唯一原件。
- 上游原文与自写导览分开保存；非 MIT 上游保留原许可并注明「独立归档，不并入自写 MIT 内容」。
- 本导览列出的字段、事件 ID 与默认取值按目标产品版本核对，未实测处以文档说明为准。
- 示例命令/配置只在隔离环境执行，先备份原配置并记录恢复方法。

## 目录状态与维护

目录状态：保留为 Linux 资源限制入口。与 [Linux/资源与cgroup](../资源与cgroup/README.md) 互补：前者收配额机制与检查方法，后者收敛具体实测笔记；不删除目录。

## 来源与许可

- 来源：本项目专题导览与方法核对，引用库内既有材料及公开规范/产品文档名称；未附新增上游原文，离线上游证据以所链既有目录为准。
- 取得时间：2026-12-24（本轮整理）。
- 许可：自写中文导览采用 MIT；所链库内文档与第三方上游原文各自沿用其原许可，非 MIT 上游独立归档、不并入自写 MIT 内容。
- 适用条件：面向离线检索与自有/授权环境核对；示例与占位符只使用回环、私网或文档网段，不写真实凭据、C2 地址或第三方目标。
- 证据状态：`文档核对`。
