# 上游原文清单（企业架构与 AAA）

取得时间：2026-12-24。本目录服务于三个批次条目：

- **R-DEEP-116**：DMZ/多层分段、NAC 与 IEEE 802.1X、EAP-TLS、动态 VLAN/MAB 与 RADIUS 集成（证据状态 `文档核对`）→ [NAC与8021X机制.md](../NAC与8021X机制.md)
- **R-DEEP-117**：SASE/SD-WAN/ZTNA 架构、策略执行点、控制面与隧道/身份绑定（证据状态 `静态摘录`）→ [SASE_SDWAN_ZTNA架构边界.md](../SASE_SDWAN_ZTNA架构边界.md)
- **R-DEEP-118**：堡垒机与 PAM 运维路径（会话录制、凭据代填、命令审计、跳板链与分段绕过条件）（证据状态 `文档核对`）→ [堡垒机与PAM运维路径.md](../堡垒机与PAM运维路径.md)

所有开源文件均按固定提交或分支 HEAD 原样复制，RFC 与官方介绍页 HTML 用 `Invoke-WebRequest` 原样抓取；唯一例外是 `文档/NIST-SP-800-207.html`，它是官方 PDF 的正文纯文本提取快照（文件内已显著注明非原始 HTML）。逐文件 SHA-256 校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。所有第三方材料**独立归档，不并入自写 MIT 内容**。

## freeradius/freeradius-server（R-DEEP-116）

- 来源 URL：https://github.com/FreeRADIUS/freeradius-server （克隆自 `https://github.com/FreeRADIUS/freeradius-server.git`）
- 固定版本与提交：tag `release_3_2_9`，提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`（`git clone --depth 1 --branch release_3_2_9`）
- 许可：主体为 GNU GPL v2（`src/lib` 为 LGPL v2，详见 `freeradius/COPYRIGHT` 第 20–34 行与 `freeradius/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 EAP 默认方法、TLS 版本范围、会话恢复缓存与 `State` 属性生成逻辑；不在真实网络发起 RADIUS 认证或配置弱口令

| 文件（相对本目录） | 用途 |
| --- | --- |
| `freeradius/LICENSE` | GPL v2 许可全文 |
| `freeradius/COPYRIGHT` | 版权归属与各子目录许可证划分（`src/lib` 为 LGPL v2，其余主体 GPL v2） |
| `freeradius/raddb/mods-available/eap` | EAP 模块配置：`default_eap_type = md5`（第 27 行，内层 PEAP 默认 `mschapv2` 见第 992 行），`tls_min_version`/`tls_max_version` 默认 `"1.2"`（第 522–523 行），`cache` 会话缓存默认 `enable = no`、有效期 24 小时、缓存恢复先于 `post-auth` 的注意事项（第 575–609 行）、`store { Tunnel-Private-Group-Id }` 在恢复会话时放入 `session-state`（第 641–654 行） |
| `freeradius/src/main/state.c` | `fr_state_get_vps` 按请求 `State` 属性在内存表中查找并恢复 `session-state` 属性列表，查不到时仅记调试日志不报错（第 605–654 行）；`fr_state_put_vps` 仅在 `Access-Challenge` 生成 16 字节随机 `State`（第 662–694 行） |

## hostapd（git.w1.fi，R-DEEP-116）

- 来源 URL：`https://git.w1.fi/hostap.git`（项目主页与镜像：https://w1.fi/wpa_supplicant/ ）
- 固定提交：`30ea6a94a6b03f76a47ec306fee00dcd92f6216e`（`git clone --depth 1` 默认 HEAD，仓库未标注 release tag）
- 许可：BSD 风格许可（去除广告条款；见 `hostap/COPYING`，其中说明 2012-02-11 起不再采用 BSD/GPLv2 双许可而只保留 BSD 选项）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 802.1X EAPOL、MAC ACL、动态 VLAN 与 RADIUS 属性处理；不启动 AP 或伪造 EAPOL 帧

