# 持久化深化命令卡（R-PERS-01..08）

本目录收录 RED-HANDOFF 第四十一节 R-PERS-01/03/04/08 的 4 张命令卡；R-PERS-02/05/06/07 按代码卡形态放在 [代码卡/README.md](../代码卡/README.md)。卡内步骤只在有快照可回滚的授权隔离主机执行，结束后按 [检测映射与回滚](检测映射与回滚.md) 复验残留。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-PERS-01 | [Windows冷门启动点.md](Windows冷门启动点.md) | Print Monitor/Processor、IFEO 与 SilentProcessExit、Accessibility ATs、AppInit/AppCertDLLs、PowerShell Profile、Time Providers、SSP/Auth Package | 靶场实测 |
| R-PERS-03 | [Windows服务组件.md](Windows服务组件.md) | IIS 模块、SQL 存储过程、Exchange Transport Agent、MSI 修复、BITS 与任务 SD 隐藏的核对、写入边界与清理 | 靶场实测 |
| R-PERS-04 | [Linux补缺.md](Linux补缺.md) | udev、Python startup、APT 钩子、motd、XDG autostart、initramfs、git hooks、cgroup release_agent 与其他扩展点 | 靶场实测 |
| R-PERS-08 | [检测映射与回滚.md](检测映射与回滚.md) | 各机制注册表/文件/事件/云审计观测点、回滚命令与残留复验 | 文档核对 |

## 代码卡

见 [代码卡/README.md](../代码卡/README.md)：R-PERS-02 Windows 认证与扩展、R-PERS-05 macOS 补缺、R-PERS-06 云与 SaaS 持久化、R-PERS-07 容器与 CI 持久化。

## 相关

- 上级索引：[持久化与启动链 README](../README.md)
- 机制原文：[Windows 启动链全景](../Windows启动链全景/README.md)、[Linux 持久化全景](../Linux持久化全景/README.md)、[macOS 持久化](../macOS持久化/README.md)
- 已有命令卡：[Windows 权限维持](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/Windows持久化.md)、[Linux 权限维持](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/Linux持久化.md)、[后渗透清理回滚](../../../身份权限/凭据获取与身份攻击/后渗透命令卡/清理回滚.md)
- 检测材料：[Windows 审计证据](../../Windows审计证据/README.md)、[Linux 审计日志](../../../Linux/审计日志/README.md)、[Sigma 规则](../../Sigma规则/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场 Windows 10 与 Kali WSL 实测及官方文档整理。

<!-- kb-navigation:start -->

- [Linux补缺.md](Linux补缺.md)
- [Windows冷门启动点.md](Windows冷门启动点.md)
- [Windows服务组件.md](Windows服务组件.md)
- [检测映射与回滚.md](检测映射与回滚.md)

<!-- kb-navigation:end -->
