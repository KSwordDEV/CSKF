# 堡垒机与 PAM 运维路径（B-DEEP-089）

范围：拆解堡垒机/特权访问管理（PAM）运维链路中的会话代理与录制、凭据代填与轮换、命令审计、多级跳板（SSH 代理转发/端口转发）机制，以及运维路径绕过网络分段的条件（从防守配置审计角度核对）。给出一组**仅用于授权隔离实验环境**的拓扑验证案例设计与复现边界、检测观测字段与规则/基线方向。

证据状态：文档核对（依据 RFC 4253 SSH 协议、OpenSSH `sshd_config(5)`/`ssh_config(5)`/`authorized_keys(5)` 手册、sudo 审计格式、Windows 远程桌面与事件日志文档静态核对；文中隔离拓扑案例为设计方案与文档预期现象推导，**未在本机或靶场实际搭建运行**，不能视为靶场实测结果）。

## 1. 堡垒机与 PAM 运维路径机制

### 1.1 路径组成与“真实操作者归因”难题

典型受控运维链路为：

`运维终端（PAW 特权工作站 / 办公终端） ──HTTPS 443 / SSH 22(或 <SSH_PORT>) / RDP 3389(或 <RDP_PORT>)──▶ 堡垒机接入网关与 PAM 会话代理 ──协议代理（SSH / RDP / VNC / 数据库协议 / HTTP）──▶ 目标资产`

链路上存在四个相互独立的身份与网络事实，审计时必须拼齐：

1. 自然人身份（`real_user`）：运维人员在堡垒机/PAM 门户登录的实名账号（最好对接企业 IAM/MFA 多因素认证），这是追责的最小单位。
2. 堡垒机前端连接来源 IP（`client_ip`）：运维终端到堡垒机的 TCP 连接来源地址。若运维人员必须先经 VPN 再进堡垒机，`client_ip` 常为 VPN 分配的虚拟地址池地址（需关联 VPN 分配日志确认具体终端）。
3. 目标机账号（`target_account`）：堡垒机在目标系统上使用的登录身份——常见为多个运维人员共享的本地特权账号（如 Linux `root` 或具 `sudo` 权限账号、Windows `Administrator` 或内置管理员 `RID 500`、网络设备 privilege 15 账号、数据库 `sysadmin` 账号）。**目标机日志里只有这个共享账号名**，看不出具体是哪个人。
4. 目标机看到的远端来源 IP（`target_peer_ip`）：堡垒机作为应用层代理重新向目标机发起 TCP 连接（SSH 会话、RDP 会话或数据库连接），因此在目标机的认证日志中：
   - Linux `/var/log/secure` 或 `/var/log/auth.log` 里 `sshd[pid]: Accepted publickey for admin from <BASTION_IP> port <EPHEMERAL_PORT>` 的来源 IP 是**堡垒机的管理口 IP**，不是运维人员电脑 IP；
   - Windows RDP 会话 `Security` 事件 4624（Logon Type 10 或 3）中的 `Source Network Address` 同样是堡垒机 IP；
   - 数据库审计日志的客户端 IP 也是堡垒机地址。
   - 例外：若链路使用纯网络层转发（如 L3 路由直通无 SNAT）或配置了 SSH `ProxyJump` 直接让堡垒机做 `direct-tcpip` 透传而不终止 SSH 会话，则目标机 `sshd` 看到的来源 IP 可能是运维终端（或上跳代理）的地址。因此**必须先确认堡垒机工作模式（“会话终止型代理（SSH/RDP 协议解析代理）”还是“透明 TCP/网络转发型（`-W`/TCP 转发）”）**，两种模式下同一套目标机来源 IP 基线完全不同。会话终止型代理下目标机日志的 `Source IP` 几乎恒定是 `<BASTION_IP>`，此时脱离堡垒机直连的来源 IP（非 `<BASTION_IP>`）才是明确异常信号。

SSH `Agent Forwarding`（`ssh -A`）补充风险：当运维人员在堡垒机上使用 SSH agent 转发登录下一跳时，堡垒机上的其他高权限用户（或目标机上的恶意 root 进程）可以通过已转发的 `SSH_AUTH_SOCK` 套接字请求堡垒机上的 agent 对其发起的签名挑战进行签名，进而冒用该私钥登录其他可达服务器（不能导出私钥本身，但能借用签名能力）。堡垒机跳机配置基线通常禁用 `AllowAgentForwarding yes`（改用堡垒机内部密钥代填或一次性会话密钥）。

### 1.2 会话录制与文件传输审计

- SSH 录制形态：
  - 终端字节流录制：代理层记录 SSH `channel` 会话上双向的数据流（stdout/stderr 输出与 stdin 输入字符），落盘为带时间戳的事件流或纯文本脚本（typescript）格式，文件尾部或伴随元数据记录退出状态与时长。优点是体积小、可全文检索命令字符串；局限见 1.4 节命令解析边界。
  - 会话元数据：每次会话应包含 `session_id`（全局唯一，贯穿录制文件命名与元数据索引）、`real_user`、`src_ip`、`target_host`/`target_ip`、`target_port`、目标账号 `target_account`（可能是证书或公钥指纹 `key_fingerprint`）、登录协议、开始时间 `start_time`、结束时间 `end_time`、录制文件路径与 SHA-256 哈希。
- RDP / 图形会话录制：RDP 图形流常采用画面帧差/位图录像或操作事件索引（窗口切换、进程启动、剪贴板操作）方式保存，检索需借助关键帧时间轴；RDP 协议细节代理（如 RemoteFX/NLA/CredSSP）若采用仅四层 TCP 透传则**堡垒机只能做端口转发和登录用户名密码代填，无法看到加密 RDP 屏幕内容**——必须做 SSL/TLS 终止（堡垒机与客户端一段 TLS、堡垒机与目标 RDP 一段 TLS，或由 RDP 网关代理）才能审计图形会话。验收堡垒机能力时先确认其 RDP 接入是否做了 TLS 终止（这决定了“有录像”是否真实存在）。
- 文件传输通道审计：
  - SFTP（SSH File Transfer Protocol 子系统）记录文件名、路径、读写方向和字节数；传统 `scp`（exec `scp -t`/`-f` 命令）与 rz/sz（Zmodem 走普通终端字节流）不一定被只监控 SFTP 子系统的策略捕获——**只禁 SFTP 但允许交互 shell 的账号仍可用 `base64` 文本粘贴或 rzsz 搬运文件**。
  - RDP 重定向通道（Clipboard 剪贴板、Drive Redirection 磁盘映射、Printer、USB/智能卡重定向）需在堡垒机或 RDP 网关策略中显式限制；开启磁盘映射意味着远端服务器可以直接读写运维终端本地磁盘。

### 1.3 凭据代填、保管库与轮换

凭据代填（Credential Injection）目标是让运维人员“用上账号但拿不到口令明文”：

