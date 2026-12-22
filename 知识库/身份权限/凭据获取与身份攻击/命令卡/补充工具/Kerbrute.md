# Kerbrute 用户名枚举与密码喷洒（R-TOOL-01）

- 服务：Kerberos（KDC 预认证 AS-REQ） ｜ 端口：88/tcp（KDC） ｜ 动作：用户名枚举、单口令喷洒与已知用户名的口令字典测试 ｜ 工具：`kerbrute` ｜ 适用系统与版本：Linux/Windows；kerbrute v1.0.x ｜ 前提：能访问 KDC 的 88 端口；目标在授权范围内；连续失败会触发账户锁定策略，先用最小字典估算尝试次数 ｜ 占位符：`<KDC>`、`<DOMAIN>`、`<USERS>`、`<PASS>`、`<USER>`、`<PASSWORDS>` ｜ 证据状态：靶场实测

## 用户名枚举

`kerbrute userenum --dc <KDC> -d <DOMAIN> <USERS>`
条件：需要验证一批用户名是否存在于目标域时使用；`<KDC>` 为域控主机（可写域名或 `IP:88`），`<USERS>` 为每行一个用户名的文件。
作用：`userenum` 对每个用户名发 AS-REQ；用户名存在时 KDC 返回 `KDC_ERR_PREAUTH_REQUIRED`，kerbrute 记为 `[+] VALID USERNAME: <user>@<DOMAIN>`，末尾输出 `Done! Tested N usernames (M valid)`。域名写错会静默退化为 0 valid，而不是报错。
`kerbrute userenum --dc <KDC> -d <DOMAIN> <USERS> --delay 300`
条件：需要放慢枚举速度、降低触发锁定或告警的风险时使用。
作用：`--delay 300` 强制单线程并在每次尝试之间等待 300ms，运行时打印 `Delay set. Using single thread and delaying 300ms between attempts`；域名大小写不影响结果。

## 密码喷洒与单用户爆破

`kerbrute passwordspray --dc <KDC> -d <DOMAIN> <USERS> <PASS>`
条件：已有一份用户名清单和一个已知口令、想找出使用该口令的账户时使用；每个账户仅尝试一次，降低锁定风险。
作用：`passwordspray` 把同一口令用于整份名单，命中输出 `[+] VALID LOGIN: <user>:<PASS>`，末尾 `Done! Tested N logins (M successes)`。
`kerbrute bruteuser --dc <KDC> -d <DOMAIN> <PASSWORDS> <USER>`
条件：已知用户名、用口令字典对该账户逐条尝试时使用；注意锁定阈值与字典大小。
作用：`bruteuser` 的参数顺序是口令字典文件在前、目标用户名在后（与 `passwordspray` 的 `<USERS> <PASS>` 顺序不同）。

## 预期输出与失败分支

- 域名写错或与 KDC 不匹配：`Done! Tested N usernames (0 valid)`，退出码仍可能为 0；先核对 `<DOMAIN>` 与 KDC 是否同一域，再怀疑用户名清单。
- 端口不通或无 KDC：先用 `nc -zv <KDC> 88` 确认 TCP 88 可达。
- 需要票据验证枚举结果：`kinit <USER>@<DOMAIN>` 后用 `klist` 查看；`klist -k` 可列出 keytab 中的主体条目，与枚举结果对照。
- 命中 `VALID LOGIN` 但后续登录失败：核对主体格式（UPN/短名）、大小写与账户是否被锁定或禁用。

## 对应检测观测

- 4768（TGT 请求）：短时间对大量不同账户请求，包含不存在的用户名也会落盘。
- 4771（Kerberos 预认证失败）：与错误口令或锁定相关。
- `passwordspray` 场景下同一源 IP 以同一口令覆盖多账户，常伴随 4625 失败类型 `0x18`（错误口令）。

## 来源与许可

- kerbrute v1.0.x（ropnop），BSD-3-Clause；项目自行补写，MIT 许可。
- 卡片只保留命令与可迁移判读，不含单机输出记录。
