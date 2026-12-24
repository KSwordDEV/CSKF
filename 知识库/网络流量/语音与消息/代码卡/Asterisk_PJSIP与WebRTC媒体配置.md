# Asterisk PJSIP 与 WebRTC 媒体配置拆解（R-DEEP-046）

语言/运行时：配置格式（Asterisk `pjsip.conf`、`extensions.conf`、`rtp.conf`、`asterisk.conf`） ｜ 平台与架构：Linux x86_64/arm64（隔离靶场 PBX 主机） ｜ 依赖与版本：Asterisk 20.9.3（上游样本与源码核对；18 LTS 同名选项未单独归档）、OpenSSL 3.x ｜ 前提与权限：自有或书面授权的隔离 PBX 与测试终端；root 仅用于启动服务与临时防火墙规则 ｜ 动作：逐段注释 PJSIP/WebRTC 传输、endpoint、auth/aor、拨号计划与 RTP 参数，并给出可核对的校验方式 ｜ 占位符：`<PBX_IP>`、`<SIP_DOMAIN>`、`<WSS_PORT>`、`<TLS_CERT>`、`<TLS_KEY>`、`<DTLS_CERT>`、`<DTLS_KEY>`、`<DTLS_CA>`、`<EXT_USER>`、`<EXT_PASS>`、`<MEDIA_PORT_START>`、`<MEDIA_PORT_END>` ｜ 证据状态：文档核对

## 用途与边界

本卡把 Asterisk 20.9.3 的 PJSIP/WebRTC 配置按职责分段拆解，字段与默认值对照上游 `configs/samples/pjsip.conf.sample`、`extensions.conf.sample`、`rtp.conf.sample` 及 `main/asterisk.c` 注释；SIP 注册、IMS AKA 与 DTLS-SRTP 机制见 [IMS / VoLTE 与 SIP 注册呼叫](../机制长文/IMS_VoLTE与SIP注册呼叫.md)。仅用于自有或书面授权的隔离 PBX 与测试终端；口令、证书与私钥均为占位符，不写入真实凭据；不涉及对第三方 SIP 系统的扫描或注册劫持。

各段按顺序拼合为四个完整文件：`pjsip.conf`（第 1–4 段）、`extensions.conf`（第 5 段）、`rtp.conf`（第 6 段）。`pjsip.conf` 以 WebRTC 分机 6001（WSS + DTLS-SRTP + ICE）为主路径，6002 为非 WebRTC 的 PJSIP 对照分机；两者共用 UDP/TLS/WSS 三个 transport。实际部署时按需删减未用 transport，避免在公网暴露 UDP 5060。

## 占位符与校验

| 占位符 | 示例值（仅文档/私网） | 使用位置 |
| --- | --- | --- |
| `<PBX_IP>` | `192.0.2.10` | transport 的 `external_media_address`/`external_signaling_address` |
| `<SIP_DOMAIN>` | `pbx.lab.test` | 证书 CN/SAN 与终端注册域（仅示例） |
| `<WSS_PORT>` | `8089` | WSS transport 监听端口 |
| `<TLS_CERT>` / `<TLS_KEY>` | 隔离靶场自签或内部 CA 签发的信令证书与私钥路径 | TLS/WSS transport |
| `<DTLS_CERT>` / `<DTLS_KEY>` / `<DTLS_CA>` | WebRTC 媒体 DTLS 证书、私钥与校验用 CA 路径 | WebRTC endpoint |
| `<EXT_USER>` / `<EXT_PASS>` | `6001` / 运行期注入的随机串 | auth 段（6001、6002 各一组） |
| `<MEDIA_PORT_START>` / `<MEDIA_PORT_END>` | `10000` / `20000` | rtp.conf |

