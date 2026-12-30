# OpenSSL 握手与证书校验边界 上游原文说明（openssl-4.1.1，固定提交归档）

本页记录 OpenSSL 握手与证书校验边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `openssl-4.1.1` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/openssl/openssl>
- 固定标签：`openssl-4.1.1`（该标签是 annotated tag，标签对象 `084cfcafe95b030d95397788996ddcd5a2130e80`，tagger 为 `openssl-machine <openssl-machine@openssl.org>`，标签消息首行为 `OpenSSL 4.1.1 release tag`，含 PGP 签名块（仅登记存在，签名未验证）。）
- 解引用提交：`e6d19b7ea82019f3b12f1dc6c291e4d7bda36e39`
- 提交树：`cf90c8e563e463b7ea1bb1471c793b6031b3a861`；父提交：`8db97243ec76e94e9b38ba0cacb00685d71a08da`
- 作者与提交者：作者 `openssl-machine <openssl-machine@openssl.org>`（2026-12-01T14:08:33Z，UTC 2026-12-01T14:08:33Z）；提交者 `openssl-machine <openssl-machine@openssl.org>`（2026-12-01T14:08:34Z，UTC 2026-12-01T14:08:34Z）
- 提交主题：`Prepare for release of 4.1.1`；正文：`Reviewed-by: Neil Horman <nhorman@openssl.org> / Reviewed-by: Tomas Mraz <tomas@openssl.foundation> / Merge-date: Tue Dec  1 14:08:33 2026 / Release: yes`；commit 对象不含签名头
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：VERSION.dat 第 1-3 行为 MAJOR=4、MINOR=1、PATCH=1，第 6 行为 RELEASE_DATE 为 1 Dec 2026
- 归档体量：90 个文件、3,475,701 字节、106,976 行；单文件最大 `ssl/ssl_lib.c`（242,062 字节、8,937 行）

## 二、许可与项目声明

- `LICENSE.txt`（10,175 字节、177 行）
- LICENSE.txt 为 10,175 字节、177 行，Apache License 2.0 全文
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **6,140** 个条目（blob 6,129 个，gitlink 11 个，符号链接 0 个）；blob 总字节 **138,957,196**，合法 UTF-8 文本按 `splitlines()` 计 **1,929,562** 行
- 全树属性：空文件 4 个；含 CR 117 个；非合法 UTF-8 151 个；非空且无末尾换行 164 个（含非 UTF-8 原始字节）；含 BOM 1 个；大小不低于 5,000,000 字节 3 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **5,969** 个；本专题归档 **90** 个，未选合规候选 **5,879** 个；未选条目合计 **6,050** 个（含 171 个非合规条目）
- 归档体量：90 个文件、3,475,701 字节、106,976 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 131 个、522 行；归档内含禁用字面量的文件 10 个、17 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本许可与构建元数据 | 7 | 279,040 | 7,243 |
| 2. TLS状态机与握手入口 | 11 | 1,269,924 | 40,749 |
| 3. 扩展记录层与记录保护 | 10 | 489,736 | 14,178 |
| 4. 证书链验证与信任存储 | 12 | 306,962 | 10,070 |
| 5. 证书扩展与名称约束 | 10 | 229,263 | 7,273 |
| 6. ASN.1编码与PEM及BIO输入 | 10 | 194,362 | 6,902 |
| 7. EVP取用与默认提供者 | 10 | 278,588 | 8,608 |
| 8. 错误配置初始化与公共头 | 10 | 280,717 | 8,510 |
| 9. TLS与证书验证手册 | 10 | 147,109 | 3,443 |
| 合计 | 90 | 3,475,701 | 106,976 |

## 五、90 个归档文件清单

### 5.1 版本许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `LICENSE.txt` | 10,175 | 177 |
| `README.md` | 8,594 | 264 |
| `README-PROVIDERS.md` | 5,459 | 145 |
| `VERSION.dat` | 99 | 7 |
| `Configure` | 150,467 | 3,965 |
| `build.info` | 31,149 | 580 |
| `INSTALL.md` | 73,097 | 2,105 |

