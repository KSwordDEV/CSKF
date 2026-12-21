# NTLM 中继条件检查（R-IDN-07）

- 适用系统与版本：实测 nxc、nmap 7.991（脚本 `smb2-security-mode`）、rpcclient（Samba 4.25.1）、smbmap v1.10.7（Kali Rolling 2026.3，WSL2）。
- 前提：目标在授权范围内；中继测试需要可控的攻击机与目标，只在靶场做。
- 占位符：`<TARGET_IP>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt` 第 111–210 行、`raw/run3b.txt` 第 13–27 行）。

## 检查签名要求

```bash
# 一条命令给出 SMB 版本、签名状态、空会话是否被接受
nxc smb <TARGET_IP> -u <USER> -p <PASSWORD>
# 用 nmap 看 SMB2 签名是 required 还是 enabled-not-required
nmap -sT -p 445 --script "smb2-security-mode" <TARGET_IP>
```

实测（`run2.txt` 200–202 行；`run3b.txt` 22–25 行）：

- `nxc` 输出 `[*] Unix - Samba (name:LABSMB) (domain:localdomain) (signing:True) (SMBv1:None) (Null Auth:True)`。
- `nmap` 输出 `smb2-security-mode: 3.1.1: Message signing enabled but not required`。

判读：**两个工具的措辞不同**。nxc 的 `signing:True` 表示会话支持签名；nmap 的「enabled but not required」才说明服务端不强制签名，是 SMB 中继可行的条件之一。以「not required」作为中继窗口，而不是把 `signing:True` 当成「已强制签名」。`Null Auth:True` 说明空会话被接受，可做 RPC 枚举；`SMBv1:None` 说明 SMB1 已禁用，依赖 SMB1 的老工具会失败。

## 协议条件检查

```bash
# 445 是否开放（中继目标侧）
nmap -sT -p 445 <TARGET_IP>
# 空会话用户枚举是否可用
rpcclient -U 'user%pass' <TARGET_IP> -c 'enumdomusers'
# 共享权限与可写性（中继成功后的落点）
smbmap -H <TARGET_IP> -u <USER> -p <PASSWORD>
```

实测（`run2.txt` 170–187 行）：`enumdomusers` 返回 alice/bob；`smbmap` 认证后 `finance READ ONLY`。只读共享意味着即使中继成功也拿不到写落点；要评估落点需查可写共享与 LDAP 写权限。

## Responder 与 ntlmrelayx 前提（本卡仅列检查项，未在靶场执行）

- 目标端：SMB 签名 not required；或 HTTP 到 LDAP/SMB 的半中继条件；LDAP 通道绑定与签名状态（本项目机制正文 [NTLM与认证中继](../../NTLM与认证中继/README.md) 有协议细节）。
- 攻击端：可控的接口、可被目标访问的地址；Responder 监听会接管的协议。
- 本批靶场只有 loopback 单机，未执行 Responder/ntlmrelayx；证据状态为「文档核对」。只有 sig/通道绑定允许且收到 NTLMv2 时才进入中继。

## 失败输出与下一分支

- `signing:True` 且 nmap 显示 `required`：SMB 中继不可行，转 Credentials relay 的其他协议或放弃中继。
- `Null Auth:False`：空会话被拒，改用已知凭据枚举。
- `ldap_sasl_bind`/401 401 错误：凭据无效，先核对。
- 发现可写共享 + not required：可进入中继实验（需隔离实验环境与授权）。

## 对应检测观测

- 目标 445/139 上来自非域内地址的 SMB 协商与 NTLM 认证（Responder 捕获的特征请求，NTLMv1/2 哈希）。
- SMB 客户端登录事件 4625/4624 异常频次。
- `nxc` 的签名/Null Auth 探测会发送 SMB2 negotiate 请求，日志可见来源 IP。

## 来源与许可

- nxc、nmap 7.991、rpcclient、smbmap 在 Kali Rolling 2026.3 实测；Responder/ntlmrelayx 行是文档核对。
- 靶场输出在 `work/redteam/lab-20261222/raw/`（本地，被 `.gitignore` 忽略）。
