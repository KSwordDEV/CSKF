# 上游原文

本目录固化本专题引用的上游源码与文档，均取自固定 commit 的克隆副本，取得日期 **2026-12-20**。
所有文件保持原样（未改一字），逐文件校验见同目录 `SHA256SUMS.txt`。

## 来源与许可

| 子目录 | 上游 | commit | 许可 | 选取范围 |
| --- | --- | --- | --- | --- |
| `dnscat2/` | https://github.com/iagox86/dnscat2 | `42f8d783488836c0e24ff25571684170be0a0cc2` | BSD-3-Clause（`dnscat2/LICENSE.md`） | 协议文档（`doc/protocol.md`、`doc/command_protocol.md`、`doc/client_architecture.md`、`doc/server_architecture.md`）、客户端 `client/controller/packet.c`、`session.c`、`controller.c`、`client/libs/crypto/encryptor.c`、`salsa20.c`、`sha3.c`、`micro-ecc/uECC.c`、`client/libs/buffer.c`、`dns.c`、`client/tunnel_drivers/driver_dns.c`、服务端 `server/controller/packet.rb`、`crypto_helper.rb`、`session.rb`、`server/tunnel_drivers/driver_dns.rb`、`driver_tcp.rb`，及各自头文件、`README.md`、`LICENSE.md` |
| `ja3/` | https://github.com/salesforce/ja3 | `502cc6395811c54743b0561419d61900a6df3ff7` | BSD-3-Clause（`ja3/LICENSE.txt`） | `README.md`、`python/ja3.py`、`python/ja3s.py`、`python/README.rst`、`python/ja3/ja3.py`、`zeek/ja3.zeek`、`zeek/ja3s.zeek`、`zeek/intel_ja3.zeek`、`zeek/README.md`、`zeek/__load__.zeek`、`lists/osx-nix-ja3.csv`、`lists/README.md` |
| `ja4/` | https://github.com/FoxIO-LLC/ja4 | `97a6b51e0ca1d8b0ee9861c7a43e7501940724ef` | **JA4 本体**：BSD-3-Clause（`ja4/LICENSE-JA4`）；其余 JA4+（JA4S/JA4H/JA4L/JA4X/JA4T/JA4SSH/JA4D…）为 FoxIO License 1.1（`ja4/LICENSE`，非商业）；“License FAQ.md” 给出区分口径 | `README.md`、`LICENSE`、`LICENSE-JA4`、`License FAQ.md`、`technical_details/JA4.md`、`technical_details/JA4H.md`、`technical_details/README.md`、`zeek/README.md`、`zeek/COPYING`、`zeek/src/ja4.cc`、`ja4.h`、`ja4.bif`、`common.cc`、`common.h`、`ssl-consts.h`、`zeek/scripts/fingerprints/ja4/*`、`utils/common.zeek`、`utils/ssl-consts.zeek`、`ja4plus-mapping.csv` |
| `malleable-c2-threatexpress/` | https://github.com/threatexpress/malleable-c2 | `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8` | GPL-3.0（`malleable-c2-threatexpress/LICENSE`，全文随附） | `README.md`、`MalleableExplained.md`（482 行）、`jquery-c2.4.9.profile`（754 行）、`LICENSE` |

### 关于 JA4+ 的取舍

`ja4/` 仓库内 JA4+ 家族源码（`zeek/src/ja4s.cc`、`ja4h.cc`、`ja4x.cc`、`ja4ssh.cc`、`ja4n.cc` 等）处于 FoxIO License 1.1 之下（含专利申请、非商业限制），**未复制**到本目录，仅在
[../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md](../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md) 中登记为“仅登记来源”。
本目录只收 JA4（TLS Client Fingerprinting）本体的算法说明与 Zeek 实现，适用 BSD-3-Clause。

### 仅登记、未复制全文的来源

- https://github.com/rsmudge/Malleable-C2-Profiles （Malleable C2 profile 样本集，commit `26323784672913923d20c5a638c6ca79459e8529`）：仓库内 **没有 LICENSE 文件**，许可不明，故不在此目录复制任何 profile；仅在来源说明中登记 URL/commit/目录清单。

## 目录结构速览

```
上游原文/
├── dnscat2/          协议文档 + 客户端 C 源码 + 服务端 Ruby 源码（30 文件）
├── ja3/              ja3.py / ja3s.py / Zeek 脚本 / 恶意样本列表（14 文件）
├── ja4/              JA4.md / License FAQ.md / Zeek C++ 实现 ja4.cc 等（21 文件）
├── malleable-c2-threatexpress/  MalleableExplained.md + jquery-c2.4.9.profile（4 文件）
├── SHA256SUMS.txt
└── README.md
```

## 证据状态

以上游原文的**静态阅读**为准；本专题未编译、未运行任何上游程序，未抓包验证。
所有行号均以本目录内文件为准（与上游 commit 一致）。

## 相邻目录

- [../README.md](../README.md) —— 本专题总览
- [../机制与源码拆解.md](../机制与源码拆解.md) —— 源码与协议逐段拆解
- [../检测映射.md](../检测映射.md) —— 观测点与检测映射
