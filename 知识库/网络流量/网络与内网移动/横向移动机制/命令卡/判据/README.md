# 观测判据命令卡（R-OUT-01..05）

本目录收录「看到什么输出 → 下一步做什么」的判据：认证失败、网络与端口失败、执行结果判定、协议成功指标、终端拦截迹象。所有条目在 Windows 10 19045 宿主机与 Kali Rolling 2026.3 WSL2 上实测，原始输出在 `work/redteam/lab-20261237/raw/`。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-OUT-01 | [认证失败对照.md](认证失败对照.md) | `STATUS_LOGON_FAILURE`、`STATUS_ACCESS_DENIED`、Kerberos 找不到 KDC、4625 SubStatus 对照 | 靶场实测 |
| R-OUT-02 | [网络失败对照.md](网络失败对照.md) | refused/timed out/filtered 区分、5985 与 5986、RDP 3389 的 TLS 握手 | 靶场实测 |
| R-OUT-03 | [执行结果判定.md](执行结果判定.md) | `$LASTEXITCODE`、SUCCESS 但未生效（服务 STOPPED、任务 Ready）、输出为空 | 靶场实测 |
| R-OUT-04 | [协议成功指标.md](协议成功指标.md) | SMB/WinRM/WMI/DCOM/RDP/SSH/LDAP/Kerberos 的成功与失败信号表 | 靶场实测 |
| R-OUT-05 | [终端拦截迹象.md](终端拦截迹象.md) | Defender 停止、Kaspersky 状态、AMSI provider、AppLocker/WDAC、脚本块日志 | 靶场实测 |

## 实测环境与证据

- 环境：Kali Rolling 2026.3（WSL2，eth0 172.27.105.129/20，默认网关 172.27.96.1）；Windows 10 专业工作站版 19045（主机名 WANGWEICM-WORKS）。
- 原始输出：`work/redteam/lab-20261237/raw/run1.txt`（认证与端口失败）、`run2.txt`（空口令、RDP、LDAP）、`run3.txt`/`run4.txt`（退出码、服务、任务、Defender、AMSI）、`run5.txt`（安全产品与 AMSI ScanString）、`run6.txt`（临时账号的成功路径与 4624/4625 字段）。

## 证据状态说明

- **靶场实测**：命令在本机真实运行并保存原始输出。
- 临时创建的测试账号 `lab37`、服务 `lab37svc`/`lab37svc2`、计划任务 `lab37task`、SMB 映射 `\\127.0.0.1\C$` 均已在采集结束后删除。

## 相关

- 上级：[横向移动机制](../../README.md)
- 工具差异：[工具差异/README.md](../工具差异/README.md)
- 基础信息收集：[信息收集/README.md](../信息收集/README.md)
- 凭据与提权：[凭据获取与身份攻击/命令卡/README.md](../../../../../身份权限/凭据获取与身份攻击/命令卡/README.md)
- 扫描与结果判读：[扫描与结果判读/README.md](../../../../../Web安全/扫描与结果判读/README.md)

## 来源与许可

- 项目自行补写（MIT），实测日期 2026-12-22。

<!-- kb-navigation:start -->

- [协议成功指标.md](协议成功指标.md)
- [执行结果判定.md](执行结果判定.md)
- [终端拦截迹象.md](终端拦截迹象.md)
- [网络失败对照.md](网络失败对照.md)
- [认证失败对照.md](认证失败对照.md)

<!-- kb-navigation:end -->
