# Linux 权限配置：sudoers、capabilities、umask 与 systemd 沙箱

## 标题与范围

本目录聚焦 Linux 主机上「如何把权限配到最小可用」：sudo 委托、文件默认权限、进程 capability、PAM/资源限制与 systemd 单元沙箱。内容以授权管理员视角的配置核对与检测观测为主，不提供针对第三方主机的提权利用步骤。

本文件为专题导览，正文拆解以库内既有材料与公开标准/文档名称为依据，不伪造未取得的上游原文；证据状态为 **文档核对**。

## 机制与材料拆解

### sudo 与账户委托

- `/etc/sudoers` 与 `/etc/sudoers.d/*` 通过 `visudo -c` 校验语法；条目按用户/组、主机、命令列表与可选标签（`NOPASSWD`、`SETENV`、`LOG_INPUT`）定义，通配符命令（如 `/bin/cat *`）常扩大实际权限。
- `Defaults` 可设置 `requiretty`、`env_reset`、`secure_path`、`logfile` 与 `timestamp_timeout`；审计时核对条目是否允许无密码、任意参数或编辑文件类命令。
- 集中管理（LDAP/SSSD）下 `sudo` 规则来源与本地缓存目录 `/var/lib/sudo/lectured` 需一并核对，避免本地残留规则与集中策略冲突。

### 文件权限与 capability

- `umask` 决定新文件/目录默认去掉的位，登录 shell、systemd 服务与容器构建上下文可能不同；`/etc/profile`、`/etc/login.defs` 与 systemd `UMask=` 是常见配置点。
- capability 把 root 特权拆为可授予个体进程的能力集合，可用 `getcap -r /`、`capsh --print`、`getpcaps <PID>` 核对；文件 capability 保存在扩展属性，复制或打包时容易丢失。
- `setcap` 给二进制赋予 `cap_net_bind_service` 等能力时，应同时确认该二进制可被非受信用户执行；`systemd` 服务可用 `AmbientCapabilities=`/`CapabilityBoundingSet=` 精确限制。

### systemd 单元与 PAM 沙箱

- systemd 常用隔离项：`User=`/`Group=`、`NoNewPrivileges=yes`、`ProtectSystem=strict`、`ProtectHome=read-only`、`PrivateTmp=yes`、`PrivateDevices=yes`、`ProtectKernelTunables=yes`、`RestrictAddressFamilies=` 与 `SystemCallFilter=`；核对 `systemctl cat <UNIT>` 与 `systemd-analyze security <UNIT>` 的实际生效值。
- `ReadWritePaths=`/`BindPaths=` 是隔离边界例外，需逐条核对是否暴露敏感目录；unit 文件权限与 drop-in 目录 `/etc/systemd/system/<UNIT>.d/` 同样影响生效配置。
- PAM 的 `pam_limits`、`pam_exec`、`pam_access` 与 `/etc/security/limits.conf` 影响登录会话与资源上限，修改后需回归登录与定时任务行为。

## 相关库内材料

- [Linux 进程能力](../进程能力/README.md)
- [systemd 服务](../systemd服务/README.md)
- [Linux 文件权限](../文件权限/README.md)
- [Linux 权限边界](../权限边界/README.md)

## 检测观测与核对清单

| 观测源 | 字段/信号 | 误报边界 |
| --- | --- | --- |
| sudo 日志 | `/var/log/auth.log` 或 journal 中 `sudo:` 记录的命令、`COMMAND=`、用户、终端、会话 | 运维批量脚本与管理平台会正常使用 sudo，需要绑定源账户、命令与变更单 |
| 账户与组变更 | `useradd`/`usermod`/`gpasswd` 的 auditd 记录、`/etc/passwd`/`/etc/group` 与 `/etc/sudoers` 文件 ctime | 自动化配置管理会周期性重写文件，需按时间窗与进程名过滤 |
| capability 与 systemd 配置 | `getcap` 输出、`systemctl show` 属性、`journalctl -u <UNIT>` 启动失败与权限拒绝 | 合法服务升级会重设 capability 或 unit 选项，需与发布记录对照 |

核对清单：

- [ ] 运行 `visudo -c`，逐条检查 sudoers 是否存在 `NOPASSWD`、通配命令、`SETENV` 与文件编辑类命令。
- [ ] 核对 `umask` 在登录 shell、systemd 与容器中的值，确认敏感文件不会创建为组可写。
- [ ] 枚举带文件 capability 的对象，确认执行位、属主与预期使用者一致。
- [ ] 用 `systemd-analyze security` 与 `systemctl cat` 检查 unit 沙箱与例外路径。
- [ ] 修改 sudoers/unit/PAM 前保存原文件与生效基线，变更后用错误路径与最小权限路径各验证一次。

## 判定顺序与常见误判

- 只检查 `/etc/sudoers` 而忽略 `/etc/sudoers.d/` 与集中目录服务下发规则。
- 看到二进制带 capability 就判定漏洞，未确认其执行权限与调用入口是否对非受信用户开放。
- 把 `ProtectSystem=strict` 当作完全只读，忽略 `ReadWritePaths=` 例外与运行时重启后的生效状态。
- 修改 PAM/limits 后未验证新登录会话，导致已有会话与策略不一致。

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

目录状态：保留为 Linux 权限配置入口。本轮补齐配置核对机制与检测清单；与 [Linux/文件权限](../文件权限/README.md)、[Linux/权限边界](../权限边界/README.md) 形成互补，不删除目录，合并需维护者确认。

## 来源与许可

- 来源：本项目专题导览与方法核对，引用库内既有材料及公开规范/产品文档名称；未附新增上游原文，离线上游证据以所链既有目录为准。
- 取得时间：2026-12-24（本轮整理）。
- 许可：自写中文导览采用 MIT；所链库内文档与第三方上游原文各自沿用其原许可，非 MIT 上游独立归档、不并入自写 MIT 内容。
- 适用条件：面向离线检索与自有/授权环境核对；示例与占位符只使用回环、私网或文档网段，不写真实凭据、C2 地址或第三方目标。
- 证据状态：`文档核对`。
