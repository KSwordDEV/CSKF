# 上游原文清单（路由协议安全）

取得时间：2026-12-24。所有文件均为按固定提交或 RFC 官方页面复制的原文，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## NLnetLabs/routinator

- 来源 URL：https://github.com/NLnetLabs/routinator
- 固定提交：`dca02552cfdde601ff81b3ec00b484002e7e1962`（`git clone --depth 1`）
- 许可：BSD 3-Clause（Copyright (c) 2018, NLnet Labs，见 `routinator/LICENSE`）
- 适用条件：仅静态核对 RPKI 校验器配置默认值、ROV 状态计算与 RTR/HTTP 监听边界；不在生产网络开放监听，不向外部 RPKI 仓库发起真实同步

| 文件（相对本目录） | 用途 |
| --- | --- |
| `routinator/LICENSE` | BSD 3-Clause 许可全文 |
| `routinator/README.md` | 项目定位：RPKI Relying Party、内置 RTR 服务器与多格式输出 |
| `routinator/etc/routinator.conf.example` | 全量 TOML 配置示例：`repository-dir`、`strict`、`stale`、`rtr-listen`、`http-listen`、`refresh`/`retry`/`expire` |
| `routinator/etc/routinator.conf.system-service` | 系统服务最小配置：`rtr-listen = ["127.0.0.1:3323"]`、`http-listen = ["127.0.0.1:8323"]` |
| `routinator/src/config.rs` | 配置结构、默认值与 TOML 解析（`DEFAULT_STRICT`、`DEFAULT_STALE_POLICY`、`DEFAULT_RTR_TCP_KEEPALIVE` 等） |
| `routinator/src/validity.rs` | `RouteValidity`/`RouteState`：按 VRP 计算 `Valid`/`Invalid`/`NotFound` |

## RIPE-NCC/rpki-validator-3

- 来源 URL：https://github.com/RIPE-NCC/rpki-validator-3
- 固定提交：`41f6fd719793ba2ded8b0dedd318d51b83ac9583`（`git clone --depth 1 --filter=blob:none --sparse`）
- 许可：BSD 3-Clause（Copyright (c) 2010-2018 RIPE NCC，见 `ripe-validator/LICENSE.txt`）
- 适用条件：仅作历史配置对照；上游 README 已声明自 2021-07-01 起停止维护并建议迁移到 Routinator 等替代实现

| 文件（相对本目录） | 用途 |
| --- | --- |
| `ripe-validator/LICENSE.txt` | BSD 许可证全文 |
| `ripe-validator/README.md` | 3.2 版本变更、停止维护公告与替代校验器清单 |
| `ripe-validator/rpki-validator/src/main/resources/application.properties` | 校验器端口 9176、数据路径、TAL 目录、严格校验 `rpki.validator.strict-validation=true`、RRDP/rsync 开关 |
| `ripe-validator/rpki-rtr-server/src/main/resources/application.properties` | RTR 端口 8323、监听地址 `localhost`、默认 `refresh`/`retry`/`expire` 与 RTR 客户端连接约束 |

## acassen/keepalived（R-DEEP-109 新增）

- 来源 URL：https://github.com/acassen/keepalived
- 固定提交：`2500776e1fe4167cbe92c08fd9e8bef6b1412174`（`git clone --depth 1`，仓库内源码根目录为 `keepalived/`）
- 取得时间：2026-12-24
- 许可：GNU General Public License v2（见 `keepalived/COPYING`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 VRRPv2/v3 报文处理、TTL/校验和、抢占定时器、HMAC/AH 扩展与配置指令；示例认证口令一律用占位符，不在未授权二层网络启动守护进程

| 文件（相对本目录） | 用途 |
| --- | --- |
| `keepalived/COPYING` | GNU GPL v2 许可全文 |
| `keepalived/keepalived/include/vrrp.h` | VRRP 组播地址 `224.0.0.18`/`ff02::12`、优先级 255/100/0、`VRRP_AUTH_*` 条件编译宏与定时器宏 |
| `keepalived/keepalived/vrrp/vrrp.c` | VRRP 报文接收校验：组播 TTL/HL=255 检查、版本检查、AH/HMAC 认证检查、Master/Backup 状态机与抢占处理 |
| `keepalived/keepalived/vrrp/vrrp_parser.c` | `virtual_router_id`、`priority`、`advert_int`、`nopreempt`、`preempt_delay`、`auth_type`、`auth_pass` 等配置关键字解析 |
| `keepalived/keepalived/vrrp/vrrp_vmac.c` | VMAC 前缀 `00:00:5e:00:01:xx` / `00:00:5e:00:02:xx` 与链路本地地址构造 |
| `keepalived/keepalived/core/main.c` | 命令行选项 `-f/--use-file`、`-t/--config-test` 定义与配置自检退出逻辑 |

