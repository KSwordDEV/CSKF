# 上游原文清单（多厂商设备 OS 与配置边界）

取得时间：2026-12-24。所有文件均为按固定提交或官方页面复制的原文，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## netmiko（开源驱动源码）

- 来源 URL：https://github.com/ktbyers/netmiko
- 固定提交：`228851505114e80ab4bbac382751262af0819196`（`git clone --depth 1`）
- 许可：MIT（见 `netmiko/LICENSE`）
- 适用条件：仅静态摘录特权模式/提示符/候选配置提交/配置保存与传输逻辑；不运行连接代码，不指向真实设备

| 文件（相对本目录） | 关联主题与用途 |
| --- | --- |
| `netmiko/LICENSE` | MIT 许可全文 |
| `netmiko/ssh_dispatcher.py` | `CLASS_MAPPER` 平台到驱动类映射（`cisco_ios`、`cisco_nxos`、`juniper`、`fortinet`、`paloalto_panos`、`checkpoint_gaia`、`f5_tmsh`、`netscaler`、`huawei_vrp`、`huawei_vrpv8`、`hp_comware`、`ruijie_os`） |
| `netmiko/cisco_base_connection.py` | `CiscoBaseConnection.enable()`、`check_enable_mode()`、`config_mode()` |
| `netmiko/cisco_ios.py` | `CiscoIosBase.set_base_prompt()`、`check_config_mode()`、`save_config()`、`InLineTransfer` |
| `netmiko/cisco_nxos.py` | `CiscoNxosBase.save_config()`、`normalize_linefeeds()`、`CiscoNxosFileTransfer` |
| `netmiko/juniper.py` | `JuniperBase.commit()`、`check_config_mode()`、`_determine_mode()` |
| `netmiko/fortinet_ssh.py` | `FortinetSSH._vdoms_enabled()`、`_config_global()`、`disable_paging()`、`cleanup()` |
| `netmiko/paloalto_panos.py` | `PaloAltoPanosBase.session_preparation()`、`commit()` |
| `netmiko/checkpoint_gaia_ssh.py` | `CheckPointGaiaSSH.enable()`、`enable_secret_handler()`、`save_config()` |
| `netmiko/f5_tmsh_ssh.py` | `F5TmshSSH.tmsh_mode()`、`exit_tmsh()`、`disable_paging()` |
| `netmiko/netscaler_ssh.py` | `NetscalerSSH.set_base_prompt()`、`session_preparation()`、`strip_prompt()` |
| `netmiko/huawei.py` | `HuaweiBase.config_mode()`、`save_config()`、`HuaweiVrpv8SSH.commit()` |
| `netmiko/hp_comware.py` | `HPComwareBase.enable()`、`save_config()`、`set_base_prompt()` |
| `netmiko/ruijie_os.py` | `RuijieOSBase.session_preparation()`、`save_config()` |

## 厂商官方公开文档快照

于 2026-12-24 用 `Invoke-WebRequest` / `curl` 抓取原始 HTML 或 PDF 保存；版权归各发布者，独立归档，不并入自写 MIT 内容。仅用于授权资产配置核对，不含针对第三方部署的绕过或攻击步骤。

