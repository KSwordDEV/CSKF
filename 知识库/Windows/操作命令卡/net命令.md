# net 与 net1 命令（R-WTOOL-08）

- 服务：Windows 本地账户、组、SMB 共享、入站会话、驱动器映射与域时间（`net`/`net1`） ｜ 端口：—（`net share`/`net session`/`net use` 关联 SMB 445/tcp） ｜ 动作：枚举本地用户/组、共享、会话、映射与时间，判断主机是否域成员 ｜ 工具：`net`、`net1` ｜ 适用系统与版本：Windows 10/11（含 `net1` 变体） ｜ 前提：查看用户、组、共享与会话一般需管理员；`net session` 需管理员；`net time /domain` 只在域环境有正常结果 ｜ 占位符：`<USER>`、`<DOMAIN>` ｜ 证据状态：靶场实测

## 账户与组

`net user`
条件：枚举本机本地账户名时使用；需管理员才能看到完整信息。
作用：逐行列出本地账户名，供下一步用 `net user <USER>` 查看单个账户属性。
`net user <USER>`
条件：查看指定本地账户的启用状态、口令设置与最近登录时间时使用。
作用：输出 `Account active`、`Password required`、`Password last set`、`Last logon` 等字段；`Account active No` 表示账户停用。
`net localgroup`
条件：枚举本机本地组前先列出全部组名。
作用：列出本地组别名，供下一步按组枚举成员。
`net localgroup administrators`
条件：确认哪些账户属于本地管理员组（提权面核对）时使用。
作用：列出 `Administrators` 组成员；域环境下可能包含域组或域账户。

## 共享、会话与时间

`net share`
条件：枚举本机 SMB 共享（含默认管理共享）时使用。
作用：列出共享名、路径与备注；`C$`~`G$`、`ADMIN$`、`IPC$` 为系统默认管理共享，自定义共享名与路径需复核。
`net session`
条件：查看本机作为 SMB 服务端的入站会话时使用；需管理员。
作用：列出连接到本机的客户端会话；非管理员报 `System error 5 Access is denied.`。
`net use`
条件：查看当前会话的驱动器映射与 SMB 连接时使用。
作用：有映射时列出本地名、远端资源与连接状态；无映射时提示记录列表为空。
`net time /domain`
条件：判断主机是否在域内、能否联系域控时使用。
作用：向所在域的域控查询时间；非域或联系不到域控时报 `Could not find the domain controller for domain <DOMAIN>`，这是判断非域主机的依据之一。
`net1 user`
条件：`net` 命令受限或需要对照输出时使用的变体。
作用：`net1` 与 `net` 参数和输出一致，可用于排除 `net` 名称解析或别名干扰。

## 预期输出与失败分支

- `net user` 的账户数量随主机而定；常见默认账户有 `Administrator`、`DefaultAccount`、`Guest`、`WDAGUtilityAccount`，后几项通常停用或未启用。
- `net user <USER>` 输出字段如 `Password required No`、`Account active Yes/No`、`Password last set`、`Last logon`；时间均为本地时间，`Last logon` 久远或从未登录只作参考，不单独定性。
- `net share` 除默认管理共享外，可能出现指向非系统目录的自定义共享，路径落在用户目录或临时目录时需复核。
- `net session` 拒绝访问 → 确认是否管理员；普通用户看不到会话列表是正常现象。
- `net time /domain` 在非域/工作组主机上报 `Could not find the domain controller for domain <DOMAIN>` 是预期，不是错误；要查本地共享权限，用 `accesschk -h *` 或 `Get-SmbShare`。
- 想枚举远程已建立会话 → 非管理员受限，可在管理员会话重试。

## 对应检测观测

- 本地用户/组变更对应 4720/4726/4732 等事件；共享创建对应 5140/5142 或 SMB 客户端日志。
- `net user` 等命令行常出现在横向移动侦察里；结合进程创建日志（父进程、账户上下文）判断。

## 来源与许可

- Microsoft `net` 命令官方参考与 `net help` 输出。
- 项目自行补写，许可 MIT。
