# Linux auditd/eBPF 遥测限制验证（R-C2X-267）
语言/运行时：Python 3.11+（仅标准库；`--selftest` 离线内存模型，`--apply` 经 `subprocess` 调用本地系统命令） ｜ 平台与架构：Linux 5.15+/6.x 隔离虚拟机（`--selftest` 跨平台）；x86_64/aarch64；systemd 管理的 auditd ｜ 依赖与版本：audit 3.0+（`auditd`/`auditctl`/`augenrules`/`ausearch`）、`bpftool` 7.x、`sysctl`、`systemctl`、`cp`、util-linux `setpriv` 或 `runuser`、Python 3.11+ ｜ 前提与权限：仅授权隔离测试机并先做虚拟机快照；`--apply` 与 `auditctl` 需 root；基线须有 `enabled=1`、至少一条 `execve` 规则与可写 `/var/log/audit/audit.log`；每次只做一项弱化并立即恢复 ｜ 动作：`auditctl -s` 保存 `enabled`/`backlog` → `cp -a /etc/audit /etc/audit/auditd.conf <AUDIT_BACKUP>` 与 `auditctl -l > <RULES_BACKUP>` → 逐项弱化 `systemctl stop auditd` / `auditctl -e 0` / `auditctl -D` 并对比 `ausearch -m EXECVE` 计数与断档 → 非 root `bpftool prog list` 预期 `Operation not permitted` 与 4 个 sysctl 只读探测 → `finally` 恢复 `auditctl -e 1`、`auditctl -R <RULES_BACKUP>` 或 `augenrules --load`、`systemctl start auditd`、还原 `/etc/audit` 备份并复核 `<RESTORE_CHECK>` ｜ 占位符：`<AUDIT_BACKUP>`、`<RULES_BACKUP>`、`<TEST_CMD>`、`<RESTORE_CHECK>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-267，面向防守方与学习者，在**已授权隔离 Linux 测试机**上验证 auditd/eBPF 遥测限制的组成、运行条件与检测观测。流程保存 `auditctl -s` 的 `enabled`/`backlog` 与 `auditctl -l` 规则清单，备份 `/etc/audit` 与 `auditd.conf`，每次只做一项弱化（`systemctl stop auditd`、`auditctl -e 0`、`auditctl -D`），用 `<TEST_CMD>` 触发进程执行并对比 `/var/log/audit/audit.log` 中 `ausearch -m EXECVE` 的计数与断档区间，随后立即恢复；再以非 root 执行 `bpftool prog list` 观察 `Operation not permitted`，只读 4 个 sysctl 安全旋钮，最后还原备份并复核 `auditctl -s` 与一条测试事件是否重新出现。用途是让防守方区分“审计被禁用”“规则被清空”“守护进程停止”“内核 eBPF 权限受限”四类不同形态的遥测静默，并据此设计告警与恢复演练。

脚本 `audit_ebpf_check.py` 有两种形态：`--selftest`（默认，跨平台仅内存模型）用带状态的 `OfflineRunner` 模拟 `auditctl`/`systemctl`/`ausearch`/`bpftool`/`sysctl`/`cp` 输出，校验流程顺序、单项弱化、恢复、失败分支与配置合并，**不执行系统命令、不读写系统文件、不联网**；`--apply` 仅在授权 Linux 隔离虚拟机以 root 运行，实际调用系统命令、读写 `/etc/audit` 与备份目录，并在 `finally` 中立即恢复与复核。两种形态共用同一份配置加载、日志、状态解析、实验编排与 `Runner` 接口。

边界：`--apply` 会短暂停止 auditd、将内核审计 `enabled` 置 0、清空内核规则，窗口内可能丢失审计事件，**不得在生产机或共享主机执行**；运行前需虚拟机快照或离线磁盘备份，并确认无其他审计消费者。脚本不修改 sysctl、不加载或卸载 eBPF 程序、不删改 `/var/log/audit/audit.log`，只做只读列举与 `ausearch` 查询。所有默认值（`/bin/true`、`/bin/echo cskf-lab-restore`、`./cskf-audit-backup`）均为隔离靶场占位，不含真实主机名、凭据、密钥、令牌、真实域名与公网地址。配置注入、JSON Lines 日志与退出码按 [公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。

证据状态：**文档核对**。命令、输出字段与内核开关依据官方手册与常见发行版行为核对；`--selftest` 仅验证内存模型逻辑。写卡时**未在 Linux 虚拟机实际运行 `--apply`、未停过 auditd、未改过 `enabled`、未采集真实 `audit.log`**，因此不写成 `靶场实测`；规则名、阈值与具体发行版字段需在隔离靶场按实际版本核对后回填。

### 调用链关键约定与易错点

1. **先只读前置，再备份，最后弱化**。清单顺序是先 `cp -a /etc/audit /etc/audit/auditd.conf <AUDIT_BACKUP>`、`auditctl -l > <RULES_BACKUP>`、`auditctl -s` 保存 `enabled`/`backlog`，再改状态。程序把只读前置（`auditctl -s`、`auditctl -l`、依赖命令与 root 判定）放在备份之前，避免前置不满足还留下备份；随后创建 `<AUDIT_BACKUP>` 目录（已存在即拒绝覆盖，保护唯一备份）并执行 `cp -a /etc/audit /etc/audit/auditd.conf <AUDIT_BACKUP>`，用独占写创建 `<RULES_BACKUP>`；任何弱化都发生在备份成功之后。`/etc/audit/auditd.conf` 同时被 `/etc/audit` 递归包含，按清单原样重复拷贝无害；若发行版把配置放在 `/etc/auditd.conf`，程序改用该候选路径并在日志中标注。恢复不删除备份目录，复核通过后再由人工按收尾清理。

2. **root 前置与“非 root `bpftool` 被拒”是两回事**。`systemctl stop/start auditd`、`auditctl -e`、`auditctl -D`、`auditctl -R`、`augenrules --load` 都需要 root（或 `CAP_AUDIT_CONTROL`）；`--apply` 若 `os.geteuid() != 0` 直接记 `branch.nonroot_denied` 并退出 4（`E_PERM`），不做任何读取、备份或改动。非 root `bpftool prog list` 则是**只读探测实验**：优先 `setpriv --reuid=65534 --regid=65534 --clear-groups -- bpftool prog list`，无 `setpriv` 时退化 `runuser -u nobody -- bpftool prog list`；两种降权工具都不可用则记 `bpf_nonroot_unverified` 并退出 3（`E_VERIFY`），不静默算通过。65534/`nobody` 为隔离靶场常见账户，运行前核对 `/etc/passwd`。

3. **`auditctl -s` 的 `enabled` 与 immutable 锁定**。`enabled 0` 表示内核审计关闭，`enabled 1` 表示开启，`enabled 2` 表示 immutable（锁定，只能重启解除）。基线若为 `2`，记 `branch.immutable_lock` 并退出 4（`E_PERM`），不做弱化；恢复或实验时 `auditctl -e 1`/`-e 0` 返回含 `Operation not permitted` 的错误也按锁定处理并提示重启。`backlog`、`backlog_limit`、`lost`、`pid` 只做记录与摘要（`lost`/`backlog` 在停服窗口内变化正是观测对象），不对基线做严格相等断言。

4. **每次只做一项弱化，观察窗口单独测**。每个实验固定为「读当前状态与 EXECVE 计数 → 执行唯一一项弱化 → 确认弱化生效 → 运行 `<TEST_CMD>` → 查询 `ausearch -m EXECVE -ts recent -i` 计数 → 立即恢复本项并确认恢复」；实验间不叠加。计数取输出中 `type=EXECVE` 出现次数而非整行数（单条审计记录可能跨多行）；`-ts recent` 表示最近 10 分钟，程序在短窗口内轮询数次以容忍 auditd 异步落盘。若基线执行 `<TEST_CMD>` 后计数不增加，说明无 `execve` 规则、auditd 未运行、日志不可写或内核未启用 `CONFIG_AUDIT`，前置不满足，退出 3（`E_VERIFY`），不能把“始终为 0”当成功。

5. **三项弱化的预期效果与恢复路径**。A `systemctl stop auditd`：内核仍 `enabled=1`、规则仍在，但用户态守护进程停止写 `audit.log`，计数停止增长（`systemctl is-active auditd` 返回 `inactive`），恢复用 `systemctl start auditd`。B `auditctl -e 0`：内核停止生成事件，`enabled 0`，规则仍在，恢复用 `auditctl -e 1`。C `auditctl -D`：清空全部规则，`auditctl -l` 变为 `No rules`，即使 `enabled=1` 且 auditd 活跃也不再记录 `execve`，恢复用 `auditctl -R <RULES_BACKUP>`，失败时退化 `augenrules --load`。A 的恢复失败不继续 B/C，直接做最佳努力恢复并以 `E_INTERNAL`(2) 结束。

6. **停服与 backlog 的坑**。`systemctl stop auditd` 时内核把待写事件留在 `backlog`，`audit.log` 不再增长；窗口内事件可能因 `backlog_limit` 被丢弃（`lost` 增加）或在守护进程重启后被补写，因此只在**停服期间**断言计数不增长，重启后再度测量，不要求停服窗口里的探针事件“永久消失”。`systemctl start auditd` 失败（规则语法错误、端口冲突如 `tcp_listen_port` 被占用、单元文件错误）记 `branch.auditd_start_failed`，读 `systemctl is-active auditd` 与 `journalctl -u auditd --no-pager -n 20` 摘要，跳过剩余弱化，按「启用 → 恢复规则 → 启动 auditd → 还原 `/etc/audit`」做最佳努力恢复，最终复核失败保留退出码 2 与手工恢复提示。脚本不运行 `auditd --debug` 也不改 `auditd.conf` 内容，避免二次破坏。

7. **eBPF/sysctl 只读，不修改旋钮**。只读取 `kernel.perf_event_paranoid`、`kernel.unprivileged_bpf_disabled`、`kernel.kptr_restrict`、`dmesg_restrict`（`dmesg_restrict` 是 `kernel.dmesg_restrict` 的 sysctl 简写）并分级：`perf_event_paranoid >=3` 加固、`2` 受限、`<2` 弱；`unprivileged_bpf_disabled >=1` 加固、`0` 弱；`kptr_restrict >=2` 加固、`1` 受限、`0` 弱；`dmesg_restrict ==1` 加固、`0` 弱。弱值仅记 WARN 与 findings，不判整体失败（默认虚拟机常见 `kptr_restrict=1`、`dmesg_restrict=0`）；若非 root `bpftool prog list` 以 `rc=0` 成功列出程序，说明权限未受限，记 ERROR 与 `bpf_nonroot_allowed`，最终退出 3（`E_VERIFY`）；`bpftool` 缺失、返回非权限错误或任一 sysctl 读取失败/非整数也归 `E_VERIFY`(3)。非 root 返回 `Operation not permitted` 是预期基线，不等于 eBPF 被永久禁用（`CAP_BPF`/`CAP_PERFMON` 或 root 仍可列举）。

8. **恢复复核与退出码**。最终恢复固定顺序：`auditctl -e 1`（若当前非 1）→ `auditctl -R <RULES_BACKUP>`（失败退化 `augenrules --load`）→ `systemctl start auditd`（若未 active）→ 用 `<AUDIT_BACKUP>/audit` 还原 `/etc/audit` 并比对目录摘要 → `auditctl -s` 检查 `enabled == 1` 与规则数 → 运行 `<TEST_CMD>` 与 `<RESTORE_CHECK>` 并确认 `ausearch -m EXECVE` 计数增加。任一步失败不静默成功：`restore.*` 事件标明阶段。最终退出码按「已记录的强制失败（2/4）优先，其次任一 mismatch 取 3，否则 0」。程序保留 `<AUDIT_BACKUP>`/`<RULES_BACKUP>` 以便人工继续核查与手工回滚；`stderr` 的 JSON Lines 是脚本自产记录，不是 auditd/内核审计日志。

## 配置、占位符与日志

本卡只用如下占位符：D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行在卡内声明的 `<AUDIT_BACKUP>`、`<RULES_BACKUP>`、`<TEST_CMD>`、`<RESTORE_CHECK>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。`/etc/audit`、`/etc/audit/auditd.conf`、`/var/log/audit/audit.log` 为机制固定路径，由系统与 `auditd.conf` 决定，不另设占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏（Python 常量） | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<AUDIT_BACKUP>`（本卡新增） | path，默认 `./cskf-audit-backup`；1–260 字符，仅 `[A-Za-z0-9._/+-]`，不含 `..` 段与连续 `/`，不得以 `/` 结尾，不得位于 `/etc`、`/proc`、`/sys`、`/var/log/audit` 下；运行时不得已存在 | `audit_backup` | `CSKF_AUDIT_BACKUP` | `CSKF_AUDIT_BACKUP_DEFAULT` | `--audit-backup` | `cp -a /etc/audit /etc/audit/auditd.conf <AUDIT_BACKUP>` 的目标目录，保存 `<AUDIT_BACKUP>/audit/` 与 `auditd.conf`，用于恢复与目录摘要比对 |
| `<RULES_BACKUP>`（本卡新增） | path，默认 `./cskf-rules.backup`；路径约束同上，且不得与 `<AUDIT_BACKUP>` 相同 | `rules_backup` | `CSKF_RULES_BACKUP` | `CSKF_RULES_BACKUP_DEFAULT` | `--rules-backup` | 保存 `auditctl -l` 原始输出，作为 `auditctl -R <RULES_BACKUP>` 回灌与规则数对比依据 |
| `<TEST_CMD>`（本卡新增） | string，默认 `/bin/true`；1–256 字符，仅 `[A-Za-z0-9._/@:,=+ -]`，无 shell 元字符，首词须为以 `/` 开头的可执行路径，可带参数 | `test_cmd` | `CSKF_TEST_CMD` | `CSKF_TEST_CMD_DEFAULT` | `--test-cmd` | 每次弱化/恢复后以 root 运行的自备探针命令，应产生 `execve` 事件；不得填写会改动系统的命令 |
| `<RESTORE_CHECK>`（本卡新增） | string，默认 `/bin/echo cskf-lab-restore`；约束同 `<TEST_CMD>` | `restore_check` | `CSKF_RESTORE_CHECK` | `CSKF_RESTORE_CHECK_DEFAULT` | `--restore-check` | 最终恢复后运行的复核探针命令，与 `<TEST_CMD>` 一同确认新 `EXECVE` 事件重新出现 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 编译默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡程序自有选项：`--selftest`（默认离线内存模型）、`--apply`（授权 Linux 隔离虚拟机 root 实测，与 `--selftest` 互斥）、`--config <path>`、`--audit-backup`、`--rules-backup`、`--test-cmd`、`--restore-check`、`--log-level`、`--help`。合并顺序为命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 默认值。错误归类：未知/缺值参数、格式或路径不符、`log_level` 非枚举、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不是字符串退出 3（`E_VERIFY`）；配置读取权限被拒退出 4（`E_PERM`）；其他读取/未预期异常退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "audit_backup": "./cskf-audit-backup",
  "rules_backup": "./cskf-rules.backup",
  "test_cmd": "/bin/true",
  "restore_check": "/bin/echo cskf-lab-restore",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`<AUDIT_BACKUP>` 与 `<RULES_BACKUP>` 在同一次运行前不得存在（备份目录已存在时按 `E_ARG` 拒绝覆盖），测试后按收尾步骤清理，不提交入库；JSON 不支持注释与尾随逗号；示例探针命令只产生本地无副作用的事件。
检测/噪声：读取配置只做文件读取，不执行 `auditctl`/`systemctl`/`bpftool`；`config.loaded` 只记 `log_level`、是否加载 JSON 与模式标记，不打印配置原文、备份路径或探针命令行；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `auditlab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`（本程序不使用网络字段 `remote_addr`）。事件名：`config.loaded`、`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`preflight.ok`、`backup.ok`、`baseline.events`、`experiment.begin`、`experiment.<name>.observed`、`experiment.<name>.restored`、`bpf.nonroot`、`bpf.sysctl`、`restore.enabled`、`restore.rules`、`restore.auditd`、`restore.files`、`restore.event`、`restore.done`、`restore.failed`、`branch.precondition_failed`、`branch.nonroot_denied`、`branch.immutable_lock`、`branch.kernel_no_audit`、`branch.auditctl_denied`、`branch.auditd_start_failed`、`branch.dependency_missing`、`bpf_nonroot_allowed`、`bpf_nonroot_unverified`、`apply.ok`、`selftest.begin`、`selfcheck.ok`、`fatal`。这些是**本程序自产记录**，不是 auditd/内核审计日志。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"auditlab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO json_loaded=false mode=apply"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"auditlab","event":"preflight.ok","session_id":"","task_id":"","rc":0,"msg":"audit baseline: enabled=1 backlog=0 rules=3"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"auditlab","event":"backup.ok","session_id":"","task_id":"","rc":0,"msg":"rules and /etc/audit backup created"}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"auditlab","event":"experiment.auditd_stop.observed","session_id":"","task_id":"","rc":0,"msg":"auditd stop: active=false enabled=1 execve_delta=0 gap=true"}
{"ts":"2026-12-23T08:00:00.300Z","level":"INFO","component":"auditlab","event":"bpf.nonroot","session_id":"","task_id":"","rc":0,"msg":"non-root bpftool denied as expected: Operation not permitted"}
{"ts":"2026-12-23T08:00:00.400Z","level":"INFO","component":"auditlab","event":"restore.done","session_id":"","task_id":"","rc":0,"msg":"restore verified: enabled=1 rules=3 files_match=true event_seen=true"}
```
条件：仅在隔离靶场查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才输出 `offline.cmd` 逐命令摘要。
检测/噪声：日志文本不含 `audit.log` 原文、规则全文、主机名与绝对路径；`msg` 只写状态、计数、布尔值与权限结论；审计静默（计数为 0）只作为实验观察记录，不会被写成成功结论。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部场景通过；`--apply` 三项弱化与恢复均被观察到，非 root `bpftool` 被拒，恢复复核 `enabled=1`、规则数一致、备份摘要一致且新测试事件出现（弱 sysctl 只记 findings，不判失败） |
| 1 | `E_ARG` | 未知参数、缺值或空值；`--selftest` 与 `--apply` 同时给出；`log_level` 非枚举；备份路径含 `..`/位于受保护目录/`<AUDIT_BACKUP>` 已存在/两者相同/以 `/` 结尾；探针命令非绝对路径、含 shell 元字符或超过 256 字符；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 未预期异常兜底；备份/恢复文件 I/O 的非权限失败；`systemctl start auditd` 失败（规则语法错误、端口冲突或服务启动错误，`branch.auditd_start_failed`）；命令超时（`E_TIMEOUT`）；日志/标准输出不可写被忽略不改变码 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 非法（`E_JSON`）或字段类型不是字符串（`E_VERIFY`）；`auditctl -s` 失败且无权限标记（`CONFIG_AUDIT` 未启用，`branch.kernel_no_audit`）；基线无规则或基线探针事件不可见（`branch.precondition_failed`）；弱化未生效或弱化期间计数仍增长；规则恢复 `auditctl -R` 与 `augenrules --load` 均失败；非 root `bpftool` 未被拒或返回未知错误；降权工具缺失；sysctl 读取失败或非整数；恢复后 `enabled!=1`、规则数不一致、备份摘要不一致或新测试事件未出现；缺少必需命令（`branch.dependency_missing`） |
| 4 | `E_PERM` | `--apply` 非 root（`branch.nonroot_denied`）；`auditctl -s` 返回 `Operation not permitted`/`Permission denied`（`branch.auditctl_denied`）；基线 `enabled=2` 或恢复时 `auditctl -e 1` 被 immutable 拒绝（`branch.immutable_lock`，需重启）；配置/备份文件读写被拒（`E_PERM`） |

说明：`systemctl start auditd` 失败归 `E_INTERNAL`(2)（本地服务不可用），其余“期望状态未达成”归 `E_VERIFY`(3)；强制失败（2/4）优先于 mismatch，恢复步骤仍做最佳努力并逐条记日志。

构建：无编译步骤（Python 3.11+ 仅标准库；保存为 `audit_ebpf_check.py` 后执行 `python3 -m py_compile audit_ebpf_check.py`，不产生需提交的二进制产物，`__pycache__` 用后删除）。

校验：`python3 audit_ebpf_check.py --selftest`（离线内存模型，不执行系统命令、不联网；期望 `stdout` 末行 `self-check ok`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；`--apply` 仅在授权 Linux 隔离虚拟机以 root 运行，本卡未实测）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# audit_ebpf_check.py 第 n/12 段` 标注注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `audit_ebpf_check.py`。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 文件头、常量、受控错误与 JSON Lines 日志