| 文件（相对本目录） | 用途 |
| --- | --- |
| `hostap/COPYING` | 许可沿革与 BSD 许可选项说明 |
| `hostap/hostapd/hostapd.conf` | 官方注释示例配置：`macaddr_acl=0`（默认非黑名单即放行，第 325–328 行）、`auth_algs=3`（第 342 行）、`ieee8021x=1`（第 1243–1244 行）、`eapol_version` 基于 802.1X-2004 默认 2、MACsec 应为 3（802.1X-2010 定义，第 1246–1254 行）、`use_pae_group_addr` 目的 MAC `01:80:c2:00:00:03` 且要求端口只接一个终端（第 1282–1286 行）、`radius_require_message_authenticator=1` 默认强制且警告关闭风险（第 1789–1799 行）、`dynamic_vlan` 0/1/2 三态含义与 Tunnel 属性说明（第 1817–1828 行） |
| `hostap/src/ap/ieee802_11_auth.c` | MAC ACL 缓存命中直接放行/拒绝（第 277–283 行）、RADIUS 应答 VLAN 解析（第 558–561 行）与合法性校验失败清零 VLAN（第 584–593 行）、`DYNAMIC_VLAN_REQUIRED` 缺 VLAN 时拒绝认证（第 594–596 行） |
| `hostap/src/ap/ieee802_1x.c` | `Access-Accept` 处理中 `dynamic_vlan == DYNAMIC_VLAN_REQUIRED` 且无 VLAN 属性时置 `authFail = true` 并返回 `-1`（第 2030–2037 行）、随后 `ieee802_1x_receive_auth` 在 `ieee802_1x_update_vlan(...) < 0` 时 `break` 跳出 switch，跳过置 `aaaSuccess = true`、密钥下发与会话超时等成功分支（第 2117–2159 行） |

## openziti/ziti-doc（R-DEEP-117）

- 来源 URL：https://github.com/openziti/ziti-doc （克隆自 `https://github.com/openziti/ziti-doc.git`）
- 固定提交：`98ae8b5f19874e1b8b32f19a2208cf332f92e138`（`git clone --depth 1` 默认分支 HEAD）
- 许可：Apache License 2.0（见 `openziti-doc/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：文档静态摘录，核对 OpenZiti Fabric/Edge/SDK/Client 分层、连接加密分层、会话与证书绑定、策略语义与 `intercept.v1` 代理拦截模型；文档中示例域名（如 `acme.example.ziti`）为上游文档原有示例，非真实目标

以下文件路径相对 `openziti-doc/` 的 `docusaurus/docs/learn/` 目录镜像保存：

| 文件（相对本目录） | 用途 |
| --- | --- |
| `openziti-doc/LICENSE` | Apache-2.0 许可全文 |
| `openziti-doc/docusaurus/docs/learn/software-architecture.md` | Fabric/Edge/SDK/Client 四层架构；明确指出仅用 Fabric 自建网状网会“general lack of initiation-side security (i.e., anything can connect)”（第 23–26 行），Edge 层才引入身份、API Session/Session 与访问控制 |
| `openziti-doc/docusaurus/docs/learn/core-concepts/security/overview.md` | 身份、认证器、API Session 与 Session 关系，认证与授权高层流程及 Posture Checks 持续评估说明 |
| `openziti-doc/docusaurus/docs/learn/core-concepts/security/connection-security.md` | 五类连接安全机制：`control`/`link`/`edge` 为 mTLS 1.2+，`controller APIs` 为 TLS/mTLS 1.2+，`service` 数据通过 libsodium 非对称公私密钥做端到端加密（第 6–15 行）；`edge` 连接必须同时具备有效 API Session token 与关联该 API Session 的 X.509 证书（第 46–60 行） |
| `openziti-doc/docusaurus/docs/learn/core-concepts/security/sessions.md` | 移除 API Session 会连带删除其创建的 Session，移除 Session 会终止使用该 Session token 的现有连接并阻止新建连接（第 200–203 行）；旧式 API Session 超时默认 30 分钟且 OIDC access token 寿命独立（默认 30 分钟，第 211–227 行） |
| `openziti-doc/docusaurus/docs/learn/core-concepts/security/authorization/policies/overview.mdx` | Dial 与 Bind 服务策略分离（授权访问与授权提供服务）；Service Policy、Edge Router Policy、Service Edge Router Policy 三类策略；角色属性、`@id` 直列、`#all` 特殊标签、`allOf`/`anyOf` 语义及任何语义下显式 `@id` 都会被包含的规则；三类策略至少各需一条流量才能通过的默认拒绝说明 |
| `openziti-doc/docusaurus/docs/learn/core-concepts/config-store/config-type-intercept-v1.md` | `intercept.v1` 配置使 OpenZiti tunneler 作为特定服务的拦截代理并充当 DNS 名称服务器（第 3–9 行），按 `addresses`（域名/通配符/IP 段）、`portRanges` 与 `protocols` 拦截本地出向流量（第 28–49 行） |

