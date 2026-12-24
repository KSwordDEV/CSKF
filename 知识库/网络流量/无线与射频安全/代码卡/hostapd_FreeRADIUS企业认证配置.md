# hostapd / wpa_supplicant 2.11 与 FreeRADIUS 3.2 企业认证配置拆解（R-DEEP-033）

语言/运行时：配置格式（`hostapd.conf`、`wpa_supplicant.conf`、`hostapd.eap_user`、FreeRADIUS `eap` 与 `clients.conf`） ｜ 平台与架构：Linux x86_64/arm64（隔离靶场 AP/STA 与 FreeRADIUS 主机） ｜ 依赖与版本：hostap 2.11（`hostapd`、`wpa_supplicant`）、FreeRADIUS 3.2.9、OpenSSL 3.x ｜ 前提与权限：自有或书面授权的隔离 AP、测试 STA 与独立 RADIUS 主机；root 仅用于启动服务与临时网卡配置 ｜ 动作：逐段注释企业认证（802.1X/EAP-TLS、SAE/OWE/192-bit 变体）的 AP、STA 与 FreeRADIUS 配置样本并给出校验命令 ｜ 占位符：`<WLAN_IFACE>`、`<CHANNEL>`、`<SSID>`、`<USER>`、`<DOMAIN>`、`<NAS_IP>`、`<RADIUS_HOST>`、`<RADIUS_PORT>`、`<SHARED_SECRET>`、`<CA_CERT>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<SERVER_CERT>`、`<SERVER_KEY>`、`<PRIVATE_KEY_PASS>`、`<RADB_DIR>` ｜ 证据状态：文档核对

## 用途与边界

本卡把 hostapd 2.11、wpa_supplicant 2.11 与 FreeRADIUS 3.2.9 的企业认证配置按职责分段拆解，所有字段均对照上游配置样本与 [8021X/EAP/EAPOL 与 RADIUS 机制长文](../机制长文/8021X_EAP_EAPOL与RADIUS.md) 注释。只用于隔离靶场的自有 AP、测试终端与独立 RADIUS 主机；共享密钥、私钥口令与用户口令均为占位符，不写入真实凭据；不涉及对第三方接入系统的测试。

各段按顺序拼合为五个完整文件：`hostapd.conf`（第 1–2 段）、`wpa_supplicant.conf`（第 3 段）、`hostapd.eap_user`（第 4 段）、`raddb/mods-available/eap`（第 5 段）、`raddb/clients.conf`（第 6 段）。`hostapd.conf` 默认以 WPA3-Enterprise（`WPA-EAP-SHA256`）配合外部 FreeRADIUS 为主路径，WPA3-Personal/192-bit/OWE 以注释变体给出，按同一配置复制后替换两个套餐字段即可切换，不要在原文件同时保留两套 AKM 与密码套件。

## 占位符与校验

| 占位符 | 示例值（仅文档/私网） | 使用位置 |
| --- | --- | --- |
| `<WLAN_IFACE>` / `<CHANNEL>` / `<SSID>` | `wlan0` / `2412` / `lab-eap` | hostapd、wpa_supplicant |
| `<NAS_IP>` / `<RADIUS_HOST>` / `<RADIUS_PORT>` | `192.0.2.10` / `192.0.2.20` / `1812` | hostapd、clients.conf |
| `<SHARED_SECRET>` | 运行期注入的 32 字符随机串 | hostapd、clients.conf |
| `<CA_CERT>` / `<SERVER_CERT>` / `<SERVER_KEY>` | 隔离靶场自签 CA 与服务端证书路径 | eap、wpa_supplicant |
| `<CLIENT_CERT>` / `<CLIENT_KEY>` / `<PRIVATE_KEY_PASS>` | 测试客户端证书与私钥口令 | wpa_supplicant、eap |
| `<USER>` / `<DOMAIN>` | `labuser` / `lab.test` | wpa_supplicant、eap_user |
| `<RADB_DIR>` | `./raddb` | FreeRADIUS 校验命令 |