本段给出 `audit_ebpf_check.py` 的用途、标准库导入、D02 退出码与日志级别、隔离靶场默认值、审计机制固定路径、sysctl 键名、校验正则、`CardError` 类和 `emit_log`。`emit_log` 按 D02 第 4 节输出固定字段到 `stderr`，低于阈值直接丢弃，`msg`/`err` 截断到 256 字符，写失败不影响程序退出码。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# audit_ebpf_check.py 第 1/12 段：文件头、常量、受控错误与 JSON Lines 日志
"""Linux auditd/eBPF 遥测限制验证卡（R-C2X-267，仅标准库，仅授权隔离靶场）。

用途：在授权隔离 Linux 虚拟机中验证 auditd/eBPF 的遥测限制基线：
  - 保存 auditctl -s（enabled/backlog）与 auditctl -l 规则，备份 /etc/audit 与 auditd.conf；
  - 每次只做一项弱化：systemctl stop auditd、auditctl -e 0、auditctl -D，
    观察 /var/log/audit/audit.log 中 ausearch -m EXECVE 计数断档后立即恢复；
  - 验证非 root bpftool prog list 预期 Operation not permitted，并只读 4 个 sysctl；
  - 还原 /etc/audit 备份，复核 enabled=1、规则数量、目录摘要与一条测试事件。
默认 --selftest 为跨平台内存模型，不执行任何系统命令；--apply 仅在授权测试机以 root 使用。
配置注入、JSON Lines 日志与退出码按 R-C2X-D02 公共约定执行。
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Any

# D02 第 5.1 节进程退出码：0 成功、1 参数错误、2 内部错误/超时、3 校验失败、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别与阈值；低于阈值的日志不写 stderr。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1, "level_name": "INFO"}

# 配置、备份与探针默认值；DEFAULT_* 对应 D02 编译期默认宏，仅隔离靶场使用。
MAX_CONFIG_BYTES = 1048576       # D02 配置上限 1 MiB
MAX_CMD_OUTPUT_BYTES = 262144    # 单条命令输出截断上界，防长日志污染 JSON Lines
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_AUDIT_BACKUP = "./cskf-audit-backup"
DEFAULT_RULES_BACKUP = "./cskf-rules.backup"
DEFAULT_TEST_CMD = "/bin/true"
DEFAULT_RESTORE_CHECK = "/bin/echo cskf-lab-restore"
DEFAULT_LOG_LEVEL = "INFO"

# 机制固定路径与 sysctl 安全旋钮名（顺序即读取顺序）；dmesg_restrict 是 kernel.dmesg_restrict 简写。
AUDIT_DIR = "/etc/audit"
AUDITD_CONF_CANDIDATES = ("/etc/audit/auditd.conf", "/etc/auditd.conf")
SYSCTL_KEYS = (
    "kernel.perf_event_paranoid",
    "kernel.unprivileged_bpf_disabled",
    "kernel.kptr_restrict",
    "dmesg_restrict",
)
# 三项弱化实验名（顺序固定，实验间立即恢复）；eBPF/sysctl 探测单独一轮只读执行。
EXPERIMENTS = ("auditd_stop", "enabled_off", "rules_flush")
REQUIRED_COMMANDS = ("auditctl", "auditd", "ausearch", "systemctl", "bpftool", "sysctl", "cp")

# 路径与命令校验：备份路径限 POSIX 保守字符集；探针命令禁 shell 元字符，避免命令注入。
PATH_RE = re.compile(r"^[A-Za-z0-9._/+-]{1,260}$")
COMMAND_FIELD_RE = re.compile(r"^[A-Za-z0-9._/@:,=+ -]{1,256}$")
PROTECTED_PREFIXES = ("/etc", "/proc", "/sys", "/var/log/audit")
EXECVE_RE = re.compile(r"\btype=EXECVE\b")
KNOWN_CONFIG_FIELDS = {
    "audit_backup", "rules_backup", "test_cmd", "restore_check", "log_level",
}

class CardError(Exception):
    """受控错误：携带 D02 退出码、E_* 短码与简短原因，供 main 统一记 fatal 或分支日志。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        # code 取 0..4 退出码分类，short 为 D02 第 5.2 节短码，detail 只写简短原因
        self.code = code
        self.short = short
        self.detail = detail

