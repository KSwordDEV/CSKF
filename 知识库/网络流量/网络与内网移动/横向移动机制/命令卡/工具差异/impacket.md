# impacket 版本与脚本名（R-TRAP-01）

- 服务：impacket 远程执行与服务控制脚本集 ｜ 端口：445/tcp（SMB）、135/tcp（RPC/WMI）、88/tcp（Kerberos）、3389/tcp（RDP，相关） ｜ 动作：核对 0.13.x 入口名、参数差异与调用模板 ｜ 工具：`impacket-psexec`、`impacket-smbexec`、`impacket-wmiexec` 等 `impacket-*` 入口、`python3` ｜ 适用系统与版本：impacket 0.13.x（`/usr/bin/impacket-*`，Kali Rolling 验证） ｜ 前提：本地安装 impacket 包；远程使用需目标端口可达与有效凭据 ｜ 占位符：`<TARGET_IP>`、`<DOMAIN>`、`<USER>`、`<PASS>`、`<HASH>` ｜ 证据状态：靶场实测

## 入口名：旧脚本名在本机已不存在

`command -v psexec.py`
条件：确认旧版裸脚本名是否还存在时使用。
作用：0.13.x 的脚本统一安装为 `impacket-` 前缀，不再提供 `psexec.py` 这类裸脚本名；无输出且 `rc=1`。
`ls /usr/bin/impacket-* | wc -l`
条件：需要了解本机安装了多少个 `impacket-` 入口时使用。
作用：列出全部入口并按行计数。
`impacket-psexec -h | head -3`
条件：确认入口名与 usage 里自报程序名的差异时使用。
作用：usage 里仍写 `usage: psexec.py [-h] ...`，程序内自报 `psexec.py`，但入口名是 `impacket-psexec`，不要被误导为旧脚本。
`python3 -c "from impacket.examples import psexec"`
条件：验证 `impacket.examples` 包内模块名与脚本名的差异时使用。
作用：报 `ImportError: cannot import name 'psexec' from 'impacket.examples'`；模块实际名与脚本名不同。
`python3 -m impacket.examples.psexec`
条件：演示不要用 `-m impacket.examples.<名字>` 调脚本。
作用：报 `No module named impacket.examples.psexec`；应直接调 `/usr/bin/impacket-<名字>`。

判读：入口列表包括 `impacket-psexec`、`impacket-smbexec`、`impacket-wmiexec`、`impacket-atexec`、`impacket-dcomexec`、`impacket-secretsdump`、`impacket-ntlmrelayx`、`impacket-smbserver`、`impacket-GetUserSPNs`、`impacket-GetNPUsers`、`impacket-getST`、`impacket-getTGT`、`impacket-ticketer`、`impacket-dpapi` 等（`impacket-certipy` 不在其中）。

## 帮助与参数

`impacket-psexec`
条件：需要查看 usage 或确认程序版本时使用。
作用：`-h` 或直接不带参数都会打印 usage（`rc=0`），首行显示 `Impacket v0.13.x - Copyright Fortra, LLC and its affiliated companies`。
`impacket-psexec -h | sed -n '1,35p'`
条件：查看 psexec 入口的参数列表时使用。
作用：`sed -n '1,35p'` 只取前 35 行；可见 `-hashes LMHASH:NTHASH`、`-no-pass`、`-k`、`-aesKey`、`-keytab`、`-dc-ip`、`-target-ip`、`-port`、`-service-name`、`-remote-binary-name`。
`impacket-smbexec -h | sed -n '1,24p'`
条件：查看 smbexec 额外参数时使用。
作用：`-share`、`-mode {SHARE,SERVER}`（SERVER 模式需 root）、`-shell-type {cmd,powershell}`。
`impacket-wmiexec -h | sed -n '1,24p'`
条件：查看 wmiexec 额外参数时使用。
作用：`-share`、`-nooutput`、`-silentcommand`、`-com-version MAJOR:MINOR`、`-A authfile`。

## 实际调用模板

`impacket-psexec '<DOMAIN>/<USER>:<PASS>@<TARGET_IP>' 'whoami'`
条件：有明文口令（或本地账号）时使用；目标串通用写法为 `[[domain/]username[:password]@]target`。
作用：认证后在目标创建服务执行指定命令（`whoami`）并回显。
`impacket-psexec -hashes :<HASH> '<DOMAIN>/<USER>@<TARGET_IP>' 'whoami'`
条件：只有 NTLM 哈希时使用（Pass-the-Hash）。
作用：`-hashes LMHASH:NTHASH`，LM 哈希可为空，写成 `:<HASH>`。
`impacket-wmiexec -k -dc-ip <TARGET_IP> '<DOMAIN>/<USER>@<TARGET_IP>' 'ipconfig'`
条件：已取得 Kerberos 票据（`KRB5CCNAME`）时使用。
作用：`-k` 走 Kerberos，`-dc-ip` 指定域控；无票据时需配合 `getTGT`/`getST` 使用。

## 预期输出与失败分支

- `psexec.py: command not found`：旧脚本名已被移除，换 `impacket-psexec`。
- `ModuleNotFoundError: No module named 'impacket.examples.psexec'`：不要用 `python3 -m impacket.examples.<名字>` 调脚本，直接调 `/usr/bin/impacket-<名字>`。
- `impacket-` 入口存在但 `-h` 报 `ImportError`：多为系统 Python 与 pip 安装的 impacket 版本混用，用 `/usr/bin/python3` 核对 `python3 -c "import impacket; print(impacket.__file__)"`。
- 认证失败时对照 `STATUS_LOGON_FAILURE` / `STATUS_NO_LOGON_SERVERS` 等回显（见 [认证失败对照](../判据/认证失败对照.md)）。

## 对应检测观测

- 进程/服务创建：psexec 会在目标创建 `PSEXESVC` 服务并写 `%WINDIR%\<random>.exe`；smbexec 走 `svcctl` 命名管道创建服务。
- 445/TCP 与 135/TCP 连接、SMB 会话与命名管道访问（`\psexecsvc`、`\svcctl`、`\atsvc`）。
- Windows 事件：System 7045（新服务）、4624（类型 3 网络登录）、4688（进程创建，带 `services.exe` 父进程）。

## 来源与许可

- 项目自行补写（MIT）。说明依据 impacket 0.13.x 帮助文本与官方文档；工具许可按上游仓库（impacket 为 Fortra 维护的开源项目）。
- 适用条件：0.13.x 统一 `impacket-` 前缀；0.9.24 及更早版本脚本名为裸 `.py`，升级后调用方式会变。
