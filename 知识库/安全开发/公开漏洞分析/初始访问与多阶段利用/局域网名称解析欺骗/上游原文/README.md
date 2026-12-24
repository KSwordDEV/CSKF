# 局域网名称解析欺骗：上游原文清单

本目录保存专题 [局域网名称解析欺骗](../README.md) 使用的固定版本上游原文。取得日期为 **2026-12-20**。所有文件只做复制、目录整理与 SHA-256 校验，未修改上游内容；中文机制拆解、逐段注释和检测映射写在专题目录的 `机制与源码拆解.md`、`拆解注释/` 与 `检测映射.md`，不混入上游原文。

Responder 的共享主程序与应答包构造代码（`Responder.py`、`packets.py`、`settings.py`、上游 `README.md` 等）未在本专题重复保存；同一 Responder 固定提交已由 [NTLM 与认证中继专题](../../../../../身份权限/凭据获取与身份攻击/NTLM与认证中继/上游原文/responder/README.md) 归档，本专题自写文档用相对链接引用那些文件。

## 一、lgandx/Responder

- 仓库：<https://github.com/lgandx/Responder>
- 固定提交：`424fbe53d6a61824e3c7685fe5f69668721b821e`
- 许可：GNU General Public License v3.0；原文见 [responder/LICENSE](responder/LICENSE)。
- 本专题归档目录：[responder/](responder/LICENSE)
- 选中文件（7 个）：
  - [Responder.conf](responder/Responder.conf)：默认配置、协议与服务开关。
  - [poisoners/LLMNR.py](responder/poisoners/LLMNR.py)：LLMNR 查询名提取与应答构造。
  - [poisoners/NBTNS.py](responder/poisoners/NBTNS.py)：NBT-NS 名称查询响应。
  - [poisoners/MDNS.py](responder/poisoners/MDNS.py)：mDNS 查询与响应分支。
  - [poisoners/DHCP.py](responder/poisoners/DHCP.py)：DHCP Discover/Request/Inform 等消息处理与响应构造。
  - [servers/DNS.py](responder/servers/DNS.py)：内置 DNS 服务对 A/AAAA 等查询的响应逻辑。
  - [LICENSE](responder/LICENSE)：GPL-3.0 许可证原文。
- 排除：`Responder.py`、`packets.py`、`settings.py`、与本专题协议无直接关系的其他服务模块、上游 README、图片、CI/Docker、二进制、缓存与 `.git`。共享代码引用 NTLM 与认证中继专题的同提交归档，不重复复制。

## 二、RFC Editor / IETF

- 来源：RFC Editor 固定编号文本 URL；无 Git 提交，取得日期 2026-12-20。
- 本专题归档目录：[rfc/](rfc/rfc2131.txt)
- 选中文件（4 个）：
  - [rfc2131.txt](rfc/rfc2131.txt)：DHCPv4 协议（1997）；文件头声明分发不受限制。
  - [rfc4795.txt](rfc/rfc4795.txt)：LLMNR 协议（2007）；IETF Trust 版权与 BCP 78 条款。
  - [rfc5452.txt](rfc/rfc5452.txt)：DNS 响应伪造抗性（2009）；IETF Trust 版权与 BCP 78 条款。
  - [rfc6762.txt](rfc/rfc6762.txt)：组播 DNS（2013）；IETF Trust 版权与 BCP 78 条款。
- 许可口径：RFC 原文的版权、分发与派生条款以每个文本文件头部的声明为准；IETF Trust 法律条款另见 <https://trustee.ietf.org/license-info/>。本目录不另造 LICENSE 文件，RFC 2131 的 “distribution unlimited” 与后续 RFC 的 IETF Trust/BCP 78 声明均保留在原文件中。

## 三、MicrosoftDocs/windowsserverdocs

- 仓库：<https://github.com/MicrosoftDocs/windowsserverdocs>
- 固定提交：`2bba87e96cb3fca7eecb177c4a75686160c4742d`
- 许可：Microsoft Learn 文档为 CC BY 4.0，代码示例为 MIT；许可证原文见 [windowsserverdocs/LICENSE](windowsserverdocs/LICENSE) 与 [windowsserverdocs/LICENSE-CODE](windowsserverdocs/LICENSE-CODE)。
- 本专题归档目录：[windowsserverdocs/](windowsserverdocs/LICENSE)
- 选中文件（11 个，含 2 个许可证文件）：
  - [LICENSE](windowsserverdocs/LICENSE)、[LICENSE-CODE](windowsserverdocs/LICENSE-CODE)
  - [WindowsServerDocs/security/osconfig/osconfig-how-to-configure-security-baselines.md](windowsserverdocs/WindowsServerDocs/security/osconfig/osconfig-how-to-configure-security-baselines.md)
  - [WindowsServerDocs/storage/file-server/smb-signing-overview.md](windowsserverdocs/WindowsServerDocs/storage/file-server/smb-signing-overview.md)
  - [WindowsServerDocs/storage/file-server/smb-signing.md](windowsserverdocs/WindowsServerDocs/storage/file-server/smb-signing.md)
  - [WindowsServerDocs/networking/technologies/dhcp/dhcp-top.md](windowsserverdocs/WindowsServerDocs/networking/technologies/dhcp/dhcp-top.md)
  - [WindowsServerDocs/networking/technologies/dhcp/dhcp-deploy-wps.md](windowsserverdocs/WindowsServerDocs/networking/technologies/dhcp/dhcp-deploy-wps.md)
  - [WindowsServerDocs/networking/technologies/dhcp/dhcp-server-events.md](windowsserverdocs/WindowsServerDocs/networking/technologies/dhcp/dhcp-server-events.md)
  - [WindowsServerDocs/networking/dns/dns-logging-and-diagnostics.md](windowsserverdocs/WindowsServerDocs/networking/dns/dns-logging-and-diagnostics.md)
  - [WindowsServerDocs/remote/remote-access/directaccess/single-server-advanced/da-adv-plan-s1-infrastructure.md](windowsserverdocs/WindowsServerDocs/remote/remote-access/directaccess/single-server-advanced/da-adv-plan-s1-infrastructure.md)
  - [WindowsServerDocs/administration/windows-commands/nbtstat.md](windowsserverdocs/WindowsServerDocs/administration/windows-commands/nbtstat.md)
- 排除：其余文档、图片、本地化与历史目录、构建脚本、示例资源与 `.git`。

## 四、校验与重新生成

`SHA256SUMS.txt` 覆盖本目录 **22 个上游原文文件**，不包含本说明文件与清单自身；清单内路径以 `./` 开头。在本目录执行：

```sh
sha256sum -c SHA256SUMS.txt
```

如需重新生成清单（仍排除自写 README 与 SHA256SUMS.txt）：

```sh
find . -type f ! -path './SHA256SUMS.txt' ! -path './README.md' -print0 \
  | LC_ALL=C sort -z \
  | xargs -0 sha256sum > SHA256SUMS.txt
```

通用来源、许可与证据状态另见 [局域网名称解析欺骗.md](../../../../../参考资料/来源说明/红队与对抗/局域网名称解析欺骗.md)。

<!-- kb-navigation:start -->

- [responder/](responder/)
- [rfc/](rfc/)
- [windowsserverdocs/](windowsserverdocs/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