## apache/guacamole-server（R-DEEP-118）

- 来源 URL：https://github.com/apache/guacamole-server （克隆自 `https://github.com/apache/guacamole-server.git`）
- 固定版本与提交：tag `1.6.0`，提交 `1f664e08feae6e7d15d8146b78acab2e6fb470ae`（`git clone --depth 1 --branch 1.6.0`）
- 许可：Apache License 2.0（见 `guacamole-server/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对堡垒机 SSH 凭据代填与屏幕录制实现边界；不部署公网堡垒机或录制他人会话

| 文件（相对本目录） | 用途 |
| --- | --- |
| `guacamole-server/LICENSE` | Apache-2.0 许可全文 |
| `guacamole-server/src/protocols/ssh/ssh.c` | SSH 会话密码来自 `settings->password` 时调用 `guac_common_ssh_user_set_password` 注入凭据（第 166–169 行，密码由服务端配置下发而非用户输入）；若配置了 `recording_path` 则调用 `guac_recording_create`（第 279–290 行），未检查其返回 NULL（创建失败仅记日志、会话继续） |
| `guacamole-server/src/common-ssh/user.c` | `guac_common_ssh_user_set_password` 释放旧密码字符串并用 `guac_strdup` 保存新值（第 57–64 行），凭据以内存字符串形式常驻 SSH 用户结构体直至销毁（第 50 行 `guac_mem_free(user->password)`） |
| `guacamole-server/src/libguac/recording.c` | 录制文件以 `O_CREAT \| O_WRONLY \| O_EXCL` 创建、权限 `S_IRUSR \| S_IWUSR \| S_IRGRP`（060 组读，第 77–82 行）并加 POSIX 写锁（第 115–130 行）；录制创建失败返回 NULL 并记 `GUAC_LOG_ERROR`（第 146–160 行）；仅在 `include_output` 时用 `guac_socket_tee` 包装发往客户端的 socket（第 180–183 行）；`include_keys` 决定是否记录按键事件（`guac_recording_report_key`） |
| `guacamole-server/src/libguac/socket-tee.c` | 写处理函数先把数据写到 secondary（录制文件）socket 且**忽略返回结果**（第 93–94 行注释 `ignoring result`），再写 primary socket 并只根据 primary 的结果返回成功或失败（第 96–101 行）——录制写入中途出错不会阻断会话 |

## sudo-project/sudo（R-DEEP-118）

- 来源 URL：https://github.com/sudo-project/sudo （克隆自 `https://github.com/sudo-project/sudo.git`）
- 固定版本与提交：tag `SUDO_1_9_16`（对应 sudo 1.9.16），提交 `c1a6140608d591b6992c6f8674ee2ce684a0481a`（`git clone --depth 1 --branch SUDO_1_9_16`）
- 许可：sudo 自有宽松许可（ISC/BSD 风格，`LICENSE.md`；`sudoreplay.c` 文件头标 `SPDX-License-Identifier: ISC`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 sudoers 事件日志与 I/O 日志默认值、`TSID` 关联字段、I/O 插件出错禁用回调逻辑和 `sudoreplay` 过滤表达式；本机未执行 sudo 命令