- 凭据存储于 PAM 加密保险库（Vault），主密钥由 KMS/HSM 或分片密钥（Shamir 分割知识/双人控制解封）保护（密钥侧审计联动：密钥治理检测映射目录尚待补写）；应用运维角色被授予“允许向 `<TARGET_IP>` 的 `<TARGET_ACCOUNT>` 发起会话”权限，而不是“读取密码字段”权限。
- 会话建立时，堡垒机后端从保险库取出凭据，在协议握手阶段直接提交（SSH password/publickey 认证、RDP CredSSP/NLA 凭据提交或 T.125 域登录参数）——运维终端屏幕上只出现目标系统提示符，不出现明文口令；SSH 公钥场景下私钥留在堡垒机内通过内存代理签名（类似受控 ssh-agent）不落到运维终端。
- 凭据代填的防护边界（不能过度宣称）：
  1. 防的是“口令明文被复制到运维人员笔记本、个人密码本、本地脚本或本地剪贴板，随后被终端木马窃取或人员离职带走”；
  2. 不阻止已在目标机获得 `root`/`Administrator` 权限的用户在目标机上执行提权配置导出、修改 sudoers/组策略、读取服务配置密钥或植入后门——这些仍要靠目标机最小权限、命令审计、EDR 与 PAM 双人复核（check-out 审批流）控制；
  3. 某些协议/客户端场景会把凭据短暂暴露给子进程命令行参数或环境变量（取决于堡垒机实现与目标协议），因此代填方式是否走 stdin/内存句柄而非命令行参数是选型核对点。
- 密码轮换（Password Rotation）与一致性风险：PAM 按策略（如每 30/90 天）或会话结束（check-in 触发）自动在目标机改密码并回写 Vault。关键故障模式是“目标机密码已修改成功、但 Vault 数据库更新或回写失败（或分布式 Vault 节点未同步）”——造成 Vault 中保存的仍是旧密码，下一次所有代填登录全部失败并触发目标账号连续失败锁定（**账号锁定风暴**）。因此 `credential_checkout` 失败率突增往往指向密码轮换失败而非有人在爆破，运维监控指标要单独采集 `password_rotation_success`/`password_rotation_failure`/`reconcile_mismatch` 指标。

### 1.4 命令审计机制与解析局限

- 工作层级差异：
  - PTY 字符流层：拦截用户输入字符串匹配黑名单/白名单。缺陷如下：
    - 交互式编辑：用户敲了敏感命令前缀后按退格（`\x7f`）、方向键（`\x1b[D`）、Home/End、Ctrl+U（`\x15` 清除行）重新编辑——按原始字节直接拼字符串会把已删除的字符或乱序转义算进去，或被编辑序列伪装绕过；
    - 编码与解释器嵌套：shell 脚本内部、`python -c`/`perl -e`、`base64 -d` 管道、`xargs`、计划任务 `crontab`/`at`、远程子机调用中真正执行的命令字符串不会作为本机顶层 shell 命令完整出现在 PTY 中；
    - 全屏程序：`vim` 内执行外部命令、`top`/`less` 快捷键进入 shell、数据库 CLI（`psql` 的 `\!` 执行 shell）在 PTY 流里表现为普通按键，外部命令文本混在界面控制码里。
  - Shell/审计钩子层：通过堡垒机下发 shell wrapper、`PROMPT_COMMAND`、`trap DEBUG` 或目标侧 shell 日志插件记录用户输入后的命令行——比原始字节干净，但仍能被执行者改环境变量/切换非 bash shell（如 dash/zsh）或调用解释器规避。
  - 目标主机真实执行层（最终事实依据）：Linux auditd `execve`/`execveat` 系统调用审计（内核记录每次实际创建进程的文件路径与参数向量）和 Windows Security `4688`（Process Creation，开启命令行审计后含完整 `CommandLine`）。**结论：PAM 代理侧命令拦截只作为事前第一道辅助控制，事后追溯必须以目标侧 `execve` 审计与 4688 命令行作为最终事实交叉核对**，二者不一致本身就是堡垒机命令审计盲区或绕过证据。
- 录制文件安全：会话录制包含屏幕上的敏感信息（配置文件明文、业务数据查询结果、输入的临时口令），且元数据关联高权限账号行为——录制文件落盘加密、哈希清单封存防篡改（审计存储 WORM/对象锁），回放权限仅限安全审计岗且回放行为本身也要记审计日志（谁、何时、看了哪段 session_id）。等保合规留存周期映射见 [AAA 与管理面日志检测映射](../../防守检查命令卡/AAA与管理面日志检测映射.md)。

## 2. 跳机链路、SSH 端口转发与分段绕过条件

### 2.1 多级跳板与 SSH 通道类型

SSH（RFC 4253，`https://www.rfc-editor.org/rfc/rfc4253.html`）连接协议中的通道（`channel open`）类型决定了一条 SSH 连接能干什么：

- `session` 通道：用于交互 shell（`pty-req` + `shell`）、远程命令（`exec`）、SFTP（`subsystem`）或 X11/agent 转发代理请求。堡垒机做会话录制通常挂在 `session` 通道的交互数据流上。
- `direct-tcpip` 通道：客户端请求堡垒机“从堡垒机这一侧主动 TCP 连接到某个目的 `host:port`，并把该通道与我的本地数据打通”——对应客户端 `ssh -L <LOCAL_PORT>:<DEST_IP>:<DEST_PORT>`、`-D`（SOCKS 动态转发）以及 `ProxyJump`（`-J` 底层用 `direct-tcpip` 转发下一跳 22 端口）和 `ssh -W`。**`direct-tcpip` 通道里跑的是端到端加密的内层协议吗？**：外层是客户端到堡垒机的 SSH 加密隧道；当堡垒机只是做 TCP 字节流转发（如 `ProxyJump` 透传到下一台 sshd）时，内层可以是下一跳 SSH 加密流量，也可以是未加密的 HTTP/SMB/RDP 流量——**如果允许到非 SSH 端口，堡垒机解析不了通道内部内容，会话录制与命令审计完全失效**。这就是堡垒机跳机链路审计最核心的一条原则：端口转发（TCP forwarding）与应用层会话审计（session recording）互斥，开放转发即放弃对该通道内容的审计。
- `forwarded-tcpip` 通道：远端转发（`ssh -R <BASTION_LISTEN_PORT>:<DEST_IP>:<DEST_PORT>`），由服务器端（堡垒机侧）监听一个端口，外部有人连接该端口时，服务器主动向客户端打开 `forwarded-tcpip` 通道回传。若堡垒机开了远端转发并绑定非回环地址（`GatewayPorts`），堡垒机直接变成内网穿透出口。

### 2.2 `sshd_config` 与 `authorized_keys` 配置拆解

以下配置块为防守基线拆解示例（参数语义依据 OpenSSH `sshd_config(5)`：官方手册 `https://man.openbsd.org/sshd_config` 与 `authorized_keys` 说明 `https://man.openbsd.org/sshd#AUTHORIZED_KEYS_FILE_FORMAT`，OpenSSH 官方主页 `https://www.openssh.com/manual.html`，BSD 许可证，版权归属 OpenSSH 项目）：