校验：任务行内提到的 `asterisk -C <FILE> -t` **不是配置校验（dry-run）**。上游 `main/asterisk.c` 的用法输出写明 `-C <configfile> Use an alternate configuration file`（第 3391 行），而 `-t` 是 `Record soundfiles in /var/tmp and move them where they belong after they are done`（第 3412 行），`getopt` 处注释为 `/* cache record files */`（第 3811 行）。可核对的方式：`asterisk -V` 确认版本；在隔离靶场用 `asterisk -C <ASTERISK_CONF> -c -vvv` 前台启动并观察配置解析报错；启动后以 `asterisk -rx "pjsip show endpoints"`、`asterisk -rx "pjsip show transports"`、`asterisk -rx "pjsip show aors"` 核对加载结果。以上均为文档核对，未在本次环境实测。

### 1. pjsip.conf 第 1/4 段：传输层 transport（UDP、TLS、WSS）

本段定义三个 PJSIP transport：UDP 5060 供传统终端与实验室对照，TLS 5061 供加密信令，WSS `<WSS_PORT>` 供浏览器 WebRTC 终端建立 SIP 信令。`protocol` 支持 `udp,tcp,tls,ws,wss,flow`；位于 NAT 后时用 `local_net` 识别内网终端，并以 `external_media_address`/`external_signaling_address` 通告隔离靶场地址。

```ini
; pjsip.conf 第 1/4 段：传输层 transport（UDP、TLS、WSS）
; 与第 2–4/4 段按顺序拼合；启动前替换 <...> 占位符，不写入真实私钥与口令。
; 仅用于自有或书面授权的隔离 PBX。
; 三个 transport 均监听在隔离靶场主机；公网部署前应删除未用项。
; transport 名称可被 endpoint 的 transport= 引用；未指定时使用默认 transport。
[transport-udp]
type=transport
; protocol 可取 udp,tcp,tls,ws,wss,flow；UDP 仅作实验室对照
protocol=udp
bind=0.0.0.0:5060
; UDP 无加密，仅用于隔离靶场抓包对照，不承载真实业务
; 本地网段用于 NAT 判断；示例使用文档网段
local_net=192.0.2.0/24
; 位于 NAT 后时在 SDP/SIP 中通告的地址，仅填隔离靶场地址
external_media_address=<PBX_IP>
external_signaling_address=<PBX_IP>

[transport-tls]
type=transport
protocol=tls
bind=0.0.0.0:5061
; 信令 TLS 证书与私钥：由隔离靶场内部 CA 签发，路径按实际替换
cert_file=<TLS_CERT>
priv_key_file=<TLS_KEY>
local_net=192.0.2.0/24
external_media_address=<PBX_IP>
external_signaling_address=<PBX_IP>

[transport-wss]
type=transport
protocol=wss
; WebRTC 终端的 SIP 信令经 WSS 承载；媒体另走 DTLS-SRTP/ICE
bind=0.0.0.0:<WSS_PORT>
cert_file=<TLS_CERT>
priv_key_file=<TLS_KEY>
; 本地网段与对外通告地址，保持与 TLS transport 一致
local_net=192.0.2.0/24
external_media_address=<PBX_IP>
external_signaling_address=<PBX_IP>
; 提示：证书 CN/SAN 应与终端访问的 <SIP_DOMAIN> 匹配，否则浏览器拒绝连接
```

条件：见卡头前提；第 1–4 段拼合为 `pjsip.conf` 后由隔离靶场 Asterisk 加载，替换 `<PBX_IP>`、`<WSS_PORT>`、`<TLS_CERT>`、`<TLS_KEY>` 并确保证书可读。
检测/噪声：PBX 启动后 `pjsip show transports` 列出三个 transport 与监听地址；WSS/TLS 握手失败会在 Asterisk 日志出现 TLS 证书或密码套件错误，属配置问题而非攻击。

### 2. pjsip.conf 第 2/4 段：WebRTC endpoint 与 DTLS-SRTP/ICE 媒体参数

本段定义分机 6001 的 WebRTC endpoint。`webrtc=yes` 会同时启用 `rtcp_mux`、`use_avpf`、`ice_support` 与 `use_received_transport`，并默认 `media_encryption=dtls`、`dtls_verify=fingerprint`、`dtls_setup=actpass`（见样本第 898–904 行）；证书与 CA 仍需显式给出。`direct_media=no`、`rtp_symmetric=yes`、`force_rport=yes`、`rewrite_contact=yes` 用于 NAT 后的浏览器终端。