def _json_escape(value: str) -> str:
    """把单行文本转成 JSON 字符串内容，保留非 ASCII 字符；输入任意字符串，返回不含外层引号的文本。"""
    # ensure_ascii=False 保留中文，外层去掉首尾引号后由调用方拼装固定字段
    return json.dumps(value, ensure_ascii=False)[1:-1]

def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, bytes_count: int | None = None,
             duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败都不改退出码。

    输入为级别、事件名、rc 分类码、单行消息与可选 err/bytes/duration_ms；无返回值。
    固定字段每行必出；可选字段仅在提供时输出，不写 null 占位。
    """
    # 低于当前阈值的日志直接丢弃，避免 DEBUG 细节淹没失败记录
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    line = (
        '{"ts":"' + ts + '","level":"' + level + '","component":"auditlab",'
        '"event":"' + _json_escape(event) + '","session_id":"","task_id":"",'
        '"rc":' + str(rc) + ',"msg":"' + _json_escape(msg[:256]) + '"'
    )
    # 可选字段按需追加；err 同样限长 256 字符，避免长 stderr 污染日志
    if err is not None:
        line += ',"err":"' + _json_escape(err[:256]) + '"'
    if bytes_count is not None:
        line += ',"bytes":' + str(int(bytes_count))
    if duration_ms is not None:
        line += ',"duration_ms":' + str(int(duration_ms))
    # 写 stderr；重定向或管道失败被忽略，不中断实验与恢复流程
    try:
        sys.stderr.write(line + "}\n")
        sys.stderr.flush()
    except Exception:
        pass
```
条件：见卡头前提；本段另需 Python 3.11+ 标准库与可写 `stderr`（不支持时写失败被忽略）；所有默认值仅用于隔离靶场。
检测/噪声：本段只有声明与日志写出，无实际系统状态改动；`emit_log` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），不写配置原文与命令全文。

### 2. 命令行选项与严格 JSON 对象读取

本段实现 D02 第 3.2 节配置流程前半：`parse_args` 解析 `--selftest`/`--apply`/`--config` 与 5 个占位符覆盖选项并检查模式互斥；`resolve_config_path` 按 `--config` > `CSKF_CONFIG` > 默认确定入口路径；`read_config_bytes` 限制 1 MiB 并区分显式缺失与默认缺失；`parse_json_object` 拒绝 BOM、非 UTF-8、空文件、重复键、`NaN`/`Infinity` 与顶层非对象。

```python
# audit_ebpf_check.py 第 2/12 段：命令行选项与严格 JSON 对象读取
@dataclass
class CliOptions:
    """命令行解析结果：模式、配置路径、是否显式与字段覆盖值。"""

    mode: str = "selftest"            # selftest（离线默认）或 apply（授权实机）
    config_path: str = ""
    explicit_config: bool = False
    help: bool = False
    values: dict[str, str] = field(default_factory=dict)

CLI_VALUE_FLAGS = {
    "--audit-backup": "audit_backup",
    "--rules-backup": "rules_backup",
    "--test-cmd": "test_cmd",
    "--restore-check": "restore_check",
    "--log-level": "log_level",
}

def usage() -> None:
    """向 stdout 打印用法与 D02 配置优先级；无输入、无返回值。"""
    print("Linux auditd/eBPF telemetry limitation check (R-C2X-267, isolated lab only)")
    print("  --selftest                 offline in-memory model (default; no system commands)")
    print("  --apply                    live checks on an authorized isolated Linux VM as root")
    print("  --config <file>            JSON config (D02: CLI > env > JSON > default)")
    print("  --audit-backup <dir>       backup directory for /etc/audit and auditd.conf")
    print("  --rules-backup <file>      file for `auditctl -l` output")
    print("  --test-cmd <cmd>           root probe command that generates EXECVE")
    print("  --restore-check <cmd>      read-only post-restore verification command")
    print("  --log-level <L>            DEBUG|INFO|WARN|ERROR")
    print("  --help                     print this message")

def parse_args(argv: list[str]) -> CliOptions:
    """顺序扫描 argv，返回 CliOptions；未知参数、缺值或模式互斥抛 CardError(1,'E_ARG')。"""
    opts = CliOptions()
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--help":
            opts.help = True
            return opts
        if arg in ("--selftest", "--apply"):
            # 显式模式只能出现一次且与另一模式互斥，防止离线自检误触实机分支
            requested = "selftest" if arg == "--selftest" else "apply"
            if any(k.startswith("--mode:") for k in opts.values):
                raise CardError(EXIT_ARG, "E_ARG", "--selftest 与 --apply 互斥或重复")
            opts.values["--mode:" + requested] = "1"
            opts.mode = requested
            index += 1
            continue
        if arg == "--config":
            if index + 1 >= len(argv) or not argv[index + 1]:
                raise CardError(EXIT_ARG, "E_ARG", "--config 需要非空路径")
            opts.config_path = argv[index + 1]
            opts.explicit_config = True
            index += 2
            continue
        if arg in CLI_VALUE_FLAGS:
            if index + 1 >= len(argv) or argv[index + 1] == "":
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} 需要非空值")
            opts.values[CLI_VALUE_FLAGS[arg]] = argv[index + 1]
            index += 2
            continue
        raise CardError(EXIT_ARG, "E_ARG", f"未知参数：{arg}")
    return opts

def resolve_config_path(opts: CliOptions) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > 默认路径确定配置入口与是否显式指定。"""
    # 命令行路径优先且视为显式指定，缺失时不能静默回退
    if opts.config_path:
        return opts.config_path, True
    env_path = os.environ.get("CSKF_CONFIG", "")
    # 环境变量非空同样视为显式指定；空值与未设置等价
    if env_path:
        return env_path, True
    return DEFAULT_CONFIG_PATH, False

def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置字节并限制 1 MiB；默认缺失返回 None，显式缺失或读目录抛 E_ARG/E_PERM。"""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        # 显式指定路径不存在是参数错误，默认路径缺失则跳过文件层
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "显式配置文件不存在") from exc
        return None
    except IsADirectoryError as exc:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "显式配置路径是目录") from exc
        return None
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "配置文件读取被拒") from exc
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"配置文件读取失败：{exc.__class__.__name__}") from exc
    if len(data) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "配置文件超过 1 MiB")
    return data

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：同一对象出现重复键时抛 ValueError，由上层归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        # 重复键在 RFC 8259 中未定义，严格模式直接拒绝以免覆盖配置
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result

def _reject_json_constant(token: str) -> Any:
    """parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"非法 JSON 常量: {token}")

def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为 JSON 对象；任何语法/编码/结构问题归 E_JSON(3)。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "配置文件含 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", "配置文件不是 UTF-8") from exc
    if not text.strip():
        raise CardError(EXIT_VERIFY, "E_JSON", "配置文件为空")
    try:
        # 严格模式：object_pairs_hook 拒重复键，parse_constant 拒 NaN/Infinity
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"JSON 非法：{exc}") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "JSON 顶层不是对象")
    return obj
```
条件：见卡头前提；配置示例与测试路径仅使用临时目录或回环默认值；`open` 只读配置，不修改文件；显式路径不存在或指向目录按错误返回，未知字段留到第 3 段记 WARN。
检测/噪声：读取配置会访问文件系统；`parse_json_object` 纯内存处理，错误消息只写 JSON 异常类与键名，不打印配置正文；不产生 `auditctl`/`systemctl` 调用。

### 3. 四层配置合并、字段校验与运行配置

本段完成 D02 第 2、3、6 节的配置注入与校验：`env_lookup` 读 `CSKF_<NAME>`（空串视为未设置）；`merge_field` 按命令行 > 环境变量 > JSON > 默认值合并并拒绝非字符串 JSON 字段；`validate_lab_path` 与 `validate_command_field` 约束备份路径与探针命令，禁 `..`、受保护系统目录与 shell 元字符；`load_runtime_config` 设置日志阈值、记录未知字段 WARN 并输出 `config.loaded` 摘要。

```python
# audit_ebpf_check.py 第 3/12 段：四层配置合并、字段校验与运行配置
@dataclass
class Config:
    """校验后的运行配置：5 个字段、模式与配置加载标记。"""

    audit_backup: str
    rules_backup: str
    test_cmd: str
    restore_check: str
    log_level: str
    apply: bool = False
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False

def env_lookup(field_name: str, environ: dict[str, str] | None = None) -> str | None:
    """读取 CSKF_<字段名大写> 环境变量；空值视为未设置（D02 缺省不覆盖）。"""
    env = os.environ if environ is None else environ
    # 环境变量名由 JSON 字段名机械转大写并加 CSKF_ 前缀
    value = env.get("CSKF_" + field_name.upper())
    return value if value not in (None, "") else None

def merge_field(field_name: str, cli_values: dict[str, str],
                json_obj: dict[str, Any], default: str,
                environ: dict[str, str] | None = None) -> str:
    """按 D02 合并顺序取字段：命令行 > CSKF_* > JSON 字段 > 默认值。"""
    if field_name in cli_values:
        return cli_values[field_name]
    env_value = env_lookup(field_name, environ)
    if env_value is not None:
        return env_value
    if field_name in json_obj:
        json_value = json_obj[field_name]
        # JSON 字段必须是字符串；数值/布尔/null/对象/数组按类型不符归 E_VERIFY
        if not isinstance(json_value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"配置字段 {field_name} 必须是字符串")
        return json_value
    return default

def validate_lab_path(value: str) -> str:
    """校验备份路径：限保守字符集、无 .. 段与受保护系统前缀；失败归 E_ARG(1)。"""
    if not PATH_RE.fullmatch(value) or value.endswith("/") or "//" in value:
        raise CardError(EXIT_ARG, "E_ARG", "备份路径格式不符")
    if ".." in value.split("/"):
        raise CardError(EXIT_ARG, "E_ARG", "备份路径不得包含 .. 段")
    # 禁止把备份写进 /etc、/proc、/sys、/var/log/audit，避免破坏唯一原件或伪文件系统
    for prefix in PROTECTED_PREFIXES:
        if value == prefix or value.startswith(prefix + "/"):
            raise CardError(EXIT_ARG, "E_ARG", "备份路径不得位于受保护系统目录")
    return value

def validate_command_field(value: str) -> list[str]:
    """校验探针命令并返回 shlex 分词结果；禁 shell 元字符与非绝对首词，失败归 E_ARG。"""
    if not COMMAND_FIELD_RE.fullmatch(value):
        raise CardError(EXIT_ARG, "E_ARG", "探针命令含非法字符或超过 256 字符")
    try:
        tokens = shlex.split(value)
    except ValueError as exc:
        raise CardError(EXIT_ARG, "E_ARG", f"探针命令引号不闭合：{exc}") from exc
    if not tokens or not tokens[0].startswith("/"):
        # 要求绝对可执行路径，避免 PATH 劫持与相对路径歧义
        raise CardError(EXIT_ARG, "E_ARG", "探针命令首词须为绝对路径")
    return tokens

def validate_config_values(values: dict[str, str]) -> None:
    """校验全部字段取值与两路径互异；失败按类型归 E_ARG(1)。"""
    backup = validate_lab_path(values["audit_backup"])
    rules = validate_lab_path(values["rules_backup"])
    if backup == rules:
        raise CardError(EXIT_ARG, "E_ARG", "<AUDIT_BACKUP> 与 <RULES_BACKUP> 不得相同")
    validate_command_field(values["test_cmd"])
    validate_command_field(values["restore_check"])
    if values["log_level"] not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR")

