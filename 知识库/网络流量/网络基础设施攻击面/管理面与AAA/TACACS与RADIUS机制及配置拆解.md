# TACACS+ 与 RADIUS 机制及配置拆解（R-DEEP-105）

范围：按 RFC 8907 核对 TACACS+ 的 12 字节包头、报文类型、混淆机制与认证/授权/计费流程；按 RFC 2865/3579/5080 核对 RADIUS 报文、属性、RADIUS/EAP 与 `Message-Authenticator`；对照 FreeRADIUS 3.2.9 与 facebook/tac_plus F4.0.4.28 的配置文件和解析源码，整理设备管理面 AAA 的配置核对项与检测观测。示例地址只使用回环、私网或文档网段，凭据一律用占位符；不向任何真实 AAA 服务器发送请求。

## 机制与材料拆解

### 1. 协议定位与端口

- TACACS+ 面向设备管理（Device Administration）：RFC 8907 第 1 节原文：“It is widely deployed today but is mainly confined for a specific subset of AAA called Device Administration, which includes authenticating access to network devices, providing central authorization of operations, and auditing of those operations.” 传输使用 TCP，默认端口 49/tcp。
- RADIUS 第 2865 号标准在 UDP/1812 上封装认证报文；RFC 2865 第 3 节写明早期部署使用 UDP/1645，官方分配端口为 1812，并规定“A RADIUS packet is encapsulated in the UDP Data field ... where the UDP Destination Port field indicates 1812 (decimal).”
- 两者共同承担认证（Authentication）、授权（Authorization）与计费/审计（Accounting），但报文格式、共享密钥用途与完整性保护机制完全不同，不能混用检测规则字段。

### 2. TACACS+ 报文、混淆与安全边界

- 包头（RFC 8907 第 4.1 节）：12 字节，依次为 `major_version | minor_version`、`type`、`seq_no`、`flags`、`session_id`、`length`。主版本固定 `TAC_PLUS_MAJOR_VER := 0xc`；`type` 取 `0x01`（认证）、`0x02`（授权）、`0x03`（计费）；客户端只发奇数序号，服务器只发偶数序号，序号回绕会终止会话。
- 标志位：`TAC_PLUS_UNENCRYPTED_FLAG := 0x01` 表示报文体未混淆，RFC 8907 原文要求“This option MUST NOT be used in production”；`TAC_PLUS_SINGLE_CONNECT_FLAG := 0x04` 用于协商单连接复用多会话。
- 报文体混淆（第 4.5 节）：使用共享密钥与会话参数生成伪随机填充，报文体逐字节异或；`MD5_1 = MD5{session_id, key, version, seq_no}`，后续哈希把前一个 MD5 结果追加到输入流末尾。RFC 明确称其为“obfuscation”，不是现代加密。
- 安全限制（第 10 节）：第 10.1 节原文指出“The TACACS+ protocol does not include a security mechanism that would meet modern-day requirements. These security mechanisms would be best referred to as "obfuscation" and not "encryption", since they provide no meaningful integrity, privacy, or replay protection.” 中间人可读取或修改报文；第 10.2/10.3 节因此建议认证与授权会话走安全传输，并注明重定向（`TAC_PLUS_AUTHEN_STATUS_FOLLOW`）已弃用、不得在现网使用。
- 认证报文（第 5.1 节 START 体）：固定字段 `action`、`priv_lvl`、`authen_type`、`authen_service` 与 `user_len`、`port_len`、`rem_addr_len`、`data_len`，后接 user/port/rem_addr/data 变长字段；认证类型可覆盖固定口令、一次性口令或挑战应答，具体算法取决于 `authen_type` 与客户端/服务器实现。
- 授权报文（第 6 节）：一次 REQUEST/REPLY；第 8.2 节列出 `service`、`protocol`、`cmd` 等参数，其中“`service` ... MUST always be included”，且“The `cmd` argument MUST be specified if service equals "shell".” 命令授权因此常成为设备运维审计的关键字段。
- 计费报文（第 7 节）：分 Start、Stop、Update 三类记录，记录服务起止时间与资源使用；可由 tac_plus 写入文件或 syslog。

