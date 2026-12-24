# Cisco IOS 15.2 / IOS-XE 17.9 / NX-OS 10.x 配置边界（R-DEEP-099）

范围：Cisco IOS 15.2(5)E、IOS-XE Cupertino 17.9.x 与 Nexus 9000 NX-OS 10.4(x) 的特权级别、AAA 认证回退、配置寄存器、运行配置与启动配置差异。用于授权资产的管理面配置拆解与只读核对；不含针对第三方部署的口令恢复执行步骤或绕过操作。R-AUDIT-35 的 CVE 版本矩阵见 [边界设备CVE矩阵](../边界设备CVE矩阵/README.md)。

## 机制与材料拆解

### 1. 特权级别与命令重映射（IOS / IOS-XE）

- [上游原文/文档/Cisco-IOS-XE-17-9-Privilege-Levels.html](上游原文/文档/Cisco-IOS-XE-17-9-Privilege-Levels.html) 与 [上游原文/文档/Cisco-IOS-15-2-Privilege-Levels.html](上游原文/文档/Cisco-IOS-15-2-Privilege-Levels.html) 是 Cisco 官方《Controlling Switch Access with Passwords and Privilege Levels》章节。17.9.x 默认行为原文：“Enable password and privilege level: No password is defined. The default is level 15 (privileged EXEC level). The password is not encrypted in the configuration file.”；“Enable secret password and privilege level: No password is defined. The default is level 15 (privileged EXEC level). The password is encrypted before it is written to the configuration file.”
- 同章规定命令行默认级别：“For level, the range is from 0 to 15. Level 1 is for normal user EXEC mode privileges. Level 15 is the level of access permitted by the enable password.” 并给出单条命令提权的配置语法：`privilege mode level level command`，示例为 `privilege exec level 14 configure`；`mode` 可取 `configure`、`exec`、`interface`、`line`。
- 同章“Monitoring Switch Access with Passwords and Privileges”表列出 `show privilege`（Displays the privilege level configuration），可作为只读核对入口；`service password-encryption` 仅对配置文件中的明文口令做弱混淆，不等同于 `enable secret` 的哈希存储。
- 17.9.x 章节另列“Disabling Password Recovery”与 `no service password-recovery` 相关限制，但本文不展开恢复步骤；物理/控制台访问与恢复能力必须作为独立资产项核对。
- 同章“Changing the Default Privilege Level for Lines”给出 `line vty <LINE>` 下的 `privilege exec level <LEVEL>`，并注明用户在登录后可用 `enable <LEVEL>` 覆盖线路默认级别；`show privilege` 是核对当前会话级别与命令可用性的官方只读命令。
- 加密语义拆解（17.9.x“Additional Password Security”）：`enable secret` 在写入配置文件前执行哈希，`enable password` 在配置文件中未加密；`service password-encryption` 只提供配置文件层面的弱混淆，用于防止直接阅读，不能替代 `enable secret` 或外部 AAA。审计中发现 `enable secret` 被删而仅保留 `enable password` 时，应记录为认证强度下降信号。

### 2. 配置寄存器与启动行为（IOS / IOS-XE）

- [上游原文/文档/Cisco-Config-Register-Use.html](上游原文/文档/Cisco-Config-Register-Use.html) 原文：“The configuration register can be set from configuration mode with the config-register command. From ROMmon, execute the confreg command. Issue the show version command to view the current setup of the configuration register”。
- 同文对 `0x2142` 的说明：“Ignores the contents of Non-Volatile RAM (NVRAM) (ignores configuration)”；并注明“configuration register 0x2142 is used for Password Recovery procedures as it can ignore the contents of NVRAM”。因此 `show version` 输出中的配置寄存器值是判断启动是否跳过 NVRAM 的关键只读字段。
- 位含义原文节选：“00-03 0x0000-0x000F Boots Field Parameters: 0x0000 - Stays at the system bootstrap prompt. 0x0001 - Boots the first system image in onboard Flash memory (EPROM). 0x0002-0x000F - Specifies a default netboot filename.”；“06 0x0040 Ignore NVRAM contents.”；“08 0x0100 Break disabled.”；“13 0x2000 Boots default ROM software if network boot fails.”。核对寄存器时按位拆分，不只看最终十六进制值。
- 配置拆解：默认启动通常从 NVRAM 读取 `startup-config`；寄存器使设备忽略 NVRAM 时，设备会以缺省配置启动，`running-config` 与 NVRAM 中保存的配置不再一致。核对时须同时记录寄存器值、`show version` 的 uptime 与上次重载原因，避免把“配置被清空”误判为“配置未保存”。
- 资产核对项：将 `<CONFIG_REGISTER>`、`<BOOT_SYSTEM>`、`<LAST_RELOAD_REASON>` 三项与变更工单关联；如果 `0x0040` 或 `0x2142` 生效且无对应维护记录，应标为待核查而不是直接判为恶意。