校验：`freeradius -XC -d <RADB_DIR>`；`hostapd -v`；`wpa_supplicant -v`；在隔离靶场逐文件启动 `hostapd -t -dd <HOSTAPD_CONF>` 与 `wpa_supplicant -t -dd -i <WLAN_IFACE> -c <WPA_CONF>` 观察配置解析。hostap 2.11 的 `-t` 只是给调试消息加时间戳（见 `hostapd/main.c` 用法 `-t include timestamps in some debug messages`），不是 dry-run；配置错误时进程会在解析阶段非零退出，正常运行时需用 `Ctrl-C` 停止。

### 1. hostapd.conf 第 1/2 段：接口、RSN 与 RADIUS 客户端

本段负责 AP 的接口/信道、SSID、WPA3-Enterprise RSN 参数与 RADIUS 客户端身份。`wpa=2` 表示 RSN，`wpa_key_mgmt=WPA-EAP-SHA256` 与 `ieee80211w=2` 组合对应强制 PMF 的企业接入；`own_ip_addr`/`nas_identifier`、`auth_server_*` 与计费服务器字段指向隔离靶场 RADIUS，共享密钥只写占位符。

```ini
# hostapd.conf 第 1/2 段：接口、RSN 与 RADIUS 客户端
# 与第 2/2 段按顺序拼合；启动前替换 <...> 占位符，不写入真实密钥与口令。
# 接口、驱动与全局控制接口：nl80211 用于真实/虚拟测试网卡
interface=<WLAN_IFACE>
driver=nl80211
ctrl_interface=/run/hostapd-lab
# 2.4 GHz、20 MHz 信道示例；按所在地区法规设置国家码与信道
hw_mode=g
channel=<CHANNEL>
country_code=<CC>
ieee80211d=1
# 实验室 SSID；隐藏 SSID 不增加安全性，保留可见便于抓包对照
ssid=<SSID>
wmm_enabled=1
# 启用 RSN（bit1=2）；WPA3-Enterprise 仍以 wpa=2 + 企业 AKM 表达
wpa=2
# 企业 AKM：强制 PMF 时使用 WPA-EAP-SHA256，避免 WPA-EAP 的兼容降级
wpa_key_mgmt=WPA-EAP-SHA256
# 单播密码套件：CCMP-128；192-bit 变体需改为 GCMP-256
rsn_pairwise=CCMP
# PMF：1=可选，2=要求；企业环境默认要求，避免旧客户端无保护接入
ieee80211w=2
# 组管理帧密码：默认 BIP（AES-128-CMAC）；192-bit 变体用 BIP-GMAC-256
group_mgmt_cipher=AES-128-CMAC
# EAPOL-Key 消息 1/4、3/4 的重试次数（默认 4），仅用于重传观测
wpa_pairwise_update_count=4
# NAS 身份：own_ip_addr 与 nas_identifier 至少配置一个，供 RADIUS 审计区分
own_ip_addr=<NAS_IP>
nas_identifier=<NAS_ID>
# RADIUS 认证服务器：UDP 1812 为 RFC 2865 默认端口，共享密钥用占位符
auth_server_addr=<RADIUS_HOST>
auth_server_port=<RADIUS_PORT>
auth_server_shared_secret=<SHARED_SECRET>
# 主服务器不可达时回退到主服务器的间隔（秒）
radius_retry_primary_interval=60
# 计费服务器：与认证服务器分开配置，便于单独关闭或观测
acct_server_addr=<RADIUS_HOST>
acct_server_port=<ACCT_PORT>
acct_server_shared_secret=<SHARED_SECRET>
# 普通客户端之间隔离二层流量，避免实验终端互相访问
ap_isolate=1
```