### 3. RADIUS 报文、属性与扩展

- 报文格式（RFC 2865 第 3 节）：`Code | Identifier | Length | Authenticator(16 字节) | Attributes ...`；最小长度 20 字节、最大 4096 字节；Code 包含 1 Access-Request、2 Access-Accept、3 Access-Reject、4/5 Accounting、11 Access-Challenge 等。
- Access-Request（第 4.1 节）要求包含 `User-Name`（SHOULD）、`NAS-IP-Address` 或 `NAS-Identifier`（MUST），并必须包含 `User-Password`、`CHAP-Password` 或 `State` 三者之一，且不得同时出现 `User-Password` 与 `CHAP-Password`。
- `User-Password`（第 5.2 节）：传输前按 16 字节分组，用 `MD5(shared secret + Request Authenticator)` 生成掩码并与口令分组异或；这只是隐藏方式，共享密钥与请求认证字共同决定安全性，不能替代 TLS 或 `Message-Authenticator`。
- 属性（第 5 节）：每个属性为 Type-Length-Value 结构；同名属性可重复，代理必须保持同名属性的相对顺序，服务器或客户端不得依赖不同类型属性之间的顺序。常见属性包括 `User-Name`(1)、`User-Password`(2)、`NAS-IP-Address`(4)、`NAS-Port`(5)、`Service-Type`(6)、`Framed-IP-Address`(8)、`Reply-Message`(18)、`State`(24)、`Vendor-Specific`(26) 等。
- RADIUS/EAP（RFC 3579 第 3.1/3.2 节）：`EAP-Message` 属性封装 EAP 报文，使 NAS 不必理解具体 EAP 方法；RFC 3579 第 3.2 节规定“`Message-Authenticator` ... MUST be used in any Access-Request, Access-Accept, Access-Reject or Access-Challenge that includes an EAP-Message attribute.” 服务器收到不匹配的值必须静默丢弃。
- RFC 5080 补充：第 2.1.1 节讨论 `State` 属性必须由客户端在新 Access-Request 中原样回传，否则会破坏 EAP 挑战会话；进行授权检查的 Access-Request 应带 `Message-Authenticator`，无 `State` 的授权检查不得返回用户机密信息。
- BlastRADIUS 相关：FreeRADIUS 3.2 `raddb/clients.conf` 注释写明“The number one way to protect yourself from the BlastRADIUS attack is to update all RADIUS servers, and then set this flag to "yes".”，并在 `raddb/radiusd.conf.in` 的 `security` 段给出 `require_message_authenticator = yes`。

### 4. FreeRADIUS 3.2.9 配置拆解