```openssh
# sshd_config 堡垒机受限转发账号示例（指令名与取值来自 OpenSSH 手册；占位符按现场替换）
# 全局建议基线（若该 sshd 同时服务普通运维与纯转发角色，优先用 Match 分角色隔离，勿全局过宽影响业务）
AllowTcpForwarding no                 # 默认基线：普通交互账号禁止 TCP 转发
AllowAgentForwarding no               # 禁止转发运维终端 ssh-agent（防 agent 借用签名）
X11Forwarding no                      # 不需要 X11 图形转发时关闭
PermitTunnel no                       # 禁止 TUN/TAP（-w）三层/二层隧道（开启会直接打通网络层路由绕过审计）
GatewayPorts no                       # 远端转发端口仅绑定 127.0.0.1（不允许客户端指定 0.0.0.0 对外监听）
PermitOpen none                       # 默认禁止 direct-tcpip 任何目的（OpenSSH 支持关键字 none 表示不允许转发目的）

# 纯受限端口转发角色（例如仅允许跳板到特定目标机的 SSH 端口，且不做交互 shell）：
Match User <FWD_ONLY_USER>,Group <FWD_GROUP>
    AllowTcpForwarding local          # 仅允许本地转发（服务端表现为 direct-tcpip），禁远端转发（-R）
    PermitOpen <TARGET_IP>:22         # 仅允许转发目的为特定目标 IP 的 22 端口；多个目的用空格分隔，禁止写 *:22 或 *:*
    GatewayPorts no                   # Match 上下文是否支持该项以本机 sshd 版本为准（Man 页会标注每项允许出现的上下文；不支持时 sshd -t 报错）
    PermitTTY no                      # 纯转发无终端分配（配合客户端 -N 使用；若需保持会话也不给交互 shell）
    ForceCommand /bin/false           # 拒绝一切 exec/shell 子系统请求（仅建立转发通道时不会执行 ForceCommand，配 PermitTTY no + 转发 ACL 使用）
    X11Forwarding no
    AllowAgentForwarding no
    PermitTunnel no

# 普通运维交互角色示例：允许登录但限制文件传输与转发
Match Group <INTERACTIVE_SSH_GROUP>
    AllowTcpForwarding local
    PermitOpen <TARGET_IP>:22
    AllowAgentForwarding no
    PermitTunnel no
    # 若该组仅应通过 SFTP 子系统传文件而不给 shell，使用内部 SFTP 并限制根目录（勿指向含系统文件的根目录 /）：
    # ForceCommand internal-sftp
    # ChrootDirectory <CHROOT_DIR>
```

条件：写入 `sshd_config` 前**必须用 `sshd -t` 做语法检查并用 `sshd -T -C user=<U>,addr=<IP>,host=<H>` 展开确认 Match 块后的最终生效值**；`sshd -T` 不带 `-C` 时不会匹配 `Match User`/`Match Address` 里的条件分支（会按缺省匹配上下文输出），导致误以为限制已生效。`Match` 块中的指令不能超出 sshd 版本允许该关键字出现在 Match 上下文的范围（如部分版本中 `PermitOpen` 允许在 Match 使用、`ForceCommand` 也允许，但全局认证/监听参数不可放 Match 内，以本机 `man sshd_config` 的 Keywords 节“Available keywords”说明核对）。修改生产 `sshd_config` 后 reload sshd 若配置有误有中断现有运维接入的风险，必须在带外管理可达的测试窗口做。
检测/噪声：修改 sshd 配置本身触发 Linux 配置文件审计（auditd watch）或配置管理系统变更事件；重启/reload sshd 会产生服务停止/启动日志；测试 `PermitOpen` 拒绝转发时 sshd 日志会产生 `refused local port forward` 记录。

`authorized_keys` 级别限制（公钥强制命令与转发约束）：

```text
# 目标机 authorized_keys 单行格式示例（字段以逗号分隔，选项内不能含未转义空格，选项与公钥类型之间用一个空格分隔）
restrict,permitopen="<TARGET_IP>:22",command="<SESSION_WRAPPER_PATH>" ssh-ed25519 <PUBKEY_BLOB> <COMMENT>

# 选项语义拆解：
# restrict             : 一次性关闭端口转发、agent 转发、X11 转发、pty 分配与 .ssh/rc 执行（比手工逐个写 no-* 更完整，防漏项）
# permitopen="host:port" : 若确需该公钥用于转发，单独把允许目的加回白名单（permitopen 允许配多次指定多个目的）
# command="..."        : 强制执行指定程序代替用户申请的命令；查看 $SSH_ORIGINAL_COMMAND 环境变量做参数白名单校验（不能简单拼接进 bash -c）
# 重要陷阱：只写 command="..." 而不加 restrict 或 no-port-forwarding，客户端用 `ssh -N`（不申请执行命令，只申请通道）仍可建立 direct-tcpip 转发绕过 command 限制！
```

条件：`restrict` 指令是较新版本 OpenSSH（OpenSSH 7.2 引入 `restrict` 选项，本机 OpenSSH 版本用 `ssh -V` 核对，老版本用 `no-pty,no-agent-forwarding,no-X11-forwarding,no-port-forwarding` 组合替代）；`<PUBKEY_BLOB>` 用公钥而非私钥，生产真实公钥不粘贴进共享文档。
检测/噪声：修改 `authorized_keys` 产生文件修改事件（auditd `-w ~/.ssh/authorized_keys -p wa` 监控时触发），SSH 认证成功日志中出现公钥指纹（若开启 `LogLevel VERBOSE`）可精确对应到是哪把 key 登录。

nftables 侧“管理端口只许堡垒机访问”的分段规则结构拆解（用于核对目标侧主机防火墙或网段防火墙 ACL 是否对称覆盖 IPv4 与 IPv6）：

```nft
# 目标机或管理边界 nftables 规则片段结构示意（表名/链名按现场替换；此处展示 hook input 过滤结构）
table inet <MGMT_TABLE> {
    set bastion_srcs { type ipv4_addr; flags interval; elements = { <BASTION_IP>, <BASTION_HA_IP> } }
    chain input {
        type filter hook input priority filter; policy drop;
        ct state established,related accept
        ct state invalid drop
        # 允许堡垒机 IP 组访问目标管理端口（SSH 22、WinRM 5985/5986、RDP 3389 按目标系统类型启用对应端口）
        ip saddr @bastion_srcs tcp dport { 22, 3389, 5985, 5986 } accept
        # 允许本地监控探活（若监控账号与堡垒机分开，单独限定监控来源 IP 和端口）
        ip saddr <MONITOR_IP> tcp dport { 22, 9100 } accept
        # 其余来源访问管理端口一律拒绝（或返回 reject with tcp reset 以便主动探测快速失败并留日志）
        tcp dport { 22, 3389, 5985, 5986 } counter log prefix "MGMT-BYPASS-ATTEMPT " reject with tcp reset
    }
}
```

条件：仅作规则结构与审计比对模板；生产若直接下发 `policy drop` 且未先放通 established 或管理源，会把当前管理员会话锁在机器外——**仅允许在已获变更授权的隔离实验主机执行写配置**。堡垒机本身的入站 ACL 同样需要限制只有办公/运维网段（而非服务器互访全段）能连堡垒机入口，否则内网失陷服务器可直接攻击堡垒机管理接口。
检测/噪声：`reject` 比 `drop` 多产生 TCP RST 回包，让正常排障命令立即得到“Connection refused”，而被拦截的探测方也会立即收到拒绝信号（噪声更小但暴露端口被过滤事实）；`log` 规则必须配速率限制（如 `limit rate 10/second burst 20 packets`）防端口扫描刷爆磁盘与 syslog——上例未加 limit 仅为展示字段结构，实际生产务必加限速。

### 2.3 堡垒机分段绕过条件：防守审计核查表

下面把“堡垒机形同虚设”的常见配置与架构根因写成**只读核查条件**（不提供利用脚本或跨网攻击步骤）：

