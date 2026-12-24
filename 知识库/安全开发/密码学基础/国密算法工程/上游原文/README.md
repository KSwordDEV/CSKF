# 国密算法工程：上游原文归档说明

取得日期：2026-12-24。本目录保存「国密算法工程」专题选定的 GmSSL `v3.1.1` 源码与许可证、hashcat 模式 31100/35100 的模块/内核与许可证，供离线核对。文件按上游相对路径原样保存，未改写；单文件均小于 5 MB。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `GmSSL/` | [guanzhi/GmSSL](https://github.com/guanzhi/GmSSL)，标签 `v3.1.1`，提交 `d655c06b3a6b0fe8cff900f293bf0e5aac6eb0a2` | Apache-2.0（`GmSSL/LICENSE`） | 1 许可 + 6 源码/头文件 |
| `hashcat/` | [hashcat/hashcat](https://github.com/hashcat/hashcat)，`master` 分支提交 `8d168facaf89fee10992e32f561de8943aedee2b`（2026-12-23） | MIT（`hashcat/LICENSE`，取自 `docs/license.txt`） | 1 许可 + 3 模式文件 |

数量不计本说明与 `SHA256SUMS.txt`。`GmSSL` 为 Apache-2.0 且 `hashcat` 为 MIT，与自写 MIT 内容不同源；独立归档，不并入自写 MIT 内容。

## 文件说明

```text
GmSSL/LICENSE
GmSSL/include/gmssl/sm2.h
GmSSL/include/gmssl/sm4.h
GmSSL/src/sm2_lib.c
GmSSL/src/sm3.c
GmSSL/src/sm4_enc.c
GmSSL/src/zuc.c
hashcat/LICENSE
hashcat/src/modules/module_31100.c
hashcat/src/modules/module_35100.c
hashcat/OpenCL/m35100-pure.cl
```

- `sm2.h`：SM2 常量、`SM2_KEY`、`SM2_SIGNATURE`、`SM2_SIGN_CTX`、签名/验签/加密/解密/密钥交换 API 声明。
- `sm4.h`：SM4 128 位密钥/分组、32 轮常量、ECB/CBC/CTR/GCM 接口与 padding 接口声明。
- `sm2_lib.c`：`sm2_do_sign`/`sm2_do_verify`、`sm2_sign`/`sm2_verify`、`sm2_compute_z`（用户 ID 与公钥进入 Z 值）与签名 DER 编解码。
- `sm3.c`：SM3 初始向量、`sm3_compress_blocks` 压缩函数、`sm3_init/update/finish/digest` 与填充/长度编码。
- `sm4_enc.c`：SM4 单块加密、T 表/轮宏、`sm4_ctr32_encrypt_blocks` 计数器模式。
- `zuc.c`：ZUC 16 个 LFSR 单元、S0/S1、初始化 32 轮与工作模式密钥流生成、`zuc_encrypt`。
- `module_31100.c`、`module_35100.c`、`m35100-pure.cl`：hashcat 原始 SM3（`sm3(pass)`）与 `$sm3$` 加盐迭代模式定义、参数与内核；仅作口令哈希模式对照。

## 排除范围与版本差异

- 未复制 GmSSL 的构建脚本、测试、命令行工具与其余算法（SM9、TLCP、TLS 实现等）；未复制 hashcat 其余模式、OpenCL 内核与规则。
- GmSSL `v3.1.1` 的公开头文件使用 `sm4_set_encrypt_key`/`sm4_set_decrypt_key` 等命名；部分旧文档或示例可能使用历史名称，专题正文以归档头文件为准。
- GM/T 0001–0004 与 GB/T 32905/32907/32918 系列标准正文未随本目录归档（标准文本受发布机构许可约束）；专题只按标准编号、标题与算法公开参数描述，标准条款原文需通过发布机构获取。
- 校验方式：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，逐行比对 11 个文件。