条件：见卡头前提；仅在隔离靶场以自备/授权测试网卡加载第 1–2 段拼合后的 `hostapd.conf`，启动前替换全部占位符并确认 `<RADIUS_HOST>` 可达。
检测/噪声：AP 启动后出现 `AP-ENABLED`、`RADIUS` 客户端初始化和 EAPOL/802.1X 日志，但本段单独配置不发起认证，无独立攻击性行为。

### 2. hostapd.conf 第 2/2 段：日志、SA Query 参数与 WPA3 变体注释

本段补全 `hostapd.conf`：默认关闭内置 EAP 服务器、交给外部 RADIUS，并给出日志、SA Query 超时与 WPA3-Personal（SAE）、WPA3-Enterprise 192-bit、OWE 的可切换注释段。变体以注释保存，避免同时启用互斥 AKM 或错误密码套件。

```ini
# hostapd.conf 第 2/2 段：日志、SA Query 参数与 WPA3 变体注释
# 默认使用外部 FreeRADIUS：内置 EAP 服务器关闭
eap_server=0
# 若临时用内置 EAP 服务器做无 RADIUS 对照，改为 1 并取消下一行注释
#eap_server=1
#eap_user_file=<EAP_USER_FILE>
# 日志级别与输出：调试日志只用于隔离靶场，不记录口令与私钥
logger_syslog=-1
logger_syslog_level=2
logger_stdout=-1
logger_stdout_level=2
# 802.11ax（HE）能力示例；关联需要双方都支持，非本卡主路径
#ieee80211ax=1
# 802.11be（EHT）能力示例；MLO/320 MHz 依赖网卡与驱动支持
#ieee80211be=1
# SA Query 超时（单位 TU，1 TU = 1.024 ms，见机制长文）
# 最大等待 1000 TU；重试间隔 201 TU；排查 PMF 掉线时先核对此两项
assoc_sa_query_max_timeout=1000
assoc_sa_query_retry_timeout=201
# ---- WPA3-Personal（SAE）变体：替换上方 AKM 与认证源 ----
#wpa_key_mgmt=SAE
#rsn_pairwise=CCMP
#ieee80211w=2
#sae_password=<SAE_PASSWORD>
#sae_groups=19 20 21
#sae_require_mfp=1
#sae_confirm_immediate=0
#sae_pwe=2
# ---- WPA3-Enterprise 192-bit 变体：强套件 + PMF 强制 ----
#wpa_key_mgmt=WPA-EAP-SUITE-B-192
#rsn_pairwise=GCMP-256
#group_mgmt_cipher=BIP-GMAC-256
#ieee80211w=2
# ---- OWE（Enhanced Open）变体：仅防被动嗅探，无身份认证 ----
#wpa_key_mgmt=OWE
#ieee80211w=2
#owe_groups=19 20 21
#owe_transition_bssid=<OWE_BSSID>
#owe_transition_ssid=<OWE_SSID>
# 保护 Beacon（可选，需驱动支持且 ieee80211w != 0）
#beacon_prot=1
```

条件：见卡头前提；同一时间只启用一条 AKM 主路径，变体切换后重新用 `hostapd -t -dd` 观察配置解析日志，并同步调整客户端配置。
检测/噪声：AP 启动日志、关联与 SA Query 调试行；`ieee80211w=2` 下旧客户端关联失败属预期兼容现象，不构成攻击。

### 3. wpa_supplicant.conf 第 1/1 段：STA 侧 EAP-TLS 配置

本段是测试 STA 的完整 `wpa_supplicant.conf`：全局控制接口与 `eapol_version`，一个 WPA3-Enterprise/EAP-TLS 网络块，以及注释形式的 SAE/OWE 变体。证书路径全部使用占位符，不在配置中写入真实口令。

