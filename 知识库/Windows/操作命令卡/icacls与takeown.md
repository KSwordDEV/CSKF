# icacls 与 takeown（R-WTOOL-12）

- 服务：Windows NTFS 文件与目录 ACL 及所有者（icacls、takeown） ｜ 端口：— ｜ 动作：查看 ACL 与继承标记，授予权限、接管所有权并备份还原 DACL ｜ 工具：`icacls`、`takeown` ｜ 适用系统与版本：Windows 10/11 ｜ 前提：读取 ACL 普通用户可做；修改 ACL 或接管所有权需管理员或对象所有者；`takeown /R` 对大目录耗时明显 ｜ 占位符：`<PATH>`、`<OUT>`、`<FILE>`、`<USER>` ｜ 证据状态：靶场实测

## 查看 ACL

`icacls C:\Windows\System32\cmd.exe`
条件：查看单个文件或目录的 DACL 与继承状态时使用，普通用户可读。
作用：逐主体输出 `主体:(权限)`，如 `NT SERVICE\TrustedInstaller:(F)`、`BUILTIN\Administrators:(RX)`、`BUILTIN\Users:(RX)`，末尾给出 `Successfully processed 1 files`。
`icacls <PATH> | Out-File <OUT>\acl.txt`
条件：需要把目录的 ACL 落盘留证或改前记录时使用。
作用：`Out-File` 保存原始输出，便于与修改后对比。
`icacls <PATH> /save <FILE>`
条件：修改 ACL 前保存原始 DACL，以便用 `/restore` 回滚。
作用：`/save` 把指定路径的 DACL 以可还原格式写入 `<FILE>`。

## 修改与接管（变更类，仅用于实验）

`icacls <PATH> /grant <USER>:(OI)(CI)RX`
条件：仅用于授权的实验；需要给用户或组增加权限时使用，`/grant` 只增不减。
作用：`/grant` 追加权限，`<USER>:(OI)(CI)RX` 表示对该用户授予读+执行，`(OI)(CI)` 让权限由文件与子目录继承。
`icacls <PATH> /inheritance:r`
条件：需要移除从父容器继承的 ACE、只保留显式权限时使用；先 `/save` 备份。
作用：`/inheritance:r` 移除所有继承的 ACE；改为 `/inheritance:e` 启用继承、`/inheritance:d` 只禁用继承而不删除 ACE。
`takeown /F <PATH> /R /D Y`
条件：当前账户无权修改 ACL、但具备管理员权限需要接管所有权时使用；仅用于实验或授权处置。
作用：`/F` 指定文件或目录，`/R` 递归，`/D Y` 对“是否替换目录权限”的提示自动回答 Yes（脚本中必须显式给 `/D Y` 或 `/D N`）。
`icacls <PATH> /restore <FILE>`
条件：需要回滚到 `/save` 保存的 DACL 时使用。
作用：`/restore` 从保存文件还原 `<PATH>` 下的 ACL。

## 预期输出与失败分支

- ACL 行格式：`主体:(权限)`；前缀 `(I)` 表示继承，`(OI)(CI)(IO)` 表示对象继承/容器继承/仅继承，权限字母 `(F)` 完全控制、`(M)` 修改、`(RX)` 读执行、`(GR,GE)` 通用读+通用执行。
- `icacls /?` 与 `takeown /?` 列出全部子命令；`/save`、`/restore`、`/reset`、`/setowner`、`/findsid` 等按需查帮助。
- 修改 ACL 报 `Access is denied` → 先 `takeown` 或确认当前账户是对象所有者。
- `/D` 参数在脚本里要求交互或报错 → 显式传 `/D Y` 或 `/D N`。
- 想回滚 → 改前用 `icacls <PATH> /save <FILE>` 存下原始 DACL，恢复用 `/restore`。

## 对应检测观测

- NTFS 权限变更经 SACL 审计会出现在 4670/4911（对象访问）事件；`takeown` 会改所有者，查 4663/4670 与文件所有者变化。
- 服务可执行文件目录/配置文件的 ACL 宽松是提权路径之一，用 `accesschk` 交叉确认（见 [handle与accesschk.md](handle与accesschk.md)）。

## 来源与许可

- Microsoft `icacls`、`takeown` 官方文档与帮助输出。
- 项目自行补写，许可 MIT。
