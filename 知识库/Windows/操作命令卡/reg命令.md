# reg 命令（R-WTOOL-11）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：`reg query`/`export` 普通用户可查 HKCU；`reg save` 需要管理员/备份特权。
- 占位符：`<KEY>`、`<OUT>`、`<HIVE>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:311-350`、`run7.txt:6-18`。

## 查询与导出

```powershell
reg query HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run
reg query HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run /f PDF24
reg export HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run <OUT>\run.reg /y
```

实测（`run2.txt:311-340`）：`Run` 键下 `SecurityHealth`（`REG_EXPAND_SZ %windir%\system32\SecurityHealthSystray.exe`）、`Everything`、`PDF24`；`/f PDF24` 1 条匹配；`reg export` 输出里 `REG_EXPAND_SZ` 被转成 `hex(2):25,00,77,...`。

## 保存 hive（提权后）

```powershell
reg save HKCU\Environment <OUT>\hkcu_env.hiv /y
reg save HKLM\SYSTEM <OUT>\sys.hiv /y
```

实测（`run7.txt:6-18`）：提权会话里两条都返回 `The operation completed successfully.`，`hkcu_env.hiv` 16,384 B、`sys.hiv` 30,818,304 B。非提权下 `reg save` 报 `ERROR: A required privilege is not held by the client.`（`run2.txt:341-350`）。

## 失败输出与下一分支

- `reg save` 权限错误 → 管理员会话或启用 `SeBackupPrivilege`；这也是离线 hive 取证的标准入口。
- `reg export` 里值看起来是十六进制 → `REG_EXPAND_SZ`/`REG_BINARY` 的正常表示，用 `reg query` 看可读形式，或把 `.reg` 导入后查。
- 想找某个字符串出现在哪个值 → `reg query <KEY> /s /f <STRING>`。

## 对应检测观测

- Run/Winlogon/Services 等键的写操作常见于 Registry 审计与 Sysmon Event 13（RegistryValueSet）。
- hive 导出/保存（`reg save`、离线解析）在取证中是常态，攻击者侧也会用它导出 SAM/SYSTEM 来做凭据获取（与 R-CRY 批次对应）。

## 来源与许可

- Microsoft reg 命令参考；本机实测 `run2.txt:311-350`、`run7.txt:6-18`。
- 项目自行补写，许可 MIT。
