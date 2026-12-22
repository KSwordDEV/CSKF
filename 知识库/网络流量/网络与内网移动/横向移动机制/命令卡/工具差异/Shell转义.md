# cmd 与 bash 转义差异（R-TRAP-06）

- 服务：跨 shell 命令与脚本传递（cmd.exe、bash、PowerShell） ｜ 端口：— ｜ 动作：对照反斜杠、引号、变量与 CRLF 的转义差异 ｜ 工具：`bash`、`cmd.exe`、`pwsh`、`tr`、`wsl` ｜ 适用系统与版本：Windows 10/11 的 `cmd.exe`（10.0.19045 验证）、bash 5.x、PowerShell 5.1/7.x ｜ 前提：跨 Windows/WSL 传递命令或脚本 ｜ 占位符：`<PATH>`、`<NAME>`、`<DRIVE>` ｜ 证据状态：靶场实测

## 反斜杠、引号与变量的对照

`echo "C:\temp\new"`
条件：bash 中验证双引号内反斜杠行为时使用。
作用：双引号里反斜杠只在 `\"`、`\$`、`\\`、`` \` `` 前特殊，其余按字面保留，输出 `C:\temp\new`。
`echo 'C:\temp\new'`
条件：需要完全字面输出路径时使用。
作用：单引号内不做任何转义，输出 `C:\temp\new`。
`echo \tmp\<NAME>`
条件：演示未加引号的反斜杠会被当作转义符时使用。
作用：`\t`、`\l` 等被转义后反斜杠消失，输出 `tmp<NAME>` 而不是换行。
`echo \tmp\<NAME> | od -c`
条件：需要确认反斜杠消失后不是换行等控制字符时使用。
作用：`od -c` 显示每个字符，可验证输出中确实没有 `\n`。

判读：bash 中加引号的路径字面保留；未加引号的 `\tmp\<NAME>` 输出 `tmp<NAME>`。PowerShell 中反斜杠也不是转义符，`"C:\temp\new"` 输出原样；换行用反引号 `` `n ``，变量转义用 `` `$ ``。

## 跨 shell 调用时的实际坑

`$arr = @('a b','c'); & cmd /c echo $arr`
条件：PowerShell 5.1 里把数组传给原生命令 cmd 时观察参数展开。
作用：5.1 会把 `@('a b','c')` 拼成 `"a b" c` 传给 cmd。
`& 'cmd' /c 'echo hello world'`
条件：需要从 PowerShell 调用带引号的命令与参数时使用。
作用：调用运算符 `&` 把带引号的字符串当命令，输出 `hello world`。
`tr -d '\r' < /mnt/<DRIVE>/<PATH>/script.sh > /tmp/script.sh && bash /tmp/script.sh`
条件：Windows 侧写出的 `.sh` 是 CRLF，在 WSL/Linux 里执行前需要去掉 `\r`。
作用：`tr -d '\r'` 删掉回车符，输出到 `/tmp` 后由 bash 执行；WSL 调 Windows 程序要传 Windows 路径或经 `/mnt/` 挂载。

判读：Windows PowerShell 写出的 `.sh` 是 CRLF；直接 `bash script.sh` 可能报 `$'\r': command not found`，先 `tr -d '\r'`。从 PowerShell 调 `wsl -- bash -c "..."` 时，内联 `for ... done` 和单引号会被外层解析器处理掉，写成 `.sh` 文件再执行。`cmd /c` 的管道里 `|` 需要写成 `^|` 或整体放引号；`wmic ... | head` 里 `head` 不是 Windows 命令，会报 `'head' is not recognized`。

## 预期输出与失败分支

- `$'\r': command not found` / `bash: script.sh: line N: unexpected end of file`：CRLF 脚本，`tr -d '\r'` 后重跑。
- 反斜杠路径被吞（如 `\tmp\<NAME>` 变 `tmp<NAME>`）：bash 里给路径加单引号。
- `'head' is not recognized`：`head` 是 Unix 工具，Windows 下改 `findstr` 或 `more`。
- PowerShell 传参被拆：`--%` 停止解析、`-File` 脚本或 `Start-Process -ArgumentList` 传引号字符串。

## 对应检测观测

- 4688/Sysmon 1 的命令行会保留转义字符原文（如 `^|`、`\"`），检测规则需考虑两层转义。
- 跨 WSL 的 `/mnt/<DRIVE>/` 路径访问与 CRLF 脚本会产生 bash 错误，与恶意执行区分开。

## 来源与许可

- 项目自行补写（MIT）。依据 bash、PowerShell、cmd 实测。