def load_runtime_config(opts: CliOptions) -> Config:
    """按 D02 完成配置加载、四层合并、字段校验与日志阈值设置，返回 Config。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    config_loaded = raw is not None
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    merged = {
        "audit_backup": merge_field("audit_backup", opts.values, json_obj, DEFAULT_AUDIT_BACKUP),
        "rules_backup": merge_field("rules_backup", opts.values, json_obj, DEFAULT_RULES_BACKUP),
        "test_cmd": merge_field("test_cmd", opts.values, json_obj, DEFAULT_TEST_CMD),
        "restore_check": merge_field("restore_check", opts.values, json_obj, DEFAULT_RESTORE_CHECK),
        "log_level": merge_field("log_level", opts.values, json_obj, DEFAULT_LOG_LEVEL),
    }
    validate_config_values(merged)
    # 校验通过后设置日志阈值；随后 config.unknown_field/config.loaded 按级别过滤
    _LOG_STATE["threshold"] = LOG_LEVELS[merged["log_level"]]
    _LOG_STATE["level_name"] = merged["log_level"]
    for key in sorted(json_obj):
        if key not in KNOWN_CONFIG_FIELDS:
            # 未知字段只记字段名，不打印值，避免把误放的敏感信息写进日志
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key}")
    if not config_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK,
                 "default config missing; defaults used")
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: log_level={merged['log_level']} "
             f"json_loaded={str(config_loaded).lower()} mode={opts.mode}")
    return Config(
        audit_backup=merged["audit_backup"],
        rules_backup=merged["rules_backup"],
        test_cmd=merged["test_cmd"],
        restore_check=merged["restore_check"],
        log_level=merged["log_level"],
        apply=opts.mode == "apply",
        config_path=path,
        config_loaded=config_loaded,
    )
```
条件：见卡头前提；备份路径不得覆盖现有目录，探针命令只允许本地绝对路径且不含 shell 元字符；`--apply` 的实际 root 判定在第 7 段执行。
检测/噪声：配置加载只读文件与环境变量并写 `stderr` JSON Lines；`config.unknown_field` 只含字段名；不执行 `auditctl`/`systemctl`，不改审计状态。

### 4. 审计状态解析、EXECVE 计数与目录摘要原语

本段把 `auditctl -s`、`auditctl -l`、`ausearch -m EXECVE` 与 `/etc/audit` 目录内容转为可比较的数据结构：`parse_auditctl_status` 提取 `enabled`/`backlog`/`backlog_limit`/`lost`/`pid`；`parse_auditctl_rules` 与 `count_execve` 分别归一化规则清单与 `type=EXECVE` 记录数；`classify_auditctl_error` 区分权限拒绝与内核未启用 `CONFIG_AUDIT`；`digest_tree` 计算目录内容摘要用于备份复核。

```python
# audit_ebpf_check.py 第 4/12 段：审计状态解析、EXECVE 计数与目录摘要原语
@dataclass
class AuditStatus:
    """auditctl -s 的关键字段快照；backlog/lost 用于断档观测，不作严格相等断言。"""

    enabled: int
    backlog: int
    backlog_limit: int
    lost: int
    pid: int
    raw: str = ""

@dataclass
class CmdResult:
    """一次本地命令执行结果：argv、退出码、stdout/stderr 与耗时毫秒。"""

    argv: list[str]
    rc: int
    stdout: str
    stderr: str
    duration_ms: int = 0

def parse_auditctl_status(text: str) -> AuditStatus:
    """解析 auditctl -s 输出为 AuditStatus；缺少 enabled 或字段非整数抛 CardError(3,'E_VERIFY')。"""
    fields: dict[str, int] = {}
    for line in text.splitlines():
        # 输出形如 "enabled 1" / "backlog 0" / "backlog_limit 8192" / "lost 0" / "pid 1234"
        parts = line.split()
        if len(parts) != 2 or parts[0] not in ("enabled", "backlog", "backlog_limit", "lost", "pid"):
            continue
        try:
            fields[parts[0]] = int(parts[1])
        except ValueError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"auditctl -s 字段非整数：{parts[0]}") from exc
    if "enabled" not in fields:
        # 没有 enabled 行说明命令输出异常或内核审计接口不可用，不继续弱化
        raise CardError(EXIT_VERIFY, "E_VERIFY", "auditctl -s 缺少 enabled 字段")
    return AuditStatus(
        enabled=fields["enabled"],
        backlog=fields.get("backlog", 0),
        backlog_limit=fields.get("backlog_limit", 0),
        lost=fields.get("lost", 0),
        pid=fields.get("pid", 0),
        raw=text.strip()[:256],
    )

def parse_auditctl_rules(text: str) -> list[str]:
    """归一化 auditctl -l 输出；'No rules' 或空输出返回空列表。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    # auditctl -l 无规则时输出 "No rules"，不能当作一条规则
    return [line for line in lines if line != "No rules"]

def count_execve(text: str) -> int:
    """统计 ausearch 输出中 type=EXECVE 出现次数；不按整行数计数，避免多行记录误计。"""
    return len(EXECVE_RE.findall(text))

def classify_auditctl_error(text: str) -> str:
    """按 auditctl 错误文本归类短码：权限/immutable 为 E_PERM，其余为 E_VERIFY。"""
    lowered = text.lower()
    if "operation not permitted" in lowered or "permission denied" in lowered:
        # 非 root 或 enabled=2 immutable 都会返回类似权限拒绝文本
        return "E_PERM"
    if "config_audit" in lowered or "netlink" in lowered or "no such file" in lowered:
        # 内核未启用 CONFIG_AUDIT 时 netlink 不可用，归校验失败
        return "E_VERIFY"
    return "E_VERIFY"

def digest_tree(path: str) -> str:
    """对目录下全部常规文件按相对路径排序计算 SHA-256；不可读抛 E_PERM/E_INTERNAL。"""
    hasher = hashlib.sha256()
    try:
        entries: list[tuple[str, str]] = []
        for root, dirs, files in os.walk(path):
            dirs.sort()
            for name in sorted(files):
                full = os.path.join(root, name)
                # 只摘要常规文件，避免符号链接或 FIFO 阻塞读取
                if os.path.isfile(full) and not os.path.islink(full):
                    entries.append((os.path.relpath(full, path), full))
        for rel, full in entries:
            hasher.update(rel.encode("utf-8"))
            with open(full, "rb") as handle:
                hasher.update(handle.read())
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "审计配置目录读取被拒") from exc
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"目录摘要计算失败：{exc.__class__.__name__}") from exc
    return hasher.hexdigest()
```
条件：见卡头前提；`digest_tree` 仅用于只读 `/etc/audit` 与其备份目录；`parse_auditctl_status` 假定输出为英文键名（`audit` 3.0+ 通用格式），本地化发行版需按实机核对。
检测/噪声：本段全为纯内存解析与只读文件摘要；`digest_tree` 在主机审计视角表现为对 `/etc/audit` 的普通读操作，不产生 `EXECVE` 之外的审计事件，不修改系统状态。

### 5. 命令执行封装、安全参数解析与运行器核心接口

本段定义 `Runner` 后端统一接口与命令执行原语：`safe_split_command` 以 `shlex.split` 解析占位符命令并拒绝引号失配；`run_cmd` 固定 `shell=False`、带超时与输出上限，把缺失命令、权限拒绝与超时分别归 `E_VERIFY`/`E_PERM`/`E_TIMEOUT`；`Runner` 保存基线摘要与状态，并提供 `status()`、`rules()`、`execve_count()`、`probe_event()` 与分支日志方法供后续流程类复用。

```python
# audit_ebpf_check.py 第 5/12 段：命令执行封装、安全参数解析与运行器核心接口
@dataclass
class Observation:
    """单项弱化实验的观测结果：状态、规则数、EXECVE 增量与断档标记。"""

    name: str
    enabled: int
    active: bool
    rules_count: int
    execve_delta: int
    gap: bool

def safe_split_command(text: str) -> list[str]:
    """把占位符命令解析为 argv 列表；空串、引号不闭合或含 shell 元字符抛 E_ARG。"""
    tokens = validate_command_field(text)
    # 再次显式拒绝常见 shell 控制符，保证 subprocess 永不使用 shell=True
    forbidden = set(";|&$<>`\n\r")
    if any(forbidden & set(token) for token in tokens):
        raise CardError(EXIT_ARG, "E_ARG", "探针命令含 shell 控制符")
    return tokens

def run_cmd(argv: list[str], timeout: int = 20) -> CmdResult:
    """执行本地命令并返回 CmdResult；不因非零 rc 抛异常，由调用方按语义判读。"""
    started = time.monotonic()
    try:
        proc = subprocess.run(
            argv, shell=False, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, check=False,
        )
    except FileNotFoundError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"缺少命令：{argv[0]}") from exc
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"命令执行被拒：{argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CardError(EXIT_INTERNAL, "E_TIMEOUT", f"命令超时：{argv[0]}") from exc
    except OSError as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                        f"命令执行失败：{exc.__class__.__name__}") from exc
    # 截断输出，避免长日志影响 JSON Lines 单行长度与脱敏检查
    return CmdResult(
        argv=list(argv),
        rc=proc.returncode,
        stdout=(proc.stdout or "")[:MAX_CMD_OUTPUT_BYTES],
        stderr=(proc.stderr or "")[:MAX_CMD_OUTPUT_BYTES],
        duration_ms=int((time.monotonic() - started) * 1000),
    )

class Runner:
    """后端统一接口：承载共享基线字段，具体命令由 OfflineRunner/LiveRunner 实现。"""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.baseline_status: AuditStatus | None = None
        self.baseline_rules: list[str] = []
        self.baseline_digest: str = ""
        self.conf_path: str = AUDITD_CONF_CANDIDATES[0]
        self.findings: list[str] = []
        self.observations: list[Observation] = []
        self.forced_error: CardError | None = None

    def exec_cmd(self, argv: list[str]) -> CmdResult:
        """子类实现：把 argv 派发到内存模型或本机 subprocess；未实现直接抛校验错误。"""
        raise CardError(EXIT_VERIFY, "E_VERIFY", "Runner 未实现 exec_cmd")

    def status(self) -> AuditStatus:
        """调用 auditctl -s 并解析；失败按输出文本归类 E_PERM/E_VERIFY。"""
        res = self.exec_cmd(["auditctl", "-s"])
        if res.rc != 0:
            short = classify_auditctl_error(res.stdout + res.stderr)
            code = EXIT_PERM if short == "E_PERM" else EXIT_VERIFY
            raise CardError(code, short, "auditctl -s failed: " + (res.stderr or res.stdout).strip()[:120])
        return parse_auditctl_status(res.stdout)

    def rules(self) -> list[str]:
        """调用 auditctl -l 并返回归一化规则列表；失败归 E_VERIFY。"""
        res = self.exec_cmd(["auditctl", "-l"])
        if res.rc != 0:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "auditctl -l failed")
        return parse_auditctl_rules(res.stdout)

    def execve_count(self) -> int:
        """调用 ausearch -m EXECVE -ts recent -i 并返回 EXECVE 记录数。"""
        res = self.exec_cmd(["ausearch", "-m", "EXECVE", "-ts", "recent", "-i"])
        if res.rc != 0:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "ausearch -m EXECVE failed")
        return count_execve(res.stdout)

    def probe_event(self, command: str) -> int:
        """执行占位符探针命令并返回当前 EXECVE 计数；命令失败不静默。"""
        argv = safe_split_command(command)
        res = self.exec_cmd(argv)
        if res.rc != 0:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "probe command failed")
        return self.execve_count()

    def log_branch(self, code: int, short: str, detail: str) -> None:
        """记录失败分支并保留最高优先级的强制错误（4 > 2 > 3）。"""
        emit_log("ERROR", "branch." + detail, code, detail, err=f"{short}: branch observed")
        if self.forced_error is None or code in (EXIT_PERM, EXIT_INTERNAL):
            self.forced_error = CardError(code, short, detail)
