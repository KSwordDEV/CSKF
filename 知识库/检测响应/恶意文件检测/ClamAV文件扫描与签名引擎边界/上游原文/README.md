# ClamAV 1.5.5 上游原文归档说明

本页说明专题目录 `上游原文/` 下的归档内容：固定标签 `clamav-1.5.5`、解引用提交 `fef3d620025bbf4342535157fe553bd37c5fa801`、取得与归档日期 2026-12-30。全部内容来自对固定提交对象的静态读取与自写脚本校验，未安装、未编译、未执行任何被分析系统、依赖或测试，文中所有统计与哈希均为静态复算结果，未实测。

## 一、固定版本与提交元数据

- 上游仓库：`https://github.com/Cisco-Talos/clamav`
- 固定标签：`clamav-1.5.5`（annotated tag）
- 标签对象 hash：`0a144207e6c5cc18add599bdc8f266329009d0c9`
- tagger：`Valerie Snyder <valsnyde@cisco.com>`，时间戳 `1795017971 -0500`
- 标签消息：`ClamAV 1.5.5 release tag.`
- 标签对象内含 PGP 签名块；本次未获取公钥，签名未验证
- 解引用提交：`fef3d620025bbf4342535157fe553bd37c5fa801`
- 提交树：`d1bd967decad2c892ae81ff9e9386cfb1a03494a`
- 父提交：`d1e382393130a07833ebac9715f81c76b98a3931`、`7671b28710bebb8495ff1200b9843f363a67952f`（合并提交）
- 作者：`Valerie Snyder <valsnyde@cisco.com>`，作者时间 `1794881154 -0500`（2026-11-16T21:05:54-05:00）
- 提交者：`GitHub <noreply@github.com>`，提交时间与作者时间相同
- 提交主题：`Merge pull request #163 from cisco-sbg-emu/CLAM-3108-clamsubmit-post-1.5`
- 提交正文：`CLAM-3108: Backport clamsubmit submission repair to 1.5`
- 提交对象含 `gpgsig` 块；`%G?` 返回 `E`（缺少公钥无法校验），密钥标识 `B5690EEEBB952194`，签名未验证
- 取得与归档日期：2026-12-30
- 版本声明位置：`CMakeLists.txt` 第 21 至 23 行 `project( ClamAV VERSION "1.5.5" ...)`；`clamav-version.h.in` 第 30 行与第 38 行是构建期替换的模板宏

## 二、许可与项目声明

| 文件 | 字节 | 行 | 许可 | 原文特征 |
| --- | --- | --- | --- | --- |
| `COPYING.txt` | 18,738 | 361 | GNU GENERAL PUBLIC LICENSE Version 2, June 1991（GPL-2.0 全文） | 首行为 `GNU GENERAL PUBLIC LICENSE`，第 2 行为 `Version 2, June 1991` |
| `COPYING/COPYING.LGPL` | 26,527 | 519 | GNU LESSER GENERAL PUBLIC LICENSE Version 2.1, February 1999 | 第 2 行为 `GNU LESSER GENERAL PUBLIC LICENSE` |
| `COPYING/COPYING.unrar` | 2,403 | 52 | UnRAR 许可（非自由许可） | 第 3 至 5 行限制不得用于重建 RAR 压缩算法 |

三个文件均保留原始字节与末尾换行，未做任何改写。需要如实登记的差异是：固定提交树中名为 `COPYING` 的条目是目录（tree `c967cf664d54e2dde049db5c819df70e1f378010`），其下存放第三方许可文本，并不存在同名的根文件；全树中也不存在 180 字节的根许可候选文件。因此本专题的根许可文件是 `COPYING.txt`，上游元数据表中“根 `COPYING` 180 字节”的说法在本提交中无法复现。

其它涉及许可或第三方片段的归档文件包括 `README.md`（第 103 行起的 Licensing 与第三方组件清单）、`SECURITY.md`（安全定义与字节码签名要求）与 `NEWS.md`（版本修复记录）。本文不做任何法律解释。

## 三、全树统计与选取范围

以下数值严格照盘点结果记录，`text_lines` 仅统计 strict UTF-8 可解码 blob。