| 编号 | 绕过条件（架构/配置根因） | 造成的后果 | 只读核查方式（命令/证据） |
| --- | --- | --- | --- |
| B1 | 网络 ACL 允许普通办公网段直接访问服务器网段的 SSH/RDP/WinRM/数据库端口，堡垒机只作“推荐路径”而非“唯一路径” | 用户（或被控办公终端）绕过 PAM 审计与审批直连目标，用共享密码或本地凭据登录 | 防火墙策略导出只读比对：`22/3389/5985/1433/3306` 等端口的 `src` 是否严格收敛到堡垒机 IP 集合；抽样核对 NetFlow/防火墙会话日志中目标管理端口上非 `<BASTION_IP>` 来源的新建连接 |
| B2 | 堡垒机 `sshd_config` 允许 `AllowTcpForwarding all/yes`（或未配 `PermitOpen` 限制），且用户可登录 OpenSSH 原生代理 | 用户在堡垒机上开本地/SOCKS 转发（`-L`/`-D`）直达未授权内网任意 TCP 服务（含内网其他服务器、数据库甚至内网 Web 管理台），PAM 命令审计看不到转发内容 | `sshd -T -C user=<U>,addr=<IP>,host=<H>` 展开检查 `allowtcpforwarding` 与 `permitopen` 实际生效值；检查 `ss -tnp`（堡垒机本机只读）看 sshd 进程建立的出站 TCP 连接目的端口是否超出授权目标清单 |
| B3 | `GatewayPorts yes` 或允许客户端指定绑定地址，配合 `-R` 远端转发 | 在堡垒机公网/办公网可达地址上开出监听端口，把内网机器端口反向暴露给外部 | `ss -tlnp` 检查堡垒机非预期回环外的 sshd 监听端口；核对 `sshd -T` 的 `gatewayports` 与 `allowtcpforwarding`（是否含 `remote`） |
| B4 | 堡垒机双网卡直接桥接办公网与管理网/生产网且路由可达，`ip_forward=1` 或配置了宽松 NAT/转发规则 | 攻击者控制一台办公终端后通过堡垒机路由直接跨段访问生产网，完全不经堡垒机应用层 | 堡垒机 `sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding`（只读）与 `ip route show`；检查 nftables/iptables FORWARD 链策略（应默认 FORWARD drop） |
| B5 | 接口 `authorized_keys` 设了 `command=` 强制包装脚本，但漏配 `no-port-forwarding`/`restrict`，包装脚本自身又有参数拼接/eval 缺陷 | 不执行交互命令而通过 `ssh -N` 端口转发绕过包装审计；或通过伪造 `SSH_ORIGINAL_COMMAND` 参数注入绕过包装脚本 | 审计全部 `authorized_keys` 行选项是否含 `restrict`（或完整 no-* 组合）；审计包装脚本源码中对 `$SSH_ORIGINAL_COMMAND` 的处理是否严格白名单匹配而非 `eval`/`bash -c` |
| B6 | 高权限账号密码同时保存在堡垒机 Vault 和运维人员本地密码管理器/脚本中；或目标机允许本地 Administrator/root 密码直连且未禁用共享本地管理员远程登录 | 运维人员绕过堡垒机直接在本地使用已知口令登录目标机（本地密码无法“代填代管”它自己的泄漏副本） | 核对目标侧认证日志：非堡垒机来源 IP 且目标账号名为共享特权账号（`administrator`/`root`）的登录成功事件——**这是 B6 的最直接检测信号**；推行本地管理员密码 LAPS 化（每次轮换且仅应急拆封审计）与 Kerberos 约束委派/Restricted Admin 远程登录限制明文缓存 |
| B7 | 运维终端到堡垒机用 RDP，堡垒机 RDP 策略开启本地驱动器映射/剪贴板无过滤，且无文件传输审批 | 内网数据直接经 RDP 磁盘映射或剪贴板外泄，不经 DLP 与文件审计 | 检查堡垒机 RDP 网关组策略/配置导出（重定向策略项）与堡垒机会话审计日志中的文件传输/重定向事件记录 |

## 3. 授权隔离拓扑案例与复现边界（设计稿，未实测）

### 3.1 隔离实验拓扑（仅设计）

以下拓扑只适用于**完全断离生产路由的虚拟化宿主机内部实验网**（例如 KVM/libvirt 私有隔离网络 `isolated=yes` 或 VirtualBox Host-Only/Internal Network，不桥接任何办公/生产物理网卡）：

```text
  节点 A：client-lab（Linux 测试终端，无生产凭据）
  地址：<CLIENT_LAB_IP>（示例 192.0.2.11，实验段 DOC-A 192.0.2.0/29）
        |
        | 实验网络 netA（仅 A 与 B 的左侧接口）
        |
  节点 B：bastion-lab（Linux OpenSSH + 审计包装，双网卡）
    eth0 = <BASTION_NETA_IP>（示例 192.0.2.12，netA：192.0.2.0/29）
    eth1 = <BASTION_MGMT_IP>（示例 198.51.100.12，实验网络 netB）
        |
        | 实验网络 netB（仅 B 的右侧接口与 C 互通；中间 nftables 过滤）
        |
  节点 C：target-lab（Linux 目标靶机，只挂 eth0 接 netB）
    eth0 = <TARGET_IP>（示例 198.51.100.23）
```

- 拓扑防误伤要求：节点 A、B、C 默认网关指向**隔离实验网关（禁止 NAT 出物理网到生产）**；实验环境中不要部署任何真实 SSH 私钥、真实 AD 账号或真实域信任；主机名用占位 `<CLIENT_HOST>`/`<BASTION_HOST>`/`<TARGET_HOST>`，全部口令/密钥用临时随机值并在实验结束时销毁。
- 防火墙基线：在节点 B 的 `eth1` 或 netB 网关上配 nftables，仅允许源 `<BASTION_MGMT_IP>`（`198.51.100.12`）访问 `<TARGET_IP>:22`；节点 A（`192.0.2.11`）到 `<TARGET_IP>` 任何端口的直连包均 `log` + `drop`。

### 3.2 案例验证矩阵与预期现象（推导，非实测）

| 用例 | 授权实验内执行的动作（概念步骤，参数化） | 预期结果（基于文档推导） | 需要保存的证据（留 `work/`） | 回滚与清理 |
| --- | --- | --- | --- | --- |
| T1 合规代理路径 | 从节点 A 经 SSH 登录节点 B 受限账号，再通过堡垒机会话代理登录节点 C `<TARGET_ACCOUNT>`；执行一条无害测试命令 `id` | 会话成功；节点 B 会话录制与元数据生成且记录 `real_user`；节点 C 的 `auth.log` 记录 `Accepted ... for <TARGET_ACCOUNT> from 198.51.100.12`；节点 C `auditd` 记录 `/usr/bin/id` 的 `execve`（`auid` 或 sudo 上下文按实验账号配置核对） | 三节点命令原文、退出码、UTC 时间戳；节点 C `/var/log/auth.log` 与 `ausearch` 导出片段；节点 B 录制文件 SHA-256 | 正常 `exit` 登出会话；确认录制文件落盘且哈希稳定（未继续写入后再哈希） |
| T2 绕过直连路径 | 从节点 A 直接向 `<TARGET_IP>:22` 发起 SSH TCP 连接（仅测试目标 C 与授权端口） | 被中间 nftables 规则拦截：`drop` 表现为连接超时，`reject` 表现为立即 `Connection refused`；nftables 计数器增长并产生 `MGMT-BYPASS-ATTEMPT` 日志；节点 C 不应产生 `sshd` Accepted 记录 | 客户端命令与退出码、nftables 规则 `counter` 前后差值、网关 drop 日志、节点 C 同期 sshd 日志（证明无成功登录） | 无需清理（无持久变更）；核对未误改网络接口状态 |
| T3 非授权 `PermitOpen` 转发拒绝 | 在已配置 `PermitOpen 198.51.100.23:22` 的前提下，从 A 请求向非白名单端口 `<TARGET_IP>:443` 建立 `direct-tcpip` 通道（如 `ssh -L <LOCAL_PORT>:<TARGET_IP>:443 <FWD_USER>@<BASTION_NETA_IP> -N -v`） | 通道打开请求被 OpenSSH 服务器拒绝；客户端 verbose 输出出现 `channel ...: open failed: administratively prohibited: open failed`；堡垒机 sshd 日志记录 `refused local port forward`（格式含用户与目的端口，具体模板按 OpenSSH 版本核对） | 客户端 `-v` 完整输出、堡垒机 sshd 日志对应行、退出码；确认节点 C:443 未收到该通道数据 | Ctrl-C 终止客户端 `-N` 前台转发进程；用 `ss -tnp` 确认堡垒机侧无残留测试转发连接 |
| T4 凭据轮换一致性演练（可选，需专门测试账号） | 使用 PAM 测试实例针对节点 C 的**专用测试账号** `<LAB_SVC_ACCOUNT>` 触发轮换，并人为在隔离环境制造一次回写 Vault 失败（如断开 Vault 测试容器存储写权限，恢复后立即还原） | 系统应标记该凭据为 `rotation_failed`/`out_of_sync` 并告警，而不是静默继续报告 `success`；节点 C 密码已变化导致旧凭据代填失败 | PAM 测试实例状态字段、Vault/PAM 告警事件原文、测试账号状态 | 立即恢复 Vault 测试存储权限并执行密码重置 reconcile 恢复一致；销毁 `<LAB_SVC_ACCOUNT>` 测试账号 |

