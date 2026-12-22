# Kerberos 票据文件（R-CRD-04）

- 适用系统与版本：Windows 10 Pro for Workstations 10.0.19045.7943（无域，WORKGROUP）；Kali Rolling 2026.3（WSL2，krb5 客户端、ktutil）。
- 前提：授权范围内。Windows 侧检查当前登录会话缓存票据和 `.kirbi` 文件；Linux 侧检查 `/tmp/krb5cc_<uid>` ccache 与 `.keytab`。票据和 keytab 等同凭据，测试后删除。
- 占位符：`<KEYTAB_PATH>`、`<CCACHE>`、`<REALM>`、`<PRINCIPAL>`。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_w2.txt`、`run_k1.txt`）。

## Windows 侧查缓存票据

```powershell
klist
klist tickets
klist tgt
# 找导出的 kirbi（票据文件）落盘位置
dir "$env:TEMP\*.kirbi" -ErrorAction SilentlyContinue
dir "$env:LOCALAPPDATA\Microsoft\Windows\INetCache\*.kirbi" -ErrorAction SilentlyContinue
```

实测（`run_w2.txt:410-441`）：`klist tickets` 显示 `Current LogonId is 0:0x37593e`、`Cached Tickets: (0)`；`klist tgt` 报 `Error calling API LsaCallAuthenticationPackage (Ticket Granting Ticket substatus): 1312` 与 `0x8009030e`（`No credentials are available in the security package`）——本机是工作组、无 KDC，因此没有票据。两处目录搜索均无 `.kirbi` 文件（`File Not Found`）。有域环境时：拿到票据后用 `klist` 看服务名，导出/转换通常需 mimikatz `sekurlsa::tickets /export` 或 Rubeus `dump`（本批未执行，属文档核对）。

## Linux 侧查 ccache 与 keytab

```bash
# 当前用户票据缓存：无缓存时提示 No credentials cache found
klist
klist -c <CCACHE>
# 查看 keytab 内容（不输出密钥本身）
klist -kte <KEYTAB_PATH>
```

实测（`run_k1.txt:83-107`）：`klist` 输出 `No credentials cache found (filename: /tmp/krb5cc_1000)`；对不存在的路径 `klist -c /tmp/lab34/nonexistent.ccache` 同样提示无缓存。

## 生成并识别一个测试 keytab

```bash
# 交互工具：addent 录入条目，wkt 写出；这里用管道喂三行命令
printf 'addent -password -p <PRINCIPAL> -k 1 -e aes256-cts-hmac-sha1-96\n<PASSWORD>\nwkt <KEYTAB_PATH>\nq\n' | ktutil
klist -kte <KEYTAB_PATH>
file <KEYTAB_PATH>
xxd <KEYTAB_PATH> | head -4
```

实测（`run_k1.txt:85-100`）：生成 80 字节 `test.keytab`，`klist -kte` 输出 `KVNO 1 ... testuser@LOCALDOMAIN (aes256-cts-hmac-sha1-96)`；`file` 识别为 `Kerberos Keytab file, realm=LOCALDOMAIN, principal=testuser/`；开头字节 `05 02` 是 keytab 版本号（`05 02 00 00 00 4a ...`）。`kinit --help` 不被支持（`run_k1.txt:101-106`），查帮助用 `kinit` 的 man 页。

## 失败输出与下一分支

- `klist` 显示 0 张票据 / `0x8009030e`：本机未加入域或尚未做 Kerberos 认证，不是命令写错；确认 `whoami` 主机名不带域名后再判断。
- 仅在工作组机子上找不到 `.kirbi`：属正常；有域时票据可能在内存中，需要先看 [LSASS转储.md](LSASS转储.md) 的会话解析（pypykatz 输出含 `== Kerberos ==` 段）。
- `command -v kerbrute` → `MISSING`（`run_k1.txt:108-109`）：本批运行的 PATH 中无 kerbrute，不等于系统未安装；kerbrute 用法见 [Kerbrute.md](../补充工具/Kerbrute.md)。
- ccache 转换（`kirbi2ccache`/`ccache2kirbi`）在本批未执行；无票据可转，留待有域靶场补测。

## 对应检测观测

- Windows 4768/4769/4770（TGT/TGS 申请与续期），4769 带 RC4 加密类型是 Kerberoasting 常见信号。
- Linux `/var/log/auth.log` 的 `krb5kdc`/`kadmin` 日志；keytab 文件访问可用 `audit`/`osquery` 观察（本 WSL 无 audit 子系统）。
- 本机无域，未产生可观测的 Kerberos 日志。

## 相关

- 机制正文：[Kerberos攻击族](../../Kerberos攻击族/README.md)、[Kerberoasting与哈希传递-T1558.003-T1550.002.md](../../Kerberoasting与哈希传递-T1558.003-T1550.002.md)
- 同一批次：[Linux本地凭据.md](Linux本地凭据.md)
- 补充工具：[Kerbrute.md](../补充工具/Kerbrute.md)

## 来源与许可

- `klist`/`kinit`/`ktutil`（MIT krb5，MIT 许可）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_w2.txt`、`run_k1.txt`（本地，被 `.gitignore` 忽略）。