| 文件（相对本目录） | 用途 |
| --- | --- |
| `sudo/LICENSE.md` | sudo 许可全文 |
| `sudo/docs/sudoers.man.in` | sudoers 手册：`NOLOG_INPUT`/`NOLOG_OUTPUT` 命令标签覆盖全局设置（第 1895–1898、1975–1986 行）；`log_passwords` 用 `passprompt_regex` 正则匹配提示符把密码替换为 `*`，但程序回显字符（如 `pwfeedback`）时只替换第一个字符，且默认开启（第 2977–3010 行）；`log_input` 与 `log_output` 均默认 `off`（第 3221–3250 行）；`EVENT LOGGING` 字段格式含 `TSID=logid` 关联 I/O 日志（第 6045–6086 行） |
| `sudo/lib/eventlog/eventlog.c` | `new_logline` 生成事件日志：TSID 来源优先取会话 ID（`sessid`）否则取 `iolog_file`（第 106–119 行），非空时输出 `TSID=%s` 字段（第 181–182 行） |
| `sudo/src/exec_iolog.c` | 执行期 I/O 回调分发到已加载 I/O 插件（如 sudoers I/O 插件）：若 `plugin->u.io->log_stdin` 返回非零，**将插件的 `log_stdin` 回调置 NULL 禁用**并记录 `audit_error`/`audit_reject`（第 341–365 行；`log_ttyin` 同理见第 310–325 行），后续输入不再经过该插件日志方法 |
| `sudo/plugins/sudoers/sudoreplay.c` | 离线回放工具：`-l` 列出会话 ID 且可接搜索表达式（`user`、`runas`、`host`、`cwd`、`command`、`tty`、`fromdate`、`todate` 等，`parse_expr` 第 1193–1275 行），`-f` 过滤显示的 I/O 类型（`filter` 选项定义第 159 行，帮助文本第 1701–1703 行） |

## 官方文档与 RFC 快照（R-DEEP-116 / 117 / 118）

于 2026-12-24 抓取，**独立归档，不并入自写 MIT 内容**。