- 上游固定 tag：`release_3_2_9`，提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`；GPLv2 独立归档，不并入本库 MIT 文字。以下片段为按行说明的节选，不是完整配置：
- `raddb/clients.conf`（49–135 行）定义 `client localhost { ipaddr = 127.0.0.1; secret = testing123 }`；注释要求“You MUST change this secret from the default”，并建议共享密钥至少 16 字符、优先 32 字符，使用 `radsecret` 或随机源生成。生产配置应改为私网/文档网段内的 `<NAS_IP>` 与 `<RADIUS_SHARED_SECRET>`，禁用示例值。
- `raddb/clients.conf`（138–160 行）说明客户端可覆盖全局 `security.require_message_authenticator`；默认 `radiusd.conf.in` 第 789 行设置为 `yes`，仅对未升级的旧 NAS 才考虑临时覆盖。
- `raddb/radiusd.conf.in` 全局设置 `cleanup_delay = 5`（255 行），`security {}` 段（550 行起）控制 `max_attributes = 200`、`reject_delay = 1` 与 `require_message_authenticator = yes`（789 行）；`reject_delay` 用于降低暴力猜口令与响应枚举效率。
- `raddb/sites-available/default` 是默认虚拟服务器：`authorize {}`（303 行起）按策略匹配用户并决定 `Auth-Type`，`authenticate {}`（584 行起）包含 `Auth-Type PAP`、`CHAP`、`MS-CHAP` 等分支，`accounting {}`（722 行起）处理计费；检查顺序或模块被注释会改变实际认证路径。
- `raddb/mods-config/files/authorize` 说明本地用户文件的首字段为用户名，后接认证条件与回复属性；特殊用户 `DEFAULT` 匹配所有未命中用户，多个 `DEFAULT` 按文件顺序处理，除非设置 `Fall-Through = Yes`。该文件不处理计费请求。

```conf
# FreeRADIUS 3.2 配置结构示意（基于 clients.conf 与 radiusd.conf.in 的字段，非完整配置）
client <NAS_IP> {
    ipaddr = <NAS_IP>
    secret = <RADIUS_SHARED_SECRET>          # 至少 16 字符，优先 32 字符随机值
    require_message_authenticator = yes      # 覆盖全局值；与全局 yes 保持一致
}
security {
    max_attributes = 200
    reject_delay = 1
    cleanup_delay = 5
    require_message_authenticator = yes      # radiusd.conf.in 第 789 行
}
```

条件：仅用于授权实验室或自备 FreeRADIUS 实例的静态核对；`<NAS_IP>` 只用回环、私网或文档网段，不写真实共享密钥。
检测/噪声：配置变更本身不产生协议日志；上线前用 `radiusd -X` 调试输出与 `clients.conf` 文件权限评估暴露面，不要在生产前台长时间运行调试模式。

### 5. tac_plus F4.0.4.28 配置拆解

- 上游固定提交：`cb2cf71397c79ee5f9c6838f1bf3786b968afcec`（MIT），源码目录 `tacacs-F4.0.4.28`。
- `config.c` 顶部语法注释定义顶层声明：`default authentication = file FILE`、`accounting file = FILE`、`accounting syslog`、`key = KEY`；`host_decl` 包含 `host = HOST { key = KEY ... }`；`user_decl` 包含 `user = USER { ... }` 与 `service = 服务名 { ... }`；`cmd_auth` 支持按命令设置 `permit`/`deny`。
- `tac_plus.conf.5.in` 的 `host` 说明：`key` 指定守护进程与客户端之间的混淆密钥，“This key must match the key configured on the clients.”；`acl` 说明 permit/deny 正则按客户端源 IP 匹配，第一条匹配生效，无匹配时隐式拒绝（需编译启用 ACL 支持）。
- `tac_plus.conf.5.in` 的 `default authentication = file FILE` 指定默认认证文件；`accounting file` 或 `accounting syslog` 指定计费记录去向。文件锁定与本地文件系统建议见手册 `accounting` 段。
- 认证与授权建议：对 `user` 同时配置 `login` 与 `service = shell` 命令白名单；高权限账号与只读账号分离，`enable` 口令不要与登录口令复用；所有共享密钥使用占位符 `<TACACS_SHARED_SECRET>`。

```conf
# tac_plus.conf 结构示意（字段来自 config.c 语法注释与 tac_plus.conf.5.in，非完整配置）
accounting file = <ACCT_LOG_PATH>
default authentication = file <TACACS_USER_FILE>

acl = <ACL_NAME> {
    permit = ^<NAS_SUBNET_REGEX>$
}

host = <NAS_IP> {
    key = <TACACS_SHARED_SECRET>
}