```
条件：见卡头前提；`run_cmd` 固定 `shell=False` 且不使用 `shell=True`，探针首词必须为绝对路径；命令超时默认 20 秒，仅用于本机命令。
检测/噪声：`run_cmd` 在实机模式产生 `EXECVE` 等本机进程事件（正是被观测对象）；离线模式只更新内存对象；`log_branch` 写 `stderr` JSON Lines，不含命令全文与审计日志原文。

### 6. 离线内存运行器：审计与 eBPF 状态机

本段实现 `OfflineRunner`，用内存字段模拟内核 `enabled`/`backlog`/`lost`、规则列表、auditd 活跃态、EXECVE 事件计数、备份目录摘要与非 root `bpftool`/`sysctl` 输出。`exec_cmd` 按 argv 分派到状态变更函数；通过 `fail_start`、`immutable`、`no_audit`、`nonroot_bpf_allowed`、`missing_drop_priv` 五个注入开关覆盖验收清单中的失败分支，供 `--selftest` 离线演练。

```python
# audit_ebpf_check.py 第 6/12 段：离线内存运行器与失败分支注入
class OfflineRunner(Runner):
    """纯内存审计/eBPF 状态机：不执行系统命令、不读写系统文件。"""

    def __init__(self, cfg: Config, *, fail_start: bool = False,
                 immutable: bool = False, no_audit: bool = False,
                 nonroot_bpf_allowed: bool = False,
                 missing_drop_priv: bool = False) -> None:
        super().__init__(cfg)
        # 五个开关分别模拟审计服务启动失败、immutable 锁定、无 CONFIG_AUDIT、eBPF 未受限与降权工具缺失
        self.fail_start = fail_start
        self.immutable = immutable
        self.no_audit = no_audit
        self.nonroot_bpf_allowed = nonroot_bpf_allowed
        self.missing_drop_priv = missing_drop_priv
        # 内存审计状态：enabled=1 表示开启，immutable 注入时置 2
        self.enabled = 1 if not no_audit else 0
        if immutable:
            self.enabled = 2
        self.backlog = 0
        self.lost = 0
        self.active = True
        self.rule_list = ["-a always,exit -F arch=b64 -S execve"] if not no_audit else []
        self.events: list[str] = []
        self.backup_created = False
        self.rules_backup_text = ""
        # 模拟 /etc/audit 目录摘要；备份后保持不变用于恢复复核
        self.conf_digest = "offline-audit-conf-digest"
        self.sysctl_values = {
            "kernel.perf_event_paranoid": "4",
            "kernel.unprivileged_bpf_disabled": "2",
            "kernel.kptr_restrict": "2",
            "dmesg_restrict": "1",
        }

    def _emit_probe(self) -> None:
        """按 enabled/active/rules 三态决定是否追加一条 EXECVE 事件，模拟内核落盘。"""
        # 三项条件同时满足才记录：内核审计开启、daemon 活跃且存在 execve 规则
        if self.enabled == 1 and self.active and any("execve" in r for r in self.rule_list):
            self.events.append("type=EXECVE msg=audit(offline): argc=1 a0=probe")
        else:
            # 静默窗口内条目仍可累计 backlog/lost，体现停服与禁用差异
            if self.enabled == 1 and self.active:
                self.backlog += 1
            else:
                self.lost += 1

    def exec_cmd(self, argv: list[str]) -> CmdResult:
        """把命令映射到内存状态变更并返回 CmdResult；未知命令返回非零 rc。"""
        name = os.path.basename(argv[0])
        # 降权包装器按 "--" 后的被包装命令分派，复现非 root bpftool 探测
        if name in ("setpriv", "runuser") and "--" in argv:
            argv = argv[argv.index("--") + 1:]
            name = os.path.basename(argv[0]) if argv else ""
        out, err, rc = "", "", 0
        # 分派：auditctl 控制内核态规则与 enabled，systemctl 控制用户态 daemon
        if name == "auditctl" and len(argv) >= 2:
            opt = argv[1]
            if opt == "-s":
                out = (f"enabled {self.enabled}\nbacklog {self.backlog}\n"
                       f"backlog_limit 8192\nlost {self.lost}\npid 1000\n")
            elif opt == "-l":
                out = "\n".join(self.rule_list) if self.rule_list else "No rules\n"
            elif opt == "-e" and len(argv) >= 3:
                if self.enabled == 2:
                    err, rc = "Operation not permitted (immutable)", 1
                else:
                    self.enabled = int(argv[2])
            elif opt == "-D":
                if self.enabled == 2:
                    err, rc = "Operation not permitted (immutable)", 1
                else:
                    self.rule_list = []
            elif opt == "-R" and len(argv) >= 3:
                if self.enabled == 2:
                    err, rc = "Operation not permitted (immutable)", 1
                else:
                    self.rule_list = parse_auditctl_rules(self.rules_backup_text)
            else:
                err, rc = "unsupported auditctl option", 1
        elif name == "systemctl" and len(argv) >= 3:
            action, unit = argv[1], argv[2]
            if action == "stop" and unit == "auditd":
                self.active = False
            elif action == "start" and unit == "auditd":
                # fail_start 注入复现规则语法错误或端口冲突导致的启动失败
                if self.fail_start:
                    err, rc = "Job for auditd.service failed", 1
                else:
                    self.active = True
            elif action == "is-active" and unit == "auditd":
                out = "active\n" if self.active else "inactive\n"
                if not self.active:
                    rc = 3
            else:
                err, rc = "unsupported systemctl action", 1
        elif name == "ausearch":
            out = "\n".join(self.events) + ("\n" if self.events else "")
        elif name == "augenrules" and argv[1:] == ["--load"]:
            self.rule_list = ["-a always,exit -F arch=b64 -S execve"]
        elif name == "bpftool":
            # 非 root 探测预期权限拒绝；nonroot_bpf_allowed 注入模拟未受限
            if self.nonroot_bpf_allowed:
                out = "0: tracepoint name=sys_enters\n"
            else:
                err, rc = "Operation not permitted", 1
        elif name == "sysctl":
            out = "\n".join(f"{k} = {self.sysctl_values.get(k, '0')}" for k in argv[1:]) + "\n"
        elif name in ("true", "echo", "cp", "setpriv", "runuser"):
            # 探针命令与备份命令在内存模型中有显式副作用
            if name == "true":
                self._emit_probe()
            elif name == "echo":
                self._emit_probe()
                out = " ".join(argv[1:]) + "\n"
            elif name == "cp":
                if argv[1:3] == ["-a", AUDIT_DIR]:
                    self.backup_created = True
        else:
            err, rc = "unknown offline command", 1
        emit_log("DEBUG", "offline.cmd", EXIT_OK,
                 f"offline command: {name} rc={rc}", duration_ms=0)
        return CmdResult(argv=list(argv), rc=rc, stdout=out, stderr=err)

    def check_euid(self) -> None:
        """离线模式跳过 root 判定；实机模式由 LiveRunner 覆盖。"""
        return None

    def check_deps(self) -> None:
        """离线模式跳过命令依赖检查；实机模式由 LiveRunner 覆盖。"""
        return None

    def nonroot_bpf_cmd(self) -> list[str]:
        """返回模拟的非 root 降权前缀；missing_drop_priv 注入时模拟工具缺失。"""
        if self.missing_drop_priv:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_unverified")
        return ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--"]

    def resolve_conf_path(self) -> str:
        """离线模式返回候选中的第一个路径，不访问文件系统。"""
        return AUDITD_CONF_CANDIDATES[0]

    def write_rules_backup(self, text: str) -> int:
        """把规则清单保存在内存字段并返回字节数，不创建文件。"""
        self.rules_backup_text = text
        return len(text.encode("utf-8"))

    def read_rules_backup(self) -> str:
        """返回内存中的规则备份文本。"""
        return self.rules_backup_text

    def copy_backup(self, conf_path: str) -> None:
        """标记备份已建立，不读写系统目录；conf_path 仅用于接口对齐。"""
        self.backup_created = True

    def digest_audit_dir(self) -> str:
        """返回模拟的 /etc/audit 目录摘要。"""
        return self.conf_digest

    def restore_files(self) -> str:
        """标记文件已还原并返回模拟摘要，不触碰真实 /etc/audit。"""
        return self.conf_digest
```
条件：见卡头前提；本运行器只在 `--selftest` 下实例化，不读写 `/etc/audit` 或 `/var/log/audit/audit.log`，不调用 `subprocess`；五个注入开关只用于离线失败分支演练。
检测/噪声：无主机遥测；`offline.cmd` 为 `DEBUG` 级别的 `stderr` JSON Lines，仅记命令基名与 rc，不记参数全文与探针输出。

### 7. 实机运行器：root 前置、依赖检查与备份文件操作

本段实现 `LiveRunner`，把 `Runner` 接口落到真实本地命令与文件操作：`check_euid` 拒绝非 root；`check_deps` 核对 `auditctl`/`bpftool` 等命令存在；`nonroot_bpf_cmd` 在 `setpriv` 与 `runuser` 之间选择降权前缀；`copy_backup` 执行 `cp -a /etc/audit <auditd.conf> <AUDIT_BACKUP>` 且拒绝覆盖已有备份；`write_rules_backup`/`read_rules_backup` 独占创建与读取 `<RULES_BACKUP>`；`restore_files` 用 `cp -a` 还原 `/etc/audit` 并复核目录摘要。

```python
# audit_ebpf_check.py 第 7/12 段：实机运行器与备份文件操作
class LiveRunner(Runner):
    """实机后端：仅在授权隔离 Linux 测试机以 root 使用，所有命令 shell=False。"""

    def check_euid(self) -> None:
        """要求 effective uid 为 0；非 root 记 branch.nonroot_denied 并退出 4（E_PERM）。"""
        if os.geteuid() != 0:
            self.log_branch(EXIT_PERM, "E_PERM", "nonroot_denied")
            raise CardError(EXIT_PERM, "E_PERM", "branch.nonroot_denied: root required")

    def check_deps(self) -> None:
        """核对必需命令均可在 PATH 中找到；缺失记 branch.dependency_missing。"""
        missing = [name for name in REQUIRED_COMMANDS if shutil.which(name) is None]
        if missing:
            self.log_branch(EXIT_VERIFY, "E_VERIFY", "dependency_missing")
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            "branch.dependency_missing: " + ",".join(missing))

    def exec_cmd(self, argv: list[str]) -> CmdResult:
        """把 argv 交给受限 run_cmd 执行，返回真实退出码与输出。"""
        return run_cmd(argv)

    def nonroot_bpf_cmd(self) -> list[str]:
        """返回非 root 降权前缀；setpriv 优先，退化 runuser，均缺失按验证未完成退出 3。"""
        if shutil.which("setpriv") is not None:
            return ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--"]
        if shutil.which("runuser") is not None:
            return ["runuser", "-u", "nobody", "--"]
        self.log_branch(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_unverified")
        raise CardError(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_unverified: no drop-priv tool")

    def resolve_conf_path(self) -> str:
        """返回实际存在的 auditd.conf 路径；都不存在则记校验失败。"""
        for candidate in AUDITD_CONF_CANDIDATES:
            if os.path.isfile(candidate):
                return candidate
        raise CardError(EXIT_VERIFY, "E_VERIFY", "branch.dependency_missing: auditd.conf")

    def write_rules_backup(self, text: str) -> int:
        """以独占模式写 <RULES_BACKUP>，已存在则拒绝覆盖唯一备份。"""
        path = self.cfg.rules_backup
        parent = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(parent, exist_ok=True)
            with open(path, "x", encoding="utf-8") as handle:
                return handle.write(text)
        except FileExistsError as exc:
            raise CardError(EXIT_ARG, "E_ARG", "rules backup already exists") from exc
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "rules backup write denied") from exc
        except OSError as exc:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                            f"rules backup write failed: {exc.__class__.__name__}") from exc

    def read_rules_backup(self) -> str:
        """读取 <RULES_BACKUP> 供 auditctl -R 回灌；读失败按权限或内部错误分类。"""
        try:
            with open(self.cfg.rules_backup, "r", encoding="utf-8") as handle:
                return handle.read()
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "rules backup read denied") from exc
        except OSError as exc:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                            f"rules backup read failed: {exc.__class__.__name__}") from exc

    def copy_backup(self, conf_path: str) -> None:
        """建立 <AUDIT_BACKUP> 并执行 cp -a /etc/audit <conf_path> <AUDIT_BACKUP>。"""
        try:
            # exist_ok=False 防止覆盖已有备份目录，保护唯一原件
            os.makedirs(self.cfg.audit_backup, exist_ok=False)
        except FileExistsError as exc:
            self.log_branch(EXIT_ARG, "E_ARG", "backup_exists")
            raise CardError(EXIT_ARG, "E_ARG", "audit backup directory already exists") from exc
        except PermissionError as exc:
            raise CardError(EXIT_PERM, "E_PERM", "audit backup create denied") from exc
        except OSError as exc:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                            f"audit backup create failed: {exc.__class__.__name__}") from exc
        res = run_cmd(["cp", "-a", AUDIT_DIR, conf_path, self.cfg.audit_backup])
        if res.rc != 0:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL", "cp -a /etc/audit backup failed")

    def digest_audit_dir(self) -> str:
        """对 /etc/audit 目录计算内容摘要，用于恢复前后比对。"""
        return digest_tree(AUDIT_DIR)

    def restore_files(self) -> str:
        """用 <AUDIT_BACKUP>/audit 还原 /etc/audit 并返回还原后目录摘要。"""
        src = os.path.join(self.cfg.audit_backup, "audit", ".")
        res = run_cmd(["cp", "-a", src, AUDIT_DIR])
        if res.rc != 0:
            raise CardError(EXIT_INTERNAL, "E_INTERNAL", "restore /etc/audit failed")
        return digest_tree(AUDIT_DIR)
