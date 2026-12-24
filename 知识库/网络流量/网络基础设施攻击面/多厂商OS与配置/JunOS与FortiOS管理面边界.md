# Junos OS 23.4R2 与 FortiOS 7.4/7.6 管理面边界（R-DEEP-100）

范围：Juniper Junos OS 23.4R2 相关登录类/权限位/精确匹配权限/候选配置回滚，以及 Fortinet FortiOS 7.4.0、7.6.0 的管理员层级、备份导出与 VDOM 边界。用于授权资产的管理面权限核对；不提供口令恢复、越权或针对第三方部署的操作步骤。

## 机制与材料拆解

### 1. Junos OS 登录类与权限位（23.4R1/R2 条款）

- [上游原文/文档/Juniper-UserAccess.pdf](上游原文/文档/Juniper-UserAccess.pdf)（Junos OS User Access and Authentication Administration Guide，Published 2026-12-10，PDF 第 27 页）表 1 列出预定义登录类：`operator` = `clear, network, reset, trace, and view`；`read-only` = `view`；`superuser or super-user` = `all`；`unauthorized` = `None`。原文同时说明：“SFTP and SCP server functionality is disabled when using the operator or read-only predefined login classes.”
- 同页 23.4R2 版本条款：“Starting in Junos OS Evolved Release 23.4R2, the superuser login class cannot write to the /var/log/ directory. Only the root user can write into /var/log/.” 这是 23.4R2 管理面与 shell 文件权限边界的关键差异，核对日志写入失败时需区分登录类与 root 身份。
- 同页“Permission Bits”原文：“Each top-level CLI command and each configuration statement has an access privilege level associated with it. Users can execute only those commands and configure and view only those statements for which they have access privileges.” 两种权限形式：“‘Plain’ form—Provides read-only capability for that permission type. An example is interface.”；“-control form—Provides read and write capability for that permission type. An example is interface-control.”
- PDF 第 33 页给出自定义登录类配置示例（`permissions [ view ]`、`permissions all` 与含 `rollback` 权限位的 `operation` 类），并写明 23.4R1 起新增精确匹配权限：“Starting in Junos OS and Junos OS Evolved Release 23.4R1, you can use the allow-configuration-exact-match and deny-configuration-exact-match configuration statements to control exact match access privileges.”
- 表 2“Login Class Permission Flags”（PDF 第 28–30 页）对高影响权限位的原文定义：`configure` — “Can enter configuration mode (using the configure command) and commit configurations (using the commit command).”；`maintenance` — “Can perform system maintenance, including starting a local shell on the device and becoming the superuser in the shell (using the su root command) and halting and rebooting the device (using the request system commands).”；`rollback` — “Can use the rollback command to return to a previously committed configuration.”；`secret` / `secret-control` — “Can view passwords and other authentication keys in the configuration.” / “Can view and modify passwords and other authentication keys in the configuration.”
- 权限位核对要点：`maintenance` 不等于 `all`，但可通过 `su root` 取得 shell root；`secret-control` 可直接改写配置中的认证密钥；`rollback` 可回退到先前已提交配置。三者应作为高影响登录类字段单独审计，而非仅关注 `superuser`。
- 预定义类不可修改，原文：“You cannot modify the predefined login classes.”；自定义类需在 `[edit system login class <CLASS_NAME>]` 下明确 `permissions` 与 `allow-configuration`/`deny-configuration` 规则，后续章节还给出正则形式的命令与配置语句允许/拒绝规则（PDF 目录“Regular Expressions to Allow and Deny Operational Mode Commands, Configuration Statements, and Hierarchies”）。

### 2. Junos OS 候选配置与自动回滚（netmiko 驱动静态摘录）

- [上游原文/netmiko/juniper.py](上游原文/netmiko/juniper.py) 的 `JuniperBase.commit()`（第 123–206 行）整理了候选配置提交的三条分支：`commit`、`commit check`（`commit_marker = "configuration check succeeds"`）与 `commit confirmed` / `commit confirmed <confirm_delay>`（`commit_marker = "commit confirmed will be automatically rolled back in"`）。`commit confirmed` 未在规定时间确认时自动回滚，是远程变更的安全边界。
- 同文件 `check_config_mode()`（第 69–84 行）注释指出“Juniper unfortunately will use # as a message indicator when not in config mode. For example, with commit confirmed.”，因此不能用 `#` 单独判定配置模式；`check_string` 默认为 `]`。
- 同文件 `_determine_mode()`（第 41–54 行）用 `root@|%|\$` 识别 shell 模式，用 `>` 或 `#` 识别 CLI 模式；`_enter_shell()` 使用 `start shell sh`。管理面审计时须区分登录类权限与 shell/root 权限。
- 同文件 `strip_context_items()`（第 213–238 行）列出 Junos 输出中需要剥离的上下文标记：`[edit...]`、`{master:0}`、`{backup:1}`、`{line...}`、`{primary...}`、`{secondary...}`。解析配置审计输出时需先剔除这些标记，否则同一命令在不同路由引擎/主备状态下会被误判为不同输出。
- [上游原文/netmiko/ssh_dispatcher.py](上游原文/netmiko/ssh_dispatcher.py) 第 324–326 行将 `juniper`、`juniper_junos`、`juniper_screenos` 映射到不同驱动类，核对资产时不可混用 ScreenOS 与 Junos OS 命令。

