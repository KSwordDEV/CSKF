# 网络基础设施攻击面命令卡

本目录按 RED-HANDOFF 第十节拆分出的 R-NET-01..03 场景卡：一张卡对应一个服务或检查对象的一个动作，覆盖管理面（SNMP/端口/HTTP）、代理与 VPN 隧道、DNS 与 IPv6。命令使用占位符，不含真实设备地址、域名、凭据或运行记录。

## 索引

| 编号 | 场景卡 | 服务与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-NET-01 | [SNMP系统信息读取.md](SNMP系统信息读取.md) | SNMP社区读取/v3 读取系统信息、authPriv 加密认证与超时重试、snmpset 类型与退出码、snmp-check 参数边界 | 靶场实测（原卡）；文档核对（R-KALI-150 补写） |
| R-NET-01 | [管理端口开放探测.md](管理端口开放探测.md) | nmap：TCP/UDP 管理端口状态 | 靶场实测 |
| R-NET-01 | [管理面HTTP响应与标题检查.md](管理面HTTP响应与标题检查.md) | HTTP 管理面：响应头、标题与版本识别 | 靶场实测 |
| R-NET-02 | [代理环境与proxychains链检查.md](代理环境与proxychains链检查.md) | 代理链：环境变量、配置与转发验证 | 靶场实测 |
| R-NET-02 | [HTTP中间人代理连通性检查.md](HTTP中间人代理连通性检查.md) | mitmproxy：HTTP/HTTPS 拦截与失败判读 | 靶场实测 |
| R-NET-02 | [WireGuard配置与接口检查.md](WireGuard配置与接口检查.md) | WireGuard：密钥、配置、启动与接口状态 | 靶场实测 |
| R-NET-02 | [OpenVPN配置与连通性检查.md](OpenVPN配置与连通性检查.md) | 静态密钥/TLS 启动；`--version`/`--show-ciphers`、`--auth-user-pass`/`--auth-nocache`、`--status` 与自检 | 靶场实测；口令认证/自检为文档核对 |
| R-NET-02 | [VPN接口与路由痕迹检查.md](VPN接口与路由痕迹检查.md) | 本机网络栈：隧道接口、路由、DNS 与套接字 | 靶场实测 |
| R-NET-03 | [DNS资源记录查询.md](DNS资源记录查询.md) | DNS：常见 RR、版本绑定与递归状态 | 靶场实测 |
| R-NET-03 | [DNS区域传送与子域枚举.md](DNS区域传送与子域枚举.md) | DNS：AXFR、字典枚举与 PTR | 靶场实测 |
| R-NET-03 | [DNSSEC链与信任锚验证.md](DNSSEC链与信任锚验证.md) | DNSSEC：签名/DS 与 delv 信任链校验 | 靶场实测 |
| R-NET-03 | [DNS动态更新检查.md](DNS动态更新检查.md) | DNS：nsupdate 无密钥/TSIG 更新判读 | 靶场实测 |
| R-NET-03 | [IPv6地址路由与连通性检查.md](IPv6地址路由与连通性检查.md) | IPv6：地址、路由、邻居、监听与连通性 | 靶场实测 |
| R-KALI-161 | [RDP安全层探测.md](RDP安全层探测.md) | RDP：安全层/加密等级枚举、NLA 主机信息与 rdp-sec-check 参数边界 | 文档核对 |
| R-NET-03 | [IPv6地址路由与连通性检查.md](IPv6地址路由与连通性检查.md) | IPv6：地址、路由、邻居、监听与连通性；补写 nmap IPv6 全端口/服务扫描、traceroute6、ping6 -I 与 AAAA 解析 | 靶场实测（原卡）；文档核对（R-KALI-018 补写） |
| R-KALI-162 | [IKE服务识别.md](IKE服务识别.md) | IPsec/IKE：UDP 500/4500 探测、Main/Aggressive/IKEv2 握手与 PSK 参数边界 | 文档核对 |
| R-KALI-163 | [DHCP与NTP客户端探测.md](DHCP与NTP客户端探测.md) | DHCP：dhcping 请求/通知探测；NTP：ntpdate/ntpq/chronyc 时间偏差与源状态 | 文档核对 |

## 判读要点

