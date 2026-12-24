# 上游原文清单（管理面与 AAA）

取得时间：2026-12-24。所有文件均为按固定提交、固定 tag 或 RFC 官方页面复制的原文，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## openconfig/gnmi

- 来源 URL：https://github.com/openconfig/gnmi
- 固定提交：`a4e40e60426e5b30ce29fd8115809d2dbe47584f`（`git clone --depth 1`）
- 许可：Apache License 2.0（见 `gnmi/LICENSE`）
- 适用条件：仅静态核对 gNMI service、RPC 与 `Path`/`TypedValue`/`Encoding` 字段定义；不连接真实设备或写入数据

| 文件（相对本目录） | 用途 |
| --- | --- |
| `gnmi/LICENSE` | Apache 2.0 许可全文 |
| `gnmi/README.md` | gNMI 仓库范围与客户端入口说明 |
| `gnmi/proto/gnmi/gnmi.proto` | `service gNMI`、`Get`/`Set`/`Subscribe`/`Capabilities`、`Path`、`TypedValue`、`Encoding` 定义；`gnmi_service` 标注 `0.10.0` |

## FreeRADIUS/freeradius-server（3.2 分支）

- 来源 URL：https://github.com/FreeRADIUS/freeradius-server
- 固定 tag：`release_3_2_9`，提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`（`git clone --depth 1 --branch release_3_2_9 --filter=blob:none --sparse`）
- 许可：GNU General Public License v2（见 `freeradius/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态摘录 RADIUS 客户端、虚拟服务器与安全配置；不部署示例共享密钥 `testing123`，不向任何真实网络发送 RADIUS 报文

| 文件（相对本目录） | 用途 |
| --- | --- |
| `freeradius/LICENSE` | GNU GPL v2 许可全文 |
| `freeradius/raddb/clients.conf` | 客户端 `ipaddr`、`secret`、`require_message_authenticator` 等配置与安全说明（含测试密钥，仅作格式引用） |
| `freeradius/raddb/sites-available/default` | 默认虚拟服务器 `authorize`/`authenticate`/`accounting` 策略 |
| `freeradius/raddb/radiusd.conf.in` | `security` 段：`max_attributes`、`reject_delay`、`require_message_authenticator` 等 |
| `freeradius/raddb/mods-config/files/authorize` | 本地用户/策略授权文件示例 |

## facebook/tac_plus

- 来源 URL：https://github.com/facebook/tac_plus
- 固定提交：`cb2cf71397c79ee5f9c6838f1bf3786b968afcec`（`git clone --depth 1`），目录 `tacacs-F4.0.4.28`
- 许可：MIT License（见 `tac_plus/LICENSE`）
- 适用条件：仅静态核对 TACACS+ 配置指令与报文构造；示例中的客户端地址、密钥一律替换为占位符，不连接真实网络设备

| 文件（相对本目录） | 用途 |
| --- | --- |
| `tac_plus/LICENSE` | MIT 许可全文 |
| `tac_plus/config.c` | 配置语法与 `host`/`key`/`user`/`acl`/`accounting` 解析入口 |
| `tac_plus/packet.c` | TACACS+ 包头与报文体封装 |
| `tac_plus/tac_plus.conf.5.in` | `host`、`key`、`acl`、`default authentication` 等指令说明 |

## IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，许可见 RFC 文档版权条款（IETF Trust），独立归档，不并入自写 MIT 内容。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC6241.html` | https://www.rfc-editor.org/rfc/rfc6241.html | NETCONF 协议层、`<rpc>`、`<get-config>`、能力与安全传输要求 |
| `文档/RFC6242.html` | https://www.rfc-editor.org/rfc/rfc6242.html | NETCONF over SSH：端口 830、`netconf` 子系统、分帧与能力交换 |
| `文档/RFC7950.html` | https://www.rfc-editor.org/rfc/rfc7950.html | YANG 1.1 数据建模语言 |
| `文档/RFC8040.html` | https://www.rfc-editor.org/rfc/rfc8040.html | RESTCONF：资源、HTTP 方法、媒体类型、TLS 要求与错误响应 |
| `文档/RFC8907.html` | https://www.rfc-editor.org/rfc/rfc8907.html | TACACS+：12 字节包头、报文类型、认证/授权/计费与安全考虑 |
| `文档/RFC2865.html` | https://www.rfc-editor.org/rfc/rfc2865.html | RADIUS：UDP/1812、报文格式、属性与 Access-* 流程 |
| `文档/RFC3579.html` | https://www.rfc-editor.org/rfc/rfc3579.html | RADIUS/EAP：`EAP-Message` 与 `Message-Authenticator` |
| `文档/RFC5080.html` | https://www.rfc-editor.org/rfc/rfc5080.html | RADIUS 实现问题与修正：会话、代理与验证细节 |
| `文档/RFC3414.html` | https://www.rfc-editor.org/rfc/rfc3414.html | RFC 3414（2002-12，Standards Track）：USM 消息格式、权威引擎、防重放与 150 秒时间窗 |
| `文档/RFC3415.html` | https://www.rfc-editor.org/rfc/rfc3415.html | RFC 3415（2002-12，Standards Track）：VACM 表项、isAccessAllowed 判定与默认视图 |

## net-snmp（SNMPv3 USM / VACM 实现源码）

- 来源 URL：https://github.com/net-snmp/net-snmp
- 固定提交：`8b28ce6bb7b9a4f3ad2e821e4fc7dce420f14ab1`（`git clone --depth 1`）
- 许可：net-snmp 多段版权声明（CMU/UCD BSD-like 等，见 `net-snmp/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 engineID 生成、USM 时间窗与 VACM 视图匹配逻辑；不编译、不运行、不包含可用凭据

| 文件（相对本目录） | 用途 |
| --- | --- |
| `net-snmp/COPYING` | 多段版权与许可声明 |
| `net-snmp/snmpv3.c` | `setup_engineID()`、`engineBoots` 与 `engineID` 配置变量 |
| `net-snmp/snmpusm.c` | `usm_generate_out_msg()`、`usm_parse_security_parameters()`、`usm_check_and_update_timeliness()`、`usm_check_secLevel_vs_protocols()` |
| `net-snmp/vacm.c` | `netsnmp_view_subtree_check()`、`netsnmp_view_get()`、`netsnmp_vacm_simple_usm_add()` |
| `net-snmp/snmpusm.h` | `USM_TIME_WINDOW` 常量定义（150 秒） |