| 项目 | 数值 |
| --- | --- |
| 全树条目数 entries | 1,441 |
| blob 数 | 1,441 |
| gitlink 数 | 0 |
| 符号链接数 | 0 |
| 全树原始字节总数 blob_bytes | 27,249,389 |
| 可解码文本行数 text_lines | 365,099 |
| 零字节 blob | 2 |
| 含 CR 的 blob | 151 |
| 非 UTF-8 blob | 239 |
| 非空但无末尾换行的 blob | 52 |
| 字节数 ≥ 5,000,000 的 blob | 0 |
| 合规候选数 | 1,169 |
| 全树含禁用字面量的文件数 | 170 |
| 全树含禁用字面量的行数 | 1,055 |
| 路径含禁用字面量的条目数 | 1 |
| 模式 `100644` | 1,397 |
| 模式 `100755` | 44 |

归档从中选取 90 个文件。未选条目共 1,351 个，其中合规候选 1,079 个、非合规 272 个；未选原因计数为零字节 2、含 CR 151、非 UTF-8 239、路径含禁用字面量 1。

未选条目按顶层目录分布（全部条目）：

| 顶层 | 条目数 |
| --- | --- |
| `.clang-format` | 1 |
| `.devcontainer` | 5 |
| `.dockerignore` | 1 |
| `.gitattributes` | 1 |
| `.github` | 6 |
| `.gitignore` | 1 |
| `CODE_OF_CONDUCT.md` | 1 |
| `COPYING` | 10 |
| `Cargo.lock` | 1 |
| `ChangeLog.md` | 1 |
| `INSTALL-cross-linux-arm64.md` | 1 |
| `INSTALL-cross-windows-arm64.md` | 1 |
| `INSTALL.md` | 1 |
| `Jenkinsfile` | 1 |
| `README.Docker.md` | 1 |
| `certs` | 2 |
| `clam-format` | 1 |
| `clamav-config.h.cmake.in` | 1 |
| `clamav-config.in` | 1 |
| `clamav-milter` | 10 |
| `clamav-types.h.in` | 1 |
| `clambc` | 2 |
| `clamconf` | 2 |
| `clamd` | 12 |
| `clamdscan` | 5 |
| `clamdtop` | 2 |
| `clamonacc` | 25 |
| `clamscan` | 4 |
| `clamsubmit` | 1 |
| `cmake` | 33 |
| `common` | 30 |
| `docs` | 10 |
| `etc` | 2 |
| `examples` | 18 |
| `freshclam` | 9 |
| `fuzz` | 7 |
| `libclamav` | 336 |
| `libclamav.pc.in` | 1 |
| `libclamav_rust` | 17 |
| `libclammspack` | 220 |
| `libclamunrar` | 159 |
| `libclamunrar_iface` | 5 |
| `libfreshclam` | 7 |
| `logo.png` | 1 |
| `platform.h.in` | 1 |
| `sigtool` | 3 |
| `target.h.cmake.in` | 1 |
| `unit_tests` | 343 |
| `win32` | 46 |

归档最大文件为 `NEWS.md`，309,138 字节、7,564 行。

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行 |
| --- | --- | --- | --- |
| G1 许可、版本与项目声明 | 10 | 421,077 | 10,258 |
| G2 官方手册与配置样例 | 8 | 111,515 | 3,051 |
| G3 签名库加载、解析与匹配引擎 | 10 | 544,900 | 15,298 |
| G4 正则、字节码与启发式判定 | 9 | 368,082 | 10,592 |
| G5 文件格式解析层 | 12 | 1,299,903 | 33,750 |
| G6 扫描引擎、递归与资源限制 | 10 | 590,824 | 17,124 |
| G7 clamd 守护进程与并发会话 | 8 | 220,170 | 6,547 |
| G8 命令行与按需扫描客户端 | 10 | 239,904 | 6,969 |
| G9 签名更新、签名工具与扫描动作 | 7 | 594,732 | 16,431 |
| G10 Rust 组件与测试入口 | 6 | 214,313 | 5,552 |
| 合计 | 90 | 4,605,420 | 125,572 |

## 五、归档文件清单

