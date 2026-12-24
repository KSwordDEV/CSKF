# ECH 与 TLS 指纹：上游原文清单

本目录保存 ECH 与 TLS 指纹主题引用的上游标准文本与开源实现原文件，按来源项目分子目录存放，未修改正文与换行；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。取得时间均为 **2026-12-24**。

## 1. IETF / RFC Editor（`ietf/`）

| 文件 | 原始 URL | 固定版本 | 说明 |
| --- | --- | --- | --- |
| [ietf/rfc9849.txt](ietf/rfc9849.txt) | `https://www.rfc-editor.org/rfc/rfc9849.txt` | RFC 9849（2026-03，Standards Track） | 正式 ECH 规范，出版后取代 `draft-ietf-tls-esni`（datatracker 于 2026-12-24 重定向确认） |
| [ietf/draft-ietf-tls-esni-25.txt](ietf/draft-ietf-tls-esni-25.txt) | `https://www.ietf.org/archive/id/draft-ietf-tls-esni-25.txt` | draft `rev=25`（datatracker API 2026-12-24 查询所得最终 rev） | 任务清单点名的 `draft-ietf-tls-esni` 草案原文；与正式 RFC 并列保留以便对照 |
| [ietf/rfc8446.txt](ietf/rfc8446.txt) | `https://www.rfc-editor.org/rfc/rfc8446.txt` | RFC 8446（2018-08） | TLS 1.3 规范，正文引用 §4.1.2 Client Hello（第 1485–1553 行） |
| [ietf/rfc9000.txt](ietf/rfc9000.txt) | `https://www.rfc-editor.org/rfc/rfc9000.txt` | RFC 9000（2021-05） | QUIC 传输规范，正文引用 Initial 数据报 ≥1200 字节填充（第 2231–2247 行） |

许可：IETF Trust 及文件标注作者所有，适用 BCP 78 与 IETF Trust Legal Provisions（见各文本头部 Copyright Notice）。非 MIT，**独立归档，不并入自写 MIT 内容**。

## 2. uTLS（`utls/`）

| 项 | 内容 |
| --- | --- |
| 来源项目 / URL | `refraction-networking/utls`，`https://github.com/refraction-networking/utls` |
| 固定版本 | commit `360383f893fbe954ff12a701b87295406abbc156`（默认分支 `git clone --depth 1` 浅克隆） |
| 许可 | BSD 3-Clause（文件内包含 Go Authors 版权声明，见 [utls/LICENSE](utls/LICENSE)），非 MIT，**独立归档，不并入自写 MIT 内容** |

文件说明（均保留上游相对路径）：

- [utls/u_ech.go](utls/u_ech.go)：uTLS 侧 `EncryptedClientHelloExtension` 接口与 `GREASEEncryptedClientHelloExtension` GREASE ECH 实现。
- [utls/ech.go](utls/ech.go)：ECHConfig 解析（`parseECHConfig`/`pickECHConfig`）、Inner ClientHello 编码与解密、外层 ECH 扩展生成。
- [utls/u_fingerprinter.go](utls/u_fingerprinter.go)：从原始 ClientHello 字节还原 `ClientHelloSpec` 的 `Fingerprinter` 实现。
- [utls/u_parrots.go](utls/u_parrots.go)：浏览器 ClientHello 预设指纹库（如第 821–967 行的 `HelloChrome_131` 等 `ClientHelloSpec` 定义），用于说明指纹模仿与误报边界。
- [utls/LICENSE](utls/LICENSE)：许可证原文。

## 3. JA4（`ja4/`）

| 项 | 内容 |
| --- | --- |
| 来源项目 / URL | `FoxIO-LLC/ja4`，`https://github.com/FoxIO-LLC/ja4` |
| 固定版本 | commit `97a6b51e0ca1d8b0ee9861c7a43e7501940724ef`（默认分支浅克隆） |
| 许可 | **JA4（TLS 客户端指纹）单独适用 BSD 3-Clause 文本**，见 [ja4/LICENSE-JA4](ja4/LICENSE-JA4)；同仓库 JA4+ 系列适用 FoxIO License 1.1（[ja4/LICENSE](ja4/LICENSE)），本次**未复制任何 JA4+ 实现文件**。所有上游许可文本**独立归档，不并入自写 MIT 内容** |

文件说明：

- [ja4/technical_details/JA4.md](ja4/technical_details/JA4.md)：JA4 算法规范（前缀字段、QUIC/DTLS 首字符、GREASE 过滤、密码哈希与扩展哈希公式）。
- [ja4/zeek/scripts/fingerprints/ja4/main.zeek](ja4/zeek/scripts/fingerprints/ja4/main.zeek)：JA4 官方 Zeek 脚本，文件头声明 JA4 为 BSD 3-Clause。
- [ja4/LICENSE-JA4](ja4/LICENSE-JA4)、[ja4/LICENSE](ja4/LICENSE)：两种许可证原文并保留，便于核查 JA4 与 JA4+ 边界。

## 4. JA3（`ja3/`）

| 项 | 内容 |
| --- | --- |
| 来源项目 / URL | `salesforce/ja3`，`https://github.com/salesforce/ja3` |
| 固定版本 | commit `502cc6395811c54743b0561419d61900a6df3ff7`（默认分支浅克隆；上游 README 第 3 行注明已不再积极维护） |
| 许可 | BSD 3-Clause（[ja3/LICENSE.txt](ja3/LICENSE.txt)），非 MIT，**独立归档，不并入自写 MIT 内容** |

文件说明：[ja3/README.md](ja3/README.md)（JA3 字段顺序、MD5 与 GREASE 规则、JA3S 格式）、[ja3/python/ja3.py](ja3/python/ja3.py)（GREASE 表与 MD5 摘要实现）、[ja3/zeek/ja3.zeek](ja3/zeek/ja3.zeek)（Zeek JA3 脚本）、[ja3/LICENSE.txt](ja3/LICENSE.txt)。

## 5. JARM（`jarm/`）

| 项 | 内容 |
| --- | --- |
| 来源项目 / URL | `salesforce/jarm`，`https://github.com/salesforce/jarm` |
| 固定版本 | commit `e00ad79b02166568048266054a38470f4814c868`（默认分支浅克隆） |
| 许可 | BSD 3-Clause（[jarm/LICENSE.txt](jarm/LICENSE.txt)，Copyright (c) 2020 Salesforce.com, Inc.），非 MIT，**独立归档，不并入自写 MIT 内容** |

文件说明：[jarm/jarm.py](jarm/jarm.py)（10 次主动探测包构造、密码表重排与 JARM 聚合哈希代码）、[jarm/README.md](jarm/README.md)（62 字符哈希结构、C2 指纹表与历史重叠率报告口径说明）、[jarm/LICENSE.txt](jarm/LICENSE.txt)。

## 排除范围与核验

- 未复制 `.git`、二进制抓包文件（`ja4/pcap/*`）、图片、JA4+ 脚本与 Wireshark 混合许可插件源码；所有复制文件均小于 5 MB。
- 哈希清单使用 `SHA256SUMS` 内相对 `上游原文/` 目录的正斜杠路径格式 `<sha256>  <相对路径>`，可在本目录用 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash` 复验。
- 证据状态：`静态摘录`（文件原样复制，哈希已登记）。
