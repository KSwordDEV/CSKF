# Linux 诊断与日志审计检查卡

本目录收录 [BLUE-HANDOFF.md](../../BLUE-HANDOFF.md)「二十、Linux 诊断与日志审计卡（对照 R-LDIAG）」的防守检查命令卡（`B-LDIAG-*`）。每张卡给出适用系统与版本、权限与前提、完整可复制命令、预期输出或字段样例、失败或空结果判据、对应事件与日志字段、来源与许可、证据状态；占位符统一用尖括号，示例仅用合成值或文档网段，不含真实主机、账户、凭据或生产日志敏感数据。

所有卡默认只读核对，不修改 sysctl、审计规则、计划任务、账户权限、文件属性或日志留存；事件号与字段按目标发行版、内核版本与工具版本核对。基础既有卡另见 [../Linux/防守检查命令卡/README.md](../Linux/防守检查命令卡/README.md)。

## 卡片列表

| 编号 | 检查卡 | 一句话用途 |
| --- | --- | --- |
| B-LDIAG-01 | [跟踪前提.md](跟踪前提.md) | 核对 Yama ptrace 限制、CAP_SYS_PTRACE、`hidepid` 与 namespace 对采集的影响 |
| B-LDIAG-02 | [端口归属.md](端口归属.md) | 用 `ss`、`lsof`、`/proc/<PID>/fd` 交叉核对监听端口与进程归属 |
| B-LDIAG-03 | [systemd与日志完整性.md](systemd与日志完整性.md) | 检查 unit 状态、journald 持久化开关、日志截断与轮转丢失 |
| B-LDIAG-04 | [auditd覆盖.md](auditd覆盖.md) | 核对 `auditctl -l` 规则、丢事件计数、`ausearch` 查询与字段判读 |
| B-LDIAG-05 | [定时任务审计.md](定时任务审计.md) | 枚举 crontab、`/etc/cron.*`、systemd timer 与 `atq` 并给出异常判据 |
| B-LDIAG-06 | [账户与权限审计.md](账户与权限审计.md) | 检查 `getent passwd`、`sudoers` 语法、`getcap`/`getfacl` 与 SUID 异常 |
| B-LDIAG-07 | [内核参数与模块.md](内核参数与模块.md) | 核对 `sysctl` 非默认项、模块列表、签名与持久化位置 |
| B-LDIAG-08 | [包与文件完整性.md](包与文件完整性.md) | 用 `rpm -V`、`dpkg -V`、`debsums` 与 AIDE/哈希基线检查文件改动 |
| B-LDIAG-09 | [容器宿主核对.md](容器宿主核对.md) | 用 `nsenter`、`lsns`、进程 namespace、挂载与设备映射交叉核对容器与宿主 |
| B-LDIAG-10 | [采集与留存.md](采集与留存.md) | 检查日志轮转、时间同步、离线保留与审计缺口检测 |
