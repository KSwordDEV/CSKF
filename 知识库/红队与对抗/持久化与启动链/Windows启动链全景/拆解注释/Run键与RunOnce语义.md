# Run 与 RunOnce 注册表键逐段注释

对象：归档 [`上游原文/MicrosoftDocs-win32/desktop-src/SetupApi/run-and-runonce-registry-keys.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SetupApi/run-and-runonce-registry-keys.md)，共 39 行，文档 `ms.date` 为 `07/19/2024`。来源仓库 MicrosoftDocs/win32，固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；许可 CC BY 4.0（见 [LICENSE](../上游原文/MicrosoftDocs-win32/LICENSE)）。本注释为中文补写，短引用原文，未改写原文件；仅静态阅读，未在 Windows 上写入这些键或运行任何程序。

## 1. 作用与触发时机（第 11 行）

原文：

> Use `Run` or `RunOnce` registry keys to make a program run when a user logs on. The `Run` key makes the program run every time the user logs on, while the `RunOnce` key makes the program run one time, and then the key is deleted. These keys can be set for the user or the machine.

注释：

- 两键的触发点是**用户登录**，不是内核或 SCM 阶段；因此它们依赖 Winlogon → Userinit → Shell 链已经走到用户会话。对应本专题机制文的“Explorer 之后”阶段。
- `Run` 每次登录都执行；`RunOnce` 只执行一次并删除值（删除时机见第 26 行）。
- “per user or per machine”决定写入范围：机器级需要 HKLM 写权限（通常管理员），用户级写入当前用户 HKCU 或该用户的 NTUSER.DAT 加载单元即可。

## 2. 值格式与执行顺序（第 13 行）

原文：

> The data value for a key is a command line no longer than 260 characters. Register programs to run by adding entries of the form *description*-*string*=*commandline*. You can write multiple entries under a key. If more than one program is registered under any particular key, the order in which those programs run is indeterminate.

注释：

- 值名是“描述字符串”，值数据是命令行，长度上限 260 字符（与 `MAX_PATH` 同量级）；超长命令行可能被截断或不被执行，检测时应记录原始值而非只看可执行文件名。
- 多个值之间**没有固定顺序**，不能用“第几个值先跑”做父子关系推断；顺序由系统实现决定，属未文档化行为。
- 这与 Task Scheduler 的计划任务不同：Run 键没有单独的触发器/条件/账户配置，执行身份就是当前登录用户。

## 3. 四个键的完整路径（第 15–20 行）

原文列出了：

- `HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\Run`
- `HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\RunOnce`
- `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`
- `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\RunOnce`

注释：

- 这是官方列出的四个“基本键”。Windows 实际还有文档未在此列举的扩展位置（如 `RunOnceEx`、`Policies\Explorer\Run`、`Wow6432Node` 重定向视图、`HKU\<SID>\...\Run` 等），它们不在本文档范围内，本专题其他文件（[注册表Run键与启动目录-T1547.001.md](../../注册表Run键与启动目录-T1547.001.md)）只做静态索引，不应把本文当作完整清单。
- 32 位程序写 HKLM 时受 WOW64 重定向影响，实际落点可能是 `HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run`；采集时两个视图都要看。

## 4. HKLM RunOnce 的管理员限制（第 22–24 行）

原文：

> **HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\RunOnce** only executes when members of the Administrators group log on after the reboot.

注释：

- 这是非常重要的可见性差异：写在 HKLM RunOnce 的项，只有在重启后**由 Administrators 组成员登录**才会执行；普通用户登录时该项保留但不运行。检测规则如果只盯“值存在”会把它当成已执行。
- 原文把“after the reboot”和“Administrators”绑定，提示它与安装程序“重启后继续”的设计目的有关；同一句还把读者引向 RunOnce Registry Key 等三篇外部链接（第 24 行），那些页面未归档。
- 对攻击者意味着：想借 HKLM RunOnce 落地且不依赖管理员登录，成功率不稳定；防御侧则可以把“HKLM RunOnce 中存在非安装期写入”作为高价值线索。

## 5. RunOnce 的删除时机与 `!` 前缀（第 26 行）

原文：

> By default, the value of a `RunOnce` key is deleted before the command line is run. You can prefix a `RunOnce` value name with an exclamation point (!) to defer deletion of the value until after the command runs. Without the exclamation point prefix, if the `RunOnce` operation fails, the associated program will not be asked to run the next time you start the computer.

注释：

- 默认“先删后跑”：命令还没执行，值已经从注册表消失。因此事后取证看不到残留值，必须靠注册表实时审计/事务日志或进程创建记录回推。
- 值名以 `!` 开头时改为“跑完再删”，失败后下次登录仍会重试。值名本身带 `!`，规则匹配 `ValueName` 时应允许前导 `!` 与 `*` 字符，不要用精确等值。
- 失败不重试意味着：想让 RunOnce 具备重试语义的持久化通常会显式带 `!`，这可作为可疑度信号（预期推理，非文档结论）。

## 6. 安全模式与 `*` 前缀（第 28 行）

原文：

> By default, these keys are ignored when the computer is started in Safe Mode. The value name of `RunOnce` keys can be prefixed with an asterisk (\*) to force the program to run even in Safe Mode.

注释：

- 默认安全模式忽略这些键；`RunOnce` 值名加 `*` 前缀可强制在安全模式运行。原文只把 `*` 写在“RunOnce keys”上，是否对 Run 键同样生效文档未说明，不要外推。
- 这给了攻击者一个“在安全模式下仍执行”的边缘选项，也给了分析人员一个线索：值名以 `*` 开头的 RunOnce 项值得单独审视。
- `!` 与 `*` 可组合出现在值名前部，具体解析顺序未在此文档说明。

## 7. 运行中的程序不应回写该键（第 30 行）

原文：

> A program that is run from any of these keys should not write to the key during its execution because this will interfere with the execution of other programs registered under the key. Applications should use the `RunOnce` key only for transient conditions, such as to complete application setup. An application must not continually recreate entries under `RunOnce` because this will interfere with Windows Setup.

注释：

- 两个含义：一是“运行中回写会干扰同键其他程序”，二是“持续重建 RunOnce 条目会干扰 Windows Setup”。
- 对检测：一个反复重新写入 `RunOnce` 值的进程，按微软文档属于不当行为；但正规安装器也可能短时间写入一次，需要结合频率与进程签名判断。
- 对攻击：这条文档间接承认“持续重建 RunOnce”是已知的反常模式，可用作规则方向（预期推理）。

## 8. 执行不及时与延迟（第 32–35 行）

原文：

> The system does not provide guarantees about how promptly the programs in the `Run` key are run. To improve the user experience, the system may choose to delay the execution of programs in the `Run` key and in the Startup group to a time when they are less likely to interfere with the foreground user experience or with each other.

注释：

- 系统不保证 Run 键程序立即执行，可能推迟，并与“启动目录（Startup group）”一样被延后。因此“登录后 5 秒内必须出现进程”的检测阈值不可靠。
- 第 35 行的延迟机制由 Explorer 一侧实现，但本归档文档没有给出具体延迟时长或算法；写到检测映射里只能标为来源报告 + 待验证，不能给固定秒数。
- 由于存在延迟，进程创建时间与登录事件（4624）之间的时间差可能较大，规则需要更宽的时间窗口或改用注册表写入作为触发点。

## 9. 相关主题（第 39 行）

文末指向 `Windows Registry`（`../sysinfo/registry.md`）与 `RunOnce Registry Key` 两个链接；前者未归档（`sysinfo` 不在选取范围），后者是 windows-hardware 驱动文档，未归档。

## 出处与许可

- 来源：MicrosoftDocs/win32，<https://github.com/MicrosoftDocs/win32>，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，取得 2026-12-21。
- 原文路径：`上游原文/MicrosoftDocs-win32/desktop-src/SetupApi/run-and-runonce-registry-keys.md`（39 行，3306 字节）。
- 许可：CC BY 4.0，[LICENSE](../上游原文/MicrosoftDocs-win32/LICENSE)；署名 Microsoft Corporation 及仓库贡献者。中文注释为本库补写。
