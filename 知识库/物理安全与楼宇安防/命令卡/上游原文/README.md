# PIV 只读枚举命令卡上游原文说明

本目录归档 [PIV只读枚举.md](../PIV只读枚举.md) 所依据的 OpenSC `piv-tool` 固定提交原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `OpenSC/` | `OpenSC/OpenSC`，<https://github.com/OpenSC/OpenSC> | `c86fbc11451738020ad0e9bb3a088df9fc1dd231` | LGPL-2.1-or-later（含 OpenSSL 例外，`OpenSC/COPYING`） | 独立归档，不并入自写 MIT 内容；仅作只读命令参数与 `GET DATA` 组装的静态核对 |

## 文件说明

- `OpenSC/src/tools/piv-tool.c`：命令行选项表 `options[]`（`--serial`、`-n`、`-s/--send-apdu`、`-r/--reader`、`-v`）、`option_help[]` 与 `main()` 参数分派，确认只读枚举不触发写对象或密钥生成。
- `OpenSC/COPYING`：OpenSC 的 LGPL 许可与 OpenSSL 例外原文。

## 排除范围与校验

未复制 `vendor/`、二进制、证书测试向量与构建产物；单文件均小于 5 MB。数据对象拆解所依据的 `card-piv.c`、`pkcs15-piv.c`、`card-cac.c` 归档于 [证件/拆解注释/上游原文](../../证件/拆解注释/上游原文/README.md)，未重复复制。

复验方式：在本目录逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