## scapy（R-DEEP-109 新增）

- 来源 URL：https://github.com/secdev/scapy
- 固定提交：`2c5f2d326c8be8ec1923be3143c378dc91057c67`（`git clone --depth 1`）
- 取得时间：2026-12-24
- 许可：GNU General Public License v2（见 `scapy/LICENSE`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态核对 HSRPv1/v2 与 VRRPv2/v3 字段布局、认证 TLV、端口和组播地址绑定；不用于向真实网络构造或发送抢占报文

| 文件（相对本目录） | 用途 |
| --- | --- |
| `scapy/LICENSE` | GNU GPL v2 许可全文 |
| `scapy/scapy/layers/hsrp.py` | HSRPv1/v2 字段、状态枚举、MD5/文本认证 TLV、UDP 1985/2029 端口与 `224.0.0.2`/`224.0.0.102`/`ff02::66` 绑定 |
| `scapy/scapy/layers/vrrp.py` | VRRPv2/VRRPv3 报文字段（vrid、priority、ipcount、addrlist）与协议号 112 绑定 |

## IETF RFC 官方 HTML 快照

于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，许可见 RFC 文档版权条款（IETF Trust），独立归档，不并入自写 MIT 内容。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC5798.html` | https://www.rfc-editor.org/rfc/rfc5798.html | VRRPv3：224.0.0.18/ff02::12、TTL/HL=255、VRID、优先级、Skew_Time、抢占状态机与第 9 节取消带内认证的理由 |
| `文档/RFC2281.html` | https://www.rfc-editor.org/rfc/rfc2281.html | HSRP v1：UDP/1985、224.0.0.2 TTL 1、Hello/Coup/Resign、状态值、8 字节明文认证、`00-00-0C-07-AC-XX` 虚拟 MAC、禁用 ICMP 重定向与第 7 节安全声明 |
| `文档/RFC4271.html` | https://www.rfc-editor.org/rfc/rfc4271.html | BGP-4：路径属性、决策过程与路由选择 |
| `文档/RFC2385.html` | https://www.rfc-editor.org/rfc/rfc2385.html | BGP 会话 TCP MD5 签名选项 |
| `文档/RFC5925.html` | https://www.rfc-editor.org/rfc/rfc5925.html | TCP Authentication Option（TCP-AO） |
| `文档/RFC6480.html` | https://www.rfc-editor.org/rfc/rfc6480.html | RPKI 架构与签名路由对象 |
| `文档/RFC6811.html` | https://www.rfc-editor.org/rfc/rfc6811.html | BGP 前缀源验证（ROV）与 VRP 定义 |
| `文档/RFC6810.html` | https://www.rfc-editor.org/rfc/rfc6810.html | RPKI 到路由器协议 v0 |
| `文档/RFC8210.html` | https://www.rfc-editor.org/rfc/rfc8210.html | RPKI 到路由器协议 v1（更新 RFC 6810） |
| `文档/RFC2328.html` | https://www.rfc-editor.org/rfc/rfc2328.html | OSPFv2：包头、LSA、泛洪、认证附录 D |
| `文档/RFC5340.html` | https://www.rfc-editor.org/rfc/rfc5340.html | OSPFv3：认证改为 IPsec、LSA 与 LSDB 变化 |
| `文档/RFC1142.html` | https://www.rfc-editor.org/rfc/rfc1142.html | OSI IS-IS 域内路由协议（历史文本） |
| `文档/RFC5308.html` | https://www.rfc-editor.org/rfc/rfc5308.html | 使用 IS-IS 路由 IPv6（非认证规范） |
| `文档/RFC5304.html` | https://www.rfc-editor.org/rfc/rfc5304.html | IS-IS HMAC-MD5 认证（TLV 10） |
| `文档/RFC5310.html` | https://www.rfc-editor.org/rfc/rfc5310.html | IS-IS 通用加密认证（Key ID 与 SA） |
| `文档/RFC7166.html` | https://www.rfc-editor.org/rfc/rfc7166.html | OSPFv3 认证尾部（Authentication Trailer） |

核对说明：批次条目列出的 RFC 8218 经核对为 MP-OLSRv2（MANET 多路径 OLSRv2 扩展），与 RPKI/ROV 无关，未归档；RPKI 到路由器协议以 RFC 6810/8210 为准。批次列出的 RFC 5308 为 IPv6 路由扩展，IS-IS 认证以 RFC 5304/5310 为准。