### 5.2 TLS状态机与握手入口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `ssl/ssl_lib.c` | 242,062 | 8,937 |
| `ssl/ssl_local.h` | 136,479 | 3,631 |
| `ssl/ssl_conf.c` | 38,686 | 1,216 |
| `ssl/ssl_cert.c` | 37,086 | 1,381 |
| `ssl/ssl_ciph.c` | 74,021 | 2,399 |
| `ssl/s3_lib.c` | 149,878 | 5,703 |
| `ssl/t1_lib.c` | 173,849 | 5,121 |
| `ssl/tls13_enc.c` | 39,452 | 1,092 |
| `ssl/statem/statem.c` | 35,936 | 1,100 |
| `ssl/statem/statem_clnt.c` | 159,190 | 4,802 |
| `ssl/statem/statem_srvr.c` | 183,285 | 5,367 |

### 5.3 扩展记录层与记录保护

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `ssl/statem/extensions.c` | 83,677 | 2,346 |
| `ssl/statem/extensions_clnt.c` | 101,533 | 2,964 |
| `ssl/statem/extensions_srvr.c` | 97,193 | 2,777 |
| `ssl/statem/statem_local.h` | 25,090 | 610 |
| `ssl/record/rec_layer_s3.c` | 57,918 | 1,676 |
| `ssl/record/record.h` | 9,532 | 235 |
| `ssl/record/methods/tls_common.c` | 72,289 | 2,334 |
| `ssl/record/methods/tls13_meth.c` | 18,624 | 551 |
| `ssl/record/methods/ssl3_cbc.c` | 14,839 | 419 |
| `ssl/record/methods/tls_pad.c` | 9,041 | 266 |

### 5.4 证书链验证与信任存储

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `crypto/x509/x509_vfy.c` | 147,920 | 4,403 |
| `crypto/x509/x509_vpm.c` | 28,252 | 1,067 |
| `crypto/x509/x509_lu.c` | 30,947 | 1,234 |
| `crypto/x509/x509_cmp.c` | 16,913 | 597 |
| `crypto/x509/x509_set.c` | 8,594 | 320 |
| `crypto/x509/x509_trust.c` | 9,417 | 305 |
| `crypto/x509/by_dir.c` | 13,189 | 448 |
| `crypto/x509/by_file.c` | 8,300 | 286 |
| `crypto/x509/by_store.c` | 9,591 | 301 |
| `crypto/x509/pcy_tree.c` | 23,165 | 726 |
| `crypto/x509/pcy_cache.c` | 6,353 | 226 |
| `crypto/x509/pcy_node.c` | 4,321 | 157 |

### 5.5 证书扩展与名称约束

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `crypto/x509/v3_purp.c` | 49,024 | 1,426 |
| `crypto/x509/v3_san.c` | 21,637 | 704 |
| `crypto/x509/v3_ncons.c` | 26,894 | 864 |
| `crypto/x509/v3_addr.c` | 43,846 | 1,432 |
| `crypto/x509/v3_asid.c` | 28,926 | 932 |
| `crypto/x509/v3_crld.c` | 22,482 | 739 |
| `crypto/x509/v3_cpols.c` | 17,657 | 533 |
| `crypto/x509/v3_akid.c` | 8,933 | 272 |
| `crypto/x509/v3_skid.c` | 3,072 | 108 |
| `crypto/x509/v3_genn.c` | 6,792 | 263 |

### 5.6 ASN.1编码与PEM及BIO输入

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `crypto/asn1/tasn_dec.c` | 38,440 | 1,270 |
| `crypto/asn1/tasn_enc.c` | 20,018 | 652 |
| `crypto/asn1/tasn_utl.c` | 8,471 | 321 |
| `crypto/asn1/a_verify.c` | 7,262 | 242 |
| `crypto/asn1/a_sign.c` | 8,865 | 296 |
| `crypto/pem/pem_lib.c` | 31,056 | 1,058 |
| `crypto/pem/pem_pkey.c` | 12,894 | 451 |
| `crypto/bio/bio_lib.c` | 26,390 | 1,123 |
| `crypto/bio/bio_sock.c` | 13,422 | 513 |
| `crypto/bio/bio_addr.c` | 27,544 | 976 |