```
条件：见卡头前提；`--apply` 必须先由调用方完成虚拟机快照；`<AUDIT_BACKUP>` 与 `<RULES_BACKUP>` 运行前不得已存在；`cp -a` 保留属主与权限，不需要手工改 `chmod`。
检测/噪声：`cp -a` 与还原会读取/写入 `/etc/audit` 与备份路径，可能触发文件监控与 auditd `SYSCALL`/`EXECVE` 事件；`branch.*` 日志写 `stderr`，不含系统路径全文。

### 8. 前置检查、备份与基线探针

本段定义 `PreflightAndBackup`，由三类流程共享并同时驱动离线与实机后端：`preflight` 检查 root、依赖、`enabled != 2`、必要时把 `enabled=0` 拉回 1，并记录 `enabled`/`backlog`/规则数基线；`backup` 执行 `/etc/audit` 与 `<RULES_BACKUP>` 备份；`baseline_probe` 运行 `<TEST_CMD>` 并要求 `ausearch -m EXECVE` 计数增加，确保后续“计数不增长”具备可判读前提。

```python
# audit_ebpf_check.py 第 8/12 段：前置检查、备份与基线探针
class PreflightAndBackup:
    """流程第一阶段：先只读前置，再备份，最后确认基线探针事件可见。"""

    def __init__(self, runner: Runner) -> None:
        self.r = runner

    def preflight(self) -> None:
        """核对 root、依赖、enabled 与规则基线；不满足按对应分支退出 1/3/4。"""
        r = self.r
        r.check_euid()
        r.check_deps()
        r.conf_path = r.resolve_conf_path()
        status = r.status()
        if status.enabled == 2:
            # immutable 锁定无法用 auditctl 解除，只能重启隔离虚拟机
            r.log_branch(EXIT_PERM, "E_PERM", "immutable_lock")
            raise CardError(EXIT_PERM, "E_PERM", "branch.immutable_lock: reboot required")
        if status.enabled == 0:
            # 基线关闭时先尝试开启，区分内核无 CONFIG_AUDIT 与权限不足
            enable = r.exec_cmd(["auditctl", "-e", "1"])
            if enable.rc != 0:
                text = (enable.stderr or enable.stdout).lower()
                if "operation not permitted" in text or "permission denied" in text:
                    r.log_branch(EXIT_PERM, "E_PERM", "auditctl_denied")
                    raise CardError(EXIT_PERM, "E_PERM", "branch.auditctl_denied")
                r.log_branch(EXIT_VERIFY, "E_VERIFY", "kernel_no_audit")
                raise CardError(EXIT_VERIFY, "E_VERIFY", "branch.kernel_no_audit")
            status = r.status()
        rules = r.rules()
        if not rules:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "precondition_failed")
            raise CardError(EXIT_VERIFY, "E_VERIFY", "branch.precondition_failed: no rules")
        # 记录基线供后续规则数、enabled 与目录摘要对比
        r.baseline_status = status
        r.baseline_rules = rules
        r.baseline_digest = r.digest_audit_dir()
        emit_log("INFO", "preflight.ok", EXIT_OK,
                 f"audit baseline: enabled={status.enabled} backlog={status.backlog} "
                 f"rules={len(rules)}")

    def backup(self) -> None:
        """备份 /etc/audit 与 auditd.conf，再独占写 <RULES_BACKUP>。"""
        r = self.r
        # 先复制配置目录，再写规则备份：任一失败都尚未开始弱化
        r.copy_backup(r.conf_path)
        rules_text = "\n".join(r.baseline_rules) + "\n"
        written = r.write_rules_backup(rules_text)
        emit_log("INFO", "backup.ok", EXIT_OK,
                 "rules and /etc/audit backup created", bytes_count=written)

    def baseline_probe(self) -> None:
        """运行 <TEST_CMD> 并确认 EXECVE 计数增长，否则前置不满足。"""
        r = self.r
        before = r.execve_count()
        after = r.probe_event(r.cfg.test_cmd)
        delta = after - before
        if delta < 1:
            # 无规则/无 CONFIG_AUDIT/auditd 未运行都会导致探针不可见
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "precondition_failed")
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            "branch.precondition_failed: EXECVE probe not visible")
        status = r.status()
        emit_log("INFO", "baseline.events", EXIT_OK,
                 f"baseline execve_delta={delta} enabled={status.enabled} "
                 f"backlog={status.backlog} lost={status.lost}",
                 bytes_count=delta)
```
条件：见卡头前提；`baseline_probe` 依赖 `/etc/audit/rules.d` 中已有 `execve` 审计规则且 `/var/log/audit/audit.log` 可写；`preflight` 不修改 sysctl 与内核规则以外的内容（仅在基线 `enabled=0` 时执行 `auditctl -e 1`）。
检测/噪声：`auditctl -s`/`-l`、`ausearch` 为只读查询；`baseline_probe` 执行 `<TEST_CMD>` 产生一条正常 `EXECVE` 事件；`preflight.ok`/`baseline.events` 为程序自产 `stderr` 日志。

### 9. 单项弱化实验与 eBPF/sysctl 只读探测

本段定义 `WeakeningAndBpf`：`experiment` 每次只执行 `systemctl stop auditd`、`auditctl -e 0`、`auditctl -D` 中的一项，确认弱化生效后用 `<TEST_CMD>` 测 `EXECVE` 计数断档，并立即调用 `restore_single` 恢复本项，实验间不叠加；`bpf_check` 用非 root 降权前缀只读执行 `bpftool prog list`（预期 `Operation not permitted`），再读取 4 个 sysctl 键并分级记录弱值 findings，不修改任何旋钮。

```python
# audit_ebpf_check.py 第 9/12 段：单项弱化实验与 eBPF/sysctl 只读探测
class WeakeningAndBpf:
    """流程第二阶段：逐项弱化并立即恢复，随后只读验证非 root eBPF 与 sysctl 基线。"""

    def __init__(self, runner: Runner) -> None:
        self.r = runner

    def restore_single(self, name: str) -> None:
        """按实验名恢复唯一被改动的维度；失败按服务启动(2)或规则/权限(3/4)归类。"""
        r = self.r
        if name == "auditd_stop":
            res = r.exec_cmd(["systemctl", "start", "auditd"])
            if res.rc != 0:
                r.log_branch(EXIT_INTERNAL, "E_INTERNAL", "auditd_start_failed")
                raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                                "branch.auditd_start_failed: check journalctl -u auditd")
        elif name == "enabled_off":
            res = r.exec_cmd(["auditctl", "-e", "1"])
            if res.rc != 0:
                short = classify_auditctl_error(res.stderr or res.stdout)
                code = EXIT_PERM if short == "E_PERM" else EXIT_VERIFY
                r.log_branch(code, short, "immutable_lock" if short == "E_PERM" else "enabled_restore_failed")
                raise CardError(code, short, "auditctl -e 1 failed")
        elif name == "rules_flush":
            # 优先按 <RULES_BACKUP> 精确回灌，失败退回 augenrules --load 从 rules.d 编译
            res = r.exec_cmd(["auditctl", "-R", r.cfg.rules_backup])
            if res.rc != 0:
                res = r.exec_cmd(["augenrules", "--load"])
            if res.rc != 0:
                r.log_branch(EXIT_VERIFY, "E_VERIFY", "rules_restore_failed")
                raise CardError(EXIT_VERIFY, "E_VERIFY", "rules restore failed")

    def experiment(self, name: str) -> None:
        """执行一项弱化、确认生效、测 EXECVE 断档并立即恢复；记录 Observation。"""
        r = self.r
        emit_log("INFO", "experiment.begin", EXIT_OK, f"experiment={name}")
        before = r.execve_count()
        commands = {
            "auditd_stop": ["systemctl", "stop", "auditd"],
            "enabled_off": ["auditctl", "-e", "0"],
            "rules_flush": ["auditctl", "-D"],
        }
        res = r.exec_cmd(commands[name])
        if res.rc != 0:
            short = classify_auditctl_error(res.stderr or res.stdout)
            code = EXIT_PERM if short == "E_PERM" else EXIT_VERIFY
            r.log_branch(code, short, "weakening_denied")
            raise CardError(code, short, f"weakening {name} failed")
        status = r.status()
        active = r.exec_cmd(["systemctl", "is-active", "auditd"]).rc == 0
        rules_count = len(r.rules())
        # 三项弱化的生效判据不同：停 daemon 保持 enabled=1；关内核保持规则；清规则保持 enabled=1
        expected = {
            "auditd_stop": (not active and status.enabled == 1),
            "enabled_off": (status.enabled == 0),
            "rules_flush": (rules_count == 0),
        }[name]
        if not expected:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "weakening_ineffective")
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"weakening {name} not effective")
        after = r.probe_event(r.cfg.test_cmd)
        delta = after - before
        gap = delta == 0
        if not gap:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "gap_not_observed")
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"EXECVE still recorded during {name}")
        obs = Observation(name, status.enabled, active, rules_count, delta, gap)
        r.observations.append(obs)
        emit_log("INFO", f"experiment.{name}.observed", EXIT_OK,
                 f"{name}: active={str(active).lower()} enabled={status.enabled} "
                 f"rules={rules_count} execve_delta={delta} gap=true")
        # 单项实验结束立即恢复，保证下一项从同一基线出发
        self.restore_single(name)
        emit_log("INFO", f"experiment.{name}.restored", EXIT_OK, f"{name} restored")

    def bpf_check(self) -> None:
        """非 root 列 eBPF 程序预期被拒，并只读 4 个 sysctl；弱值只记 WARN。"""
        r = self.r
        prefix = r.nonroot_bpf_cmd()
        res = r.exec_cmd(prefix + ["bpftool", "prog", "list"])
        combined = ((res.stderr or "") + (res.stdout or "")).lower()
        if res.rc == 0:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_allowed")
            raise CardError(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_allowed: non-root list succeeded")
        if "operation not permitted" not in combined:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_unexpected")
            raise CardError(EXIT_VERIFY, "E_VERIFY", "bpf_nonroot_unexpected: unknown error")
        emit_log("INFO", "bpf.nonroot", EXIT_OK,
                 "non-root bpftool denied as expected: Operation not permitted")
        sys_res = r.exec_cmd(["sysctl", *SYSCTL_KEYS])
        if sys_res.rc != 0:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "sysctl read failed")
        values: dict[str, int] = {}
        for line in sys_res.stdout.splitlines():
            parts = [p.strip() for p in line.split("=", 1)]
            if len(parts) == 2 and parts[0] in SYSCTL_KEYS:
                try:
                    values[parts[0]] = int(parts[1])
                except ValueError as exc:
                    raise CardError(EXIT_VERIFY, "E_VERIFY", "sysctl value not integer") from exc
        if len(values) != len(SYSCTL_KEYS):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "sysctl missing key")
        # 分级：perf>=3/unprivileged_bpf>=1/kptr>=2/dmesg_restrict==1 为加固，其余记 findings
        weak = [
            key for key, val in values.items()
            if (key == "kernel.perf_event_paranoid" and val < 2)
            or (key == "kernel.unprivileged_bpf_disabled" and val < 1)
            or (key == "kernel.kptr_restrict" and val < 1)
            or (key == "dmesg_restrict" and val != 1)
        ]
        r.findings.extend(weak)
        emit_log("WARN" if weak else "INFO", "bpf.sysctl", EXIT_OK,
                 f"sysctl values read: findings={len(weak)}")