### 3. FortiOS 7.4.0 / 7.6.0 管理员层级与权限分组

- [上游原文/文档/FortiOS-7-4-Administrator-Profiles.html](上游原文/文档/FortiOS-7-4-Administrator-Profiles.html) 与 [上游原文/文档/FortiOS-7-6-Administrator-Profiles.html](上游原文/文档/FortiOS-7-6-Administrator-Profiles.html) 原文一致：“By default, the FortiGate has an admin administrator account that uses the super_admin profile. super_admin profile This profile has access to all components of FortiOS, including the ability to add and remove other system administrators.”
- 同章明确备份/恢复权限边界：“For certain administrative functions, such as backing up and restoring the configuration, super_admin access is required.”；“The super_admin profile cannot be deleted or modified. Lower level administrator profiles cannot backup or restore the FortiOS configuration.”；“Access to CLI diagnose commands can also be disabled for global and VDOM level administrators.”
- CLI 配置对象原文：“config system accprofile / edit <name> / set secfabgrp {none | read | read-write} / set ftviewgrp {none | read | read-write} / set authgrp {none | read | read-write} / set sysgrp {none | read | read-write | custom} / set netgrp {none | read | read-write | custom} / set loggrp {none | read | read-write | custom} / set fwgrp {none | read | read-write | custom}”。每个功能组独立设置 `none`/`read`/`read-write`（部分支持 `custom`），构成最小权限基线。`super_admin` 账户重命名需先建立第二个管理员账户。
- 权限分组核对含义：`sysgrp` 控制系统与管理员配置，`authgrp` 控制认证配置，`loggrp` 控制日志查看与设置，`netgrp`/`fwgrp` 控制网络与防火墙策略；把 `sysgrp` 或 `loggrp` 从 `read` 提升为 `read-write` 会显著扩大管理面影响范围，应与变更工单核对。

### 4. FortiOS VDOM 边界

- [上游原文/文档/FortiOS-7-4-VDOM-Overview.html](上游原文/文档/FortiOS-7-4-VDOM-Overview.html) 与 [上游原文/文档/FortiOS-7-6-VDOM-Overview.html](上游原文/文档/FortiOS-7-6-VDOM-Overview.html) 原文：“In multi VDOM mode, the FortiGate can have multiple VDOMs that function as independent units. When multi VDOM mode is first enabled, all VDOM configurations will move to the root VDOM by default. The root VDOM cannot be deleted, and remains in the configuration even if it is not processing any traffic.”
- 同章区分全局与每 VDOM 配置：“Global settings are configured outside of a VDOM. They effect the entire FortiGate, and include settings such as interfaces, firmware, DNS, some logging and sandboxing options, and so on.” 因此 VDOM 级管理员可见范围不等于全局配置范围。
- [上游原文/netmiko/fortinet_ssh.py](上游原文/netmiko/fortinet_ssh.py) 的 `FortinetSSH._vdoms_enabled()`（第 57–63 行）用 `get system status | grep Virtual` 匹配 `Virtual domain configuration: (multiple|enable|split-task)` 判定多 VDOM；`_config_global()`（第 65–74 行）执行 `config global`，`disable_paging()`（第 84–110 行）在多 VDOM 时先进入 `config global` 再执行 `config system console / set output standard / end`，`cleanup()`（第 177–191 行）恢复原 `output` 模式。管理员权限不足时 `config global` 会失败，这也是权限边界的可观测信号。

### 5. FortiOS 配置备份与导出差异

- [上游原文/文档/FortiOS-7-4-Configuration-Backups.html](上游原文/文档/FortiOS-7-4-Configuration-Backups.html) 原文：“You can use the GUI or CLI to back up the configuration in FortiOS or YAML format.”；备份文件中口令与密钥被替换为 `FortinetPasswordMask`；“Encryption Enable Encryption to encrypt the configuration file. A configuration file cannot be restored on the FortiGate without a set password.”
- [上游原文/文档/FortiOS-7-6-Config-Backups-Reset.html](上游原文/文档/FortiOS-7-6-Config-Backups-Reset.html) 在相同说明基础上补充算法：“Encryption is performed using AES-GCM algorithm.”；7.6 文件名标题为《Configuration backups and reset》，明确重置到出厂默认会清除现有配置，需依赖可用备份恢复。
- 配置拆解：备份文件含配置全量对象且 `FortinetPasswordMask` 仅遮蔽任意口令字段，仍可能包含拓扑、地址对象与策略；应按敏感配置管理，导出与存储需授权，不把备份文件当作无害文本共享。

