# PowerShell 5.1 与 7（R-TRAP-05）

- 服务：PowerShell（Desktop 5.1 与 Core 7.x） ｜ 端口：—（本地或 WinRM 会话内） ｜ 动作：识别版本与语言模式、核对编码命令与引号/转义/参数传递差异 ｜ 工具：`powershell.exe`、`pwsh`、`iconv`、`base64` ｜ 适用系统与版本：Windows PowerShell 5.1（Desktop，Windows 10/11）与 PowerShell 7.x（Core，Linux/Windows） ｜ 前提：本机或远端有对应版本；`-EncodedCommand` 要求 UTF-16LE ｜ 占位符：`<COMMAND>`、`<BASE64_UTF16>` ｜ 证据状态：靶场实测

## 版本识别

`$PSVersionTable.PSVersion.ToString()`
条件：在目标会话里需要确认 PowerShell 版本时使用。
作用：输出主次版本与修订号（如 5.1.x 或 7.x）。
`$PSVersionTable.PSEdition`
条件：需要区分 Desktop（Windows PowerShell 5.1）与 Core（pwsh 7）时使用。
作用：输出 `Desktop` 或 `Core`，决定后续可用的语法与进程名（`powershell.exe` vs `pwsh.exe`）。

## -EncodedCommand 必须是 UTF-16LE

`$b64 = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes('<COMMAND>'))`
条件：需要生成 Windows PowerShell 可正确解码的 Base64 命令串时使用。
作用：`[Text.Encoding]::Unicode` 即 UTF-16LE，`ToBase64String` 把编码结果转成 Base64；结果 `$b64` 即 `<BASE64_UTF16>`。
`powershell -NoProfile -EncodedCommand $b64`
条件：已用上一条生成 UTF-16LE Base64 串后执行时使用。
作用：`-NoProfile` 跳过配置文件，`-EncodedCommand`（可简写 `-enc`）按 UTF-16LE 解码执行。
`$bad = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('<COMMAND>'))`
条件：对照演示「UTF-8 编码的 Base64 串」为何不可用时使用。
作用：UTF-8 字节被 PowerShell 按 UTF-16LE 解码，产生乱码。
`powershell -NoProfile -EncodedCommand $bad`
条件：观察上一条导致的报错时使用。
作用：5.1 与 pwsh 7 都会报 `The term '...' is not recognized`。
`printf '%s' '<COMMAND>' | iconv -f UTF-8 -t UTF-16LE | base64 -w0`
条件：在没有 PowerShell 的 Linux 侧生成 `<BASE64_UTF16>` 时使用。
作用：`printf` 输出命令原文，`iconv` 从 UTF-8 转 UTF-16LE，`base64 -w0` 输出单行 Base64。

判读：UTF-16LE 版输出命令的正常结果；UTF-8 版两版均报 `The term '...' is not recognized`——这是 UTF-8 字节被当 UTF-16LE 解码。`$b64` 可用 `powershell -NoProfile -EncodedCommand <BASE64_UTF16>` 或在 Windows 会话内以 `$b64` 方式调用。

## 引号、转义与参数传递

`Write-Output "C:\temp\new"`
条件：验证反斜杠在 PowerShell 中是否转义时使用。
作用：输出原样 `C:\temp\new`，反斜杠是普通字符，不把 `\n` 当换行。
``Write-Output "a`nb"``
条件：需要在双引号字符串里写换行时使用。
作用：反引号是 PowerShell 的转义字符，`n` 表示换行，输出两行 `a`/`b`。
``Write-Output "price `$5"``
条件：需要输出美元符而不是变量引用时使用。
作用：`$5` 会被当成变量引用，需用反引号转义 `$`。
`& 'cmd' /c 'echo hello world'`
条件：命令名或参数是带引号的字符串时使用。
作用：调用运算符 `&` 把字符串当命令执行，输出 `hello world`。
`& cmd /c echo $arr`
条件：已把 `$arr` 设为数组（如 `@('a b','c')`）时，观察向原生命令传参的展开。
作用：PowerShell 5.1 会把 `@('a b','c')` 拼成 `"a b" c` 传给 cmd；带空格的元素被加引号，参数边界与预期不同。

判读：here-string 以 `@'` 开头、`'@` 结束（结束符必须顶格），内部不做变量展开，属多行语法，按需写在脚本文件中。原生程序参数边界会按空格拆开，带空格参数用 `--%`、`-File` 脚本或 `Start-Process -ArgumentList` 传引号字符串。PowerShell 7 的 native 参数传递更严格，字符串数组作参数会被拆开。

## 预期输出与失败分支

- `-EncodedCommand` 后乱码/找不到命令：编码不是 UTF-16LE，改用 `[Text.Encoding]::Unicode`。
- 5.1 里 `&&`/`||` 不能用：5.1 不支持管道链运算符，用 `; if ($?) {}` 或换 pwsh 7。
- pwsh 7 的 native 参数传递更严格：传带空格参数时用 `--%` 或 `-File` 脚本。
- 5.1 脚本用 UTF-8 无 BOM 保存后中文乱码：5.1 默认按 ANSI 读无 BOM 脚本，需 UTF-8 BOM 或改用 pwsh 7。

## 对应检测观测

- PowerShell 脚本块日志 4104：`-EncodedCommand` 的脚本在 4104 里会被解码记录（前提是已启用脚本块日志）。
- 进程命令行 4688/Sysmon 1 带 `-EncodedCommand` 或 `-nop -w hidden` 是强特征；PowerShell 操作日志 4103/4104。
- 5.1 与 7 的进程名不同（`powershell.exe` vs `pwsh.exe`），检测规则要分别匹配。

## 来源与许可

- 项目自行补写（MIT）。依据 Windows PowerShell 5.1 与 PowerShell 7.x 实测。