### 3. 运行配置与启动配置（IOS / IOS-XE / NX-OS）

- [上游原文/netmiko/cisco_ios.py](上游原文/netmiko/cisco_ios.py) 的 `CiscoIosBase.save_config()`（第 57–61 行）默认命令为 `write mem`，注释为 `Saves Config Using Copy Run Start`；`CiscoIosBase.set_base_prompt()`（第 23–42 行）说明“Cisco IOS/IOS-XE abbreviates the prompt at 20-chars in config mode”，实现中把 `base_prompt` 截断为 16 字符。这解释了长主机名在配置模式下提示符被截断的现象，不能据此判断设备身份变化。
- [上游原文/netmiko/cisco_nxos.py](上游原文/netmiko/cisco_nxos.py) 的 `CiscoNxosBase.save_config()`（第 34–64 行）默认命令为 `copy running-config startup-config`，并先调用 `self.enable()`；`CiscoNxosFileTransfer.remote_md5()`（第 166–175 行）使用 `show file <file_system><remote_file> md5sum` 校验文件，`normalize_linefeeds()`（第 19–23 行）注释指出 NX-OS 9K 存在异常回车导致 MD5 不一致的问题。
- [上游原文/netmiko/cisco_base_connection.py](上游原文/netmiko/cisco_base_connection.py) 的 `CiscoBaseConnection.enable()`（第 18–31 行）默认 `cmd="enable"`，`exit_enable_mode()`（第 35–37 行）默认 `exit_command="disable"`；[上游原文/netmiko/ssh_dispatcher.py](上游原文/netmiko/ssh_dispatcher.py) 第 251–252 行将 `cisco_ios`、`cisco_nxos` 分别映射到 `CiscoIosSSH`、`CiscoNxosSSH`。这些是自动化只读巡检时的模式判定依据，不产生配置变更。
- [上游原文/文档/Cisco-NX-OS-10-4-AAA.html](上游原文/文档/Cisco-NX-OS-10-4-AAA.html) 的 AAA 配置步骤写明“(Optional) copy running-config startup-config — Copies the running configuration to the startup configuration.”；并列出 `show aaa authentication`（Displays the configuration of the console login authentication methods）与 `aaa authentication login default` 的本地/RADIUS/TACACS+ 方法池。
- AAA 方法语法原文：“aaa authentication login default { group group-list [ none ] | local | none }”，示例为 `aaa authentication login default group radius`；`group-list` 可为 `radius` 全局池或命名的 RADIUS/TACACS+/LDAP 服务器子集，“The local method uses the local database for authentication.”。章节还包含“Disable fallback to local authentication”、“Log successful and failed login attempts”与“Configure login block per user”，说明外部 AAA 故障时的本地回退与登录失败记录应作为独立配置项核对。

### 4. NX-OS 用户角色与 RBAC（10.4(x)）

- [上游原文/文档/Cisco-NX-OS-10-4-RBAC.html](上游原文/文档/Cisco-NX-OS-10-4-RBAC.html) 原文：“network-admin—Complete read-and-write access to the entire Cisco NX-OS device”、“network-operator or vdc-operator—Complete read access to the entire Cisco NX-OS device”。
- 同章明确限制：“The network-operator role does not have access to the show running-config or show startup-config commands.”；“By default, the user accounts without an administrator role can access only the show, exit, end, and configure terminal commands.”；Nexus 9000 仅支持单个 VDC，因此 `vdc-admin` 与 `network-admin` 权限等同。
- 角色创建与核对：`role name <ROLE_NAME>` 进入角色配置模式，`rule <NUM> deny read-write oid ...` 可限制 SNMP OID 写权限；验证命令包括 `show role`、`show role feature`、`show user-account`、`show cli syntax roles network-admin`。官方说明“You can configure up to 64 user roles. Each user role can have up to 256 rules.”
- 官方验证命令表节选：`show cli syntax roles network-admin` 显示 `network-admin` 可用命令语法；`show cli syntax roles network-operator` 显示 `network-operator` 可用命令语法；`show role` 显示用户角色配置。权限核对时以该表输出与账号实际绑定角色交叉比对，避免只看角色名。
- 同章包含“About no service Password-Recovery”与“Enable no service Password-Recovery”小节，与 IOS 的口令恢复禁用能力对应；该设置属于不可逆管理决策，核对时仅记录是否启用及对应工单，不执行恢复流程。

### 5. 三平台差异对照

| 维度 | IOS 15.2(5)E / IOS-XE 17.9.x | NX-OS 10.4(x) |
| --- | --- | --- |
| 权限模型 | 0–15 级 + `privilege <mode> <level> <command>` 逐命令重映射 | 预定义/自定义角色 + 命令/特性/OID 规则（最多 64 角色、每角色 256 规则） |
| 只读核对入口 | `show privilege`、`show version` | `show role`、`show user-account`、`show aaa authentication` |
| 配置保存 | `write mem` / `copy running-config startup-config` | `copy running-config startup-config` |
| 启动绕开 NVRAM | `config-register 0x2142`（仅记录寄存器字段，不执行恢复） | `no service password-recovery` 相关限制见 RBAC 章节 |

