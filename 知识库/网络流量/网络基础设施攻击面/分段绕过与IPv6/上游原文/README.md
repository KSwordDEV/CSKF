# 上游原文清单（网络分段绕过与 IPv6 双栈隔离逃逸）

取得时间：2026-12-24。所有文件均为按固定提交或官方页面复制的原文，未改写、未编译、未执行；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## thc-ipv6

- 来源 URL：https://github.com/vanhauser-thc/thc-ipv6
- 固定提交：`477fa5b9fba07c30310e3d8bd9b059ff88e23e61`（`git clone --depth 1`）
- 许可：GNU Affero General Public License v3（见 `thc-ipv6/LICENSE`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 RA/DHCPv6/Redirect 机制与前提，用于检测设计；不在非授权网段运行，不复制 vendor、二进制或 >5 MB 文件

| 文件（相对本目录） | 用途 |
| --- | --- |
| `thc-ipv6/LICENSE` | GNU AGPL v3 许可全文 |
| `thc-ipv6/README.md` | 项目说明与依赖范围 |
| `thc-ipv6/fake_router6.c` | `help()`、`send_rs_reply()`、`main()`：RS/RA 交互、扩展头与默认路由宣告前提 |
| `thc-ipv6/fake_dhcps6.c` | `help()`：伪造 DHCPv6 服务器配置地址与 DNS 的机制 |
| `thc-ipv6/redir6.c` | `help()`、`main()`：ND Redirect 前提与目的 MAC 不存在导致 DoS 的条件 |
| `thc-ipv6/thc-ipv6.8` | 工具手册页，命令行语义核对 |

## IETF RFC 官方 HTML 快照

均于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，许可见 RFC 文档版权条款，独立归档，不并入自写 MIT 内容。

| 文件（相对本目录） | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/RFC4861.html` | https://www.rfc-editor.org/rfc/rfc4861.html | Neighbor Discovery：RA 源地址、M/O 位、Router Lifetime、DAD 与 Redirect |
| `文档/RFC4862.html` | https://www.rfc-editor.org/rfc/rfc4862.html | IPv6 SLAAC：RA 处理条件、Autonomous 标志与前缀拼装 |