### G1 许可、版本与项目声明

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `CMakeLists.txt` | 45,619 | 1,278 |
| `CMakeOptions.cmake` | 3,782 | 131 |
| `COPYING.txt` | 18,738 | 361 |
| `COPYING/COPYING.LGPL` | 26,527 | 519 |
| `COPYING/COPYING.unrar` | 2,403 | 52 |
| `Cargo.toml` | 90 | 8 |
| `NEWS.md` | 309,138 | 7,564 |
| `README.md` | 5,659 | 146 |
| `SECURITY.md` | 7,016 | 131 |
| `clamav-version.h.in` | 2,105 | 68 |

### G2 官方手册与配置样例

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `docs/man/clamd.8.in` | 8,075 | 158 |
| `docs/man/clamd.conf.5.in` | 30,310 | 884 |
| `docs/man/clamonacc.8.in` | 2,630 | 84 |
| `docs/man/clamscan.1.in` | 16,943 | 357 |
| `docs/man/freshclam.conf.5.in` | 8,304 | 229 |
| `docs/man/sigtool.1.in` | 6,842 | 221 |
| `etc/clamd.conf.sample` | 30,453 | 897 |
| `etc/freshclam.conf.sample` | 7,958 | 221 |

### G3 签名库加载、解析与匹配引擎

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `libclamav/cvd.c` | 29,343 | 989 |
| `libclamav/matcher-ac.c` | 124,922 | 3,249 |
| `libclamav/matcher-bm.c` | 15,075 | 426 |
| `libclamav/matcher-byte-comp.c` | 38,894 | 1,013 |
| `libclamav/matcher-hash.c` | 14,660 | 467 |
| `libclamav/matcher-pcre.c` | 28,109 | 781 |
| `libclamav/matcher.c` | 57,806 | 1,527 |
| `libclamav/matcher.h` | 15,167 | 395 |
| `libclamav/readdb.c` | 212,655 | 6,231 |
| `libclamav/readdb.h` | 8,269 | 220 |

### G4 正则、字节码与启发式判定

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `libclamav/bytecode.c` | 129,349 | 3,649 |
| `libclamav/bytecode_api.c` | 70,835 | 2,291 |
| `libclamav/bytecode_detect.c` | 9,711 | 329 |
| `libclamav/bytecode_vm.c` | 55,814 | 1,341 |
| `libclamav/dlp.c` | 22,630 | 665 |
| `libclamav/filetypes.c` | 23,198 | 541 |
| `libclamav/openioc.c` | 10,625 | 335 |
| `libclamav/regex_list.c` | 29,018 | 916 |
| `libclamav/regex_suffix.c` | 16,902 | 525 |

### G5 文件格式解析层

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `libclamav/elf.c` | 31,587 | 891 |
| `libclamav/mbox.c` | 157,982 | 4,596 |
| `libclamav/message.c` | 78,372 | 2,666 |
| `libclamav/ole2_extract.c` | 116,243 | 3,263 |
| `libclamav/ooxml.c` | 19,987 | 479 |
| `libclamav/pdf.c` | 171,868 | 5,153 |
| `libclamav/pdfdecode.c` | 38,101 | 1,108 |
| `libclamav/pe.c` | 223,628 | 5,866 |
| `libclamav/pe.h` | 4,325 | 99 |
| `libclamav/unzip.c` | 78,875 | 2,147 |
| `libclamav/vba_extract.c` | 88,285 | 2,477 |
| `libclamav/xlm_extract.c` | 290,650 | 5,005 |

### G6 扫描引擎、递归与资源限制

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `libclamav/blob.c` | 16,489 | 693 |
| `libclamav/cache.c` | 26,024 | 831 |
| `libclamav/clamav.h` | 111,780 | 2,686 |
| `libclamav/events.c` | 14,642 | 512 |
| `libclamav/fmap.c` | 47,860 | 1,661 |
| `libclamav/fmap.h` | 18,620 | 479 |
| `libclamav/others.c` | 112,143 | 3,060 |
| `libclamav/scan_layer.c` | 6,376 | 232 |
| `libclamav/scanners.c` | 230,955 | 6,830 |
| `libclamav/scanners.h` | 5,935 | 140 |

