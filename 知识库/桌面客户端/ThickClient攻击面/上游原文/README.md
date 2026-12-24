# 上游原文：Microsoft Learn（Thick Client 桌面客户端攻击面）

本目录保存 Thick Client 本地信任边界、DLL 搜索顺序与签名、命名管道 IPC、凭据缓存和更新接口相关的 Microsoft Learn 官方文档页面，仅用于固定日期离线核对机制与 API 条款。HTML 由 `Invoke-WebRequest` 抓取，抓取日期均为 **2026-12-24**；Microsoft Learn 页面不是 Git 仓库，没有 commit/tag。

## 来源与固定信息

| 文件（本目录） | 原始 URL | 页面主题 | 许可/权利说明 |
| --- | --- | --- | --- |
| `ms-dll-search-order.html` | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order> | Dynamic-Link Library Search Order；标准搜索顺序、`LOAD_LIBRARY_SEARCH_*`、`AddDllDirectory`、`SetDefaultDllDirectories` | Microsoft Learn 官方文档（页面页脚列 Terms of Use；版权归 Microsoft） |
| `ms-dll-security.html` | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-security> | Dynamic-Link Library Security；DLL preloading / binary planting 与全路径/搜索标志建议 | 同上 |
| `ms-named-pipes.html` | <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipes> | Named Pipes；`CreateNamedPipe`/`ConnectNamedPipe`/`CreateFile`、跨机与实例模型 | 同上 |
| `ms-named-pipe-security.html` | <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights> | Named Pipe Security and Access Rights；安全描述符与 `PIPE_ACCESS_*` 打开模式 | 同上 |
| `ms-credential-locker.html` | <https://learn.microsoft.com/en-us/windows/apps/develop/security/credential-locker> | Credential locker for Windows apps；`PasswordVault`、AppContainer 边界与桌面应用访问范围 | 同上 |
| `ms-windows-update-agent.html` | <https://learn.microsoft.com/en-us/windows/win32/wua_sdk/portal-client> | Windows Update Agent API；WUA COM 接口、WSUS、事件查看器 `WindowsUpdateClient` | 同上 |

上述页面为 Microsoft 官方文档，版权归 Microsoft，**独立归档，不并入自写 MIT 内容**；仅作离线核对与引用，不再分发。页面中出现的路径、注册表键与示例均为官方文档原文，不构成对真实第三方主机的操作步骤。

## 选取范围与用途

- DLL 搜索顺序与安全页：用于说明「未指定全路径的 `LoadLibrary`/依赖解析」如何依次搜索应用目录、系统目录、当前目录与 `PATH`，以及 `SetDefaultDllDirectories`/`LOAD_LIBRARY_SEARCH_*` 的收敛方式；对应桌面客户端的插件加载、更新器提取目录与本地目录写权限边界。
- 命名管道两页：用于说明本地服务 IPC 的创建、连接、安全描述符与打开模式；对应本地服务/代理/更新器 IPC 端点枚举与权限判读（`FILE_GENERIC_READ`/`FILE_GENERIC_WRITE` 等）。
- 凭据缓存页：用于说明 WinRT `PasswordVault` 凭据锁与 AppContainer/桌面应用访问差异；正文将其与 Windows Credential Manager/DPAPI 的边界分开标注「写卡时核对」。
- Windows Update Agent API 页：用于说明更新接口 COM 模型、WSUS 与 `WindowsUpdateClient` 事件线索；不下载或归档任何更新二进制。

未取得并排除的材料：未归档任何真实商业 Thick Client 安装包、可执行文件、插件 DLL、更新包或抓包；这些属于二进制与本地环境材料，按存储规则不进入上游原文目录。

## 校验

`SHA256SUMS.txt` 为本目录全部 6 个上游文件（不含本 README 与 `SHA256SUMS.txt`）的 SHA-256，路径相对本目录。复验方式（在 `上游原文/` 目录下）：

```text
# Git Bash / Linux
sha256sum -c SHA256SUMS.txt

# 仅 Python 的 Windows 环境
python -c "import hashlib,pathlib; root=pathlib.Path('.'); lines=[l.split('  ',1) for l in pathlib.Path('SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()]; bad=[p for h,p in lines if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]; print(len(lines),'files; mismatches:',len(bad))"
```

生成时间为 2026-12-24；未在 Windows 上启动任何 Thick Client、创建命名管道、读取凭据锁或调用 WUA 接口。