| 文件（相对本目录） | 原始 URL | 许可与说明 | 服务的条目 |
| --- | --- | --- | --- |
| `文档/RFC3580.html` | https://www.rfc-editor.org/rfc/rfc3580.html | IETF Trust；IEEE 802.1X RADIUS 用法（Informational，2003）：`Called-Station-Id`/`Calling-Station-Id` 大写 ASCII MAC 加 `-` 分隔（第 634–647 行），`EAP-Message`（第 697–704 行），`Message-Authenticator` MUST（第 706–710 行），VLAN 三属性 `Tunnel-Type=VLAN (13)`、`Tunnel-Medium-Type=802`、`Tunnel-Private-Group-ID=VLANID`、VLANID 范围 1–4094 编码为字符串、Tag 单隧道 SHOULD 为 `0x00`（§3.31 第 757–798 行） | R-DEEP-116 |
| `文档/RFC2868.html` | https://www.rfc-editor.org/rfc/rfc2868.html | IETF Trust；RADIUS 隧道属性：同一隧道的多个属性 Tag 一致原则与多隧道为候选备选关系（第 65–79 行）、`Tunnel-Type` Type 64 长度恒 6（第 129–132 行）、`Tag` 有效值 `0x01`–`0x1F`、不用时 MUST 为 `0x00`（第 137–138 行）、`Tunnel-Medium-Type` Type 65 且 `6` 对应 `802`（第 193、214 行）、`Tunnel-Private-Group-ID` Type 81（第 519–536 行，注意 Tag >0x1F 时该字节被视为 String 首字节） | R-DEEP-116 |
| `文档/RFC2865.html` | https://www.rfc-editor.org/rfc/rfc2865.html | IETF Trust；RADIUS 基础属性：User-Name、Reply-Message（§5.18 第 2247 行）、Called-Station-Id（§5.30 第 2775 行）、Calling-Station-Id（§5.31 第 2822 行） | R-DEEP-116 |
| `文档/RFC3579.html` | https://www.rfc-editor.org/rfc/rfc3579.html | IETF Trust；RADIUS 承载 EAP：`EAP-Message`（§3.1 第 785 行起）与 `Message-Authenticator`（§3.2 第 872 行起） | R-DEEP-116 |
| `文档/RFC5216.html` | https://www.rfc-editor.org/rfc/rfc5216.html | IETF Trust；EAP-TLS：基于证书的双向认证与密钥导出（第 22–25 行），认证端（NAS/AP）可作为透传把 EAP 转发给后端认证服务器（§2.1 第 187–192 行），EAP-Response/Identity 可与客户端证书身份不同（§2.2 第 879–881 行） | R-DEEP-116 |
| `文档/RFC9190.html` | https://www.rfc-editor.org/rfc/rfc9190.html | IETF Trust；EAP-TLS 1.3：TLS 1.3 下 Early Data MUST NOT、Post-handshake authentication MUST NOT（第 1510–1512 行），TLS 导出器标签 `EXPORTER_EAP_TLS_Key_Material` 与 `EXPORTER_EAP_TLS_Method-Id`（第 2108–2112 行），§5.4 要求验证证书链所有证书（除信任锚外）的吊销状态（第 2305–2315 行） | R-DEEP-116 |
| `文档/RFC4253.html` | https://www.rfc-editor.org/rfc/rfc4253.html | IETF Trust；SSH 传输层协议（加密与完整性信道、消息编号与会话信道帧封装，第 177–182、355 行），32 页全文完整 | R-DEEP-118 |
| `文档/RFC4254.html` | https://www.rfc-editor.org/rfc/rfc4254.html | IETF Trust；SSH 连接协议：`forwarded-tcpip`（第 960 行）与 `direct-tcpip`（第 980 行）通道类型定义，`ProxyJump`/跳板端口转发的协议基础 | R-DEEP-118 |
| `文档/NIST-SP-800-207.html` | https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-207.pdf | NIST 官方出版物（2020-08，SP 800-207 *Zero Trust Architecture*，DOI https://doi.org/10.6028/NIST.SP.800-207），NIST 政府作品不受美国版权保护，第三方图示权利以原文为准。**说明**：由官方 PDF（966,908 字节，59 个 PDF 页）用 pypdf 逐页提取正文生成纯文本 HTML 快照（非原始网页，页码标记 `===== PDF PAGE n =====`）；官方 HTML 介绍页另存为 `文档/nist-sp800-207-page.html`（原始 URL https://csrc.nist.gov/pubs/sp/800/207/final ，49,858 字节） | R-DEEP-117 |
| `文档/csa-sdp-v1.html` | https://cloudsecurityalliance.org/artifacts/sdp-specification-v1-0/ | Cloud Security Alliance SDP Specification 1.0 官方落地页原始 HTML（未改写，73,313 字节） | R-DEEP-117 |

## 未取得或未归档全文的材料（如实说明）

