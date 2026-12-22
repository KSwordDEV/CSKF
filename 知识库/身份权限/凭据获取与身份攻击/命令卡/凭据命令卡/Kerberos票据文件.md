# Kerberos 票据文件（R-CRD-04）

- 服务：Kerberos 票据缓存与 keytab 文件 ｜ 端口：—（KDC 侧 88/tcp；本卡只读取本机缓存与文件） ｜ 动作：检查 Windows 缓存票据与 `.kirbi`、Linux ccache 与 keytab，生成并识别测试 keytab ｜ 工具：`klist`、`ktutil`、`file`、`xxd`、`dir` ｜ 适用系统与版本：Windows 10/11；Linux（MIT krb5 客户端 1.19+，Kali Rolling 内核 6.x） ｜ 前提：授权范围内；Windows 侧查看当前登录会话缓存票据与 `.kirbi`，Linux 侧查看 `/tmp/krb5cc_<uid>` 与 `.keytab`；票据与 keytab 等同凭据，测试后删除 ｜ 占位符：`<KEYTAB_PATH>`、`<CCACHE>`、`<PRINCIPAL>`、`<PASS>` ｜ 证据状态：靶场实测

## Windows 侧查缓存票据

`klist`
条件：在当前 Windows 登录会话中查看已缓存的 Kerberos 票据时使用。
作用：无参数列出当前登录会话的票据缓存（`Current LogonId`、`Cached Tickets` 及各服务票据）；工作组主机或未做 Kerberos 认证时显示 `Cached Tickets: (0)`。
`klist tickets`
条件：只看当前会话缓存的票据条目时使用。
作用：`tickets` 子命令列出票据；无域或未取得票据时返回 `Cached Tickets: (0)`，属环境正常现象，不是命令写错。
`klist tgt`
条件：确认当前会话是否存在 TGT 时使用；无域或无 Kerberos 登录时会报错。
作用：向 LSA 请求 TGT；报 `Error calling API LsaCallAuthenticationPackage (Ticket Granting Ticket substatus): 1312` 与 `0x8009030e`（`No credentials are available in the security package`）表示当前会话没有 Kerberos 凭据。
`dir "$env:TEMP\*.kirbi" -ErrorAction SilentlyContinue`
条件：在用户临时目录查找已导出的 `.kirbi` 票据文件时使用（PowerShell）。
作用：`-ErrorAction SilentlyContinue` 抑制无匹配报错；无输出说明该目录没有 `.kirbi`，不代表内存中没有票据。
`dir "$env:LOCALAPPDATA\Microsoft\Windows\INetCache\*.kirbi" -ErrorAction SilentlyContinue`
条件：在 INetCache 目录查找导出的 `.kirbi` 时使用。
作用：同上；有域的环境中票据导出通常用 mimikatz `sekurlsa::tickets /export` 或 Rubeus `dump`（本卡未执行，属文档核对）。

## Linux 侧查 ccache 与 keytab

`klist`
条件：以目标用户查看默认 ccache（`/tmp/krb5cc_<uid>` 或 `KRB5CCNAME` 指向的文件）时使用。
作用：无缓存时输出 `No credentials cache found (filename: /tmp/krb5cc_<uid>)`；有缓存时列出默认主体与票据。
`klist -c <CCACHE>`
条件：需要查看指定路径的 ccache 而不是默认缓存时使用。
作用：`-c` 指定缓存文件；路径不存在时同样提示 `No credentials cache found`，不要误判为文件被删除。

## 生成并识别测试 keytab

`printf 'addent -password -p <PRINCIPAL> -k 1 -e aes256-cts-hmac-sha1-96\n<PASS>\nwkt <KEYTAB_PATH>\nq\n' | ktutil`
条件：需要在隔离靶场生成测试 keytab 以验证识别与解析命令时使用；`<PRINCIPAL>`、`<PASS>`、`<KEYTAB_PATH>` 全用测试值。
作用：向交互工具 `ktutil` 的 stdin 喂入三行指令：`addent` 录入口令条目（kvno 1、`aes256-cts-hmac-sha1-96`），`wkt` 写出 keytab，`q` 退出；`printf` 中的 `\n` 用单引号保留，由 printf 转成换行。
`klist -kte <KEYTAB_PATH>`
条件：确认 keytab 可读并查看其 kvno、主体与加密类型时使用（只读，不导出密钥）。
作用：`-k` 读 keytab、`-t` 列条目、`-e` 显示加密类型；输出形如 `KVNO 1 <PRINCIPAL> (aes256-cts-hmac-sha1-96)`。
`file <KEYTAB_PATH>`
条件：快速确认生成物是否为 keytab 及包含的 realm、principal 时使用。
作用：按文件头识别为 `Kerberos Keytab file, realm=..., principal=...`，其中显示实际域名与主体。
`xxd <KEYTAB_PATH> | head -4`
条件：需要检查 keytab 头部版本字节时使用。
作用：前两字节 `05 02` 为 keytab 版本号（大端 0x0502），其后为条目计数等字段；`head -4` 只看开头 4 行十六进制。

## 预期输出与失败分支

- Windows 工作组主机或未做 Kerberos 登录：`klist tickets` 显示 `Cached Tickets: (0)`，`klist tgt` 报 `0x8009030e`，两处 `*.kirbi` 搜索无结果，三处一致才说明本会话无 Kerberos 票据。
- 有域环境：`klist` 查看票据后可用 mimikatz `sekurlsa::tickets /export` 或 Rubeus `dump` 导出，用 `kirbi2ccache`/`ccache2kirbi` 转换；这些导出/转换命令属文档核对，未在本卡执行，且票据等同凭据，仅限隔离靶场。
- 有域仍显示 0 票据：确认是否已 `kinit` 或当前进程令牌是否来自域登录；必要时先看 [LSASS转储.md](LSASS转储.md) 的会话解析（`pypykatz` 输出的 `== Kerberos ==` 段）。
- `ktutil` 生成后 `klist -kte` 无输出或报错：确认 `<PASS>` 输入行与 `addent` 的 `-p` 主体格式一致，`wkt` 写出路径可写。
- `kinit` 不支持 `--help`，帮助看 `kinit` 的 man 页；`command -v` 查不到 kerbrute 仅说明 PATH 中没有该工具，不等于未安装，用法见 [Kerbrute.md](../补充工具/Kerbrute.md)。

## 对应检测观测

- Windows 4768/4769/4770（TGT/TGS 申请、续期与失效），4769 带 RC4 加密类型是 Kerberoasting 常见信号。
- Linux `/var/log/auth.log` 中 `krb5kdc`/`kadmin` 相关记录；keytab 文件读取可用 audit/osquery 观察（需相应子系统）。
- 无域主机不产生 Kerberos 认证日志，不能以「无 4768」判断无票据活动。

## 相关

- 机制正文：[Kerberos攻击族](../../Kerberos攻击族/README.md)、[Kerberoasting与哈希传递-T1558.003-T1550.002.md](../../Kerberoasting与哈希传递-T1558.003-T1550.002.md)
- 同一批次：[Linux本地凭据.md](Linux本地凭据.md)
- 补充工具：[Kerbrute.md](../补充工具/Kerbrute.md)

## 来源与许可

- `klist`/`kinit`/`ktutil`（MIT krb5，MIT 许可）；项目自行补写，MIT 许可。
- 卡片只保留实测命令的可迁移判读，原始记录不入库。