```ini
; pjsip.conf 第 2/4 段：WebRTC endpoint 与 DTLS-SRTP/ICE 媒体参数
; 与第 1/4、3/4、4/4 段拼合；分机号 6001 仅为实验室示例。
[6001]
type=endpoint
context=internal
; 仅保留 WebRTC 所需编解码，避免协商到浏览器不支持的编码
disallow=all
allow=opus
allow=ulaw
allow=alaw
; WebRTC 开关：同时启用 rtcp_mux、use_avpf、ice_support、use_received_transport
webrtc=yes
; 注意：webrtc=yes 不是独立认证手段，仍需 auth= 做入站摘要认证
; 以下显式写出关键默认值，便于与上游样本和抓包对照
ice_support=yes
media_encryption=dtls
dtls_verify=fingerprint
dtls_setup=actpass
; 媒体面 DTLS 证书、私钥与校验 CA：与信令 TLS 证书分开管理
dtls_cert_file=<DTLS_CERT>
dtls_private_key=<DTLS_KEY>
dtls_ca_file=<DTLS_CA>
; SDP fingerprint 哈希算法，默认 SHA-256
dtls_fingerprint=SHA-256
; 若终端不校验证书链，可改为 dtls_verify=fingerprint 并只比对 SDP 指纹；
; 实验环境仍建议配置 dtls_ca_file 便于核对证书来源。
; NAT 与对称 RTP：浏览器/终端位于 NAT 后时使用
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
; 入站认证与地址记录绑定（在 3/4 段定义）
auth=6001-auth
aors=6001
; 可选：媒体超时与加密重协商保持默认，勿在正式资料写入真实地址
; 若需指定 transport，可增加 transport=transport-wss（或 transport-tls）
; 若终端仅支持明文 RTP，请改用第 4/4 段的非 WebRTC 对照配置
; 调试时可用 pjsip show endpoint 6001 核对实际生效值
; 提示：webrtc=yes 依赖浏览器端支持 ICE/DTLS-SRTP，不支持时需降级对照
; 提示：本段不写 transport=，默认使用首个 transport；可按需显式指定
```

条件：见卡头前提；需同时存在 `[transport-wss]`、`[6001-auth]` 与 `[6001]`（type=aor），且 `<DTLS_CERT>`/`<DTLS_CA>` 在有效期内。
检测/噪声：浏览器注册后 `pjsip show endpoint 6001` 可见 `webrtc=yes`、`media_encryption=dtls`；DTLS 握手失败、指纹不匹配或 ICE 无候选会在媒体建立阶段报错，应与真实攻击区分。

### 3. pjsip.conf 第 3/4 段：入站认证 auth 与地址记录 aor

本段定义 6001 与 6002 的 `auth` 与 `aor`。`auth_type=userpass` 用用户名/口令做入站摘要认证；`aor` 的 `max_contacts`、`default_expiration`（样本默认 3600 秒）、`remove_existing` 决定同一 AoR 允许的注册绑定数与过期行为。口令只写占位符，运行期注入。

```ini
; pjsip.conf 第 3/4 段：入站认证 auth 与地址记录 aor
; 与第 1/4、2/4、4/4 段拼合；口令用占位符，运行期注入。
[6001-auth]
type=auth
auth_type=userpass
username=<EXT_USER>
password=<EXT_PASS>

[6001]
type=aor
; 单终端实验只允许一个 Contact；多设备注册时按需调大
max_contacts=1
; 注册过期时间（秒），样本默认 3600
default_expiration=3600
; 新注册顶替已有 Contact，避免实验终端切换后残留旧绑定
remove_existing=yes
; 可选静态 contact（与 max_contacts 二选一，示例注释掉）
;contact=sip:192.0.2.50:5060
; 说明：max_contacts=0 表示不限制（样本默认），实验环境不要留 0
; 说明：remove_unavailable 等字段在样本中为默认 no，按需再启用
; 提示：aor 段不存口令，口令只在 auth 段；两者通过名称关联

[6002-auth]
type=auth
auth_type=userpass
username=<EXT_USER>
password=<EXT_PASS>
; 6002 为非 WebRTC 对照分机，口令应与 6001 分开注入

[6002]
type=aor
max_contacts=1
default_expiration=3600
remove_existing=yes
; 提示：6001/6002 的 username 与 password 在运行期按分机分别注入，
; 不要把同一口令复用到多个分机或写入正式资料。
; 可选：allow_unavailable 与 remove_unavailable 等字段按版本注释核对后再用。
; 修改本段后可在 Asterisk 控制台执行 pjsip reload 并查看 aor 列表
; 提示：auth 与 aor 名称可自定义，但必须与 endpoint 的 auth=/aors= 对应
; 提示：若终端注册被拒，先核对 username/password 与 auth_type=userpass
```