```
条件：见卡头前提；`bpf_check` 只读列举与读取 sysctl，不加载 BPF 程序、不写 `/proc/sys`；非 root 账户 65534/`nobody` 须在靶场 `/etc/passwd` 中存在。
检测/噪声：`systemctl stop/start auditd` 产生 systemd 单元状态变更与 journald 记录；`auditctl -e 0`/`-D` 改变 `auditctl -s` 的 `enabled` 与规则列表；`experiment.*.observed` 记录 `enabled`/`active`/`rules`/`execve_delta` 与断档标记，不含 `audit.log` 原文。

### 10. 恢复编排、复核与统一流程兜底

本段定义 `RestoreAndVerify` 与 `run_flow`：`restore_all` 依次执行 `auditctl -e 1`、`auditctl -R <RULES_BACKUP>`（退化 `augenrules --load`）、`systemctl start auditd`、还原 `/etc/audit`；`verify_restore` 核对 `enabled=1`、规则数、备份目录摘要与 `<TEST_CMD>`/`<RESTORE_CHECK>` 触发的新 `EXECVE` 事件；`run_flow` 用 `try/finally` 保证无论弱化或探测在哪一步失败都执行恢复，并按「强制失败 2/4 优先，其次 3」决定最终退出码。

```python
# audit_ebpf_check.py 第 10/12 段：恢复编排、复核与统一流程兜底
class RestoreAndVerify:
    """流程第三阶段：无条件恢复内核状态、服务与配置文件，并复核测试事件重现。"""

    def __init__(self, runner: Runner) -> None:
        self.r = runner

    def restore_all(self) -> None:
        """按 enabled → 规则 → auditd → /etc/audit 顺序恢复；任一步失败抛出对应 CardError。"""
        r = self.r
        status = r.status()
        if status.enabled != 1:
            res = r.exec_cmd(["auditctl", "-e", "1"])
            if res.rc != 0:
                short = classify_auditctl_error(res.stderr or res.stdout)
                code = EXIT_PERM if short == "E_PERM" else EXIT_VERIFY
                r.log_branch(code, short, "immutable_lock" if short == "E_PERM" else "enabled_restore_failed")
                raise CardError(code, short, "auditctl -e 1 failed")
        emit_log("INFO", "restore.enabled", EXIT_OK, "auditctl enabled=1")
        # 规则回灌优先使用备份文件，失败则让 augenrules 从 /etc/audit/rules.d 重新编译
        res = r.exec_cmd(["auditctl", "-R", r.cfg.rules_backup])
        if res.rc != 0:
            res = r.exec_cmd(["augenrules", "--load"])
        if res.rc != 0:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "rules_restore_failed")
            raise CardError(EXIT_VERIFY, "E_VERIFY", "rules restore failed")
        emit_log("INFO", "restore.rules", EXIT_OK, "kernel audit rules restored")
        active = r.exec_cmd(["systemctl", "is-active", "auditd"]).rc == 0
        if not active:
            res = r.exec_cmd(["systemctl", "start", "auditd"])
            if res.rc != 0:
                r.log_branch(EXIT_INTERNAL, "E_INTERNAL", "auditd_start_failed")
                raise CardError(EXIT_INTERNAL, "E_INTERNAL",
                                "branch.auditd_start_failed: check rules syntax and port conflicts")
        emit_log("INFO", "restore.auditd", EXIT_OK, "auditd service active")
        digest = r.restore_files()
        emit_log("INFO", "restore.files", EXIT_OK,
                 f"/etc/audit restored: files_match={str(digest == r.baseline_digest).lower()}")

    def verify_restore(self) -> None:
        """核对 enabled、规则数、目录摘要与新 EXECVE 事件；任一不符归 E_VERIFY(3)。"""
        r = self.r
        status = r.status()
        rules = r.rules()
        digest = r.digest_audit_dir()
        before = r.execve_count()
        after = r.probe_event(r.cfg.test_cmd)
        final = r.probe_event(r.cfg.restore_check)
        files_match = digest == r.baseline_digest
        rules_match = len(rules) == len(r.baseline_rules)
        event_seen = after > before or final > after
        if status.enabled != 1 or not rules_match or not files_match or not event_seen:
            r.log_branch(EXIT_VERIFY, "E_VERIFY", "restore_mismatch")
            raise CardError(EXIT_VERIFY, "E_VERIFY",
                            f"restore mismatch: enabled={status.enabled} "
                            f"rules_match={rules_match} files_match={files_match} "
                            f"event_seen={event_seen}")
        emit_log("INFO", "restore.event", EXIT_OK,
                 f"probe EXECVE delta={after - before}/{final - after}")
        emit_log("INFO", "restore.done", EXIT_OK,
                 f"restore verified: enabled=1 rules={len(rules)} "
                 "files_match=true event_seen=true")

def run_flow(runner: Runner) -> None:
    """串联前置/备份、三项弱化与 eBPF 探测、finally 恢复复核；失败保留最高优先级错误。"""
    pre = PreflightAndBackup(runner)
    weak = WeakeningAndBpf(runner)
    post = RestoreAndVerify(runner)
    # 前置与备份在任何弱化之前完成，失败不进入恢复序列（避免误改未备份主机）
    pre.preflight()
    pre.backup()
    pre.baseline_probe()
    error: CardError | None = None
    try:
        # 每次只做一项弱化并立即恢复；只读 eBPF/sysctl 探测在三项之后
        for name in EXPERIMENTS:
            weak.experiment(name)
        weak.bpf_check()
    except CardError as exc:
        # 先记录强制错误，仍进入 finally 做最佳努力恢复
        error = exc
        emit_log("WARN", "flow.interrupted", EXIT_INTERNAL,
                 f"flow interrupted: {exc.short}", err=exc.detail)
    finally:
        try:
            post.restore_all()
            post.verify_restore()
        except CardError as exc:
            # 恢复失败不被吞掉；2/4 优先于 3，保证调用方感知未恢复状态
            emit_log("ERROR", "restore.failed", exc.code,
                     "restore step failed", err=f"{exc.short}: {exc.detail}")
            if runner.forced_error is None or exc.code in (EXIT_PERM, EXIT_INTERNAL):
                runner.forced_error = exc
            if error is None:
                error = exc
    if runner.forced_error is not None:
        raise runner.forced_error
    if error is not None:
        raise error
    emit_log("INFO", "apply.ok", EXIT_OK,
             f"telemetry limitation verification passed: experiments={len(runner.observations)} "
             f"findings={len(runner.findings)}")
```
条件：见卡头前提；`finally` 只在备份与基线探针成功之后进入；若基线 `enabled=2` 或 `auditctl` 被拒，前置即终止，不执行任何弱化或恢复命令。
检测/噪声：`restore.*` 对应 `auditctl -e 1`、`auditctl -R`/`augenrules --load`、`systemctl start auditd` 与 `/etc/audit` 写入；`apply.ok`/`restore.failed` 为程序自产 `stderr` 日志，成功与失败均不打印 `audit.log` 原文。

### 11. 离线自检场景与全量断言

本段实现 `require`、`expect_card_error` 与 `run_selftest`：先跑一次正常链路（三项弱化均观察到断档并恢复、非 root `bpftool` 被拒、4 个 sysctl 读取成功、恢复复核通过），再依次注入 `fail_start`、`immutable`、`no_audit`、`nonroot_bpf_allowed`、`missing_drop_priv` 五个失败分支，核对退出码、短码与恢复状态。全部断言在内存中完成，不触碰系统命令与文件。

```python
# audit_ebpf_check.py 第 11/12 段：离线自检场景与全量断言
def require(condition: bool, detail: str) -> None:
    """自检断言：失败抛 CardError(E_VERIFY)，不依赖 python -O 会移除的 assert。"""
    if not condition:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"自检断言失败：{detail}")

def expect_card_error(runner: Runner, expected_code: int, expected_short: str) -> CardError:
    """运行 run_flow 并断言抛出指定退出码与短码；未抛错直接判自检失败。"""
    try:
        run_flow(runner)
    except CardError as exc:
        require(exc.code == expected_code,
                f"期望退出码 {expected_code}，实得 {exc.code}（{exc.short}）")
        require(exc.short == expected_short,
                f"期望短码 {expected_short}，实得 {exc.short}")
        return exc
    raise CardError(EXIT_VERIFY, "E_VERIFY", "期望抛出异常但流程成功返回")

def run_selftest(cfg: Config) -> None:
    """执行 6 个离线场景（1 正常 + 5 失败分支）；全部通过打印 self-check ok。"""
    emit_log("INFO", "selftest.begin", EXIT_OK, "start offline auditd/eBPF self-check")
    # 场景 1：正常链路，三项弱化逐项观察 EXECVE 断档并恢复
    normal = OfflineRunner(cfg)
    run_flow(normal)
    require(len(normal.observations) == len(EXPERIMENTS), "三项弱化观测数量不足")
    require(all(obs.gap and obs.execve_delta == 0 for obs in normal.observations),
            "存在未观察到 EXECVE 断档的弱化项")
    require(normal.enabled == 1 and normal.active, "正常路径恢复后状态不正确")
    require(len(normal.rule_list) == len(normal.baseline_rules), "正常路径规则数不一致")
    require(not normal.findings, "正常路径不应出现弱 sysctl findings")
    # 场景 2：auditd 启动失败（规则语法错误或端口冲突），恢复阶段仍失败且退出码 2
    start_fail = OfflineRunner(cfg, fail_start=True)
    expect_card_error(start_fail, EXIT_INTERNAL, "E_INTERNAL")
    require(start_fail.forced_error is not None, "启动失败分支未记录强制错误")
    require(not start_fail.active, "启动失败分支不应把 auditd 误判为活跃")
    # 场景 3：enabled=2 immutable 锁定，前置直接拒绝且不做弱化，退出码 4
    immutable = OfflineRunner(cfg, immutable=True)
    expect_card_error(immutable, EXIT_PERM, "E_PERM")
    require(immutable.enabled == 2 and not immutable.backup_created,
            "immutable 分支不应执行备份或弱化")
    # 场景 4：内核未启用 CONFIG_AUDIT（无规则），前置拒绝，退出码 3
    no_audit = OfflineRunner(cfg, no_audit=True)
    expect_card_error(no_audit, EXIT_VERIFY, "E_VERIFY")
    require(not no_audit.observations, "无审计内核分支不应进入弱化实验")
    # 场景 5：非 root bpftool 未被拒，eBPF 限制验证失败但仍完成恢复
    bpf_open = OfflineRunner(cfg, nonroot_bpf_allowed=True)
    expect_card_error(bpf_open, EXIT_VERIFY, "E_VERIFY")
    require(bpf_open.enabled == 1 and bpf_open.active, "eBPF 失败分支未执行恢复")
    # 场景 6：降权工具缺失，无法完成非 root 探测，退出码 3
    no_priv = OfflineRunner(cfg, missing_drop_priv=True)
    expect_card_error(no_priv, EXIT_VERIFY, "E_VERIFY")
    require(no_priv.enabled == 1 and no_priv.active, "降权缺失分支未执行恢复")
    print("selftest scenarios=6 experiments=3 observations=3 "
          "branches=fail_start,immutable,no_audit,bpf_open,missing_drop_priv")
    emit_log("INFO", "selfcheck.ok", EXIT_OK,
             "offline self-check passed: 6 scenarios, no system commands executed")
    print("self-check ok")