user = <ADMIN_USER> {
    login = file <TACACS_USER_FILE>
    service = shell {
        set priv-lvl = 15
    }
}
```

条件：仅在授权实验室或自备设备上静态核对；`<ACL_NAME>`、`<NAS_SUBNET_REGEX>`、`<TACACS_SHARED_SECRET>` 均需替换，不在文档中保存真实值。
检测/噪声：`tac_plus` 的计费文件与 syslog 会出现 Start/Stop/Update 记录；配置重载或测试账号登录会产生正常认证日志，应与批量失败或异常命令授权区分。

### 6. 鉴权失败与配置核对表

| 核对项 | TACACS+ | RADIUS | 依据 |
| --- | --- | --- | --- |
| 传输保护 | 混淆不提供完整性/抗重放，需管理网隔离或安全传输 | UDP/1812 明文承载，需 TLS/DTLS 或受控网络，EAP 必带 `Message-Authenticator` | RFC 8907 §10.1；RFC 2865 §3；RFC 3579 §3.2 |
| 共享密钥 | `host` 的 `key` 与客户端一致，按设备独立 | `clients.conf` 的 `secret` 随机长值，禁止 `testing123` | `tac_plus.conf.5.in`；FreeRADIUS `clients.conf` |
| 认证/授权细化 | `service`、`cmd` 命令级授权，`priv_lvl` 分级 | 属性驱动，`Service-Type`/`Framed-*`/`Filter-Id` 等 | RFC 8907 §8.2；RFC 2865 §5 |
| 重放与会话 | `seq_no` 奇偶递增、`session_id` 关联；无时间戳 | `Identifier`、`State` 绑定挑战会话；防重复请求 | RFC 8907 §4.1；RFC 2865 §3；RFC 5080 §2.1.1 |
| 日志可信度 | 混淆可被中间人改写，需保护计费日志 | `Message-Authenticator` 校验失败报文被丢弃，不应记为成功 | RFC 8907 §10.1；RFC 3579 §3.2 |
| 账号与口令 | 用户文件权限、`default authentication` | `files/authorize` 顺序、`DEFAULT` 兜底、`reject_delay` | `config.c`；FreeRADIUS `radiusd.conf.in` |

## 检测观测与核对清单

- TACACS+ 信号：TCP/49 会话的源地址不在 NAS 清单、认证失败/授权拒绝记录、计费 Start 无对应 Stop、单连接复用异常、抓包中 `flags` 的 `TAC_PLUS_UNENCRYPTED_FLAG` 置位、同一 `session_id` 序号跳变或重复。
- TACACS+ 日志字段：设备侧 `tacacs`/`AAA` 审计中的用户名、`priv_lvl`、`service`/`cmd`、客户端源 IP、结果（PASS/FAIL）、时间；服务器侧计费文件/syslog 的 Start/Stop/Update 与命令记录。
- RADIUS 信号：UDP/1812 的 Access-Reject 比例突增、未知客户端源、`Message-Authenticator` 校验失败（服务器静默丢弃，需结合 NAS 超时与重传判断）、`State` 不匹配导致的重复挑战、`User-Password`/`CHAP-Password` 同时出现、属性数量接近 `max_attributes`。
- RADIUS 日志字段：FreeRADIUS 运行日志中的 `Access-Reject`、`Invalid Message-Authenticator`、`Unknown client`、用户名与 NAS 标识、`NAS-IP-Address`、`NAS-Port`、`Calling-Station-Id`、EAP 方法；日志中不得记录明文口令或共享密钥。
- 误报边界：运维人员输错口令、批量初始化时集中失败、NAT 后多个 NAS 共享源地址、健康检查账号频繁 Access-Request、计划内密钥轮换、旧设备尚未升级导致 `Message-Authenticator` 缺失，均可能造成短时告警；以设备资产清单和变更窗口排除。
- 关联阅读：[802.1X/EAP/EAPOL 与 RADIUS](../../../网络流量/无线与射频安全/机制长文/8021X_EAP_EAPOL与RADIUS.md) 覆盖无线接入侧的 EAPOL/EAP 时序；[边界设备与虚拟化管理面](../../../网络流量/防守检查命令卡/边界设备与虚拟化管理面.md) 覆盖管理面暴露检查；协议日志映射见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- ATT&CK ID：写卡时核对（本页未逐条映射 technique ID）。

### 7. 规则与配置基线方向补充（B-DEEP-079）

- 配置基线方向：① TACACS+ 客户端禁用明文 `UNENCRYPTED` 标志并在生产用安全传输或严格管理网 ACL 保护；`tac_plus` 中每个 NAS 独立 `host`/`key`、拒绝兜底 `DEFAULT` 高权限命令、ACL 无匹配隐式拒绝且编译启用 ACL；② RADIUS FreeRADIUS 3.2 全局与 NAS 级 `require_message_authenticator = yes`、禁用默认 `testing123` 密钥、密钥长度 ≥16（建议 32）字符、`reject_delay = 1`、`max_attributes = 200` 防属性泛洪；③ 账户侧管理员只读与可写角色分离，计费日志目录仅 AAA 守护进程可写。上述参数已在前文归档配置快照中逐行核对。
- 规则方向（离线 SIEM/Sigma 思路，未在 SIEM 编译运行）：以 `service`/`port`（TACACS+ TCP/49，RADIUS UDP/1812）和归一化后的 `event_type`（`tacacs_auth_fail`、`tacacs_cmd_deny`、`radius_access_reject`、`radius_ma_fail`）做分组阈值：单 `<USER>` 在 5 分钟内 `tacacs_auth_fail` 或 RADIUS Reject 超过基线 P99（演示起始值 ≥10 次），或单 `<NAS_IP>` 的 `radius_ma_fail`/`Unknown client` 由 0 突变为非零。命令授权侧对高危变更命令（如配置覆盖、用户新建、权限提升命令，具体正则按设备 OS 命令树写卡时核对）在非维护窗口出现 `permit`/`PASS` 计费记录时单独告警。
- 字段注意：FreeRADIUS 校验失败的 `Message-Authenticator` 报文被**静默丢弃**（RFC 3579），服务器日志里未必有对应失败行，必须同时看 NAS 侧 RADIUS 重传/超时计数与 `Message-Authenticator` 异常字段；TACACS+ 混淆可被中间人改写，设备本地审计日志与 AAA 服务器日志要双向比对而非只信一端。管理面日志的系统化基线另见 BLUE-HANDOFF 条目 B-DEEP-081 规划方向（写卡时核对目标文件是否已归档，不预先建失效链接）。

## 来源与许可

- 来源：IETF RFC 8907（TACACS+）、RFC 2865（RADIUS）、RFC 3579（RADIUS/EAP）、RFC 5080（RADIUS Issues & Fixes），https://www.rfc-editor.org/ ，许可见 RFC 文档版权条款；官方 HTML 快照与 SHA-256 见 [上游原文清单](上游原文/README.md)。
- 来源：FreeRADIUS/freeradius-server，固定 tag `release_3_2_9`（提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`），GPLv2（[上游原文/freeradius/LICENSE](上游原文/freeradius/LICENSE)）；**独立归档，不并入自写 MIT 内容**。
- 来源：facebook/tac_plus，固定提交 `cb2cf71397c79ee5f9c6838f1bf3786b968afcec`，MIT（[上游原文/tac_plus/LICENSE](上游原文/tac_plus/LICENSE)）。
- 取得时间：2026-12-24。
- 适用条件：仅作 AAA 协议机制与配置静态核对；不部署示例共享密钥 `testing123`，不复制真实凭据或真实 NAS 地址，不向外部 AAA 服务发送报文。
- 证据状态：文档核对（报文格式、配置字段与安全限制均已对照归档 RFC、FreeRADIUS 3.2.9 与 tac_plus 源码，未在本机启动服务或抓包实测）。
