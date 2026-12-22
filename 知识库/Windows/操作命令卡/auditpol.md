# 审计策略工具（R-WTOOL-16）

- 服务：Windows 高级审计策略（Audit Policy） ｜ 端口：— ｜ 动作：查看与备份审计策略、为子类别开启成功/失败审计并支持还原 ｜ 工具：`auditpol` ｜ 适用系统与版本：Windows 10/11（高级审计策略子类别） ｜ 前提：查看系统审计策略与修改均需管理员（`SeSecurityPrivilege`），非管理员报 `0x00000522` ｜ 占位符：`<FILE>`、`<SUBCATEGORY>` ｜ 证据状态：靶场实测

## 查看与导出

`auditpol /get /category:*`
条件：管理员会话下查看全部类别与子类别的审计设置。
作用：`/get` 读取策略，`/category:*` 展开全部类别；每个子类别取值为 `No Auditing`、`Success`、`Failure` 或 `Success and Failure`。
`auditpol /backup /file:<FILE>`
条件：修改策略前先备份；目标文件必须不存在，否则失败。
作用：`/backup` 把当前策略导出为 CSV 到 `<FILE>`，供 `/restore` 还原。
`Remove-Item <FILE>`
条件：`/backup` 报目标已存在时，确认旧备份无用后删除再重试。
作用：删除已存在的同名 CSV，使 `/backup` 能新建文件。
`auditpol /restore /file:<FILE>`
条件：需要把策略回滚到备份状态时使用；仅管理员。
作用：`/restore` 从备份 CSV 导入并还原策略设置。
`auditpol /set /subcategory:"<SUBCATEGORY>" /success:enable /failure:enable`
条件：需要为某个子类别打开成功与失败审计时使用；先备份当前策略，`<SUBCATEGORY>` 用系统显示的子类别名。
作用：`/set` 修改指定子类别，`/success:enable` 与 `/failure:enable` 分别打开成功与失败审计，把 `enable` 换成 `disable` 即关闭。

## 预期输出与失败分支

- `/get /category:*` 输出按类别分组、每个子类别一行，多数默认子类别为 `No Auditing` 或仅 `Success`；逐项核对「登录/注销」「对象访问」「账户登录」等关键子类别是否开启成功与失败审计，行数随系统版本与已装组件变化。
- 非管理员：`Error 0x00000522 ... A required privilege is not held by the client.`，rc≠0 → 换管理员会话。
- `/backup` 目标已存在：退出码 80，报 `Failed to open file Error 0x00000000050 The file exists.`，目标文件不会写入内容 → 工具不会覆盖旧文件，先删除或换新文件名。
- 想关闭某个子类别 → 用同一 `/set` 形式把 `enable` 改为 `disable`；修改前一律先 `/backup`。

## 对应检测观测

- 审计策略本身是检测能力的前提：`No Auditing` 的子类别意味着相应事件不会出现在 Security 日志里。
- 策略变更可对应 4719（系统审计策略已更改），可据此发现审计被关闭或改弱。

## 来源与许可

- Microsoft `auditpol` 官方文档与 `auditpol /?` 帮助。
- 项目自行补写，许可 MIT。