### G7 clamd 守护进程与并发会话

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `clamd/clamd.c` | 31,275 | 927 |
| `clamd/clamd_others.c` | 21,531 | 723 |
| `clamd/localserver.c` | 6,891 | 203 |
| `clamd/scanner.c` | 22,676 | 666 |
| `clamd/server-th.c` | 69,284 | 1,867 |
| `clamd/session.c` | 22,754 | 655 |
| `clamd/tcpserver.c` | 5,999 | 196 |
| `clamd/thrmgr.c` | 39,760 | 1,310 |

### G8 命令行与按需扫描客户端

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `clamdscan/clamdscan.c` | 9,094 | 263 |
| `clamdscan/client.c` | 15,835 | 506 |
| `clamdscan/proto.c` | 18,907 | 656 |
| `clamonacc/clamonacc.c` | 14,875 | 478 |
| `clamonacc/fanotif/fanotif.c` | 12,405 | 323 |
| `clamonacc/inotif/inotif.c` | 32,494 | 886 |
| `clamonacc/scan/thread.c` | 14,561 | 426 |
| `clamscan/clamscan.c` | 22,615 | 401 |
| `clamscan/manager.c` | 63,160 | 2,043 |
| `clamsubmit/clamsubmit.c` | 35,958 | 987 |

### G9 签名更新、签名工具与扫描动作

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `common/actions.c` | 114,987 | 3,947 |
| `common/optparser.c` | 109,109 | 1,604 |
| `freshclam/freshclam.c` | 76,480 | 2,204 |
| `libfreshclam/libfreshclam.c` | 38,972 | 1,086 |
| `libfreshclam/libfreshclam.h` | 11,082 | 268 |
| `libfreshclam/libfreshclam_internal.c` | 103,103 | 2,982 |
| `sigtool/sigtool.c` | 140,999 | 4,340 |

### G10 Rust 组件与测试入口

| 路径（相对 tagdir） | 字节 | 行 |
| --- | --- | --- |
| `libclamav_rust/src/cvd.rs` | 28,496 | 821 |
| `libclamav_rust/src/evidence.rs` | 17,481 | 532 |
| `libclamav_rust/src/fuzzy_hash.rs` | 18,563 | 560 |
| `unit_tests/CMakeLists.txt` | 28,203 | 637 |
| `unit_tests/check_clamav.c` | 93,206 | 2,407 |
| `unit_tests/check_matchers.c` | 28,364 | 595 |

以上共 90 个文件，原始字节未做任何改动：不转码、不补换行、不改任何字符，每个文件都与固定提交对象的 blob 逐字节一致。

## 六、SHA-256 清单与校验

- 清单文件：`上游原文/SHA256SUMS.txt`，共 90 行、8,995 字节
- 自身 SHA-256：`f8437c01901bd2c3abfc375b2c2bafd4034eed5e82bdefc9047f0bffe1e47dca`
- 首行原文：`0cc3c3db21ec3b65351997167d76e48dd9f86bfbc52a8169e7b78a4dfd1e2eea  clamav-1.5.5/CMakeLists.txt`
- 末行原文：`cfad0c6914aff5eabde517bcea08fc0e502131fef2711a229dded50ce728103b  clamav-1.5.5/unit_tests/check_matchers.c`
- 格式：每行 `<64 位小写 sha256>  <tagdir>/<仓库相对路径>`，按路径码点排序
- 逐项复算：90 个归档文件的 SHA-256 全部与清单一致；blob SHA-1 亦与固定提交对象一致
- 合规统计：90 个文件全部为合法 UTF-8、无 BOM、无 CR、非空、末尾有换行；无末尾换行的文件为 0 个
- 复验方式：在包含 `上游原文/` 的目录下执行 `sha256sum -c SHA256SUMS.txt`（本专题未执行该命令，仅由自写脚本复算）

## 七、归档禁用字面量行登记

下表按路径码点排序列出归档中实际包含禁用字面量的文件及其行号（行号升序）。本页不写出禁用词本身。