### 5.7 EVP取用与默认提供者

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `crypto/evp/evp_enc.c` | 48,012 | 1,624 |
| `crypto/evp/evp_lib.c` | 36,579 | 1,298 |
| `crypto/evp/evp_fetch.c` | 27,640 | 780 |
| `crypto/evp/evp_pkey.c` | 7,537 | 271 |
| `crypto/evp/digest.c` | 31,752 | 1,112 |
| `crypto/evp/signature.c` | 42,499 | 1,227 |
| `crypto/evp/exchange.c` | 20,297 | 651 |
| `crypto/evp/keymgmt_meth.c` | 19,263 | 617 |
| `providers/defltprov.c` | 39,370 | 845 |
| `providers/baseprov.c` | 5,639 | 183 |

### 5.8 错误配置初始化与公共头

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `crypto/err/err.c` | 24,707 | 877 |
| `crypto/err/err_save.c` | 4,305 | 154 |
| `crypto/conf/conf_def.c` | 28,413 | 1,005 |
| `crypto/conf/conf_lib.c` | 11,123 | 485 |
| `crypto/conf/conf_mod.c` | 19,989 | 762 |
| `crypto/init.c` | 15,487 | 507 |
| `crypto/ex_data.c` | 13,804 | 502 |
| `crypto/mem.c` | 10,628 | 444 |
| `include/openssl/ssl.h.in` | 115,748 | 2,920 |
| `include/openssl/x509_vfy.h.in` | 36,513 | 854 |

### 5.9 TLS与证书验证手册

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `doc/man7/ossl-guide-tls-introduction.pod` | 17,279 | 321 |
| `doc/man7/ossl-guide-tls-client-block.pod` | 24,647 | 588 |
| `doc/man7/ossl-guide-tls-server-block.pod` | 13,752 | 329 |
| `doc/man7/ossl-guide-quic-introduction.pod` | 9,312 | 195 |
| `doc/man7/provider.pod` | 9,579 | 285 |
| `doc/man7/property.pod` | 7,753 | 215 |
| `doc/man3/SSL_CTX_set_verify.pod` | 15,482 | 381 |
| `doc/man3/SSL_CTX_load_verify_locations.pod` | 7,771 | 204 |
| `doc/man3/X509_verify_cert.pod` | 22,014 | 490 |
| `doc/man3/X509_VERIFY_PARAM_set_flags.pod` | 19,520 | 435 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,250 字节；自身 SHA-256 为 `21f180601a0134fe8bb27b9c9f48e1abfebc628e0154dcb78b5a2d15309cd1aa`
- 首行：`b7fc90e4f8e6e30e28f29957e728db0125ed195125c3880a2b633718e1f2822c  openssl-4.1.1/Configure`
- 末行：`1c6d489de1759462c12a6e5164958f305e10e7b77777554c63b584174e0743c0  openssl-4.1.1/ssl/tls13_enc.c`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `Configure`：第 188 行
- `INSTALL.md`：第 2069 行
- `README.md`：第 206、244 行
- `crypto/asn1/tasn_enc.c`：第 240 行
- `crypto/asn1/tasn_utl.c`：第 293、301 行
- `crypto/x509/v3_purp.c`：第 92 行
- `crypto/x509/v3_san.c`：第 693 行
- `ssl/record/methods/tls_common.c`：第 420 行
- `ssl/ssl_lib.c`：第 2182、2624、2689、2974、5591、5955 行
- `ssl/statem/statem_clnt.c`：第 2970 行

以上 10 个文件共 17 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[OpenSSL握手与证书校验边界](../../../../参考资料/来源说明/红队与对抗/OpenSSL握手与证书校验边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [openssl-4.1.1/](openssl-4.1.1/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