| 版本 | 备份格式 | 加密与恢复约束 |
| --- | --- | --- |
| FortiOS 7.4.0 | FortiOS 格式或 YAML 格式；FortiOS 格式可保存到本地 PC、USB、FTP、TFTP（FTP/TFTP 仅 CLI） | 可启用文件加密；未设置密码无法恢复；备份 VPN 证书需启用加密 |
| FortiOS 7.6.0 | 同上，章节标题为《Configuration backups and reset》 | 明确“Encryption is performed using AES-GCM algorithm.”；重置到出厂默认会清除配置，需依赖备份恢复 |

### 6. 管理面只读核对起点

- Junos 只读核对：`show system login`、`show configuration system login`、`show configuration | compare rollback <N>`（只读比对候选与回滚点），以及 `show system commit`；具体字段与可用性写卡时核对。
- FortiOS 只读核对：`get system status`（含 `Virtual domain configuration` 与 `Version` 行）、`show system admin`、`show system accprofile`、`get system console`；多 VDOM 下读取全局对象需 `config global` 权限，低权限账户失败属预期边界。
- 两平台均应先记录 `<DEVICE_IP>`、`<OS_VERSION>`、`<ADMIN_ACCOUNT>`、`<LOGIN_CLASS>` / `<ACCPROFILE>`、`<VDOM_MODE>`，再比对账号与权限基线，避免在未确认授权范围的会话中执行模式切换。

## 检测观测与核对清单

- 信号：Junos 登录类被改为 `permissions all` 或新增 `allow-configuration-exact-match` 放行敏感层级；`commit confirmed` 后未确认触发自动回滚；FortiOS 新增 `super_admin` 账户或自定义 `accprofile` 提升 `sysgrp`/`loggrp` 为 `read-write`；`config global` 被低权限管理员尝试；配置备份导出频率或目标异常。
- 日志与事件字段：Junos 核对 `show system login`、登录类与配置变更审计（`syslog`/`commit` 日志）；FortiOS 核对事件日志中的管理员登录、`config` 变更与备份/还原操作；具体字段名与 SIEM 映射写卡时核对。
- 核对顺序：①采集 `<DEVICE_IP>`、`<OS_VERSION>`、`<LOGIN_CLASS>` / `<ACCPROFILE>`、`<VDOM_MODE>`；②确认默认管理员账户是否已重命名且存在第二个管理员；③核对 `super_admin`/`super-user` 账户清单与最近登录来源；④核对 VDOM 级管理员是否被授予 `config global` 或备份权限；⑤核对配置导出记录与备份文件加密状态。

| 核对项 | 只读证据 | 需关联判断 |
| --- | --- | --- |
| Junos 登录类权限位 | `show configuration system login` | 是否新增 `maintenance`、`secret-control`、`rollback` 或精确匹配放行 |
| Junos 提交与回滚 | `show system commit`、`show system commit detail` | `commit confirmed` 自动回滚与手工 `rollback` 的来源和工单 |
| FortiOS 管理员层级 | `show system admin`、`show system accprofile` | `super_admin` 账户数量、默认 `admin` 是否已重命名 |
| FortiOS VDOM 与全局 | `get system status`、`config global` 可达性 | 多 VDOM 模式下管理员是否被授予全局配置权 |
| FortiOS 配置导出 | 事件日志中备份/还原记录 | 导出目标、加密状态与文件保管责任 |

- 误报边界一：Junos 23.4R2 `superuser` 登录类不能写 `/var/log/` 是版本设计，不等于审计功能失效。
- 误报边界二：Junos 提示符 `#` 可能是 `commit confirmed` 消息标识而非配置模式（见 `juniper.py` 注释）。
- 误报边界三：FortiOS 多 VDOM 下 `config global` 失败可能来自账户权限不足，而非设备不支持 VDOM。
- 权限/检测映射：ATT&CK ID 写卡时核对（本批未逐条映射 technique ID）。

## 来源与许可

- 来源：netmiko（https://github.com/ktbyers/netmiko），固定提交 `228851505114e80ab4bbac382751262af0819196`，MIT 许可，库内 [上游原文/netmiko/LICENSE](上游原文/netmiko/LICENSE)；文件说明见 [上游原文/README.md](上游原文/README.md)。
- 来源：Juniper《Junos OS User Access and Authentication Administration Guide》（Published 2026-12-10，© 2026 HPE Development LP）与 Fortinet FortiOS 7.4.0 / 7.6.0 Administration Guide 官方快照，存于 `上游原文/文档/`，版权归各发布者，独立归档，不并入自写 MIT 内容。
- 取得时间：2026-12-24。
- 适用条件：仅用于授权资产的管理面基线核对；Juniper 文档为 2026-12-10 版且正文含 23.4R1/R2 条款，不等同于 23.4R2 专属手册；FortiOS 7.4/7.6 差异按原文记录，其他分支写卡时核对。
- 证据状态：静态摘录。
