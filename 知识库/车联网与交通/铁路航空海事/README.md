# 铁路、航空与海事

本目录按交通行业子类归档铁路信号（CBTC、ERTMS/ETCS 与 GSM-R）、航空（ARINC 429、ADS-B、ACARS）与海事（AIS、ECDIS、NMEA）安全机制与蓝队观测材料。仅面向授权离线样本、模拟器与只读接收场景。

## 子主题与文档

| 文档/目录 | 范围 | 证据状态 |
| --- | --- | --- |
| [CBTC/README.md](CBTC/README.md) | CBTC DCS 无线、联锁 CI、移动授权、列车定位与 ZC 交接机制及检测映射（仅观测，不涉控制指令） | 静态摘录 |
| [铁路ERTMS与GSM-R/README.md](铁路ERTMS与GSM-R/README.md) | ETCS L1–L3 Eurobalise、Euroradio、RBC 会话与 GSM-R 机制拆解和检测映射 | 静态摘录 |
| [航空ARINC与ADS-B_ACARS/README.md](航空ARINC与ADS-B_ACARS/README.md) | ARINC 429 字结构/SSM/奇偶、ADS-B DF17/18 与 ACARS 机制、只读接收命令卡及位置跳变/重复 ICAO24/信号基线检测 | 静态摘录 / 文档核对 |
| [海事AIS_ECDIS_NMEA2000/README.md](海事AIS_ECDIS_NMEA2000/README.md) | AIS TDMA 与报文、ECDIS（IEC 61174 背景，标准原文未取得如实标注）、NMEA 0183/2000 PGN 机制、只读解码命令卡与 MMSI/跳变/校验和检测 | 文档核对 |

## 来源与许可

- 本索引文字为项目补写（MIT），取得时间 2026-12-24；各子目录正文与上游源码遵循其自身标注的原许可。
