# 后渗透检测卡

本目录存放 [BLUE-HANDOFF.md](../../../../BLUE-HANDOFF.md) 第十九节「后渗透检测验证（对照 R-POST）」中 B-POST-01 至 B-POST-06 的静态检测验证卡。每张卡给出只读检查命令、预期事件与字段、失败或空结果判据、检测规则方向、误报对照、来源与许可及证据状态；占位符统一用尖括号，示例仅使用占位值或文档网段，不含真实凭据、主机名与生产日志。

本批卡片证据状态均为「文档核对」：命令、事件 ID、字段与检测逻辑按 Microsoft Learn、Sysmon、云厂商文档与 MITRE ATT&CK 整理，未在真实主机、域控、云租户或靶场执行验证。上线前需按目标 Windows 版本、域功能级别、云日志配置复核字段与保留范围。

## 卡片索引

| 编号 | 检查卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| B-POST-01 | [凭据访问事件.md](凭据访问事件.md) | 4656/4663/4670/4662 与 SAM/LSA/NTDS.dit 访问、复制权限 GUID、注册表与目录 SACL 核对及检测方向 | 文档核对 |
| B-POST-02 | [LSASS转储.md](LSASS转储.md) | Sysmon 10 目标进程访问权限与 `CallTrace`、Sysmon 11/23 转储文件、4688 命令行、LSA 保护与 Credential Guard 状态 | 文档核对 |
| B-POST-03 | [DPAPI与浏览器.md](DPAPI与浏览器.md) | DPAPI `Protect`/`Credentials` 目录、Chromium/Firefox 凭据与 Cookie 文件、4663 文件审计与复制/打包行为观测 | 文档核对 |
| B-POST-04 | [凭据文件.md](凭据文件.md) | `unattend.xml`、SYSVOL GPP `Groups.xml`（cpassword 布尔检测）、PSReadLine 历史与转录、5145 共享访问与命令行线索 | 文档核对 |
| B-POST-05 | [云CLI凭据.md](云CLI凭据.md) | AWS/Azure/GCP 等 CLI 凭据缓存路径元数据、进程与文件遥测、CloudTrail/Activity Log/Entra/GCP 审计查询与字段 | 文档核对 |
| B-POST-06 | [令牌与特权.md](令牌与特权.md) | 4672/4673/4674/4703 事件字段与过滤、审计子类别前提、令牌调整与敏感特权调用检测方向 | 文档核对 |
| B-AUDIT-11 | [域持久化专项.md](域持久化专项.md) | AdminSDHolder、SIDHistory、DSRM、DCShadow 的 5136/4662/4928/4929 字段与规则方向 | 文档核对 |
| B-AUDIT-20 | [Windows提权与远程执行.md](Windows提权与远程执行.md) | UAC 绕过注册表与 4657/4663/Sysmon 13、服务 ACL 与 7045/7040/4697、DCOM/WMI 远程执行字段与误报基线 | 文档核对 |

## 使用约定

- 所有命令只读；不修改 SACL、审计策略、令牌或凭据文件；不读取并输出密钥、cpassword、浏览器数据或历史命令原文；演练与样本动作仅在授权隔离环境执行并保存原始证据到 `work/` 或授权存储。
- 占位符统一用 `<DOMAIN>`、`<USER>`、`<TARGET_USER>`、`<START_TIME>`、`<END_TIME>`、`<OUT_DIR>`、`<ACCESS_KEY_ID>`、`<SOURCE_IP>`、`<LOG_PATH>` 等尖括号写法；示例目录、事件字段与云记录均为合成或占位值。
- 需要预先部署遥测才能产生事件：Security 对象访问需 SACL 与对应审核子类别；Sysmon 需配置 1/10/11 等事件；云侧需确认审计日志已启用且在保留期内。卡内对不确定的字段与事件 ID 标注「写卡时核对」。
- 相关入口：[免杀与终端规避检测验证卡](../../免杀与终端规避/检测验证卡/README.md)、[事件响应](../README.md)、[Sigma 规则](../../Sigma规则/README.md)、[Sysmon 日志采集](../../Sysmon日志采集/README.md)。
