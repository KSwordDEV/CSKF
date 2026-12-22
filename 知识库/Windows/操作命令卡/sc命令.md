# sc 与服务管理（R-WTOOL-09）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：查询服务状态普通用户可用；创建/配置/删除需要管理员。
- 占位符：`<SVC>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:222-264`、`run7.txt:1-4`。

## 查询服务状态与配置

```powershell
sc query | Out-File <OUT>\services.txt
sc qc <SVC>
sc queryex <SVC>
```

实测（`run2.txt:222-244`）：`sc query` 输出 321 行 `SERVICE_NAME:` 条目；`sc qc Spooler`（`run2.txt:245-260`）给出 `TYPE 110 WIN32_OWN_PROCESS (interactive)`、`START_TYPE 2 AUTO_START`、`ERROR_CONTROL 1 NORMAL`、`BINARY_PATH_NAME C:\WINDOWS\System32\spoolsv.exe`、`LOAD_ORDER_GROUP SpoolerGroup`。`sc queryex WinDefend` 只输出 1 行 `SERVICE_NAME: WinDefend`（`run2.txt:261-264`）。判读：`BINARY_PATH_NAME` 含空格且未加引号时是经典「未加引号路径」提权面；`SERVICE_START_NAME`（`qc` 后半段）显示运行账户。

## 权限与变更（提权后）

- 创建/删除服务在非管理员下失败；本机在管理员会话（`run7.txt:1-4`）才具备 `BUILTIN\Administrators` 启用状态。
- 变更前先导出配置：`sc qc <SVC>` + `reg query HKLM\SYSTEM\CurrentControlSet\Services\<SVC>`，便于回滚。

## 失败输出与下一分支

- `sc qc` 报 `The specified service does not exist` → 核对服务名（`sc query` 里的 `SERVICE_NAME`）；中文显示名不要直接当服务名。
- `Access is denied` / `[SC] OpenSCManager FAILED 5` → 需要管理员会话。
- 想快速看服务对应的可执行文件权限 → 用 `sc qc` 取路径后再跑 `accesschk`（见 [handle与accesschk.md](handle与accesschk.md)）。

## 对应检测观测

- 服务安装/配置变更对应 7045、7040、4697（安全日志）以及 System 日志里的服务控制管理器事件。
- 关注 `BINARY_PATH_NAME` 在用户可写目录、服务账户为非 SYSTEM 的情况。

## 来源与许可

- Microsoft sc 命令参考；本机实测 `run2.txt:222-264`、`run7.txt:1-4`。
- 项目自行补写，许可 MIT。