```ini
# wpa_supplicant.conf 第 1/1 段：STA 侧 EAP-TLS 配置
# 替换 <...> 占位符后由隔离靶场测试终端加载；私钥文件权限保持 0600。
ctrl_interface=/run/wpa_supplicant-lab
update_config=0
# 未启用 MACsec 时使用 1；与 AP 的 eapol_version 保持一致
eapol_version=1
ap_scan=1
# 全局 PMF 默认值：1=可选，2=要求；本卡网络块内显式覆盖为 2
#pmf=0
# WPA3-Enterprise（EAP-TLS）网络
network={
    ssid="<SSID>"
    scan_ssid=1
    proto=RSN
    # 企业接入 AKM；如抓包看到降级为 WPA-EAP，检查 AP 与客户端配置
    key_mgmt=WPA-EAP
    # 单播/组密码套件：与 AP 的 rsn_pairwise/group 设置保持一致
    pairwise=CCMP
    group=CCMP
    # 强制 PMF（2=required）；服务端未开启时关联会失败
    ieee80211w=2
    # EAP 方法：EAP-TLS；证书校验失败时检查 CA 与域名匹配
    eap=TLS
    identity="<USER>@<DOMAIN>"
    # CA 证书用于校验 RADIUS/AP 的服务器证书链
    ca_cert="<CA_CERT>"
    # 客户端证书与私钥；口令由占位符替代，运行期注入
    client_cert="<CLIENT_CERT>"
    private_key="<CLIENT_KEY>"
    private_key_passwd="<PRIVATE_KEY_PASS>"
    # 服务器证书主题域名匹配，降低误信测试证书的风险
    domain_suffix_match="<DOMAIN>"
    # 禁止旧 TLS 版本（1.0/1.1）；是否仅允许 TLS 1.3 按靶场对端能力决定
    phase1="tls_disable_tlsv1_0=1 tls_disable_tlsv1_1=1"
}
# ---- WPA3-Personal（SAE）变体：无证书，口令为占位符 ----
#network={
#    ssid="<SSID>"
#    key_mgmt=SAE
#    pairwise=CCMP
#    group=CCMP
#    ieee80211w=2
#    psk="<SAE_PASSWORD>"
#}
# ---- OWE 变体：无凭据，仅加密空口 ----
#network={
#    ssid="<SSID>"
#    key_mgmt=OWE
#    pairwise=CCMP
#    group=CCMP
#    ieee80211w=2
#}
```

条件：见卡头前提；测试终端须信任 `<CA_CERT>` 且能访问 AP 的 SSID，私钥口令只通过本地运行期注入。
检测/噪声：supplicant 调试日志出现 `CTRL-EVENT-CONNECTED` 与 EAP-TLS 完成事件；证书/PMF/套件不匹配时出现 `CTRL-EVENT-EAP-FAILURE` 或关联拒绝，属配置与兼容性现象。

### 4. hostapd.eap_user 第 1/1 段：内置 EAP 服务器身份映射

本段是 hostapd 内置 EAP 服务器的身份/方法映射样本，仅在 `hostapd.conf` 临时改为 `eap_server=1` 且 `eap_user_file` 指向本文件时生效；正常路径由 FreeRADIUS 处理，本段用于无 RADIUS 的离线对照。规则为首个匹配条目生效，匿名外层身份与内层真实身份分开列出，通配符置于末尾。

