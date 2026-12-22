# NTLM 中继条件检查（R-IDN-07）

- 服务：SMB（445/tcp、139/tcp）与 LDAP（389/tcp）的 NTLM 认证 ｜ 端口：445/tcp、139/tcp、389/tcp ｜ 动作：检查 SMB 签名是否强制、空会话是否被接受、共享权限与 LDAP 通道条件，作为 NTLM 中继的前置判定 ｜ 工具：`nxc`、`nmap`、`rpcclient`、`smbmap` ｜ 适用系统与版本：Linux；nxc 1.x、nmap 7.9x、rpcclient（Samba 4.x）、smbmap 1.10.x ｜ 前提：目标在授权范围内；中继测试需要可控攻击机与目标，只在隔离靶场做 ｜ 占位符：`<TARGET_IP>`、`<USER>`、`<PASS>` ｜ 证据状态：靶场实测

## 检查签名要求

`nxc smb <TARGET_IP> -u <USER> -p <PASS>`
条件：用一条命令查看 SMB 版本、签名状态与空会话是否被接受时使用；凭据可用已知账户或空口令做空会话测试。
作用：`nxc smb` 走 SMB 协议、`-u`/`-p` 指定账号口令；输出形如 `SMB ... (signing:True/False) (SMBv1:...) (Null Auth:True/False)`。`signing:True` 只表示会话支持签名，不等于服务端强制签名。
`nmap -sT -p 445 --script "smb2-security-mode" <TARGET_IP>`
条件：确认 SMB2 签名是必需还是仅支持时使用；`-sT` 不需要 root。
作用：`--script` 调用 NSE 脚本 `smb2-security-mode`；输出 `smb2-security-mode: 3.1.1: Message signing enabled but not required` 或 `... required`。**判读以这里为准**：出现「enabled but not required」才是 SMB 中继可行的条件之一。

## 协议条件检查

`nmap -sT -p 445 <TARGET_IP>`
条件：确认目标 445 端口状态时使用。
作用：输出 `445/tcp open microsoft-ds`、`closed` 或 `filtered`；`filtered` 可能是防火墙丢包，不等同于服务不存在。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'enumdomusers'`
条件：空会话被接受或已有可用凭据时，验证 RPC 可达并枚举域用户。
作用：`-U '用户%口令'` 指定凭据（空会话可用空用户名与空口令，或加 `-N` 免口令）；`-c` 执行命令 `enumdomusers` 列出域用户。`Null Auth:True` 时该调用通常可用，返回 `NT_STATUS_ACCESS_DENIED` 说明被拒或凭据无效。
`smbmap -H <TARGET_IP> -u <USER> -p <PASS>`
条件：认证后查看共享及权限（中继成功后的落点评估）时使用。
作用：输出共享名与当前用户权限，如 `READ ONLY`、`READ, WRITE`、`NO ACCESS`。只有只读共享时，即使中继成功也缺少可写落点，还需检查其他可写共享与 LDAP 写权限。

## Responder 与 ntlmrelayx 前提（本卡未执行）

- 目标端：SMB 签名 `not required`；或到 LDAP/SMB 的半中继条件满足；LDAP 通道绑定（EPA）与签名状态允许。协议机制见 [NTLM与认证中继](../../NTLM与认证中继/README.md)。
- 攻击端：可控的网络接口、可被目标访问的地址、Responder 拟监听并接管的协议。
- 只有签名/通道绑定允许、且确实收到 NTLMv2 认证时，才可能进入中继。Responder 与 ntlmrelayx 的部署与用法属文档核对，本卡未在靶场执行，仅列检查项。

## 预期输出与失败分支

- nmap 输出 `Message signing enabled and required`（或 nxc `signing:True` 同时 nmap 为 `required`）：SMB 中继不可行，转其他协议或放弃中继。
- `Null Auth:False`：空会话被拒，改用已知凭据做 rpcclient 枚举。
- nxc 的 `signing:True` 与 nmap 的措辞不同：前者是「支持签名」，后者「enabled but not required」才是「不强制」，不要把 `signing:True` 误读为已强制签名。
- `enumdomusers` 返回 `NT_STATUS_ACCESS_DENIED`，或 SMB/LDAP 绑定报 401/`ldap_sasl_bind` 错误：凭据无效或无权限，先核对账号口令与域。
- `smbmap` 只显示 `READ ONLY`：无可写落点，需继续找可写共享与 LDAP 写权限，不能仅凭签名条件就判定中继可利用。
- 445 显示 `filtered` 或 `closed`：前者可能被防火墙过滤，先确认端口可达再谈中继。

## 对应检测观测

- 目标 445/139 上来自非域内地址的 SMB 协商与 NTLM 认证；Responder 捕获特征为 NTLMv1/NTLMv2 认证请求与异常的主机名/域名解析请求。
- SMB 客户端登录事件 4625/4624 异常频次；空会话访问对应 4624 类型 3 或匿名登录记录。
- `nxc` 的签名/Null Auth 探测会发送 SMB2 negotiate 请求，日志可见来源 IP 与短时多次连接。

## 来源与许可

- nxc（1.x）、nmap 7.9x、rpcclient（Samba 4.x）、smbmap 1.10.x，许可按各自上游仓库；项目自行补写，MIT 许可。
- Responder/ntlmrelayx 相关条目为文档核对，未在靶场执行；卡片不含单机靶场输出记录。