条件：见卡头前提；`[6001]`/`[6002]` 的 type=aor 与第 2/4、4/4 段 endpoint 的 `aors=` 同名，auth 名与 `auth=` 一致。
检测/噪声：`pjsip show aors` 显示绑定数与过期时间；401/407 挑战失败、过期重注册与 `remove_existing` 顶替旧 Contact 均属正常认证行为，不能仅凭单次 401 判为攻击。

### 4. pjsip.conf 第 4/4 段：非 WebRTC 的 PJSIP endpoint 对照

本段定义 6002 作为传统 PJSIP 终端对照：不启用 ICE/AVPF，媒体加密默认 `no`，并注释给出 `sdes` 变体。`sdes` 依赖信令面保护（应配合 TLS transport），且与 DTLS-SRTP 互斥；`srtp_tag_32` 控制 32 字节认证标签（默认 no）。

```ini
; pjsip.conf 第 4/4 段：非 WebRTC 的 PJSIP endpoint 对照
; 与第 1/4–3/4 段拼合；6002 仅作实验室对照分机。
; 对照目的：在同一 PBX 上比较 WebRTC（DTLS-SRTP）与传统 SIP（明文/SDES）。
; 若不需要对照，可删除本段与第 3/4 段的 6002-auth、6002 aor。
[6002]
type=endpoint
context=internal
; 仅保留窄带语音编解码，模拟传统 SIP 话机
disallow=all
allow=ulaw
allow=alaw
; 非 WebRTC 终端不启用 ICE/AVPF；浏览器接入请用 6001 的 WebRTC 段
ice_support=no
use_avpf=no
; 媒体加密：no=明文 RTP；sdes=SDES-SRTP（应配合 TLS 信令）
media_encryption=no
; 如启用 SDES，取消下一行注释并改用 TLS transport 注册
; media_encryption=sdes
; SDES 的 32 字节认证标签开关（默认 no）
srtp_tag_32=no
; NAT 处理：与 6001 保持一致，便于对照抓包
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
; 入站认证与 AoR（在 3/4 段定义）
auth=6002-auth
aors=6002
; 提示：若 6002 改用 TLS transport，需在终端侧配置同一 CA 与 SIP 域
; 提示：endpoint 名 6002 同时被 extensions.conf 的 Dial(PJSIP/6002) 引用
; 提示：如只做 WebRTC 实验，可整段删除 6002 及第 3/4 段对应 auth/aor
; 提示：disallow=all 后必须至少 allow 一种编解码，否则 INVITE 协商失败
; 提示：direct_media=no 让媒体始终经过 PBX，便于抓包与 NAT 处理
; 提示：rtp_symmetric=yes 要求双向媒体使用同一地址/端口对
; 提示：force_rport=yes 与 rewrite_contact=yes 配合处理终端 NAT
; 提示：修改本段后执行 pjsip reload 并核对 pjsip show endpoint 6002
; 提示：不要在生产 PBX 上直接套用本段明文 RTP 配置
; 提示：抓包时可用 SDP 的 m= 行与 crypto 属性核对实际协商结果
; 提示：若终端注册成功但无语音，先查 direct_media 与媒体端口放行
; 提示：对照实验结束后可关闭 6002 以减少明文 RTP 暴露面
```