- SNMP 符号 OID 依赖本机 MIB 文件，缺 MIB 时直接改用数字 OID；错误社区串通常表现为超时而非明确拒绝。
- 配置了管理面的 HTTP 响应可能有多行 `Server` 头，版本识别结果需以页面标题和登录页特征交叉验证。
- proxychains 的 `strict_chain` 与 `proxy_dns` 决定 DNS 是否走代理解析；代理链失败时看 `socket error or timeout`。
- mitmproxy 拦截 HTTPS 时客户端需信任其 CA，且上游自签证书会导致 502；`--proxy-insecure` 只影响客户端到代理/目标的校验分支，需区分状态码 `000` 与 `502`。
- VPN 静态密钥模式在 OpenVPN 2.7 属于弃用路径，配置缺少 `allow-deprecated-insecure-static-crypto`、cipher 不一致或客户端未设 `nobind` 会直接失败。
- DNS 泛解析会让不存在的子域也返回同一 IP；枚举前先用随机名字确认并过滤。AXFR 需要 TCP 53 且被服务器允许。
- DNSSEC 验证依赖信任锚文件；`delv` 未加载锚显示 `No trusted keys were loaded`，锚错误显示 `broken trust chain`。
- IPv6 只有 link-local 路由时访问文档/公网地址会得到 `Network is unreachable`；目标是否监听 `[::]` 可用 `ss` 与 `nmap -6` 核对。
- IPv6 全端口 SYN 扫描需 root/CAP_NET_RAW 且要单独授权；link-local 目标要带 `%<IFACE>`，`traceroute6` 只显示部分跳不等于单跳。
- IKE 服务 UDP 扫描常为 `open|filtered`；`ike-scan` 汇总 `returned notify > 0` 已证明有 IKE 应答，`returned handshake` 为 0 与退出码 0 都不能单独判死；`-M` 是多行排版而非 Main Mode，`-P` 文件名必须紧贴选项或用 `--pskcrack=`。
- RDP 安全层探测在 Nmap 非调试模式下只显示成功项；Kali 7.993 的 `nselib/rdp.lua` 仍带“把解析结果当函数调用”的 `pcall` 旧写法，`rdp-enum-encryption` 可能只输出错误文本，需先核对脚本或用 `rdp-sec-check` 取得同一组结论。
- `dhcping` 只校验应答来源 IP，同服务器返回的 DHCPNAK 也会显示 `Got answer from`；Kali 的 `ntpdate` 是 `ntpdig` shim，输出单行 offset 且 `-p/-o/-e` 已不支持，`ntpq` 依赖 mode 6 而 chrony 目标只能接受 `chronyc`。

## 相关目录

- 上级：[网络基础设施攻击面](../README.md)、[网络流量 目录](../../README.md)
- 同方向：[协议命令卡](../../协议命令卡/README.md)、[DNS解析](../../DNS解析/README.md)、[隧道与VPN](../隧道与VPN/README.md)
- 机制与检测：[横向移动机制](../../网络与内网移动/横向移动机制/README.md)、[控制通道与远程任务](../../控制通道与远程任务/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；命令依据隔离靶场中 NET-SNMP、Nmap、curl、proxychains-ng、mitmproxy、WireGuard、OpenVPN、BIND 9 等工具的实测输出整理。
- `IKE服务识别.md` 为文档核对补写（项目补写文字 MIT）：依据 ike-scan 1.9.5 源码与 `--help`、Kali `ike-scan` 1.9.5-2 包信息、nmap v7.991 `ike-version.nse`/`shortport.lua`/`nmap-services` 核对，未在本靶场运行；ike-scan 源码许可为 GPL-3.0-or-later（附 OpenSSL 链接例外），Nmap 脚本按 Nmap 上游许可。
- `RDP安全层探测.md` 为文档核对补写（项目补写文字 MIT）：依据 Kali `nmap-common 7.993+dfsg-1kali1` 包内 `rdp.lua`/`rdp-enum-encryption.nse`/`rdp-ntlm-info.nse`、Nmap `v7.992` 与 master `843b78e` 修复提交、`rdp-sec-check 0.9-beta`（`d0cc143e`）源码核对，未对真实 RDP 服务运行；Nmap 脚本按 `Same as Nmap` 许可，`rdp-sec-check` 为 GPL-2.0，CPAN `Encoding::BER 1.02` 的许可字段在 MetaCPAN 标为 unknown。
- `DHCP与NTP客户端探测.md` 为文档核对补写（项目补写文字 MIT）：依据 Kali `dhcping 1.2-6`、`ntpsec 1.2.5+dfsg-1`（含 `ntpsec-ntpdate`/`ntpsec-ntpdig`）、`chrony 4.9-3` 包内 man 页、`ntpdate` shim 脚本与上游源码核对，未对真实 DHCP/NTP 服务发包；dhcping 为 BSD-2-Clause，NTPsec 客户端为 BSD-2-Clause，chrony 为 GPL-2.0。

<!-- kb-navigation:start -->

- [DHCP与NTP客户端探测.md](DHCP与NTP客户端探测.md)
- [DNSSEC链与信任锚验证.md](DNSSEC链与信任锚验证.md)
- [DNS动态更新检查.md](DNS动态更新检查.md)
- [DNS区域传送与子域枚举.md](DNS区域传送与子域枚举.md)
- [DNS资源记录查询.md](DNS资源记录查询.md)
- [HTTP中间人代理连通性检查.md](HTTP中间人代理连通性检查.md)
- [IKE服务识别.md](IKE服务识别.md)
- [IPv6地址路由与连通性检查.md](IPv6地址路由与连通性检查.md)
- [OpenVPN配置与连通性检查.md](OpenVPN配置与连通性检查.md)
- [RDP安全层探测.md](RDP安全层探测.md)
- [SNMP系统信息读取.md](SNMP系统信息读取.md)
- [VPN接口与路由痕迹检查.md](VPN接口与路由痕迹检查.md)
- [WireGuard配置与接口检查.md](WireGuard配置与接口检查.md)
- [代理环境与proxychains链检查.md](代理环境与proxychains链检查.md)
- [管理端口开放探测.md](管理端口开放探测.md)
- [管理面HTTP响应与标题检查.md](管理面HTTP响应与标题检查.md)

<!-- kb-navigation:end -->