### 3.3 复现边界与证据留存要求

- 授权与环境确认：如果后续要在靶场真正执行上述用例，按 `BLUE-HANDOFF.md`「接单与检测验证规则」先确认用户提供的靶场环境、可用工具版本、允许动作、时间窗与回滚方式；优先使用现成的 Linux 虚拟机或容器镜像在隔离网络中部署，**绝不对用户公司生产网络或真实第三方堡垒机/设备执行绕过探测**。
- 实测与文档分离：正式文档内只保留拓扑设计、预期现象与证据状态说明；真实运行时的终端输出、录制文件、pcap、日志导出、退出码与环境快照一律保存在 `work/<批次>/<任务>/` 下，不写入正式卡或 Git 提交。只有实际跑完并核对原始输出后，对应条目的证据状态才能从 `文档核对` 升级为 `靶场实测`（本卡当前全部结论均为 `文档核对`）。
- 数据脱敏：录制的会话和 sshd 日志中若包含临时测试密码或私钥片段，正式交接记录只引用去敏摘要与哈希，原始凭据随实验环境销毁。

## 4. 只读核对命令（针对真实运维堡垒机与目标机，需只读授权）

以下命令均为只读查询，用于核查堡垒机 SSH 配置、转发进程与目标侧登录来源。不在生产改配置或重启服务。

```bash
# 1) OpenSSH 有效配置只读核对（-T 打印合并后生效配置；-C 指定连接上下文才能命中 Match User/Group/Address）
sudo sshd -t -f /etc/ssh/sshd_config 2>&1                  # 语法检查，返回空输出且退出码 0 表示语法正确（不写文件）
sudo sshd -T -f /etc/ssh/sshd_config -C user=<BASTION_USER>,addr=<CLIENT_IP>,host=<BASTION_HOST> 2>/dev/null \
  | grep -E '^(allowtcpforwarding|allowagentforwarding|x11forwarding|permittunnel|gatewayports|permitopen|permitlisten|forcecommand|permittty|passwordauthentication|pubkeyauthentication|kbdinteractiveauthentication)\b'

# 2) 堡垒机本机转发/监听连接与转发开关（只读）
sysctl net.ipv4.ip_forward net.ipv6.conf.all.forwarding 2>/dev/null
ss -tlnp 2>/dev/null | head -60                            # 查看本机监听端口，排查 sshd 远程转发（如非预期端口 LISTEN）
ss -tnp state established 2>/dev/null | head -80           # 查看 sshd 主动向哪些内部 IP:端口发起 TCP 连接（转发通道出站）

# 3) sshd 本机日志（Ubuntu/Debian 常为 /var/log/auth.log，RHEL/CentOS 为 /var/log/secure；或 journalctl -u ssh -u sshd）
sudo grep -E 'Accepted |Failed |refused local port forward|refused remote port forward|administratively prohibited|Disconnected from user' \
  /var/log/secure /var/log/auth.log 2>/dev/null | tail -150
journalctl -u ssh -u sshd --since '<START_TIME>' --no-pager 2>/dev/null | grep -E 'Accepted |refused|forward' | tail -80

# 4) sudo 授权命令记录（sudo 日志文件或 syslog 中 sudo 标签；记录调用 sudo 时的命令行，内部子命令仍需 auditd）
sudo grep 'sudo:' /var/log/secure /var/log/auth.log /var/log/sudo.log 2>/dev/null | grep -E 'COMMAND=|incorrect password' | tail -100

# 5) 目标侧命令执行审计（auditd execve 审计，需事先部署 execve 规则才存在；空结果判读见失败判据节）
sudo auditctl -l 2>/dev/null | grep -E 'execve|syscall'
sudo ausearch -sc execve -ts '<START_TIME>' -i 2>/dev/null | tail -100
# 检查 authorized_keys 行是否含 restrict 或 no-port-forwarding（只读查看选项字段，不输出公钥主体全文）：
awk 'NF { for(i=1;i<=NF;i++){ if($i ~ /^ssh-(rsa|ed25519)|^ecdsa-/) { print $1 ":" $2 " ... opts=" substr($0, 1, index($0, $i)-2) ; break } } }' \
  <HOME_DIR>/.ssh/authorized_keys 2>/dev/null
```

PowerShell（目标 Windows 主机或日志平台本地导出文件上的只读查询）：

```powershell
# Windows 4624 登录事件：重点看 LogonType（10=RemoteInteractive RDP；3=Network 网络/SMB/WinRM 部分模式；4=Batch 计划任务）
# 下例用 XML EventData 按字段名取值，避免 Properties[] 下标随版本偏移
$start = (Get-Date).AddHours(-24)
Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4624,4648,4672; StartTime = $start } -ErrorAction SilentlyContinue |
  Where-Object { $_.Id -eq 4624 } |
  ForEach-Object {
    $d = ([xml]$_.ToXml()).Event.EventData.Data
    $get = { param($n) ($d | Where-Object Name -eq $n).'#text' }
    [pscustomobject]@{
      TimeUTC   = $_.TimeCreated.ToUniversalTime()
      User      = (& $get 'TargetUserName')
      LogonType = (& $get 'LogonType')
      SrcIP     = (& $get 'IpAddress')
      AuthPkg   = (& $get 'AuthenticationPackageName')
      Process   = (& $get 'ProcessName')
    }
  } | Where-Object { $_.LogonType -in @('2','3','10') } |
  Select-Object -First 60 | Format-Table -AutoSize

# 远程桌面连接事件：
# TerminalServices-RemoteConnectionManager/Operational Event 1149（用户远程连接请求，认证层）：含 Param1=用户、Param3=源 IP（具体字段位置以 XML 模板核对）
Get-WinEvent -LogName 'Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational' -MaxEvents 30 -ErrorAction SilentlyContinue |
  Where-Object Id -eq 1149 |
  ForEach-Object {
    $d = ([xml]$_.ToXml()).Event.UserData.EventXML
    [pscustomobject]@{ TimeUTC = $_.TimeCreated.ToUniversalTime(); EventId = $_.Id; ParamData = ($_.Properties.Value -join ' | ') }
  } | Format-Table -AutoSize

# TerminalServices-LocalSessionManager/Operational Event 21（本地/远程会话登录开始）、23（会话注销）、24（会话断开连接）：字段含 User、SessionID、Address
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-TerminalServices-LocalSessionManager/Operational'; Id = 21,23,24 } -MaxEvents 30 -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id, @{n='Fields';e={ ($_.Properties.Value -join ' | ') }} | Format-Table -AutoSize
```