```text
# hostapd.eap_user 第 1/1 段：内置 EAP 服务器身份映射
# 格式：身份 方法 [口令] [选项]；# 开头为注释。
# 仅用于隔离靶场对照，不接入任何真实用户目录。
# 身份用双引号包裹；方法名区分大小写（TLS、PEAP、TTLS、MSCHAPV2、GTC 等）。
# 同一身份可在 Phase 1 与 Phase 2 各出现一次，用途以 [2] 区分。
# 未标注 [2] 的条目只在外层（未加密）阶段匹配。
# 标注 [2] 的条目只在已建立的 TLS 隧道内匹配。
# ---- Phase 1：外层 TLS/隧道身份 ----
# 匿名外层身份用于 PEAP/TTLS，避免明文暴露真实用户名
"anonymous@<DOMAIN>"    PEAP,TTLS,TLS
# 真实用户允许 EAP-TLS（无口令，靠客户端证书认证）
"<USER>@<DOMAIN>"       TLS
# 测试用户允许 PEAP/TTLS，内层方法在 Phase 2 条目中约束
"<USER>@<DOMAIN>"       PEAP,TTLS
# 禁止未知身份在 Phase 1 直接使用口令型 EAP
"blocked@<DOMAIN>"      MD5     "invalid-placeholder"
# 不带域的用户名示例：便于与 FreeRADIUS 的 NAI 默认域行为对照
"labuser"               TLS
# 第二个测试主体：仅允许 PEAP，用于核对方法协商失败分支
"<PEAP_USER>@<DOMAIN>"  PEAP
# ---- Phase 2：隧道内认证 ----
# [2] 标记表示该条目只在 Phase 2 隧道内匹配
# 内层 MSCHAPv2 口令占位符，部署时由运行期注入
"<INNER_USER>@<DOMAIN>" MSCHAPV2 "<INNER_PASSWORD>"    [2]
# 内层 TTLS-PAP 组合；仅用于对比 TTLS 内层行为
"<TTLS_USER>@<DOMAIN>"  TTLS-PAP,TTLS-CHAP,TTLS-MSCHAPV2 "<TTLS_PASSWORD>" [2]
# 内层 EAP-TLS（隧道内再证书认证的对照条目）
"<INNER_TLS_USER>@<DOMAIN>" TLS    [2]
# 内层 GTC：仅用于观察挑战/响应日志，不用于口令认证
"<GTC_USER>@<DOMAIN>"   GTC     "<GTC_PASSWORD>"       [2]
# 哈希口令示例：使用 hash:<32位hex> 替代明文，占位符不得当作真实哈希
"<HASH_USER>@<DOMAIN>"  MSCHAPV2 hash:<NTHASH_HEX>     [2]
# 多方法条目：按列出的顺序尝试，客户端选择首个可接受方法
"<MULTI_USER>@<DOMAIN>" MD5,GTC,MSCHAPV2 "<MULTI_PASSWORD>" [2]
# 仅允许隧道内 TTLS 的条目，避免外层误用
"<TTLS_ONLY>@<DOMAIN>"  TTLS-MSCHAPV2 "<TTLS_PASSWORD>" [2]
# 说明：EAP-TLS、PEAP、TTLS 等不使用口令；MSCHAPV2/GTC 等需要口令或哈希
# 说明：通配符 * 会匹配任意未命中身份，实验时只放在文件末尾
# 通配符条目必须放在最后：仅匹配上述未命中且允许的方法
# 注释掉以禁止兜底匹配；需要兜底时按最小方法集取消注释
#*                      PEAP,TTLS,TLS
# 前缀匹配示例（仅 Phase 1 允许）：匹配 "guest" 开头的身份
# 实验时按需取消注释，并限制到具体前缀
#"guest"*               PEAP,TTLS
```

条件：见卡头前提；只有 `hostapd.conf` 设置 `eap_server=1` 且 `eap_user_file` 指向本文件时读取，替换全部占位符后使用。
检测/噪声：内置 EAP 服务器日志记录身份匹配与方法协商；不匹配或口令错误表现为 EAP 失败，属配置/凭据分支。

### 5. FreeRADIUS eap 模块配置（raddb/mods-available/eap）

本段是 FreeRADIUS 3.2.9 的 EAP 模块配置（源码树路径 `raddb/mods-available/eap`，安装后由 `mods-enabled/eap` 引用）：公共 `tls-config`、EAP-TLS 与 TTLS/PEAP 隧道配置。证书路径使用 `${certdir}`/`${cadir}` 与占位符证书文件名，私钥口令用占位符；默认 EAP 类型为 TLS。