条件：见卡头前提；6002 的终端需与 `[transport-udp]` 或 `[transport-tls]` 匹配，且 `allow` 列表与终端编解码一致。
检测/噪声：`pjsip show endpoint 6002` 显示 `media_encryption=no`；明文 RTP 在实验网内是预期配置，不应直接判为异常，需与资产策略对照。

### 5. extensions.conf 第 1/1 段：拨号计划 contexts、互拨与失败处理

本段给出最小拨号计划：`[general]` 使用 `static=yes`、`writeprotect=no`、`clearglobalvars=no`；`[internal]` 内 6001/6002 互拨、6000 回环回声测试，以及仅允许到文档网段测试对端的呼出示例。`exten =>` 与 `same => n` 语法见样本第 204、424 行，`Dial(PJSIP/<endpoint>)` 见第 251 行。

```ini
; extensions.conf 第 1/1 段：拨号计划 contexts、分机互拨与失败处理
; 与 asterisk.conf 的 astetcdir 对应；仅隔离靶场使用。
[general]
static=yes
writeprotect=no
clearglobalvars=no

[internal]
; 6001/6002 互拨：Dial 目标为 PJSIP/<endpoint>，超时 30 秒
exten => 6001,1,NoOp(Internal call to WebRTC extension 6001)
same => n,Dial(PJSIP/6001,30)
same => n,Voicemail(6001@internal,u)
same => n,Hangup()

exten => 6002,1,NoOp(Internal call to PJSIP extension 6002)
same => n,Dial(PJSIP/6002,30)
same => n,Voicemail(6002@internal,u)
same => n,Hangup()

; 回环测试分机：只在本机回放，不接外线
exten => 6000,1,NoOp(Echo test)
same => n,Answer()
same => n,Echo()
same => n,Hangup()

; 呼出示例：只允许到文档网段内的测试号码，禁止拨真实号码
exten => _9XXX,1,NoOp(Lab outbound to test peer)
same => n,GotoIf($["${EXTEN}" != "9001"]?deny)
same => n,Dial(PJSIP/6002,30)
same => n,Hangup()
same => n(deny),Playback(sorry-cant-dial)
same => n,Hangup()

; 未知分机或认证失败后的兜底入口
exten => s,1,NoOp(Default context entry)
same => n,Playback(sorry-cant-dial)
same => n,Hangup()

; 说明：static=yes 表示从本文件加载且不自动保存；writeprotect=no 允许控制台保存。
; 说明：clearglobalvars=no 保留启动时的全局变量；实验环境按需调整。
; 说明：外呼示例只放行 9001，避免误拨真实号码；生产环境应接入鉴权与路由策略。
```

条件：见卡头前提；`[internal]` 需与 endpoint 的 `context=internal` 一致；`Voicemail` 需另有 `voicemail.conf` 信箱定义，否则可删除该行。
检测/噪声：`asterisk -rx "dialplan show internal"` 可核对拨号计划加载；未定义分机或认证失败会落到 `s` 或返回 404/401，属预期失败分支。

### 6. rtp.conf 第 1/1 段：RTP/RTCP 端口范围与严格 RTP

本段收窄媒体端口范围便于隔离靶场抓包与防火墙放行，并启用 `strictrtp`、`probation`、`srtpreplayprotection` 与 ICE。样本默认端口为 5000–31000（`rtp.conf.sample` 第 8 行），示例改为 `<MEDIA_PORT_START>`–`<MEDIA_PORT_END>`；`strictrtp`、`probation=8`、`srtpreplayprotection=yes`、`icesupport=false` 的默认值见样本第 39、46、58、61 行。

