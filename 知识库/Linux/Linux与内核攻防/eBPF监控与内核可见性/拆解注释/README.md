# 拆解注释目录说明

本目录是 eBPF 监控与内核可见性专题的逐段中文注释。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：代码块是上游原文节选（标题标出源行范围），`// ...` 表示删去的中间行；代码块外的段落是补写说明。上游原文与中文补写分文件保存。只做静态阅读，未编译、未加载任何 BPF 程序。

## 篇目与对应上游

| 篇目 | 主题 | 上游原文文件（相对 `上游原文/`） | 关键行号（节选） |
| --- | --- | --- | --- |
| [01-linux-bpf系统调用-ringbuf与写用户内存helper.md](01-linux-bpf系统调用-ringbuf与写用户内存helper.md) | `bpf()` 系统调用入口与命令分发、ID 枚举的权限与返回、加载权限分层、验证器权限分水岭、`bpf_probe_write_user` 实现与加载警告、`bpf_override_return`、ring buffer reserve/commit、BPF LSM 白名单与 GPL 门槛 | `linux/kernel/bpf/syscall.c`、`linux/include/uapi/linux/bpf.h`、`linux/kernel/bpf/verifier.c`、`linux/kernel/trace/bpf_trace.c`、`linux/kernel/bpf/ringbuf.c`、`linux/kernel/bpf/bpf_lsm.c` | `syscall.c:5758-5761`、`4274-4298`、`2691-2707`；`bpf.h:922-940`；`verifier.c:22330-22337`；`bpf_trace.c:156-170`、`326-349`、`360-369`；`ringbuf.c:408-468`、`543-562`；`bpf_lsm.c:120-135` |
| [02-bad-bpf-pidhide-getdents64目录项改写.md](02-bad-bpf-pidhide-getdents64目录项改写.md) | bad-bpf `pidhide`：map 结构、`sys_enter/sys_exit_getdents64` 保存与遍历缓冲区、匹配目标 PID 目录项、改写前一项 `d_reclen` 覆盖目标、ring buffer 事件；同仓库 `sudoadd`/`exechijack`/`writeblocker` 手法对照 | `bad-bpf/src/pidhide.bpf.c`、`bad-bpf/src/common.h` 等 | `pidhide.bpf.c:11-48`、`51-58`、`67-89`、`91-161`、`163-211`；`sudoadd.bpf.c:180-203`；`exechijack.bpf.c:19`、`53`；`writeblocker.bpf.c:19` |
| [03-nysm-隐藏bpf对象-审计日志与pid.md](03-nysm-隐藏bpf对象-审计日志与pid.md) | nysm：隐藏 eBPF 程序/map/link ID 的加载-枚举两段式、`sys_enter/sys_exit_bpf` 改写 `next_id`、`audit_log_end` 与 `recvfrom` 清审计记录、`alloc_pid`/`free_pid` 与 `getdents64` 隐藏新 PID、命名空间自豁免与局限 | `nysm/src/nysm.bpf.c`、`nysm/README.md` | `nysm.bpf.c:6-8`、`248-257`、`259-270`、`288-311`、`313-341`、`343-381`、`383-476`、`491-565`、`582-700`；`README.md:30-54` |
| [04-tetragon-通用kprobe与lsm观测流水线.md](04-tetragon-通用kprobe与lsm观测流水线.md) | Tetragon 通用观测程序：kprobe/LSM/fentry 的 `PROG_ARRAY` tail-call 流水线、段名宏、`raw_tracepoint/sys_execve` 两级 tail call 与限速、进程参数读取、与恶意用法的对照 | `tetragon/bpf/process/bpf_generic_kprobe.c`、`bpf_generic_lsm_core.c`、`bpf_generic_fentry.c`、`bpf_generic_tracepoint.c`、`bpf_execve_event.c`、`bpf_process_event.h` | `bpf_generic_kprobe.c:30-52`、`57-65`、`67-94`；`bpf_generic_lsm_core.c:30-61`；`bpf_execve_event.c:25-80`；`bpf_generic_tracepoint.c:181-182`；`bpf_process_event.h:22-62` |
| [05-triplecross-XDP触发器与execve劫持.md](05-triplecross-XDP触发器与execve劫持.md) | TripleCross：XDP 收包匹配魔术串触发命令、ring buffer 回传用户态、execve 改写 filename、TC egress 改包、与防守侧对照 | `triplecross/src/ebpf/kit.bpf.c`、`include/xdp/backdoor.h`、`include/bpf/exec.h`、`include/bpf/tc.c` | `kit.bpf.c:65-87`、`91-109`；`backdoor.h:13-48`；`exec.h`（`handle_tp_sys_enter_execve` 约 40-90、注释 147）；`tc.c:23-24`、`124-145` |

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体结构，再按主题选读本目录篇目；观测面、auditd 字段与检测方向见 [检测映射.md](../检测映射.md)。
- 行号对应固定提交，不复用上游当前 `HEAD`；原文与中文补写分文件保存，需要核对原文时打开 `上游原文/<来源>/<路径>`。
- 笔记中的“未编译、未加载”适用于本目录全部篇目；其中的检测与对抗效果均为静态阅读得出的推理，不作本机实测结论。

<!-- kb-navigation:start -->

- [01-linux-bpf系统调用-ringbuf与写用户内存helper.md](01-linux-bpf系统调用-ringbuf与写用户内存helper.md)
- [02-bad-bpf-pidhide-getdents64目录项改写.md](02-bad-bpf-pidhide-getdents64目录项改写.md)
- [03-nysm-隐藏bpf对象-审计日志与pid.md](03-nysm-隐藏bpf对象-审计日志与pid.md)
- [04-tetragon-通用kprobe与lsm观测流水线.md](04-tetragon-通用kprobe与lsm观测流水线.md)
- [05-triplecross-XDP触发器与execve劫持.md](05-triplecross-XDP触发器与execve劫持.md)

<!-- kb-navigation:end -->