## 预期输出或字段样例

以下为合成值（文档网段 `192.0.2.0/24`、`198.51.100.0/24` 与合成用户名），非真实生产日志：

1. **`sshd -T -C ...` 输出片段（受限角色应然基线）**：
   ```text
   allowtcpforwarding local
   allowagentforwarding no
   x11forwarding no
   permittunnel no
   gatewayports no
   permitopen 192.0.2.30:22
   forcecommand /usr/local/sbin/pam-session-proxy
   ```
   异常偏离：`allowtcpforwarding yes`（未限定 `local` 允许远端转发）或 `permitopen *:*`（不限制目的）或 `gatewayports yes`。
2. **OpenSSH sshd 日志（合成）**：
   - 认证：`sshd[1842]: Accepted publickey for ops_jump from 192.0.2.11 port 51422 ssh2: ED25519 SHA256:<PUBKEY_FINGERPRINT>`
   - 转发拒绝：`sshd[1842]: refused local port forward: originator 192.0.2.11 port 51422, forward to 192.0.2.99 port 443`（文本模板随 OpenSSH 版本可能为 `refused local port forward: ...`，按本机样本核对）
3. **目标机 sshd 与 sudo 日志（合成）**：
   - `sshd[20310]: Accepted password for admin from 198.51.100.12 port 44108 ssh2`（目标机来源为堡垒机 IP `198.51.100.12`）
   - `sudo: admin : TTY=pts/0 ; PWD=/home/admin ; USER=root ; COMMAND=/usr/sbin/sshd -t`（sudo 经典日志字段：`TTY`、`PWD`、`USER`、`COMMAND`）
   - auditd `execve`（`ausearch -i` 简化字段）：`type=SYSCALL msg=audit(...): arch=c000003e syscall=execve success=yes pid=20401 ppid=20390 comm="python3" exe="/usr/bin/python3" key="execve" ... proctitle=707974...`（`proctitle` 为 NUL 分隔的 hex 字符串，可用 Python `bytes.fromhex(...).replace(b'\x00', b' ')` 解码还原参数——解码脚本仅处理本地文本，勿用 shell 直接 `eval` 执行解出的字符串）。
4. **Windows RDP 事件字段（合成）**：`Event 1149`（RemoteConnectionManager）`Param1 (User)` = `ops-zhangsan`、`Param3 (Source IP)` = `198.51.100.12`（若会话经堡垒机内层 RDP 客户端转发则为堡垒机 IP；若堡垒机做 Remote Desktop Gateway 传递原始终端 IP 或直连透传，则可能是办公终端 IP——按堡垒机架构核对预期）；`LocalSessionManager` `Event 21` 字段 `User` = `<DOMAIN>\Administrator`、`SessionID` = `2`、`Address` = `198.51.100.12`；同时 `Security` `4624` `LogonType` = `10`、`TargetUserName` = `Administrator`、`IpAddress` = `198.51.100.12`。

## 失败或空结果判据

| 现象 | 原因与排查 | 判读边界与下一步 |
| --- | --- | --- |
| `sshd -T` 输出与实际会话行为不一致 | 未加 `-C` 导致 `Match User`/`Match Group`/`Match Address` 分支未应用；或 sshd 配置了多个实例文件（`sshd -f <OTHER_CONF>`，生产进程实际用非 `/etc/ssh/sshd_config` 配置文件） | 用 `ps -eo args | grep sshd` 确认运行中 sshd 进程使用的 `-f` 配置文件路径后，对该文件跑 `sshd -T -f <实际文件> -C ...` |
| 目标机看到 `Source IP` 都是堡垒机 IP，查不到真实用户 | 堡垒机是终止型协议代理，这是架构预期现象，不是日志丢字段 | 必须到堡垒机侧按 `(target_ip, target_account, start_time ± 窗口)` 关联 PAM 会话索引；只查目标机日志无法定位自然人，别把堡垒机 IP 当攻击者封禁了导致全员断网运维 |
| 目标机有 `sudo` 日志但 `ausearch` 无 `execve` | auditd 未安装/未运行，或内核未加载 execve 审计规则，或审计 backlog 满导致丢弃（`auditd` 日志或 `dmesg` 中有 `audit_backlog_limit` 超限丢弃告警） | 记录审计覆盖缺口，先用 sudo 日志与 Shell 历史（不完整且易被清理，不能单独当审计证据）补充，并推动合规部署 execve 审计规则 |
| 堡垒机会话录制存在但检索不到某条敏感命令 | PTY 击键编辑、命令在脚本/解释器内部执行、或堡垒机只录制 stdout 未录制部分交互输入流、或会话走了纯 TCP 端口转发通道 | 到目标机查 `execve` 审计（每次真实执行都有进程调用，除非无 root 权限装载审计规则被绕）与 EDR 命令行日志；核对会话录制元数据中是否标记为 tunnel-only 会话 |
| Windows 查不到 `4688` 或只有进程名无 `CommandLine` | 组策略未开启“审核进程创建”或“在进程创建事件中包括命令行”（`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit` 下 `ProcessCreationIncludeCmdLine_Enabled` DWORD = 1 才含命令行） | 只读查该注册表键确认命令行审计是否开启；空 `CommandLine` 是策略未开而非攻击者抹掉了字符串 |

## 对应事件与日志字段、规则方向与跨源关联

日志路径与占位符：`<BASTION_AUDIT_LOG>`（PAM 平台审计导出/DB 报表路径）、`<SYSLOG_PATH>`（集中 Syslog 索引）、`<SESSION_REC_DIR>`（堡垒机录制文件存储目录，权限受限）；事件字段下表统一命名建议（字段名与原始字段映射按各 SIEM 解析器核对）。

### 4.1 事件与日志字段映射

