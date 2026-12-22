# cmd 与 bash 转义差异（R-TRAP-06）

- 适用系统与版本：Windows 10 宿主 `cmd.exe`；Kali WSL2 bash 5.3；PowerShell 5.1/7。
- 前提：跨 Windows/WSL 传递命令或脚本。
- 占位符：`<PATH>`、`<NAME>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run2.txt` 第 186–194 行；`runw1.txt` 第 106–126 行）。

## 反斜杠、引号与变量的对照

```bash
# bash：双引号和单引号里的反斜杠都按字面保留（除了双引号里的 \" \$ \\ `）
echo "C:\temp\new"     # 输出 C:\temp\new
echo 'C:\temp\new'     # 输出 C:\temp\new
echo \tmp\lab36        # 未加引号的反斜杠会被当作转义符吞掉：输出 tmplab36
```

实测（`run2.txt:186-191`）：

- `echo "C:\temp\new"` → `C:\temp\new`；`echo 'C:\temp\new'` → `C:\temp\new`。
- `echo \tmp\lab36` → `tmplab36`（反斜杠消失）；`od -c` 验证字符串里不是换行。
- PowerShell 中反斜杠也不是转义符，`"C:\temp\new"` 输出原样（`runw1.txt:107-108`），换行用反引号 `` `n ``，变量转义用 `` `$ ``（`runw1.txt:110-114`）。

## 跨 shell 调用时的实际坑

```powershell
# PowerShell 里给 cmd 传数组：5.1 会把 @('a b','c') 拼成 "a b" c
& cmd /c echo $arr
# 正确：用 --% 或先拼成单个字符串
& cmd /c "echo a b"
```

实测（`runw1.txt:117-121`）：`@('a b','c')` 传给 `cmd /c echo` 输出 `"a b" c`；`& 'cmd' /c 'echo hello world'` 输出 `hello world`。

```bash
# WSL 调 Windows 程序时要传 Windows 路径或经 /mnt/ 挂载
# WSL 脚本先在 Windows 侧用 tr -d '\r' 去掉 CR，再在 bash 执行
tr -d '\r' < /mnt/e/<PATH>/script.sh > /tmp/script.sh && bash /tmp/script.sh
```

- Windows PowerShell 写出的 `.sh` 是 CRLF；直接 `bash script.sh` 可能报 `$'\r': command not found`，先 `tr -d '\r'`（本批所有 `trap_run*.sh` 都这样调用）。
- 从 PowerShell 调 `wsl -- bash -c "..."` 时，内联 `for ... done` 和单引号会被外层解析器处理掉：写成 `.sh` 文件再执行（参照本批做法）。
- `cmd /c` 的管道里 `|` 需要写成 `^|` 或整体放引号；在 `wmic ... | head` 里 `head` 不是 Windows 命令，会报 `'head' is not recognized`（见 R-WTOOL 的 wmic 卡）。

## 失败输出与下一分支

- `$'\r': command not found` / `bash: script.sh: line N: unexpected end of file`：CRLF 脚本，`tr -d '\r'` 后重跑。
- 反斜杠路径被吞（如 `\tmp\lab36` 变 `tmplab36`）：bash 里给路径加单引号。
- `cmd: 'head' is not recognized`：`head` 是 Unix 工具，Windows 下改 `findstr` 或 `more`。
- PowerShell 传参被拆：`--%` 停止解析、`-File` 脚本或 `Start-Process -ArgumentList` 传引号字符串。

## 对应检测观测

- 4688/Sysmon 1 的命令行会保留转义字符原文（如 `^|`、`\"`），检测规则需考虑两层转义。
- 跨 WSL 的 `/mnt/e/` 路径访问与 CRLF 脚本会产生 bash 错误，与恶意执行区分开。

## 来源与许可

- 项目自行补写（MIT）。依据本机 bash/PowerShell/cmd 实测；原始输出 `work/redteam/lab-20261236/raw/run2.txt`、`runw1.txt`。