### 6. 只读核对与文件完整性注意事项

- IOS / IOS-XE 只读核对起点：`show version`、`show privilege`、`show running-config`、`show startup-config`、`show archive log config all`（归档功能启用时）；NX-OS 起点：`show role`、`show user-account`、`show aaa authentication`、`show cli syntax roles <ROLE_NAME>`。上述命令均不修改配置，但输出可能包含本地账号与密钥哈希，需按敏感数据处理。
- [上游原文/netmiko/cisco_ios.py](上游原文/netmiko/cisco_ios.py) 的 `InLineTransfer._tcl_newline_rationalize()`（第 148–167 行）注释指出：通过 `tclsh` 写入文件时，花括号与行尾反斜杠会破坏配置内容；这属于配置导入侧风险，审计导出/导入事件时应核对源文件哈希与设备侧校验结果，避免把传输损坏误判为配置篡改。
- [上游原文/netmiko/cisco_nxos.py](上游原文/netmiko/cisco_nxos.py) 的 `CiscoNxosFileTransfer.remote_md5()`（第 166–175 行）使用 `show file bootflash:<FILENAME> md5sum` 获取文件摘要；`normalize_linefeeds()`（第 19–23 行）注释说明 NX-OS 9K 的异常回车会影响 MD5 计算。跨版本比对配置文件哈希时应记录设备版本与校验命令。

## 检测观测与核对清单

- 信号：特权级别被非管理员账户提升至 15；`privilege` 命令新增/改写；`enable secret` 被替换为明文 `enable password`；`config-register` 变更；`startup-config` 与 `running-config` 无变更记录却出现差异；NX-OS 自定义角色新增 `permit read-write` 规则。
- 日志与事件字段：优先核对设备 AAA/认证日志、配置变更审计（`archive`/`logger` 或 syslog 中的配置命令记录）、`show privilege` 与 `show role` 输出快照；具体字段名与 SIEM 映射写卡时核对。
- 核对顺序：①只读采集 `<DEVICE_IP>`、`<VERSION>`、`<PRIVILEGE_LEVEL>`、`<CONFIG_REGISTER>`、`<AAA_METHOD>`；②比对运行配置与启动配置哈希及最后保存时间；③核对本地账号与角色/级别是否超出授权基线；④记录重载原因与 `show version` 中的寄存器值。

| 核对项 | 只读证据 | 需关联判断 |
| --- | --- | --- |
| 特权级别 | `show privilege`、`show running-config` 中 `privilege` 行 | 用户基线级别、是否存在 14/15 级逐命令放行 |
| 配置寄存器 | `show version` 中的 `Configuration register is ...` | 是否含 `0x0040`/`0x2142`，与维护工单比对 |
| AAA 方法 | NX-OS `show aaa authentication`、运行配置 `aaa authentication login default` | 外部服务器可达时的本地 `none`/`local` 回退策略 |
| 角色边界 | NX-OS `show role`、`show user-account`、`show cli syntax roles <ROLE_NAME>` | 自定义角色是否包含 `read-write` 规则与 OID 放宽 |
| 配置落盘 | 运行配置与启动配置哈希、最后保存时间 | 是否存在未保存变更或保存后回退 |

- 误报边界一：IOS 配置模式下提示符在 20 字符处截断（netmiko 截为 16 字符）不是设备重启或主机名篡改。
- 误报边界二：NX-OS `network-operator` 无法执行 `show running-config`，采集失败是权限边界而非设备离线。
- 误报边界三：配置寄存器非默认值可能来自合法口令恢复或返修流程，须结合工单与重载时间判断。
- 权限/检测映射：ATT&CK ID 写卡时核对（本批只做机制与配置核对，未逐条映射 technique ID）。

## 来源与许可

- 来源：netmiko（https://github.com/ktbyers/netmiko），固定提交 `228851505114e80ab4bbac382751262af0819196`，MIT 许可，库内 [上游原文/netmiko/LICENSE](上游原文/netmiko/LICENSE)；文件说明见 [上游原文/README.md](上游原文/README.md)。
- 来源：Cisco IOS XE 15.2(5)E / Cupertino 17.9.x Security Configuration Guide、Nexus 9000 NX-OS 10.4(x) Security Configuration Guide、Cisco Support Document `50421-config-register-use`，官方 HTML 快照存于 `上游原文/文档/`，版权归 Cisco Systems, Inc.，独立归档，不并入自写 MIT 内容。
- 取得时间：2026-12-24。
- 适用条件：仅用于授权资产的版本与配置核对；官方原文以 Cisco 当前发布为准，NX-OS 文档取 10.4(x) 章节代表 10.x 系列，具体子版本差异写卡时核对。
- 证据状态：静态摘录。