| 文件（相对本目录） | 原始 URL | 版本/用途 |
| --- | --- | --- |
| `文档/Cisco-IOS-15-2-Privilege-Levels.html` | https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst2960xr/software/15-2_5_e/configuration_guide/b_1525e_consolidated_2960xr_cg/controlling_switch_access_with_passwords_and_privilege_levels.html | IOS XE 15.2(5)E：密码与特权级别 |
| `文档/Cisco-IOS-XE-17-9-Privilege-Levels.html` | https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst9300/software/release/17-9/configuration_guide/sec/b_179_sec_9300_cg/controlling_switch_access_with_passwords_and_privilege_levels.html | IOS XE Cupertino 17.9.x：密码、特权级别与口令恢复禁用 |
| `文档/Cisco-NX-OS-10-4-RBAC.html` | https://www.cisco.com/c/en/us/td/docs/dcn/nx-os/nexus9000/104x/configuration/security/cisco-nexus-9000-series-nx-os-security-configuration-guide-release-104x/m-configuring-user-accounts-and-rbac.html | NX-OS 10.4(x)：用户账号、角色与规则 |
| `文档/Cisco-NX-OS-10-4-AAA.html` | https://www.cisco.com/c/en/us/td/docs/dcn/nx-os/nexus9000/104x/configuration/security/cisco-nexus-9000-series-nx-os-security-configuration-guide-release-104x/m-configuring-aaa.html | NX-OS 10.4(x)：AAA 认证方法 |
| `文档/Cisco-Config-Register-Use.html` | https://www.cisco.com/c/en/us/support/docs/routers/10000-series-routers/50421-config-register-use.html | 配置寄存器位含义与 `0x2142` 说明 |
| `文档/Juniper-UserAccess.pdf` | https://www.juniper.net/documentation/us/en/software/junos/user-access/user-access.pdf | Junos OS User Access and Authentication Administration Guide（Published 2026-12-10，含 23.4R1/R2 条款；© 2026 HPE Development LP） |
| `文档/FortiOS-7-4-Administrator-Profiles.html` | https://docs.fortinet.com/document/fortigate/7.4.0/administration-guide/294491/administrator-profiles | FortiOS 7.4.0：管理员配置文件 |
| `文档/FortiOS-7-4-VDOM-Overview.html` | https://docs.fortinet.com/document/fortigate/7.4.0/administration-guide/597696/vdom-overview | FortiOS 7.4.0：VDOM 概览 |
| `文档/FortiOS-7-4-Configuration-Backups.html` | https://docs.fortinet.com/document/fortigate/7.4.0/administration-guide/702257/configuration-backups | FortiOS 7.4.0：配置备份 |
| `文档/FortiOS-7-6-Administrator-Profiles.html` | https://docs.fortinet.com/document/fortigate/7.6.0/administration-guide/294491/administrator-profiles | FortiOS 7.6.0：管理员配置文件 |
| `文档/FortiOS-7-6-VDOM-Overview.html` | https://docs.fortinet.com/document/fortigate/7.6.0/administration-guide/597696/vdom-overview | FortiOS 7.6.0：VDOM 概览 |
| `文档/FortiOS-7-6-Config-Backups-Reset.html` | https://docs.fortinet.com/document/fortigate/7.6.0/administration-guide/702257/configuration-backups-and-reset | FortiOS 7.6.0：配置备份与重置（AES-GCM 加密） |
| `文档/PANOS-11-1-Admin-Role-Profile.html` | https://docs.paloaltonetworks.com/content/techdocs/en_US/ngfw/administration/firewall-administration/manage-firewall-administrators/configure-an-admin-role-profile/configure-an-admin-role-profile-pan-os.html | PAN-OS 11.1 适用文档页（2026-12-16 更新）：Admin Role Profile |
| `文档/PANOS-11-1-Audit-Log-Fields.html` | https://docs.paloaltonetworks.com/content/techdocs/en_US/ngfw/administration/monitoring/use-syslog-for-monitoring/syslog-field-descriptions/audit-log-fields.html | PAN-OS 11.1 适用文档页：Audit Log 字段 |
| `文档/NetScaler-14-1-System-Users.html` | https://docs.netscaler.com/us/en/citrix-adc/current-release/system/authentication-and-authorization-for-system-user/user-usergroups-command-policies.html | Citrix ADC / NetScaler 14.1：系统用户与命令策略 |
| `文档/F5-17-1-Local-User-Database.html` | https://techdocs.f5.com/en-us/bigip-17-1-0/big-ip-access-policy-manager-authentication-methods/local-user-database.html | BIG-IP 17.1：APM 本地用户数据库（非系统角色章节） |

未取得正文的官方指南：Check Point R81.20 管理指南、SonicWall SonicOS 7.x 管理员指南、F5 BIG-IP 17.1 系统管理指南（HTTP 404 或需 JS/登录）；华为 VRP、H3C Comware 7、锐捷 RGOS 11.x 配置指南（HTTP 403 或需 JS/登录）。对应条目标「写卡时核对」，不推断命令与版本。