- `CMakeLists.txt`：第 135、687、740 行
- `clamd/clamd_others.c`：第 476 行
- `clamd/server-th.c`：第 536、774、1148、1196、1209、1235、1266、1329、1335、1343 行
- `clamd/session.c`：第 289、606、610 行
- `clamd/thrmgr.c`：第 414 行
- `clamdscan/clamdscan.c`：第 174 行
- `clamonacc/inotif/inotif.c`：第 84、137 行
- `clamonacc/scan/thread.c`：第 77、110 行
- `clamscan/manager.c`：第 79、505、895、1682、1827、1832、1837、1848、1858、1871、1913、1919 行
- `common/optparser.c`：第 23、329、552、562、607 行
- `freshclam/freshclam.c`：第 1035 行
- `libclamav/blob.c`：第 681 行
- `libclamav/bytecode.c`：第 181、502、798、969、1668、1673、2176、2201、2228、2357、2945、3055 行
- `libclamav/bytecode_api.c`：第 166、202、203、476 行
- `libclamav/bytecode_vm.c`：第 707、1019、1312 行
- `libclamav/cache.c`：第 687 行
- `libclamav/elf.c`：第 802 行
- `libclamav/events.c`：第 71、178、261、319、377、440 行
- `libclamav/filetypes.c`：第 525 行
- `libclamav/fmap.c`：第 62、445 行
- `libclamav/matcher-ac.c`：第 729、2064、2483、2497、2722、3059、3070、3197 行
- `libclamav/matcher-bm.c`：第 77 行
- `libclamav/matcher-hash.c`：第 153 行
- `libclamav/matcher-pcre.c`：第 203、427、491、536、631、721 行
- `libclamav/matcher.c`：第 503、666、777、933 行
- `libclamav/mbox.c`：第 284、330、332、336、337、339、340、341、390、483、810、1051、1127、1293、1467、1468、1615、1628、1770、2017、2170、2455、2702、3047、3179、3330、3630、3832、3854、3891、3940 行
- `libclamav/message.c`：第 21、387、446、1174、1270、1314、1777、1779、1828、2244、2320、2450 行
- `libclamav/ole2_extract.c`：第 947、3125 行
- `libclamav/others.c`：第 669、679、1201、1641、2256、2718 行
- `libclamav/pdf.c`：第 23、24、1298、1494、1766、1878、3960、4108 行
- `libclamav/pdfdecode.c`：第 76、242、875 行
- `libclamav/pe.c`：第 120、215、412、2410、2418、2453、2478、2825、2850、2890、3135、3257、3352、3791、3816、3855、4309、4436、4441、4444、4451、4457、4568、5011、5014、5022、5025、5050、5051、5065、5072、5138、5139、5181、5217、5228、5259、5409、5454、5779 行
- `libclamav/pe.h`：第 45 行
- `libclamav/readdb.c`：第 205、226、243、546、1771、2342、3616、3678、3734、3818、3832、3937、4028、4046、4175、4418、4460、4554、5155、5197、6173 行
- `libclamav/regex_list.c`：第 593、791 行
- `libclamav/scanners.c`：第 413、899、1620、2581、2989、3099、3792、3809、3841、3891、3906、4003、4019、4034、4049、4064、5369、5478 行
- `libclamav/unzip.c`：第 22、422、692、755 行
- `libclamav/vba_extract.c`：第 294、295、1826 行
- `libclamav/xlm_extract.c`：第 3880 行
- `libclamav_rust/src/fuzzy_hash.rs`：第 246、284、344 行
- `libfreshclam/libfreshclam.c`：第 506 行
- `libfreshclam/libfreshclam_internal.c`：第 2848 行
- `sigtool/sigtool.c`：第 111、119、1457、2797、3020 行
- `unit_tests/check_clamav.c`：第 328、356、382、410 行

以上 44 个文件共 258 行

## 八、文档关系与静态边界

- 专题入口：[README.md](../README.md)
- 机制与源码拆解：[机制与源码拆解.md](../机制与源码拆解.md)
- 检测映射：[检测映射.md](../检测映射.md)
- 逐段注释索引：[拆解注释/README.md](../拆解注释/README.md)
- 来源与许可说明：[来源说明](../../../../参考资料/来源说明/红队与对抗/ClamAV文件扫描与签名引擎边界.md)

本页全部内容来自静态阅读与自写脚本复算，未安装、未编译、未执行任何被分析系统、依赖或测试，所有统计与哈希均未实测。

<!-- kb-navigation:start -->

- [clamav-1.5.5/](clamav-1.5.5/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