```ini
; rtp.conf 第 1/1 段：RTP/RTCP 端口范围、严格 RTP 与 ICE 开关
; 仅在隔离靶场使用；端口范围需与防火墙和抓包过滤一致。
; 与 pjsip.conf 第 1–4 段、extensions.conf 第 5 段配套使用。
; 修改本文件后需重启 Asterisk 或重新加载 rtp 配置。
[general]
; RTP 媒体端口范围：默认 5000–31000，实验收窄便于抓包
; 要求：rtpstart 与 rtpend 均为偶数且 rtpend > rtpstart。
rtpstart=<MEDIA_PORT_START>
rtpend=<MEDIA_PORT_END>
; 严格 RTP：仅接受已协商端口与来源的 RTP，降低注入与误投递
strictrtp=yes
; 严格 RTP 的探测包数量：默认 8
probation=8
; SRTP 重放保护：默认 yes，配合 DTLS-SRTP/SDES
srtpreplayprotection=yes
; ICE 开关：WebRTC 终端需要 ICE；非 WebRTC 可保持 false
icesupport=true
; STUN 服务器：隔离靶场可留空或指向本地 stunserver（示例文档地址）
stunaddr=192.0.2.60:3478
; 提示：rtpstart/rtpend 必须为偶数且 rtpend 大于 rtpstart；
; 抓包过滤示例：udp.port >= <MEDIA_PORT_START> && udp.port <= <MEDIA_PORT_END>
; 若只做非 WebRTC 对照，可将 icesupport 改回 false 以减少 ICE 噪声
; 修改后需重启 Asterisk 或重新加载 rtp.conf 才生效
; 防火墙只放行隔离靶场网段到上述端口范围，不对公网开放
; 本段不定义 RTCP 端口：RTCP 使用 RTP 端口 +1，按 Asterisk 约定处理
; 采集时同时记录 SIP 信令与媒体端口，便于关联 SDP 协商与实际流
; 严禁把本段示例端口范围直接映射到生产网络
; 若使用 DTLS-SRTP，媒体仍走上述 RTP 端口范围，DTLS 握手在媒体端口上完成
; 若使用 SDES-SRTP，密钥经 SIP/SDP 传递，需配合 TLS transport 保护信令
; stunaddr 仅用于隔离靶场测试；不要指向不可控的公网 STUN 服务
; 抓包时建议同时保存 SIP 与 RTP/DTLS 两个流，便于核对协商与媒体一致性
; 端口范围收窄后，确认终端与防火墙规则同步更新，否则会出现单通
; 如只需离线分析，可直接使用上游 rtp.conf.sample 默认范围
; 本段不记录任何真实运营商或生产 PBX 地址
; 端口范围建议与 pjsip.conf 的 external_media_address 同时核对
; 若抓包看到端口范围外的 RTP，优先检查终端是否绕过 PBX 直连
; 严格 RTP 开启后，首包探测失败会在日志中提示，可适当调大 probation
; 修改端口范围需同步更新隔离靶场防火墙与抓包过滤器
; 完成实验后恢复默认端口范围并关闭临时防火墙放行
; 本文件只含媒体端口与 ICE 参数，不涉及分机与认证配置
```

条件：见卡头前提；`<MEDIA_PORT_START>`/`<MEDIA_PORT_END>` 需为偶数范围并与防火墙规则一致；`icesupport=true` 仅用于 WebRTC 实验。
检测/噪声：`asterisk -rx "rtp show settings"` 可核对端口与严格 RTP 状态；端口范围外的 RTP、非对称来源与重放包在 `strictrtp`/`srtpreplayprotection` 下会被丢弃并记日志，需与扫描流量区分。

## 预期输出与失败分支

