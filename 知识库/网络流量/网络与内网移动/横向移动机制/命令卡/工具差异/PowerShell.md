# PowerShell 5.1 与 7（R-TRAP-05）

- 适用系统与版本：Windows 10 宿主 PowerShell 5.1.19041.7940（Desktop）；Kali WSL2 的 `pwsh` 7.6.6（Core）；二者在同一实验主机上都可运行。
- 前提：本机或远端有对应版本；`-EncodedCommand` 要求 UTF-16LE。
- 占位符：`<COMMAND>`、`<BASE64_UTF16>`。
- 证据状态：宿主与 WSL 实测（`work/redteam/lab-20261236/raw/runw1.txt` 第 1–128 行；`run2.txt` 第 174–194 行；`run7.txt` 第 1–3 行）。

## 版本识别

```powershell
$PSVersionTable.PSVersion.ToString()   # 5.1.19041.7940 / 7.6.6
$PSVersionTable.PSEdition              # Desktop / Core
```

实测：`runw1.txt:1-3`（ps51 5.1.19041.7940 Desktop）、`run7.txt:1-3`（5.1.19041.7940 Desktop / 7.6.6 Core）。

## -EncodedCommand 必须是 UTF-16LE

```powershell
# 正确：UTF-16LE 编码后 Base64
$b64 = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes('Write-Output "hi"'))
powershell -NoProfile -EncodedCommand $b64

# 错误：UTF-8 编码，PowerShell 5.1 与 pwsh 7 都会把字节按 UTF-16 解码成乱码
$bad = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('Write-Output "hi"'))
powershell -NoProfile -EncodedCommand $bad
```

实测（`runw1.txt:4-105`）：

- UTF-16 版输出 `hi-test`（`runw1.txt:99`）。
- UTF-8 版两版均报 `The term '牗瑩ⵥ畏灴瑵∠楨琭獥≴' is not recognized`——这是 UTF-8 字节被当 UTF-16LE 解码（`runw1.txt:5`、`runw1.txt:102`）。
- 生成侧在 Linux 写成 `printf '%s' '<COMMAND>' | iconv -f UTF-8 -t UTF-16LE | base64 -w0`（`run2.txt:180-182` 输出 `hi-utf16`）。

## 引号、转义与参数传递

```powershell
# 反引号是 PowerShell 的转义字符，不是 bash 的反斜杠
Write-Output "a`nb"        # 输出两行 a / b
Write-Output "price `$5"   # $5 是变量引用，需反引号转义
# here-string：@' 开始、'@ 结束（结束符必须顶格），内部不做变量展开
@'
line1 $notvar
'@
```

实测（`runw1.txt:106-127`）：

- `Write-Output "C:\temp\new"` 在宿主 5.1 与 pwsh 7 中都不会把 `\n` 当换行（`runw1.txt:107-108`）——反斜杠在 PowerShell 是普通字符。
- pwsh 7 的 `"a`nb"` 输出两行 `a`/`b`（`runw1.txt:110-111`），`run2.txt:192-194` 同。
- 数组传给原生命令时，5.1 会把 `@('a b','c')` 展开成 `"a b" c`（`runw1.txt:118`）。
- 调用运算符 `&` 才能把带引号的字符串当命令：`& 'cmd' /c 'echo hello world'`（`runw1.txt:120`）。
- `runw1.txt:123-126` 里 `pwsh -Command '& echo "a b" c'` 输出分行 `a`/`b`/`c`，换到原生程序时参数边界会按空格拆开。

## 失败输出与下一分支

- `-EncodedCommand` 后乱码/找不到命令：编码不是 UTF-16LE，改用 `[Text.Encoding]::Unicode`（`runw1.txt:5`）。
- 5.1 里 `&&`/`||` 不能用：5.1 不支持管道链运算符，用 `; if ($?) {}` 或换 pwsh 7。
- pwsh 7 的 native 参数传递更严格：字符串数组作为参数会被拆开（`run2.txt:192-194`），传带空格参数时用 `--%` 或 `-File` 脚本。
- 5.1 脚本用 UTF-8 无 BOM 保存后中文乱码：5.1 默认按 ANSI 读无 BOM 脚本，需 UTF-8 BOM 或改用 pwsh 7。

## 对应检测观测

- PowerShell 脚本块日志 4104：`-EncodedCommand` 的脚本在 4104 里会被解码记录（前提是已启用脚本块日志）。
- 进程命令行 4688/Sysmon 1 带 `-EncodedCommand` 或 `-nop -w hidden` 是强特征；PowerShell 操作日志 4103/4104。
- 5.1 与 7 的进程名不同（`powershell.exe` vs `pwsh.exe`），检测规则要分别匹配。

## 来源与许可

- 项目自行补写（MIT）。依据本机 PowerShell 5.1 与 pwsh 7.6.6 实测；原始输出 `work/redteam/lab-20261236/raw/runw1.txt`、`run2.txt`、`run7.txt`。