```text
# raddb/mods-available/eap 第 1/1 段：EAP 模块与 TLS 公共配置
eap {
    # 收到 EAP-Identity 后默认启动的方法；EAP-TLS 证书直连
    default_eap_type = tls
    # EAP 会话表过期时间（秒）
    timer_expire = 60
    # 不认识的 EAP 类型直接拒绝，不盲目代理
    ignore_unknown_eap_types = no
    # 兼容旧 Cisco AP 的缺陷开关，保持关闭
    cisco_accounting_username_bug = no
    # 并发 EAP 会话上限沿用全局 max_requests
    max_sessions = ${max_requests}
    # 公共 TLS 配置；EAP-TLS/TTLS/PEAP 均引用此段
    tls-config tls-common {
        # 私钥口令占位符；生产由运行期注入，不写入配置文件
        private_key_password = <PRIVATE_KEY_PASS>
        # 服务器证书与私钥；确认文件权限仅 RADIUS 用户可读
        certificate_file = ${certdir}/<SERVER_CERT>
        private_key_file = ${certdir}/<SERVER_KEY>
        # 自签测试 CA 路径；不要信任公共根 CA 作为客户端认证信任锚
        ca_file = ${cadir}/<CA_CERT_NAME>
        # 是否检查客户端证书链中的 CRL；测试证书可为 no
        check_crl = no
        # 自动补全证书链（按 OpenSSL 版本与证书内容选择）
        auto_chain = no
        # 允许的 TLS 版本下限：禁用 1.0/1.1；EAP-TLS 1.3 由 OpenSSL 协商
        tls_min_version = "1.2"
        # 密码套件：隔离靶场可用默认；生产按 192-bit 套件收紧
        cipher_list = "DEFAULT@SECLEVEL=2"
        # 加密套件偏好由客户端选择时关闭，建议由服务器优先
        cipher_server_preference = yes
        # ECDH 曲线；group 19（P-256）便于与 SAE/OWE 对照
        ecdh_curve = "prime256v1"
        # 会话缓存：默认关闭，关闭后每次完整握手便于观察失败分支
        cache {
            enable = no
            lifetime = 24
            max_entries = 255
        }
        # 证书有效期与链验证：使用系统时间，不跳过验证
        verify {
        }
    }
    # EAP-TLS：直接使用公共 TLS 配置，可挂接证书校验虚拟服务器
    tls {
        tls = tls-common
        # 需要按客户端证书 CN 决定授权时启用下一行
        #virtual_server = check-eap-tls
    }
    # EAP-TTLS：隧道内默认 EAP-MD5，仅作对照，不建议生产
    ttls {
        tls = tls-common
        default_eap_type = md5
        copy_request_to_tunnel = no
        use_tunneled_reply = no
        virtual_server = "inner-tunnel"
    }
    # EAP-PEAP：隧道内默认 MSCHAPv2；内层认证由 inner-tunnel 处理
    peap {
        tls = tls-common
        default_eap_type = mschapv2
        copy_request_to_tunnel = no
        use_tunneled_reply = no
        virtual_server = "inner-tunnel"
    }
}
```

条件：见卡头前提；需先准备 `<SERVER_CERT>`、`<SERVER_KEY>`、`<CA_CERT_NAME>` 对应文件与 `inner-tunnel` 虚拟服务器，并用 `freeradius -XC -d <RADB_DIR>` 校验配置。
检测/噪声：FreeRADIUS 启动日志加载 `eap` 模块与 `tls-common`；证书/私钥/口令占位符未替换时配置校验失败，属预期失败分支。

### 6. FreeRADIUS clients.conf：NAS 客户端与共享密钥

本段定义隔离靶场 AP（NAS）的 RADIUS 客户端条目：`ipaddr` 指向 `<NAS_IP>`、共享密钥为占位符、强制 `require_message_authenticator`、TCP 连接限额（RadSec 场景）。客户端条目只允许靶场地址，不写 `0.0.0.0/0` 或域名。