- `asterisk -V` 输出 `Asterisk 20.9.3`（或同版本构建号）；`asterisk -C <ASTERISK_CONF> -c -vvv` 正常启动时加载 `pjsip.conf`、`extensions.conf`、`rtp.conf` 并输出 transport/endpoint 注册日志；配置语法错误、未知选项或占位符未替换会在解析阶段报文件与行号并拒绝加载对应模块。
- `asterisk -C <FILE> -t` 不是配置校验：它把录音缓存到 `/var/tmp` 并在结束后移动（`main/asterisk.c` 第 3412、3811 行），不能用来判断 `pjsip.conf` 是否合法；请用上一节给出的启动日志与 `pjsip show ...` 核对。
- 启动后 `asterisk -rx "pjsip show transports"` 应列出 `transport-udp`、`transport-tls`、`transport-wss`；缺证书或私钥不可读时 TLS/WSS transport 加载失败并报证书错误；`pjsip show endpoints` 中 6001 应显示 `webrtc=yes`、`media_encryption=dtls`，6002 显示 `media_encryption=no`。
- 终端注册失败常见分支：SIP 域或证书 SAN 不匹配（TLS/WSS 握手失败）、口令错误（401/407 循环）、`auth=`/`aors=` 名称不一致（endpoint 加载警告）、媒体端口未放行（INVITE 后无 RTP/DTLS）、ICE 无候选（仅内网可用）、`Voicemail` 未配置（拨号计划执行报错）。逐项对照 Asterisk 日志与抓包即可定位。

## 对应检测观测

- PBX 侧：`pjsip show endpoints/transports/aors` 状态、TLS/WSS 握手错误、401/407 频次、REGISTER 绑定变化、`remove_existing` 顶替记录、拨号计划执行日志、`strictrtp` 丢弃计数；运维面关注 `pjsip.conf`/`extensions.conf`/`rtp.conf` 变更、证书替换与端口范围改动。
- 网络侧：SIP over TLS/WSS 的连接元数据（无法解密时看证书、SNI、端口与流量特征）、UDP 5060 的明文 SIP（仅实验对照）、RTP/DTLS 端口范围与 SDP 协商是否一致、DTLS 证书指纹变化、明文 RTP 出现在应为 SRTP 的分机上。
- 终端侧：浏览器/软电话的注册状态、证书告警、ICE 候选与 DTLS 指纹；异常分机号或未知 User-Agent 的注册尝试。
- 机制与字段详见 [IMS / VoLTE 与 SIP 注册呼叫](../机制长文/IMS_VoLTE与SIP注册呼叫.md) 第 3–5、7 节；ATT&CK 映射：本卡为配置拆解与防御核对，不凭猜测填 Technique ID，写检测规则时按具体行为核对编号。

## 清理与回滚

1. 停止隔离靶场 Asterisk 进程，删除临时 `asterisk.conf` 与测试用 `pjsip.conf`/`extensions.conf`/`rtp.conf`，恢复上游 20.9.3 样本或备份基线。
2. 删除本卡生成的测试证书、私钥与 CA（`<TLS_CERT>`、`<TLS_KEY>`、`<DTLS_CERT>`、`<DTLS_KEY>`、`<DTLS_CA>`），吊销测试证书并轮换 `<EXT_PASS>`。
3. 清理 `/var/log/asterisk`、`/var/tmp` 下测试录音与调试输出；关闭隔离靶场防火墙对 5060/5061/`<WSS_PORT>` 与媒体端口范围的临时放行。
4. 确认测试终端不再向该 PBX 注册；在资产台账记录配置变更、证书轮换与回滚时间。

## 来源与许可

- 上游原文：Asterisk `20.9.3`（提交 `c5e30b7e157b67ec6dba64d3b1a3a3cac907e524`，<https://github.com/asterisk/asterisk>，GPL-2.0 及链接例外，[LICENSE](上游原文/asterisk-20.9.3/LICENSE)），归档 `configs/samples/pjsip.conf.sample`、`extensions.conf.sample`、`rtp.conf.sample` 与 `main/asterisk.c`，见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。Asterisk 18 LTS 未单独归档，同名选项按其文档核对。
- 机制出处：[IMS / VoLTE 与 SIP 注册呼叫](../机制长文/IMS_VoLTE与SIP注册呼叫.md)（RFC 3261/3711/5764 与 3GPP 条款引用）。
- 自写部分：本库原创，MIT 许可；证据状态为**文档核对**（字段与默认值依据 Asterisk 20.9.3 上游样本与 `main/asterisk.c` 注释整理，未在本次执行环境启动服务实测）。适用条件：仅用于自有或书面授权的隔离 PBX 配置与检测开发；口令、证书、私钥不得写入正式资料，测试结束按「清理与回滚」恢复。