| 数据源 | 事件标识（`<EVENT_ID>` 或日志类型） | 关键字段（原始名 → 统一解析字段） | 说明与陷阱 |
| --- | --- | --- | --- |
| 堡垒机 / PAM 会话审计 | PAM 自定义事件类型：`session_start`、`session_end`、`auth_success`/`auth_failed`、`credential_checkout`/`checkin`、`command_filter_hit`、`file_transfer`、`approval_granted` | 原始常见：`user`/`real_username` → `real_user`；`account`/`target_account` → `target_account`；`asset_ip`/`dst_ip` → `target_ip`；`src_ip`/`client_ip` → `client_ip`；`session_id` → `session_id`；`policy_name`/`approval_id` → `approval_id`；`action`/`result` → `result` | `session_id` 是跨源关联主键；堡垒机前端账号名（`real_user`）与目标机账号名（`target_account`）必须分开存两个字段，不能混用同一个 `user` 字段覆盖 |
| Linux `sshd`（Syslog `<SYSLOG_PATH>` / `journalctl`） | 无数字事件 ID，按 Syslog tag `sshd` + 消息模式映射 | `pid`、`Accepted`（认证方式 `password`/`publickey`）、`user`（for 后字符串）、`src_ip`（from 后 IP）、`src_port`（port 后数字）、`pubkey_fingerprint`（若 `LogLevel VERBOSE`）、`forward_type`/`dest_host`/`dest_port`（`refused local port forward` 文本中） | `root` 或共享管理员登录若来自非堡垒机 IP 为异常；`disconnect` 原因码（SSH_DISCONNECT_BY_APPLICATION 等）辅助判断异常断开 |
| Linux `auditd`（`execve`） | `type=SYSCALL`（`syscall=execve`/`execveat`），`<EVENT_ID>` 可映射为规则自定义 key（如 `pam-target-exec`） | `comm`、`exe`、`pid`/`ppid`、`auid`（原始登录用户 ID，账号切换后仍保留最初登录身份——`auid` 是 Linux 追踪“谁最初登录进来”的关键字段，比 `uid`（当前有效用户如 root）更适合追责！）、`uid`、`ses`（audit 会话号）、`proctitle`（hex 编码命令行） | `auid` 在 `sudo -i`/`su` 后依然保留初始登录人，这是关联“谁敲的 sudo”的天然证据；前提进程未调用 `audit_setloginuid` 改它（普通非特权用户改不了 loginuid） |
| Linux `sudo` | Syslog tag `sudo` | `user`（执行 sudo 的用户）、`target_user`（`USER=` 字段）、`tty`、`cwd`（`PWD=`）、`cmd`（`COMMAND=`） | `sudo: command not allowed` 表示 sudoers 策略拒绝；`incorrect password attempts` 表示密码错误 |
| Windows Security | `<EVENT_ID>` = `4624`（登录成功）、`4625`（登录失败）、`4634`/`4647`（注销）、`4648`（显式凭据登录）、`4672`（新登录分配特殊权限）、`4688`（进程创建） | XML `EventData`：`TargetUserName`、`TargetDomainName`、`LogonType`（`2` 交互、`3` 网络、`10` RemoteInteractive RDP、`5` Service 服务登录）、`IpAddress`（来源 IP，`127.0.0.1`/`-` 需排除本地进程）、`AuthenticationPackageName`（`Negotiate`/`Kerberos`/`NTLM`）、`SubjectLogonId`（登录会话 ID，把同一会话内的 4672/4688 与 4624 串起来的关键关联键！）、`NewProcessName`、`CommandLine` | 本地管理员账号密码登录在 `LogonType=10` 下 `AuthenticationPackageName` 常为 `NTLM`（Kerberos 不适用纯本地账号名）；若发现域环境生产服务器频繁用本地管理员账号走 NTLM 登录，同时无 Kerberos 票据保护，应作为 PAM 代管绕过线索核对 |
| Windows RDP 通道日志 | `TerminalServices-RemoteConnectionManager/Operational` `<EVENT_ID>` = `1149`；`TerminalServices-LocalSessionManager/Operational` `<EVENT_ID>` = `21`（会话开始）、`23`（会话注销）、`24`（会话断开）、`25`（会话重连） | `User`/`Domain`、`SessionID`、`Address`（源 IP 字段）；`Security` 4624 的 `LogonId`（会话登录 ID）可与 RDP 事件交叉 | RDP 断开后会话不一定注销（断开 `Event 24` 后进程仍在后台跑！）——审计运维操作时长时不能只看 4624→4634，要核对 21/23/24/25 会话生命周期 |

### 4.2 告警规则与基线方向

基线建议（阈值均为起点参数，按企业规模调优）：

- 管理面来源白名单基线：所有服务器/网络设备管理端口（SSH/RDP/WinRM/设备 vty）的非堡垒机来源成功登录应**接近零**（除明确白名单的备份代理服务器 `<BACKUP_IP>`、漏洞扫描器 `<SCANNER_IP>`、监控探活账号 IP `<MONITOR_IP>`，且它们使用专用服务账号而非通用 `admin`/`Administrator`）。非堡垒机来源登录共享管理员账号属于高置信异常（直接对应上表 B1/B6 绕过条件）。
- PAM 使用行为基线：按账号角色统计每 10 分钟新建会话的目标主机数 `dc(target_ip)`、目标账号切换次数、文件上传字节量与命令过滤命中次数；同一自然人账号在非排班时间从非运维终端网段发起对多台高价值服务器的会话（凭据代填不要求知道密码，拿到 PAM 会话权限即可横向批量开屏——**“免密代填”降低了横向扩散的操作门槛，所以 PAM 会话本身的 MFA/审批与异常并发检测至关重要**）。

规则 1（Sigma）：非堡垒机来源登录共享管理员账号（针对 Windows 4624 与 Linux sshd 分写两个规则更清晰；下面为 Windows 4624 规则，字段 `LogonType`/`IpAddress` 为 Sigma Windows 标准字段，按后端映射确认）：

```yaml
title: Interactive Remote Admin Logon Outside Bastion Hosts
id: 2b7d41f0-8c3e-4d5a-a961-4c6b8d0f2e13
status: experimental
description: Detects Windows network or RemoteInteractive logons by shared privileged accounts whose source IP is outside approved bastion/jump hosts (direct access bypassing PAM).
logsource:
    product: windows
    service: security
detection:
    sel_logon:
        EventID: 4624
        LogonType:
            - 10     # RemoteInteractive (RDP)
            - 3      # Network（含远程 SMB/WinRM 部分模式，按业务裁剪）
    filter_machine_account:
        TargetUserName|endswith: '$'
    filter_approved_source:
        IpAddress:
            - '<BASTION_IP>'
            - '<BASTION_HA_IP>'
            - '127.0.0.1'
            - '-'
    filter_local_admin_disabled_scope:
        TargetUserName:
            - 'Administrator'
            - 'admin'
            - '<SHARED_ADMIN_2>'   # 合成占位：替换为批准的共享管理员账号名
    condition: sel_logon and filter_local_admin_disabled_scope and not filter_machine_account and not filter_approved_source
falsepositives:
    - 堡垒机高可用故障切换使用了未列入白名单的第三台应急堡垒机（把所有备用堡垒机 IP 纳入 filter）
    - 运维人员获紧急授权绕过堡垒机直连修复 PAM 故障（break-glass 应急流程必须单独审批，且事后必须回顾该审计记录——break-glass 告警本身就是要留痕复核的，不应静默丢弃）
level: high
tags:
    - attack.lateral_movement
```

注：若现场存在 `IpAddress == '-'` 的本地 `LogonType=3` 系统内部登录（非网络对端连接），把 `'-'` 加进 `filter_approved_source` 白名单；跨语言环境的 `TargetUserName` 对内置管理员也可能是本地化名称或 SID 映射名（`S-1-5-21-...-500` 尾号 500 的内置管理员账号），生产建议在 SIEM 中先统一做账号 SID 富化再匹配管理员身份。

规则 2（Sigma）：堡垒机 OpenSSH 拒绝端口转发（检测转发权限测试或滥用尝试）：

```yaml
title: SSH Port Forwarding Refused on Bastion
id: 7e4a91c3-1d5b-4e8f-a032-b5c9d7e3f641
status: experimental
description: Detects sshd refusing local or remote port forwarding requests from a bastion account.
logsource:
    category: application    # 部署时映射为 linux sshd 的 syslog 源
detection:
    selection:
        message|contains:
            - 'refused local port forward'
            - 'refused remote port forward'
    condition: selection
falsepositives:
    - 运维人员本地 SSH 客户端配置了固定多跳转发脚本，其中某个目标地址未同步更新进堡垒机 PermitOpen 列表（常出现持续每分钟重试重连）
level: medium
tags:
    - attack.lateral_movement
```

