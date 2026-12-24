# 上游原文归档说明：ISO 8583 授权报文

本目录保存 [授权报文机制.md](../授权报文机制.md) 与 [代码卡/8583解析与MAC校验.md](../代码卡/8583解析与MAC校验.md) 引用与核对的源码、规范说明与许可原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：`moov-io/iso8583` 为 Apache-2.0，`ansix9242004` 为 MIT，`openemv/pinblock` 为 LGPL-2.1-or-later；第三方原文**独立归档，不并入自写 MIT 内容**，保留原版权头与许可文本。
- 证据状态：`文档核对`（未接入 HSM、收单/转接模拟环境或真实交易数据）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `moov-iso8583/` | moov-io/iso8583，<https://github.com/moov-io/iso8583> | 分支 `master`，commit `a94a3c21e8cfae2d4aed4765a99404401f2030a2` | Apache-2.0（`LICENSE`） | 5 |
| `openemv-pinblock/` | openemv/pinblock，<https://github.com/openemv/pinblock> | 分支 `master`，commit `9244b36df6b99e7a6a56b6bc642fc1f115e75865` | LGPL-2.1-or-later（`LICENSE`），独立归档 | 5 |
| `ansix9242004/` | alessandrozamberletti/ansix9242004，<https://github.com/alessandrozamberletti/ansix9242004> | 分支 `main`，commit `f4719f2591cf8edd0bd7ad27adca361855ee9c6b` | MIT（`LICENSE`） | 3 |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键定义 | 对应主文档小节 |
| --- | --- | --- | --- |
| `moov-iso8583/docs/mti.md` | `docs/mti.md` | MTI 四位含义与取值表（L9–63）、`1100` 拆解（L65–76）、各版本 MTI 对照（L84–135） | 1 |
| `moov-iso8583/docs/bitmap.md` | `docs/bitmap.md` | 主/次位图、`0x4210000000000000` 与 `0xF000000000000000` 示例（L3–9） | 1 |
| `moov-iso8583/docs/data-elements.md` | `docs/data-elements.md` | 值类型表、LVAR 长度记法与示例（L3–32） | 1 |
| `moov-iso8583/message_spec.go` | `message_spec.go` | 声明式字段规格与解析流程源码 | 1 |
| `moov-iso8583/spec87ascii.json` | `spec87ascii.json` | ISO 8583:1987 ASCII 字段规格样例 | 1 |
| `openemv-pinblock/src/pinblock.h` | `src/pinblock.h` | PIN 长度 4–12、Format 0–4 常量与 8/16 字节尺寸、ISO 9564-1:2017 9.3 引用（L31–46、L48–67） | 2 |
| `openemv-pinblock/src/pinblock.c` | `src/pinblock.c` | `pinblock_pack_pin()`（L30–72）、`pinblock_pack_pin_with_nonce()`（L74–133）、Format 1（L455–522）、Format 3 的 `0xA–0xF` nonce（L631–690） | 2 |
| `openemv-pinblock/test/pinblock_format0_test.c` 等 3 个测试 | `test/pinblock_format*_test.c` | Format 0/1/3 的编码/解码测试向量（仅合成数据） | 2 |
| `ansix9242004/src/main/java/ansi/x9_24_2004/mac/RetailMacFactory.java` | 同名路径 | ANSI X9.19 Retail MAC：`E_KL` 逐块、`D_KH` 再 `E_KL`（L6–52） | 3 |
| `ansix9242004/src/main/java/ansi/x9_24_2004/pin/PinProcessor.java` | 同名路径 | ISO 9564 Format 0 PIN Block 与 PAN 块异或（L8–46） | 2 |
| `ansix9242004/src/main/java/ansi/x9_24_2004/encryption/TripleDes.java` | 同名路径 | Retail MAC 依赖的 3DES 加解密实现 | 3 |
| `*/LICENSE`、`*/README.md` | 对应根目录 | 许可全文与项目说明 | 来源与许可 |

## 排除范围与校验

- 排除了 `moov-iso8583` 的其余编码模块/测试、`openemv-pinblock` 依赖的 `openemv/crypto`（`crypto_mem.h`、`crypto_rand.h` 不在本仓库内，故归档源码不可直接独立编译）、`ansix9242004` 的 DUKPT 与其余测试；未复制二进制、vendor 或超过 5 MB 的文件。
- ISO 8583、ISO 9564-1、ANSI X9.9/X9.19 标准正文与卡组织/转接规范未归档；ZMK/ZPK/TMK 层级及密钥注入流程按公开概念说明，具体条款与算法套件写卡时核对。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
