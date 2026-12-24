# PIV/CAC 数据对象拆解上游原文说明

本目录归档 [PIV与CAC数据对象.md](../PIV与CAC数据对象.md) 所依据的 OpenSC 固定提交原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `OpenSC/` | `OpenSC/OpenSC`，<https://github.com/OpenSC/OpenSC> | `c86fbc11451738020ad0e9bb3a088df9fc1dd231` | LGPL-2.1-or-later（含 OpenSSL 例外，`OpenSC/COPYING`） | 独立归档，不并入自写 MIT 内容；仅作 FIPS 201-2 / SP 800-73 数据对象的静态拆解 |

## 文件说明

- `OpenSC/src/libopensc/card-piv.c`：枚举 `PIV_OBJ_*`、`piv_objects[]` 数据对象表（OID、数据对象 tag、容器 ID、访问标志）、`piv_get_data` 的 `GET DATA` APDU 组装与响应标签校验。
- `OpenSC/src/libopensc/pkcs15-piv.c`：`piv_oid2name` 对应的 PKCS#15 对象映射表、CHUID 中 FASC-N 的处理与 9A/9C/9D/9E 密钥槽位和 PIN 策略。
- `OpenSC/src/libopensc/card-cac.c`：CAC 硬件与 APDU 常量、`CAC_TAG_*` 标签、`CAC_INS_READ_FILE (0x52)` 与 CCC 解析。
- `OpenSC/src/libopensc/card-cac-common.c`：CAC 通用辅助定义。
- `OpenSC/COPYING`：OpenSC 的 LGPL 许可与 OpenSSL 例外原文。

## 排除范围与校验

未复制 `vendor/`、二进制、证书测试向量与构建产物；单文件均小于 5 MB。与命令卡共用的 `src/tools/piv-tool.c` 归档于 [命令卡/上游原文/OpenSC](../../../命令卡/上游原文/README.md)，未重复复制。

复验方式：在本目录逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