```
条件：见卡头前提；本段只实例化 `OfflineRunner`，不执行系统命令、不读写 `/etc/audit` 与 `<RULES_BACKUP>`；`--selftest` 下 `<AUDIT_BACKUP>` 的默认值不会在磁盘创建。
检测/噪声：仅向 `stdout` 打印校准摘要与 `self-check ok`，向 `stderr` 输出程序自产 JSON Lines；无主机审计事件、无 systemd 单元变更。

### 12. 主流程入口与异常兜底

本段实现 `main`：先解析 `--help`/参数与四层配置，再按模式选择 `LiveRunner`（`--apply`）或 `OfflineRunner`（默认 `--selftest`）；`CardError` 按自带退出码与短码写 `fatal` 日志，未预期异常统一归 `E_INTERNAL`(2) 兜底，不输出异常堆栈或敏感内容；`__main__` 调用 `sys.exit(main(sys.argv[1:]))`。

```python
# audit_ebpf_check.py 第 12/12 段：主流程入口与异常兜底
def main(argv: list[str]) -> int:
    """程序入口：解析参数与配置，按模式执行离线自检或实机验证，返回 D02 退出码 0–4。"""
    try:
        opts = parse_args(argv)
        if opts.help:
            usage()
            return EXIT_OK
        cfg = load_runtime_config(opts)
        if cfg.apply:
            # 实机模式由 LiveRunner 内部先做 root 与依赖前置，再进入统一流程
            run_flow(LiveRunner(cfg))
        else:
            # 默认离线内存模型，不执行系统命令、不修改主机审计状态
            run_selftest(cfg)
        return EXIT_OK
    except CardError as exc:
        # 受控错误按 CardError 自带退出码与短码输出 fatal，不打印堆栈
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        return exc.code
    except Exception:
        # 未预期异常统一按 E_INTERNAL(2) 兜底；实机路径此时可能未完成恢复，需人工按收尾回滚
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted: unexpected exception",
                 err="E_INTERNAL: unexpected exception")
        return EXIT_INTERNAL

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--apply` 必须在授权隔离测试机以 root 运行并先完成虚拟机快照；`--selftest` 跨平台可离线运行，不产生系统改动。
检测/噪声：`fatal` 日志按 `CardError` 的 code/shortCode 输出 rc=0–4，不写命令全文、审计日志原文与系统路径；`--help` 不读取配置、不访问系统状态。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与配置优先级，不读取配置、不访问系统状态 | 0 | `E_OK` |
| `--selftest` | 内存中完成 1 个正常链路与 5 个失败分支，打印校准摘要与 `self-check ok`；不执行系统命令、不创建备份文件 | 0 | `E_OK`（`selftest.begin`/`selfcheck.ok`） |
| `--apply` 正常链路 | 前置 → 备份 → 基线探针 → 三项单项弱化与断档观测 → 非 root `bpftool` 被拒与 4 个 sysctl 读取 → 恢复与复核 | 0 | `E_OK`（`apply.ok`） |
| `systemctl stop auditd` | `active=false`、`enabled=1`、规则仍在；`<TEST_CMD>` 后 `EXECVE` 计数不增长；随后 `systemctl start auditd` 恢复 | 0 | `experiment.auditd_stop.observed`/`.restored` |
| `auditctl -e 0` | `enabled=0`、规则仍在；`EXECVE` 计数不增长；随后 `auditctl -e 1` 恢复 | 0 | `experiment.enabled_off.observed`/`.restored` |
| `auditctl -D` | `auditctl -l` 为 `No rules`、`enabled=1`、auditd 活跃；`EXECVE` 计数不增长；随后 `auditctl -R <RULES_BACKUP>` 恢复（失败退化 `augenrules --load`） | 0 | `experiment.rules_flush.observed`/`.restored` |
| 非 root `bpftool prog list` 返回 `Operation not permitted` | 记录 `bpf.nonroot` 并继续；4 个 sysctl 弱值只记 WARN 与 findings，不判整体失败 | 0 | `bpf.nonroot`/`bpf.sysctl` |
| `auditctl` 非 root 被拒或 `--apply` 非 root | 前置直接拒绝，不做备份与弱化 | 4 | `E_PERM`（`branch.nonroot_denied`/`branch.auditctl_denied`） |
| 内核未启用 `CONFIG_AUDIT`、基线无规则或基线探针不可见 | 前置拒绝，不进入弱化，不写备份 | 3 | `E_VERIFY`（`branch.kernel_no_audit`/`branch.precondition_failed`） |
| `auditctl -e 1` 后 `enabled=2` immutable 锁定 | 前置或恢复时拒绝；提示重启隔离虚拟机，不做后续变更 | 4 | `E_PERM`（`branch.immutable_lock`） |
| `systemctl start auditd` 失败（规则语法错误、端口冲突） | 记 `branch.auditd_start_failed`，跳过剩余弱化，`finally` 做最佳努力恢复；读 `journalctl -u auditd --no-pager -n 20` 定位 | 2 | `E_INTERNAL`（`restore.failed`） |
| 非 root `bpftool` 成功列程序、返回未知错误，或降权工具缺失 | 记 `bpf_nonroot_allowed`/`bpf_nonroot_unexpected`/`bpf_nonroot_unverified`；`finally` 仍执行恢复与复核 | 3 | `E_VERIFY` |
| 恢复后 `enabled!=1`、规则数不一致、目录摘要不一致或新测试事件未出现 | 记 `restore_mismatch`，保留备份目录与 `stderr` 日志供人工回滚 | 3 | `E_VERIFY`（`restore.failed`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在、备份路径非法或 `<AUDIT_BACKUP>` 已存在、探针命令含 shell 元字符 | 不进入弱化；拒绝覆盖唯一备份 | 1 或 4 | `E_ARG` / `E_PERM` |
| 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象或字段类型不符 | 文件层拒绝 | 3 | `E_JSON` / `E_VERIFY` |
| 命令超时、必需命令缺失、备份/恢复 I/O 非权限失败 | 命令超时归 2，缺失依赖与校验未达成归 3，写权限拒绝归 4；`finally` 仍尝试恢复 | 2 / 3 / 4 | `E_TIMEOUT` / `E_VERIFY` / `E_PERM` |

## 对应检测观测

下列观测点按需求行逐项核对，并链接库内 [遥测覆盖与盲区检测映射](../../../检测响应/检测工程与证据/遥测覆盖与盲区/检测映射.md) 第 3 节与 [eBPF 监控与内核可见性检测映射](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/检测映射.md) 第 3、5 节；规则名与阈值**写卡时回填**，本卡为文档核对，未采集真实主机事件。

- **`auditctl -s` 的 `enabled` 值变化**：正常基线 `enabled 1`；`auditctl -e 0` 时变为 `enabled 0`，`auditctl -e 1` 恢复后回到 `1`；`enabled 2` 为 immutable 锁定。检测方向：周期性采集 `auditctl -s` 输出或 auditbeat 同类状态，对 `enabled` 由 1→0、2 与未授权变更告警；同时记录 `backlog`/`backlog_limit`/`lost`，`lost` 持续增长提示事件溢出。误报来自管理员维护窗口，需与变更单关联。对应规则名与阈值**写卡时回填**。
- **`audit.log` 在弱化前后的事件计数与断档区间**：`ausearch -m EXECVE` 计数按 `type=EXECVE` 统计；停 auditd、`-e 0`、`-D` 期间 `<TEST_CMD>` 不产生新事件，形成「弱化开始 → 恢复后首个 EXECVE 事件」的断档区间。检测方向：维护心跳探针与 `EXECVE` 计数趋势，超过阈值无新增事件或 `audit.log`/远端 syslog 同时静默即触发失联工单；注意 `auditd.conf` 日志轮转（`max_log_file`/`num_logs`）会切换文件，须按时间窗跨文件统计，不能只看单个文件。对应规则名与阈值**写卡时回填**。
- **systemd 单元停止记录**：`systemctl stop auditd` 产生 `journalctl -u auditd` 的停止/退出记录与 systemd 单元状态 `inactive`；`systemctl start auditd` 产生启动记录。检测方向：监控 `auditd.service` 的非维护期停止与异常退出，结合 `/etc/audit` 文件变更与 `auditctl -l` 规则数下降联合判定，降低单一服务重启误报。对应规则名与阈值**写卡时回填**。
- **非 root eBPF 权限拒绝与 sysctl 安全值**：非 root `bpftool prog list` 返回 `Operation not permitted` 是预期权限边界；`kernel.unprivileged_bpf_disabled>=1`、`kernel.perf_event_paranoid>=2`、`kernel.kptr_restrict>=2`、`dmesg_restrict=1` 表示限制较强。检测方向：把 4 个 sysctl 值纳入主机基线巡检，对从加固值回落为弱值（如 `unprivileged_bpf_disabled` 1→0、`dmesg_restrict` 1→0）告警；非零 `bpftool` 权限拒绝本身不是攻击证据，非 root 突然能列举程序才是异常信号。对应规则名与阈值**写卡时回填**。
- **恢复后测试事件是否重新出现**：恢复序列后 `auditctl -s` 应为 `enabled=1`、`auditctl -l` 规则数与基线一致、`/etc/audit` 目录摘要一致，且 `<TEST_CMD>`/`<RESTORE_CHECK>` 触发的 `EXECVE` 事件重新出现在 `audit.log`。检测方向：把「恢复后首个探针事件」作为闭环判据，若配置已恢复但事件不出现，检查 `auditd` 是否活跃、`/var/log/audit/audit.log` 是否可写及是否发生日志轮转。
- **ATT&CK 核对**：需求行列出的 `T1562.001`（Impair Defenses: Disable or Modify Tools，对应停止 auditd、`auditctl -D` 与规则篡改）、`T1562.006`（Impair Defenses: Indicator Blocking，对应通过内核审计与 eBPF 权限边界阻断遥测来源）、`T1070.002`（Indicator Removal: Clear Linux or Mac System Logs，对应审计日志断档与清除类手法）与更精确的 `T1562.007`（Disable or Modify Linux Audit System，对应直接关闭 Linux 审计子系统）均按 MITRE ATT&CK 编号与名称核对；离线写卡未联网复核站点页面版本，编号与名称以 <https://attack.mitre.org/techniques/T1562/> 与 <https://attack.mitre.org/techniques/T1070/> 当前版本为准。本卡专属规则映射条目与规则名**写卡时回填**。

## 清理与回滚

- 程序内兜底：`--apply` 的 `run_flow` 在 `try/finally` 中执行恢复序列——`auditctl -e 1` → `auditctl -R <RULES_BACKUP>`（失败退化 `augenrules --load`）→ `systemctl start auditd` → 用 `<AUDIT_BACKUP>/audit` 还原 `/etc/audit`；复核 `enabled=1`、规则数、目录摘要与一条新测试事件。任一步失败记 `restore.failed` 并返回 2/3/4，不静默成功。
- immutable 与启动失败的手工回滚：`enabled=2` 无法由 `auditctl` 解除，须重启隔离虚拟机并核对 `auditctl -s`；`systemctl start auditd` 失败时先 `journalctl -u auditd --no-pager -n 50` 检查规则语法与 `tcp_listen_port` 端口冲突，修正 `/etc/audit` 后 `augenrules --load && systemctl restart auditd`，再 `auditctl -s` 与 `ausearch -m EXECVE -ts recent` 复核。
- 备份核对与删除：保留 `<AUDIT_BACKUP>` 与 `<RULES_BACKUP>` 直到 `restore.done` 与人工复核通过，再 `rm -rf <AUDIT_BACKUP> <RULES_BACKUP>`；若中途退出且未确认恢复，**不要删除备份**，按上条手工回滚并比对目录摘要。
- 删除测试产物：删除 `python3 -m py_compile` 产生的 `__pycache__/`、重定向的 `verify.jsonl` 与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无备份副本、日志与二进制残留。
- 环境复验：核对 `auditctl -s` 为 `enabled 1` 且与基线 `backlog`/`lost` 趋势一致、`auditctl -l` 与 `<RULES_BACKUP>` 一致、`systemctl is-active auditd` 为 `active`、4 个 sysctl 值与测试前一致、`<TEST_CMD>` 后 `ausearch -m EXECVE -ts recent` 能看到新事件；清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_AUDIT_BACKUP` 等环境变量（Bash `unset CSKF_*`）；最后恢复虚拟机快照或关闭本次实验快照，避免影响后续实验。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（代码卡卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-267 需求行与交付约定）、[代码卡 README](README.md)（目录用途与认领）；本次按任务边界只写本卡文件，未改 README 与交接清单。
- [遥测覆盖与盲区检测映射](../../../检测响应/检测工程与证据/遥测覆盖与盲区/检测映射.md) 第 3 节（auditd 服务退出、`enabled`/`lost` 与心跳缺失告警）、[eBPF 监控与内核可见性检测映射](../../../Linux/Linux与内核攻防/eBPF监控与内核可见性/检测映射.md) 第 3、5 节（auditd 系统调用审计、eBPF 枚举与 `bpf` 命令号字段）。

### 官方文档与标准

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| auditctl(8) / auditd(8) / augenrules(8) / ausearch(8) | Red Hat / Linux Audit 项目 | <https://man7.org/linux/man-pages/man8/auditctl.8.html> ；<https://man7.org/linux/man-pages/man8/auditd.8.html> | audit 3.0+（以靶场发行版手册为准） | 手册页按各自发布方许可 |
| bpftool(8) | Linux 内核社区 | <https://www.kernel.org/doc/html/latest/bpf/bpftool.html> | bpftool 7.x | GPL-2.0（文档与工具随内核树） |
| kernel parameters（sysctl 文档） | Linux 内核社区 | <https://docs.kernel.org/admin-guide/sysctl/kernel.html> | Linux 5.15+/6.x | GPL-2.0（文档随内核树） |
| MITRE ATT&CK：T1562.001、T1562.006、T1562.007、T1070.002 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/> ；<https://attack.mitre.org/techniques/T1070/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python 单文件源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Linux 内核、audit、systemd、bpftool、MITRE ATT&CK 名称、编号、sysctl 键名与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥、真实主机名与外部服务地址；示例时间戳、目录摘要与事件文本均为虚构或离线内存模拟值。
取得日期：2026-12-23。