```text
# raddb/clients.conf 第 1/1 段：隔离靶场 NAS 客户端
# 不保留上游样本中的 localhost/testing123 默认条目；按需显式添加。
client lab-ap {
    # 仅允许靶场 AP 的单个 IPv4 地址作为 NAS
    ipaddr = <NAS_IP>
    # 共享密钥占位符；用 radsecret 等工具生成随机值并在运行期注入
    secret = <SHARED_SECRET>
    # 短名用于日志与 RADIUS 计费记录
    shortname = <NAS_SHORTNAME>
    # NAS 类型：通用 other；不依赖 checkrad 厂商脚本
    nas_type = other
    # 传输协议：UDP 1812 为传统 RADIUS；RadSec 客户端改为 tls
    proto = udp
    # 强制校验 Message-Authenticator，缓解 BlastRADIUS 类问题
    require_message_authenticator = yes
    # 限制代理状态属性长度，降低代理状态伪造面
    limit_proxy_state = yes
    # 仅对 TCP/TLS 生效的连接限额；UDP 客户端忽略
    limit {
        max_connections = 16
        lifetime = 0
        idle_timeout = 900
    }
}
# ---- RadSec（RADIUS/TLS）客户端变体：默认端口 2083 ----
#client lab-ap-radsec {
#    ipaddr = <NAS_IP>
#    secret = <SHARED_SECRET>
#    proto = tls
#    require_message_authenticator = yes
#    shortname = <NAS_SHORTNAME>
#    limit {
#        max_connections = 16
#        lifetime = 3600
#        idle_timeout = 900
#    }
#}
# ---- 仅本地回环测试的客户端（可选，不作为默认条目）----
#client lab-loopback {
#    ipaddr = 127.0.0.1
#    secret = <SHARED_SECRET>
#    shortname = lab-loopback
#    nas_type = other
#}
```

条件：见卡头前提；`clients.conf` 必须位于 `<RADB_DIR>` 的 `clients.conf` 路径，`<NAS_IP>` 与 AP 出口地址一致，共享密钥与 `hostapd.conf` 的 `auth_server_shared_secret` 相同。
检测/噪声：FreeRADIUS 启动时加载客户端条目，认证请求日志出现 NAS 来源与拒绝原因；未替换占位符或密钥不一致时请求被丢弃/拒绝。

## 预期输出与失败分支

- `freeradius -XC -d <RADB_DIR>` 校验通过时输出 `Configuration appears to be OK` 并退出 0；配置语法、证书路径或占位符错误时输出对应文件与行号并退出非零。`hostapd -v`/`wpa_supplicant -v` 输出 `hostapd v2.11` 与 `wpa_supplicant v2.11`（或同版本构建号）。
- `hostapd -t -dd <HOSTAPD_CONF>` 正常解析并启动时输出 `AP-ENABLED`，`-t` 仅给调试消息加时间戳；配置缺项（如缺 `ssid`、AKM 与 `ieee80211w` 组合不合法、RADIUS 字段拼错）在解析阶段报 `Line <n>` 与 `Failed to read or parse configuration` 一类错误并非零退出。
- `wpa_supplicant -t -dd -i <WLAN_IFACE> -c <WPA_CONF>` 配置错误时报行号并退出非零；正常启动后出现扫描/关联日志。证书路径错误、CA 不信任、服务器证书与 `domain_suffix_match` 不符、PMF 要求不一致分别表现为 TLS 告警、`CTRL-EVENT-EAP-FAILURE`、关联拒绝或 4-way handshake 失败。
- RADIUS/AP 共享密钥不一致、`require_message_authenticator=yes` 但 NAS 未携带 Message-Authenticator、或 NAS IP 不在 `clients.conf` 时，FreeRADIUS 记录丢弃/拒绝，AP 侧表现为 Access-Request 超时与重传。以上失败均可从 AP 与 RADIUS 日志对照定位，不需要修改真实生产配置。

## 对应检测观测