KQL：跨源关联 PAM 会话与目标 Windows 4624 管理员登录（解决“目标机只见堡垒机 IP”的自然人归因问题；假设目标登录在 `WindowsEvent`、PAM 会话导出表在 `PAM_Sessions`，字段名按现场表结构替换）：

```kusto
let TargetLogons =
    WindowsEvent
    | where TimeGenerated between (todatetime('<START_TIME>') .. todatetime('<END_TIME>'))
    | where EventID == 4624
    | extend ev = ([xml]EventData)   // 若后端已把 EventData 拆成动态字典则直接用 EventData 取值
    | extend tgt_user = tostring(column_ifexists('TargetUserName', '')), src_ip = tostring(column_ifexists('IpAddress', ''));
// 说明：不同 Log Analytics 字段抽取器对 EventData 的展开程度不同，若 column_ifexists 取不到，请改用正则 extract 从 Message 中提取
let BastionIPs = dynamic(["192.0.2.12", "198.51.100.12"]);  // 文档网段合成示例：替换为堡垒机真实 IP
let PAM = materialize(
    PAM_Sessions
    | where session_end >= todatetime('<START_TIME>') and session_start <= todatetime('<END_TIME>')
    | project pam_id = session_id, real_user, pam_target_ip = target_ip, target_account, session_start, session_end
);
TargetLogons
| extend tgt_host_ip = tostring(column_ifexists('Computer', ''))  // 若表中有目标主机 IP 字段则优先用主机 IP，Computer 只是主机名时可关联资产表
| where src_ip in (BastionIPs)
| join kind=leftouter (
    PAM
) on $left.tgt_host_ip == $right.pam_target_ip
| where isnull(session_start)   // 目标机发生了管理员登录，却找不到任何同时段 PAM 会话 —— 疑似未走堡垒机审计（直连或绕过堡垒机）
    or (TimeGenerated !between (session_start .. session_end))
| project TimeGenerated, tgt_host_ip, tgt_user, src_ip, matched_pam_session = session_id
```

KQL 调优说明：
1. 上式关联条件只用主机维度和存在性过滤做演示——真实运维多会话重叠时必须加时间差条件（如 `abs(datetime_diff('minute', TimeGenerated, session_start)) <= 10` 且找时间最近的 PAM 会话），否则一个并发会话会“掩护”另一个未审计会话；生产建议用窗口函数 `row_rank` 按时间差排序取每个目标登录最近的一条 PAM 会话。
2. 大表 join 之前先 `materialize` 缩小 PAM 子表并把左右表限制到同一时间窗，`leftouter` 语义匹配不到时右侧字段为 null/空（`isnull(session_start)` 过滤的是无匹配行；对非空时间边界重叠请结合上下时间差条件细化）。

SPL（统计 PAM 异常批量会话扩展，方向参考）：

```splunk
index=<PAM_INDEX> sourcetype=<PAM_SOURCETYPE> event_type IN ("session_start", "auth_success")
| bucket _time span=10m
| stats dc(target_ip) AS target_hosts dc(target_account) AS target_accounts values(target_ip) AS ip_list by user, src_ip, _time
| where target_hosts >= 15 OR target_accounts >= 5   // 排除已登记的自动化巡检/配置备份专用服务账号（用 | search NOT user IN (...) 排除）
| sort - target_hosts
```

关联阅读：
- OpenSSH 协议与认证隔离机制：[OpenSSH 认证通道与权限隔离边界（机制与源码拆解）](../../远程访问/OpenSSH认证通道与权限隔离边界/机制与源码拆解.md) 及其 [检测映射](../../远程访问/OpenSSH认证通道与权限隔离边界/检测映射.md)。
- SSH 入站与端口转发检测映射在库内的其他入口：[管理端口开放探测](../命令卡/管理端口开放探测.md)。
- AAA 命令审计与配置变更追责：[AAA 与管理面日志检测映射](../../防守检查命令卡/AAA与管理面日志检测映射.md)。
- 网络设备现场取证采集顺序（登录会话、运行配置、日志缓冲）：[网络设备取证与配置审计](../../../数字取证/操作检查卡/网络设备取证与配置审计.md)。

## 来源与许可

- 来源：IETF RFC 4253（The Secure Shell (SSH) Transport Layer Protocol）与 SSH Connection Protocol 扩展说明，https://www.rfc-editor.org/rfc/rfc4253.html 与 SSH 连接协议 RFC 4254（`https://www.rfc-editor.org/rfc/rfc4254.html`：`session`、`direct-tcpip`、`forwarded-tcpip` 通道定义与“administratively prohibited”通道打开失败错误码 `SSH_OPEN_ADMINISTRATIVELY_PROHIBITED` = 1——RFC 4254 §5.2/§7.1 定义 open failure reason code 1 对应 administratively prohibited，对应 OpenSSH 客户端英文文本），许可 IETF 文档版权条款，取得时间 2026-12-24。
- 来源：OpenSSH 官方手册 `sshd_config(5)`（`https://man.openbsd.org/sshd_config`）、`ssh_config(5)`（`https://man.openbsd.org/ssh_config`：`ProxyJump`、`LocalForward`、`DynamicForward`、`RemoteForward`、`PermitLocalCommand` 等）、OpenSSH 项目说明与许可证（`https://www.openssh.com/` ，BSD 系列许可证，具体文件版权声明以本机 `/usr/share/common-licenses` 或源码 LICENSE 为准）；本文配置注释与参数语义按手册事实引用，版本特性如 `restrict` 选项以本机 `ssh -V` 与 man 页核对。取得时间：2026-12-24。
- 来源：sudo 项目手册 `sudoers(5)` 与 `sudo(8)`（https://www.sudo.ws/docs/man/ ，sudo 采用 BSD 风格开源许可，版权归 Todd C. Miller 与贡献者）；Linux audit 用户空间工具手册 `ausearch(8)`、`auditctl(8)`（https://linux.die.net/man/8/ausearch 或发行版 man pages，GPLv2 工具手册按各发行版声明）。取得时间：2026-12-24。
- 来源：Microsoft Learn 文档：Windows Security Auditing Event 4624/4648/4672/4688 说明、Remote Desktop Services 事件日志（`TerminalServices-LocalSessionManager` 与 `RemoteConnectionManager`）说明（https://learn.microsoft.com/ ），版权归 Microsoft Corporation，文档文本许可按各页面声明（通常 CC BY 4.0）；NIST SP 800-53 Rev.5（AC-5 Separation of Duties、AC-6 Least Privilege、AU-9 Protection of Audit Information 方向，`https://csrc.nist.gov/publications/detail/sp/800-53/rev-5/final` ，NIST 美国政府作品按美国版权法 17 U.S.C. 105 公共领域原则及 NIST 版权说明使用）与 GB/T 22239-2019（三级运维安全审计与集中管控方向，标准原文按官方出版文本核对条款编号）。取得时间：2026-12-24。
- 本页自写机制分析、配置注释、规则模板与拓扑设计为项目原创补写，许可 MIT。示例 IP 仅用 RFC 5737 文档网段（`192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`）或占位符，不含真实账号、口令、公钥或主机信息。

## 证据状态

证据状态：文档核对
