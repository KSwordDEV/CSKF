# 拆解注释索引

本目录是对 [上游原文/](../上游原文/README.md) 中关键源码/配置的逐段中文注释。每篇注释只解释“这段代码在做什么、为什么这样做、在网络上留下什么痕迹”，不含可执行载荷、不提供复现步骤。

> 证据状态：**未执行 / 静态阅读**。所有行号以本目录的 `上游原文/` 副本为准（固定 commit，见 `上游原文/README.md`）。

| 注释文件 | 原文件（相对 `上游原文/`） | 行范围 | 覆盖主题 |
| --- | --- | --- | --- |
| [dnscat2-包格式与帧解析注释.md](dnscat2-包格式与帧解析注释.md) | `dnscat2/server/controller/packet.rb`、`dnscat2/client/controller/packet.c` | packet.rb 25–402；packet.c 24–351 | 5 字节帧头、SYN/MSG/FIN/PING/ENC 五类 body、两端序列化/解析对照 |
| [dnscat2-加密与签名注释.md](dnscat2-加密与签名注释.md) | `dnscat2/client/libs/crypto/encryptor.c` | 24–284 | P-256 ECDH、SHA3-256 派生、Salsa20 加密、6 字节截断签名、重组顺序 |
| [dnscat2-DNS隧道编码注释.md](dnscat2-DNS隧道编码注释.md) | `dnscat2/client/tunnel_drivers/driver_dns.c`、`dnscat2/server/tunnel_drivers/driver_dns.rb` | driver_dns.c 23–220；driver_dns.rb 23–234 | 长度预算宏、hex 编码与 62 字符切段、TXT/MX/CNAME/A/AAAA 编码器、服务端解码校验 |
| [JA3与JA4指纹构造注释.md](JA3与JA4指纹构造注释.md) | `ja3/python/ja3.py`、`ja4/zeek/src/ja4.cc`、`ja4/technical_details/JA4.md` | ja3.py 80–226；ja4.cc 31–240 | JA3 五段公式与 GREASE 过滤；JA4 a/b/c 三段、排序哈希、JA4_r/o/ro |
| [Malleable-C2-jQuery-profile注释.md](Malleable-C2-jQuery-profile注释.md) | `malleable-c2-threatexpress/jquery-c2.4.9.profile`、`MalleableExplained.md` | profile 1–754 选段；Explained 5–120 | http-stager/http-get/http-post 三块、数据变换语言、域前置 Host 注释、DNS/TCP/SMB/SSH 字段 |

## 与主文档的对应

| 主文档章节（[机制与源码拆解.md](../机制与源码拆解.md)） | 对应注释 |
| --- | --- |
| 第 2.2 节 http-stager | `Malleable-C2-jQuery-profile注释.md` |
| 第 3 节 Malleable C2 profile | `Malleable-C2-jQuery-profile注释.md` |
| 第 4 节 域前置与重定向 | `Malleable-C2-jQuery-profile注释.md` 第 4 节 |
| 第 5 节 JA3 | `JA3与JA4指纹构造注释.md` 第 1–3 节 |
| 第 6 节 JA4 | `JA3与JA4指纹构造注释.md` 第 4–6 节 |
| 第 7.1–7.2 节 DNS 编码 | `dnscat2-DNS隧道编码注释.md` |
| 第 7.3 节 包格式 | `dnscat2-包格式与帧解析注释.md` |
| 第 7.5 节 加密与签名 | `dnscat2-加密与签名注释.md` |

<!-- kb-navigation:start -->

- [JA3与JA4指纹构造注释.md](JA3与JA4指纹构造注释.md)
- [Malleable-C2-jQuery-profile注释.md](Malleable-C2-jQuery-profile注释.md)
- [dnscat2-DNS隧道编码注释.md](dnscat2-DNS隧道编码注释.md)
- [dnscat2-加密与签名注释.md](dnscat2-加密与签名注释.md)
- [dnscat2-包格式与帧解析注释.md](dnscat2-包格式与帧解析注释.md)

<!-- kb-navigation:end -->
