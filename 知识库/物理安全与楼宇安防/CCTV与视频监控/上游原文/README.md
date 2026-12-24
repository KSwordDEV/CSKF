# 上游原文说明（R-DEEP-154 ONVIF 与 RTSP 机制拆解）

本目录保存 R-DEEP-154 主文档《机制与源码拆解-ONVIF与RTSP.md》引用的上游源码、IETF 标准全文与官方安全通报。所有原件均按原始字节复制或下载，未改动内容。逐文件哈希见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定版本与许可

| 文件 | 来源与固定版本 | 取得时间 | 许可 | 说明 |
| --- | --- | --- | --- | --- |
| [go2rtc/pkg/onvif/client.go](go2rtc/pkg/onvif/client.go)、[envelope.go](go2rtc/pkg/onvif/envelope.go)、[auth.go](go2rtc/pkg/onvif/auth.go)、[tcp/auth.go](go2rtc/pkg/tcp/auth.go)、[xnet/digest.go](go2rtc/pkg/xnet/digest.go) | <https://github.com/AlexxIT/go2rtc>，commit `d9f8b7ab499831d312135a34bd5ed6d03cd776dc` | 2026-12-24 | MIT（[go2rtc/LICENSE](go2rtc/LICENSE)） | ONVIF 客户端发现/Profile/流 URI/请求信封、WS-Security UsernameToken 生成与校验、旧式 RTSP Basic/Digest 与 RFC 7616 Digest 实现 |
| [IETF/rfc2326.txt](IETF/rfc2326.txt) | IETF RFC 2326《Real Time Streaming Protocol (RTSP/1.0)》，<https://www.rfc-editor.org/rfc/rfc2326.txt>，1998-04，标准固定编号无源码 commit | 2026-12-24 | Internet Society (1998) All Rights Reserved（见 [IETF/LICENSE-NOTICE.txt](IETF/LICENSE-NOTICE.txt)）；独立归档，不并入自写 MIT 内容 | RTSP 方法、`WWW-Authenticate`（§12.44）、Basic/Digest 能力要求 |
| [IETF/rfc7616.txt](IETF/rfc7616.txt) | IETF RFC 7616《HTTP Digest Access Authentication》，<https://www.rfc-editor.org/rfc/rfc7616.txt>，2015-09，标准固定编号无源码 commit | 2026-12-24 | Copyright (c) 2015 IETF Trust，BCP 78（见 [IETF/LICENSE-NOTICE.txt](IETF/LICENSE-NOTICE.txt)）；独立归档，不并入自写 MIT 内容 | MD5/SHA-256、`-sess`、`qop="auth"`、`nc`、`cnonce`、`opaque`、`userhash` |
| [CISA/cisa-icsa-22-193-01.html](CISA/cisa-icsa-22-193-01.html) | CISA 官方通报 ICSA-22-193-01（Dahua ASI7213X-T1），<https://www.cisa.gov/news-events/ics-advisories/icsa-22-193-01> | 2026-12-24 | 美国政府 CISA 公开通报（页内第三方商标归原主）；独立归档，不并入自写 MIT 内容 | 含 CVE-2022-30563（ONVIF 认证重放）、CVE-2022-30561（哈希重放）、CVE-2022-30562（用户名枚举） |

## 库内已归档、未重复复制的 ONVIF 官方 PDF

ONVIF Core 23.12、Media 24.12、Profile S 1.3、Profile T 1.0、Streaming 26.06、Profile G 1.1 官方 PDF 与 ONVIF 许可文件已归档在库内 [ONVIF服务与鉴权/上游原文/ONVIF](../../../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/README.md)。按数据契约「同一原文只保存一份」，本目录不重复保存上述 PDF，主文档直接以相对路径链接到该目录对应 PDF 并标注页码/条款。ONVIF PDF 版权归 ONVIF 所有，独立归档，不并入自写 MIT 内容。

## 适用条件

第三方源码、RFC 与通报仅作只读静态核对与学习参考，不因导入知识库而执行代码；本项目自写说明采用 MIT 许可。
