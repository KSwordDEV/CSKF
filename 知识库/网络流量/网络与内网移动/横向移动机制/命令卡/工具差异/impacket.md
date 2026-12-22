# impacket 版本与脚本名（R-TRAP-01）

- 适用系统与版本：Kali Rolling 2026.3 WSL2；impacket 0.13.1（`/usr/lib/python3/dist-packages/impacket`），61 个 `/usr/bin/impacket-*` 入口。
- 前提：本地安装 impacket 包；远程使用需目标端口可达与有效凭据。
- 占位符：`<TARGET_IP>`、`<DOMAIN>/<USER>:<PASSWORD>`、`<NTHASH>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run1.txt` 第 1–112 行；`run2.txt` 第 1–50 行）。

## 入口名：旧脚本名在本机已不存在

```bash
# 0.13.x 的脚本统一安装为 impacket- 前缀，不再提供 psexec.py 这类裸脚本名
command -v psexec.py            # 输出为空，返回 1
ls /usr/bin/impacket-* | wc -l  # 61
impacket-psexec -h | head -3    # usage 里的 prog 名仍是 psexec.py
```

实测（`run1.txt:6-74`）：

- `impacket_scripts` 列出 61 个入口：`impacket-psexec`、`impacket-smbexec`、`impacket-wmiexec`、`impacket-atexec`、`impacket-dcomexec`、`impacket-secretsdump`、`impacket-ntlmrelayx`、`impacket-smbserver`、`impacket-GetUserSPNs`、`impacket-GetNPUsers`、`impacket-getST`、`impacket-getTGT`、`impacket-ticketer`、`impacket-dpapi`、`impacket-certipy` 不在其中等。
- `command -v psexec.py` → `psexec.py MISSING`；`python3 -c "from impacket.examples import psexec"` 报 `ImportError: cannot import name 'psexec' from 'impacket.examples'`（`run1.txt:68-74`）。
- `python3 -m impacket.examples.psexec` → `No module named impacket.examples.psexec`（`run2.txt:1-3`）；模块实际名与脚本名不同，例如 `impacket.examples.smbexec` 对应 `impacket-smbexec`，但 `examples` 包内只暴露 12 个模块（`run2.txt:4-6`）。

## 帮助与参数

```bash
# 看帮助：-h 或直接不带参数都会打印 usage（rc=0）
impacket-psexec
impacket-psexec -h | sed -n '1,35p'
# 新版参数：-hashes、-no-pass、-k、-aesKey、-keytab、-dc-ip、-target-ip、-port
impacket-smbexec -h | sed -n '1,24p'
impacket-wmiexec -h | sed -n '1,24p'
```

实测（`run1.txt:75-112`）：

- `impacket-psexec` usage 第一行仍是 `Impacket v0.13.1 - Copyright Fortra, LLC and its affiliated companies`，其后 `usage: psexec.py [-h] ...`——入口名是 `impacket-psexec`，程序内自报 `psexec.py`，不要被误导为旧脚本。
- 参数包含 `-hashes LMHASH:NTHASH`、`-no-pass`、`-k`、`-aesKey hex key`、`-keytab KEYTAB`、`-dc-ip`、`-target-ip`、`-port [destination port]`、`-service-name`、`-remote-binary-name`。
- `impacket-smbexec` 多了 `-share SHARE`、`-mode {SHARE,SERVER}`（SERVER 模式注释 `needs root!`）、`-shell-type {cmd,powershell}`（`run2.txt:8-30`）。
- `impacket-wmiexec` 多了 `-share SHARE`、`-nooutput`、`-silentcommand`、`-com-version MAJOR_VERSION:MINOR_VERSION`、`-A authfile`（`run2.txt:31-50`）。

## 实际调用模板

```bash
# 口令认证：[[domain/]username[:password]@]target
impacket-psexec '<DOMAIN>/<USER>:<PASSWORD>@<TARGET_IP>' 'whoami'
# 哈希传递：LM 哈希可为空，格式是 :NTHASH
impacket-psexec -hashes :<NTHASH> '<DOMAIN>/<USER>@<TARGET_IP>' 'whoami'
# Kerberos：-k 配合 -dc-ip，或直接 -aesKey
impacket-wmiexec -k -dc-ip <TARGET_IP> '<DOMAIN>/<USER>@<TARGET_IP>' 'ipconfig'
```

## 失败输出与下一分支

- `psexec.py: command not found`：旧脚本名已被移除，换 `impacket-psexec`（`run1.txt:68-74`）。
- `ModuleNotFoundError: No module named 'impacket.examples.psexec'`：不要用 `python3 -m impacket.examples.<名字>` 调脚本，直接调 `/usr/bin/impacket-<名字>`（`run2.txt:1-3`）。
- `impacket-` 入口存在但 `-h` 报 `ImportError`：多为系统 Python 与 pip 安装的 impacket 版本混用，用 `/usr/bin/python3` 核对 `python3 -c "import impacket; print(impacket.__file__)"`。
- 认证失败时对照 `STATUS_LOGON_FAILURE` / `STATUS_NO_LOGON_SERVERS` 等回显（见「判据/认证失败对照」）。

## 对应检测观测

- 进程/服务创建：psexec 会在目标创建 `PSEXESVC` 服务并写 `%WINDIR%\<random>.exe`；smbexec 走 `svcctl` 命名管道创建服务。
- 445/TCP 与 135/TCP 连接、SMB 会话与命名管道访问（`\psexecsvc`、`\svcctl`、`\atsvc`）。
- Windows 事件：system 7045（新服务）、4624（类型 3 网络登录）、4688（进程创建，带 `services.exe` 父进程）。

## 来源与许可

- 项目自行补写（MIT）。说明依据 impacket 0.13.1 本机帮助文本与官方文档；实测原始输出见 `work/redteam/lab-20261236/raw/run1.txt`、`run2.txt`。
- 适用条件：版本固定为 0.13.1；0.9.24 及更早版本脚本名为裸 `.py`，升级后调用方式会变。
