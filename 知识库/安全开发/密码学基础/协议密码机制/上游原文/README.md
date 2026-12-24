# 协议密码机制：上游原文清单

本目录归档 R-DEEP-136 所涉四类协议的公开标准与开源实现片段：Kerberos（RFC 4120/6113 与 MIT krb5）、WPA3/SAE（hostap 及其 `sae.c`）、GSM A5/1–A5/3（libosmocore `a5.c`）、LoRaWAN 1.0.4/1.1 AES-128 CMAC（`brocaar/lorawan` `phypayload.go`）。取得时间均为 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)（14 条）。所有文件均排除 vendor、二进制与 >5 MB 文件，未修改原始字节。

## 来源、固定版本与许可

| 项目/文档 | 来源 URL | 固定提交/tag | 许可与归档约束 | 归档文件 |
| --- | --- | --- | --- | --- |
| IETF RFC 4120 | `https://www.rfc-editor.org/rfc/rfc4120.html` | RFC 4120（2005-07） | IETF Trust 文档许可 | [rfc4120.html](rfc/rfc4120.html) |
| IETF RFC 6113 | `https://www.rfc-editor.org/rfc/rfc6113.html` | RFC 6113（2010-10） | IETF Trust 文档许可 | [rfc6113.html](rfc/rfc6113.html) |
| `krb5/krb5` | `https://github.com/krb5/krb5.git` | commit `757a1fe91a382db97745eebd6f92112832af9ac7` | MIT 风格 BSD 许可（见 [NOTICE](krb5/NOTICE)） | [aes.c](krb5/src/lib/crypto/builtin/enc_provider/aes.c)、[enc_dk_cmac.c](krb5/src/lib/crypto/krb/enc_dk_cmac.c)、[fast.c](krb5/src/lib/krb5/krb/fast.c) |
| `vanhoefm/hostap-wpa3`（w1.fi hostap 的公开研究分支） | `https://github.com/vanhoefm/hostap-wpa3.git` | commit `72e297507b896702e6635540f5b241ec5e02ed06` | BSD（见 [COPYING](hostap-wpa3/COPYING) 与 [README](hostap-wpa3/README)） | [sae.c](hostap-wpa3/src/common/sae.c)、[sae.h](hostap-wpa3/src/common/sae.h) |
| `osmocom/libosmocore` | `https://github.com/osmocom/libosmocore.git` | commit `e243e90262bacaeceb008d024a13371089e264b4` | **GPL-2.0-or-later**（见 [COPYING](libosmocore/COPYING)） | [a5.c](libosmocore/src/gsm/a5.c) |
| `brocaar/lorawan` | `https://github.com/brocaar/lorawan.git` | commit `4bb09b3bdacba097680894e8d35dbcbc0d260c7e` | MIT（见 [LICENSE](lorawan/LICENSE)） | [phypayload.go](lorawan/phypayload.go) |

`libosmocore` 为 GPL-2.0-or-later，**独立归档，不并入自写 MIT 内容**；主文档仅按行号摘录关键事实与独立中文机制说明。其余上游保留各自许可文本与署名；MIT/BSD 许可与自写 MIT 内容并存时须保留原版权声明。

## 文件说明

- [rfc4120.html](rfc/rfc4120.html)：Kerberos 协议消息、加密类型与 AS-REQ/AS-REP/TGS 交换定义。
- [rfc6113.html](rfc/rfc6113.html)：Kerberos FAST（Flexible Authentication via Secure Tunneling）与 armor 机制。
- [krb5/.../aes.c](krb5/src/lib/crypto/builtin/enc_provider/aes.c)：AES-CTS 加密与解密实现（`krb5int_aes_encrypt` / `krb5int_aes_decrypt`，含 `blockN1`/`blockN2` 与 IV 处理）。
- [krb5/.../enc_dk_cmac.c](krb5/src/lib/crypto/krb/enc_dk_cmac.c)：使用 CMAC 的派生密钥加密类型与 SP800-108 KDF。
- [krb5/.../fast.c](krb5/src/lib/krb5/krb/fast.c)：`fast_armor_ap_request()` 与 `KRB5_FAST_ARMOR_AP_REQUEST` armor 密钥构造。
- [hostap-wpa3/.../sae.c](hostap-wpa3/src/common/sae.c)：SAE（Dragonfly）Hunting-and-Pecking、ECC/FFC 组选择与提交/确认流程。
- [libosmocore/.../a5.c](libosmocore/src/gsm/a5.c)：A5/1、A5/2、A5/3、A5/4 流生成与 A5/1 多数时钟函数。
- [lorawan/phypayload.go](lorawan/phypayload.go)：LoRaWAN 1.0/1.1 上行与下行 MIC 的 AES-128 CMAC 计算（`cmacF`/`cmacS` 拼接）。

IEEE 802.11i/802.11ax、3GPP TS 35.201/35.205/35.208 与 LoRaWAN 1.0.4/1.1 规范正文未归档（需授权或付费获取），机制结论来自上述开源实现与 RFC 的静态核对，写卡时须以现行标准文本复核。证据状态：`静态摘录`。
