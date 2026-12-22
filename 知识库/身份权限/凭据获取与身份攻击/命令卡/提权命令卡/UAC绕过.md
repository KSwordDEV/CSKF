# UAC 绕过（R-CRD-10）

- 适用系统与版本：Windows 10 Pro for Workstations 10.0.19045.7943；sigcheck 2.93（`-m` 读嵌入清单）。
- 前提：先确认 UAC 配置与自动提升（autoElevate）清单；本批只做了配置与清单核对，**未执行**任何绕过利用。
- 占位符：`<TARGET_EXE>`。
- 证据状态：靶场实测配置与清单（`run_w2.txt`、`run_w4.txt`）；利用命令为文档核对。

## 读 UAC 注册表配置

```powershell
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v EnableLUA
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v ConsentPromptBehaviorAdmin
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v PromptOnSecureDesktop
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v FilterAdministratorToken
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v LocalAccountTokenFilterPolicy
```

实测（`run_w2.txt:65-95`）：`EnableLUA=0x1`、`ConsentPromptBehaviorAdmin=0x2`（按微软文档 0x2 为「在安全桌面上提示同意」）、`PromptOnSecureDesktop=0x1`、`FilterAdministratorToken=0x1`（管理员批准模式对内置 Administrator 生效）、`LocalAccountTokenFilterPolicy` 不存在。该组合说明 UAC 处于开启状态、管理员令牌默认拆分。

## 查可自动提升的清单

```powershell
# sigcheck -m 读取二进制内嵌 manifest；输出 UTF-16LE，注意转码
sigcheck64.exe -accepteula -nobanner -m <TARGET_EXE> | Out-String
```

实测（`run_w4.txt:2-286`）六个系统二进制的 `autoElevate` 与 `requestedExecutionLevel`：

| 程序 | requestedExecutionLevel | autoElevate | 行号 |
| --- | --- | --- | --- |
| fodhelper.exe | requireAdministrator | true | `run_w4.txt:27,35` |
| eventvwr.exe | highestAvailable | true | `run_w4.txt:68,76` |
| sdclt.exe | requireAdministrator | true | `run_w4.txt:121,130` |
| slui.exe | asInvoker | true | `run_w4.txt:172,181` |
| computerdefaults.exe | highestAvailable | true | `run_w4.txt:222,230` |
| taskmgr.exe | highestAvailable | true | `run_w4.txt:274,282` |

注意 `slui.exe` 虽是 `autoElevate=true` 但清单写 `asInvoker`；`fodhelper` 是 `requireAdministrator`。自动提升对象常见利用点是 `HKCU\Software\Classes` 下的协议/命令关联（如 `ms-settings`），**本批未执行**，需要单独授权靶场验证，不要把这些程序直接运行在宿主上。

## 失败输出与下一分支

- `sigcheck -m` 输出每个字符间带空格或 UTF-16 编码：用 `-Encoding Unicode` 或 `Out-String`，本批 `run_w4` 里已转码成可读文本。
- `reg query` 报 `ERROR: The system was unable to find the specified registry key or value.`：表示该策略未设置（如 `LocalAccountTokenFilterPolicy`，`run_w2.txt:84`），不是命令写错。
- 想验证自动提升是否真的可行：用普通进程（中完整性）启动、看是否不弹 UAC 直接以高完整性运行（`whoami /groups` 看 `S-1-16-12288`），再决定是否继续。
- 相关前提：当前已是高完整性管理员（`run_w2.txt:31`），UAC 绕过只在「中完整性 → 高完整性」场景有意义。

## 对应检测观测

- 4688 显示 `fodhelper.exe`/`computerdefaults.exe` 由非管理员父进程创建，或 `HKCU\Software\Classes\ms-settings` 注册表写入（4657 若开启审核）。
- 进程完整性级别变化与 `consent.exe` 是否启动；本批未执行利用，未产生对应日志。

## 相关

- 同一批次：[Windows令牌.md](Windows令牌.md)、[任务与COM.md](任务与COM.md)
- 检测规则：[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)

## 来源与许可

- Windows 自带 `reg.exe`；Sigcheck 2.93（Sysinternals，Microsoft 许可）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_w2.txt`、`run_w4.txt`（本地，被 `.gitignore` 忽略）。