- **CSA SDP Specification 1.0（2014-04，28 页 PDF）**：官方 PDF 下载地址 `https://cloudsecurityalliance.org/download/artifacts/sdp-specification-v1-0` 已于 2026-12-24 成功下载核对（1,012,484 字节），但**PDF 全文未归档**。原因：原 PDF 第 2 页版权声明写明 “All rights reserved” 且条件为 “(a) the Document may be used solely for your personal, informational, non-commercial use; (b) the Document may not be modified or altered in any way; (c) the Document may not be redistributed”，同时又注明允许按美国版权法 Fair Use 条款署名摘录（“You may quote portions of the Document as permitted by the Fair Use provisions of the United States Copyright Act, provided that you attribute the portions to the Cloud Security Alliance Software Defined Perimeter Specification 1.0 (2014)”）。（PDF 第 28 页另有模板性字样 “Distribution of this memo is unlimited”，两处表述不一致，本库从严处理。）因此本目录只保存未改动的官方介绍页 HTML `文档/csa-sdp-v1.html`，正文中仅作少量署名短摘录并标注 PDF 页码与官方下载 URL，不复制 PDF 全文或生成全文转换稿。
- **IEEE Std 802.1X-2020 标准全文**：**上游原文未取得**。IEEE 标准全文为付费出版，2026-12-24 尝试以 `Invoke-WebRequest` 抓取官方产品页 `https://standards.ieee.org/ieee/802.1X/7183/` 返回 `HTTP 403 Forbidden`。因此 R-DEEP-116 不虚构 802.1X-2020 条款编号，只引用 hostapd 源码注释中明确提到的版本基线（`hostapd.conf` 第 1247–1253 行：实现基于 802.1X-2004，MACsec 时 EAPOL v3 定义于 802.1X-2010）及公开 RFC（5216/9190/3580/2868/2865）做交叉核对。
- **CSA SASE 框架与厂商 SASE 实现文档**：SASE 是架构融合概念（将 SD-WAN、SWG、CASB、ZTNA 等按统一云交付与身份驱动策略组合），并非单一 IETF 协议标准；未找到可免费原样再分发的单一“CSA SASE 标准全文”。本文以 NIST SP 800-207（逻辑组件、PE/PA/PEP、控制面/数据面分离）+ CSA SDP 1.0（零信任接入的 AH 默认丢弃、SPA 与双向 TLS 工作流，短摘录）+ OpenZiti 开源实现文档为可核验锚点，厂商私有 SASE PoP、SD-WAN 隧道编排 CLI/API 细节标记为「写卡时核对」。

## 同库复用原件（OpenSSH，R-DEEP-118 未重复复制）

跳板链、客户端 `ProxyJump`/`ProxyCommand` 与 `sshd` 侧 `ForceCommand`/`AllowTcpForwarding`/`PermitOpen` 的原件复用同库已归档的 OpenSSH（tag `V_10_6_P2`，提交 `d449e662b6b8b8cb20e852d8084c269af1c5e8f1`，BSD 系列许可），原始出处说明见 [OpenSSH 认证通道与权限隔离边界/上游原文/README.md)](../../../远程访问/OpenSSH认证通道与权限隔离边界/上游原文/README.md)：

- [ssh.c)](../../../远程访问/OpenSSH认证通道与权限隔离边界/上游原文/openssh-V_10_6_P2/ssh.c)（`ProxyJump` 生成隐式 `ProxyCommand` 的源码）
- [readconf.c)](../../../远程访问/OpenSSH认证通道与权限隔离边界/上游原文/openssh-V_10_6_P2/readconf.c)（`proxycommand`、`proxyjump` 配置项解析）
- [servconf.c)](../../../远程访问/OpenSSH认证通道与权限隔离边界/上游原文/openssh-V_10_6_P2/servconf.c)（`ForceCommand` 服务端解析）
- [session.c)](../../../远程访问/OpenSSH认证通道与权限隔离边界/上游原文/openssh-V_10_6_P2/session.c)（`adm_forced_command` 覆盖、`permitopen` 限制与会话启动日志）
- [LICENCE)](../../../远程访问/OpenSSH认证通道与权限隔离边界/上游原文/openssh-V_10_6_P2/LICENCE)（OpenSSH 许可文本）