- AP 侧：hostapd 日志中的 `AP-ENABLED`、802.1X/EAPOL 状态、关联拒绝、SA Query、`wpa_auth` 调试；运维面关注 `auth_server_*` 配置变更、`ieee80211w` 被改为 0/1、`rsn_pairwise`/`group_mgmt_cipher` 被降级、`eap_user_file` 被替换等配置漂移。
- STA 侧：wpa_supplicant 调试日志中 `CTRL-EVENT-EAP-*`、`CTRL-EVENT-ASSOC-REJECT`、TLS 证书错误、PMF 要求不匹配；终端审计关注 `ca_cert`/`private_key` 路径异常与未授权网络块新增。
- RADIUS 侧：Access-Request/Accept/Reject/Challenge 计数与用户、Calling-Station-Id、NAS-Identifier、Message-Authenticator 缺失计数；FreeRADIUS 日志与配置校验变更；`clients.conf` 新增未知客户端或共享密钥轮换。
- 抓包字段见 [8021X/EAP/EAPOL 与 RADIUS 机制长文](../机制长文/8021X_EAP_EAPOL与RADIUS.md) 第 9 节；Windows 域控/NPS 或 Linux 交换机 802.1X 失败事件可与本卡 AP/RADIUS 日志关联。
- ATT&CK 映射：本卡为配置拆解与防御核对，不凭猜测填 Technique ID；写检测规则时按具体行为（如配置篡改、认证降级）核对编号。

## 清理与回滚

1. 停止 `hostapd` 与 `wpa_supplicant` 测试进程，恢复/删除隔离靶场临时网卡与 `ctrl_interface` 目录（`/run/hostapd-lab`、`/run/wpa_supplicant-lab`）。
2. 删除本卡生成的测试证书、私钥、DH 文件与内层用户样本，清除 `/var/log/freeradius` 或隔离日志中的调试输出；吊销测试 CA 并轮换 `<SHARED_SECRET>`。
3. `raddb` 恢复为上游 3.2.9 原始配置（`mods-available/eap`、`clients.conf` 从备份还原或重新解包），删除 `mods-enabled/eap` 中临时新增的本地修改并重新执行 `freeradius -XC -d <RADB_DIR>` 确认基线。
4. 关闭靶场防火墙临时放行规则（RADIUS 1812/1813、RadSec 2083、管理/调试端口），确认 AP 不再指向测试 RADIUS 主机；在资产台账中记录配置变更与回滚时间。

## 来源与许可

- 上游原文：hostap `hostap_2_11`（标签对象 `e313f6c0a8e8a95ece631644e8356c6b4c7ca3c5`，提交 `d945ddd368085f255e68328f2d3b020ceea359af`，<https://w1.fi/hostap.git>，BSD 许可，[COPYING](上游原文/hostap_2_11/COPYING)），库内 [上游原文/hostap_2_11/](上游原文/hostap_2_11/hostapd/hostapd.conf)；FreeRADIUS Server `release_3_2_9`（提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`，<https://github.com/freeradius/freeradius-server.git>，GPL-2.0，[LICENSE](上游原文/freeradius_3_2_9/LICENSE)），库内 [上游原文/freeradius_3_2_9/](上游原文/freeradius_3_2_9/raddb/mods-available/eap)。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 机制出处：[8021X、EAP/EAPOL 与 RADIUS 机制长文](../机制长文/8021X_EAP_EAPOL与RADIUS.md)、[OWE 与 PMF 机制对照](../机制长文/OWE与PMF80211w.md)、[802.11ax/be 与 WPA3-SAE 拆解](../机制长文/80211ax_be与WPA3_SAE.md)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**文档核对**（配置字段依据 hostap 2.11 与 FreeRADIUS 3.2.9 上游样本与源码注释整理，未在本次执行环境启动服务实测）。适用条件：仅用于授权隔离靶场的接入认证配置与检测开发；共享密钥、证书与用户口令不得写入正式资料，测试结束按「清理与回滚」恢复。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
