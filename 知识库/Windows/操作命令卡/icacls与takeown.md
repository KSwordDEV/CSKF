# icacls 与 takeown（R-WTOOL-12）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：读取 ACL 普通用户可做；修改/接管所有权需要管理员或所有者。
- 占位符：`<PATH>`、`<OUT>`、`<USER>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:351-420`。

## 查看 ACL

```powershell
icacls C:\Windows\System32\cmd.exe
icacls <DIR> | Out-File <OUT>\acl.txt
```

实测（`run2.txt:351-361`）：`cmd.exe` 的 ACL 为 `NT SERVICE\TrustedInstaller:(F)`、`BUILTIN\Administrators:(RX)`、`NT AUTHORITY\SYSTEM:(RX)`、`BUILTIN\Users:(RX)`、`ALL APPLICATION PACKAGES:(RX)`、`所有受限制的应用程序包:(RX)`，`Successfully processed 1 files`。目录的继承标记（`run2.txt:362-374`）：`(I)` 继承、`(OI)(CI)(IO)` 对子对象/容器/仅继承生效，`(F)` 完全控制、`(M)` 修改、`(RX)` 读执行、`(GR,GE)` 通用读+执行。

## 修改与接管（变更类，仅用于实验）

```powershell
# 授予用户读权限（/grant 只增不减；/inheritance:r 移除继承；/T 递归）
icacls <PATH> /grant <USER>:(OI)(CI)RX
# 接管所有权：/F 文件 /R 递归；之后才能授予自己访问
takeown /F <PATH> /R /D Y
```

实测帮助输出：`takeown` 用法 65 行（`run2.txt:375-397`），`icacls` 用法 135 行（`run2.txt:398-420`），含 `/save`、`/restore`、`/reset`、`/setowner`、`/findsid` 等子命令。

## 失败输出与下一分支

- 修改 ACL 报 `Access is denied` → 先 `takeown` 或确认是对象所有者。
- `/D` 参数在脚本里要求交互或报错 → 显式传 `/D Y` 或 `/D N`。
- 想回滚 → `icacls <PATH> /save <FILE>` 存下原始 DACL 后再改，恢复用 `/restore`。

## 对应检测观测

- NTFS 权限变更经 SACL 审计会出现在 4670/4911（对象访问）事件；`takeown` 会改所有者，查 4663/4670 与文件所有者变化。
- 服务可执行文件目录/配置文件的 ACL 宽松是提权路径之一，用 `accesschk` 交叉确认。

## 来源与许可

- Microsoft icacls/takeown 参考；本机实测 `run2.txt:351-420`。
- 项目自行补写，许可 MIT。
