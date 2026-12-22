# 审计策略工具（R-WTOOL-16）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：读取与修改审计策略都需要管理员；非管理员报特权错误。
- 占位符：`<OUT>`、`<FILE>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:576-593`、`run7.txt:19-49`。

## 查看与导出

```powershell
auditpol /get /category:*
auditpol /backup /file:<FILE>
```

实测（`run7.txt:19-37`）：管理员会话下 `/get /category:*` 输出 132 行，部分子类别是 `No Auditing`，部分是 `Success and Failure` 或 `Success`。非管理员（`run2.txt:576-593`）报 `Error 0x00000522 ... A required privilege is not held by the client.`。

## 备份/还原

- `auditpol /backup /file:<FILE>` 把策略导出到 CSV；`/restore` 还原。
- 实测在 `run7.txt:38-49`：`/backup` 退出码 80，报 `Failed to open file Error 0x00000000050 The file exists.`，`audit.csv` 为 0 B——因为目标文件已存在且工具不会覆盖。先删除旧文件或换新文件名。

## 失败输出与下一分支

- `0x00000522` → 非管理员，换管理员会话。
- `/backup` 失败 `0x50 The file exists` → 目标已存在；先 `Remove-Item` 或指定新路径。
- 想设置某个子类别 → `auditpol /set /subcategory:"<子类别>" /success:enable /failure:enable`，设置前先备份当前策略。
- 查看当前策略是否影响登录审计 → 重点看「登录/注销」「对象访问」「账户登录」子类别。

## 对应检测观测

- 审计策略本身是检测能力的前提：`No Auditing` 的子类别意味着相应事件不会出现在 Security 日志里。
- 策略变更可对应 4719（系统审计策略已更改），可据此发现审计被关闭或改弱。

## 来源与许可

- Microsoft auditpol 参考；本机实测 `run2.txt:576-593`、`run7.txt:19-49`。
- 项目自行补写，许可 MIT。
