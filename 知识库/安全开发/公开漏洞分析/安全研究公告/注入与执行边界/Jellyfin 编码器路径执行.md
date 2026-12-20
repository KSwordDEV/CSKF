# Jellyfin 编码器路径执行

公告：GHSL-2023-028_jellyfin；CVE-2023-48702。

管理员可配置的编码器路径会进入版本探测执行，UNC 网络路径让远端可执行文件进入本机进程上下文。另一入口按请求 Content-Type 为启动图片定扩展名，却未核实文件内容，可与编码器执行链组合。

## 版本与证据

- 受影响/测试版本：维护者列 <=10.8.12；GHSL 测试写 Latest，源码固定 1c72a8e0068fec8045884fa386a67c90a364ee0a。
- 修复：10.8.13。
- 条件和缺口：需要管理员和 RequiresElevation API 权限；不能描述为未认证执行。公告页包含 GHSL-2023-028 和 GHSL-2023-029 两个问题，合计一篇。
- PoC 状态：复现步骤/请求。GHSL 包含 UNC 路径和启动图片上传两组步骤；可执行文件由实验者自行提供，未收二进制。

正文中的请求、代码和观测来自上游报告。本库只做静态归档，没有启动目标、安装依赖或运行漏洞代码。

## 出处与代码定位

- GitHub Security Lab：[完整公告](https://securitylab.github.com/advisories/GHSL-2023-028_jellyfin/)；取得日期 2026-12-20；上游页面未提供统一修订号，以下 SHA-256 固定本次原 HTML。
- 原 HTML SHA-256：`54f6b55ffebddbed3475ca9364127b2f71fcb69480ceeadfd43baa0b6e716318`。
- <https://github.com/jellyfin/jellyfin/releases/tag/v10.8.13>
- <https://github.com/jellyfin/jellyfin/blob/1c72a8e0068fec8045884fa386a67c90a364ee0a/Jellyfin.Api/Controllers/ConfigurationController.cs#L130>
- <https://github.com/jellyfin/jellyfin/blob/1c72a8e0068fec8045884fa386a67c90a364ee0a/Jellyfin.Api/Controllers/ImageController.cs#L1764>

已取得的维护者公告、修复或发行页面（上游地址）：

- <https://github.com/jellyfin/jellyfin/security/advisories/GHSA-rr9h-w522-cvmr>

本说明由本库独立整理，采用 MIT；上游文章及维护者页面的再分发许可仍待核，不因项目代码许可而推定文章许可。
