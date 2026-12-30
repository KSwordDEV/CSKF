# ClamAV 1.5.5 拆解注释索引

本目录收录五篇逐段注释，合计节选 124 处，覆盖 90 个不同的归档文件。全部内容来自固定标签 `clamav-1.5.5` 解引用提交 `fef3d620025bbf4342535157fe553bd37c5fa801` 的原始字节，取得与归档日期为 2026-12-30。每处节选都由脚本从归档按 1-based 闭区间抽取，围栏内文本与归档原文逐行一致。本索引与五篇注释全部来自静态阅读，未安装、未编译、未执行任何被分析系统、依赖或测试，文中涉及的机制判断、默认值与错误路径均未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-许可版本构建与配置文档注释.md](01-许可版本构建与配置文档注释.md) | 25 | 18 | `CMakeLists.txt` L13-L49（节选 13-33、35-49）<br>`CMakeOptions.cmake` L35-L119（节选 35-38、107-119）<br>`COPYING.txt` L1-L7（节选 1-7）<br>`COPYING/COPYING.LGPL` L1-L12（节选 1-12）<br>`COPYING/COPYING.unrar` L1-L9（节选 1-9）<br>`Cargo.toml` L1-L8（节选 1-8）<br>`NEWS.md` L6-L24（节选 6-24）<br>`README.md` L103-L120（节选 103-120）<br>`SECURITY.md` L5-L13（节选 5-13）<br>`clamav-version.h.in` L26-L38（节选 26-38）<br>`docs/man/clamd.8.in` L13-L29（节选 13-29）<br>`docs/man/clamd.conf.5.in` L39-L760（节选 39-44、105-118、285-298、358-391、643-666、750-760）<br>`docs/man/clamonacc.8.in` L8-L10（节选 8-10）<br>`docs/man/clamscan.1.in` L274-L281（节选 274-281）<br>`docs/man/freshclam.conf.5.in` L99-L120（节选 99-120）<br>`docs/man/sigtool.1.in` L113-L127（节选 113-127）<br>`etc/clamd.conf.sample` L1-L20（节选 1-20）<br>`etc/freshclam.conf.sample` L1-L20（节选 1-20） |
| [02-签名库加载与匹配引擎注释.md](02-签名库加载与匹配引擎注释.md) | 23 | 12 | `libclamav/cvd.c` L291-L583（节选 291-312、476-500、559-583）<br>`libclamav/matcher-ac.c` L51-L2044（节选 51-69、645-679、2041-2044）<br>`libclamav/matcher-bm.c` L39-L64（节选 39-64）<br>`libclamav/matcher-byte-comp.c` L452-L470（节选 452-470）<br>`libclamav/matcher-hash.c` L29-L45（节选 29-45）<br>`libclamav/matcher-pcre.c` L54-L392（节选 54-57、369-392）<br>`libclamav/matcher.c` L120-L232（节选 120-142、207-232）<br>`libclamav/matcher.h` L66-L263（节选 66-73、253-263）<br>`libclamav/readdb.c` L1060-L5169（节选 1060-1068、2350-2362、4746-4760、5087-5095、5156-5169）<br>`libclamav/readdb.h` L35-L60（节选 35-60）<br>`libclamav/regex_list.c` L150-L168（节选 150-168）<br>`libclamav/regex_suffix.c` L475-L496（节选 475-496） |
| [03-字节码启发式与扫描引擎注释.md](03-字节码启发式与扫描引擎注释.md) | 27 | 20 | `libclamav/blob.c` L177-L200（节选 177-200）<br>`libclamav/bytecode.c` L238-L2680（节选 238-244、1615-1632、2655-2680）<br>`libclamav/bytecode_api.c` L1790-L1807（节选 1790-1807）<br>`libclamav/bytecode_detect.c` L182-L205（节选 182-205）<br>`libclamav/bytecode_vm.c` L41-L130（节选 41-72、125-130）<br>`libclamav/cache.c` L566-L810（节选 566-590、781-810）<br>`libclamav/clamav.h` L307-L354（节选 307-330、350-354）<br>`libclamav/dlp.c` L37-L74（节选 37-74）<br>`libclamav/events.c` L51-L66（节选 51-66）<br>`libclamav/filetypes.c` L300-L328（节选 300-328）<br>`libclamav/fmap.c` L51-L1019（节选 51-61、999-1019）<br>`libclamav/fmap.h` L186-L204（节选 186-204）<br>`libclamav/openioc.c` L176-L217（节选 176-217）<br>`libclamav/others.c` L1215-L1317（节选 1215-1250、1296-1317）<br>`libclamav/scan_layer.c` L117-L167（节选 117-167）<br>`libclamav/scanners.c` L3385-L3420（节选 3385-3420）<br>`libclamav/scanners.h` L42-L70（节选 42-70）<br>`libclamav_rust/src/cvd.rs` L325-L350（节选 325-350）<br>`libclamav_rust/src/evidence.rs` L45-L76（节选 45-76）<br>`libclamav_rust/src/fuzzy_hash.rs` L413-L435（节选 413-435） |
| [04-文件格式解析层注释.md](04-文件格式解析层注释.md) | 21 | 12 | `libclamav/elf.c` L675-L700（节选 675-700）<br>`libclamav/mbox.c` L272-L745（节选 272-282、565-575、723-745）<br>`libclamav/message.c` L207-L946（节选 207-232、910-946）<br>`libclamav/ole2_extract.c` L1094-L1118（节选 1094-1118）<br>`libclamav/ooxml.c` L421-L450（节选 421-450）<br>`libclamav/pdf.c` L745-L3775（节选 745-752、3042-3050、3747-3775）<br>`libclamav/pdfdecode.c` L67-L540（节选 67-75、520-540）<br>`libclamav/pe.c` L121-L3778（节选 121-126、3306-3312、3749-3778）<br>`libclamav/pe.h` L75-L88（节选 75-88）<br>`libclamav/unzip.c` L693-L922（节选 693-704、913-922）<br>`libclamav/vba_extract.c` L359-L380（节选 359-380）<br>`libclamav/xlm_extract.c` L4609-L4640（节选 4609-4640） |
| [05-守护进程客户端与签名更新注释.md](05-守护进程客户端与签名更新注释.md) | 28 | 28 | `clamd/clamd.c` L486-L500（节选 486-500）<br>`clamd/clamd_others.c` L92-L120（节选 92-120）<br>`clamd/localserver.c` L53-L80（节选 53-80）<br>`clamd/scanner.c` L575-L600（节选 575-600）<br>`clamd/server-th.c` L67-L94（节选 67-94）<br>`clamd/session.c` L75-L110（节选 75-110）<br>`clamd/tcpserver.c` L52-L80（节选 52-80）<br>`clamd/thrmgr.c` L695-L720（节选 695-720）<br>`clamdscan/clamdscan.c` L62-L90（节选 62-90）<br>`clamdscan/client.c` L168-L200（节选 168-200）<br>`clamdscan/proto.c` L74-L100（节选 74-100）<br>`clamonacc/clamonacc.c` L333-L360（节选 333-360）<br>`clamonacc/fanotif/fanotif.c` L66-L100（节选 66-100）<br>`clamonacc/inotif/inotif.c` L138-L160（节选 138-160）<br>`clamonacc/scan/thread.c` L112-L136（节选 112-136）<br>`clamscan/clamscan.c` L76-L100（节选 76-100）<br>`clamscan/manager.c` L295-L330（节选 295-330）<br>`clamsubmit/clamsubmit.c` L325-L350（节选 325-350）<br>`common/actions.c` L526-L552（节选 526-552）<br>`common/optparser.c` L59-L73（节选 59-73）<br>`freshclam/freshclam.c` L278-L300（节选 278-300）<br>`libfreshclam/libfreshclam.c` L97-L110（节选 97-110）<br>`libfreshclam/libfreshclam.h` L30-L41（节选 30-41）<br>`libfreshclam/libfreshclam_internal.c` L862-L880（节选 862-880）<br>`sigtool/sigtool.c` L1071-L1100（节选 1071-1100）<br>`unit_tests/CMakeLists.txt` L365-L404（节选 365-404）<br>`unit_tests/check_clamav.c` L1810-L1838（节选 1810-1838）<br>`unit_tests/check_matchers.c` L201-L241（节选 201-241） |
| 合计 | 124 | 90 | 五篇合计覆盖 90 个不同归档文件 |

## 与主文的对应关系

五篇注释按专题主文 `机制与源码拆解.md` 的章节顺序组织：第一篇对应许可、版本、构建与配置文档层，第二篇对应签名库加载与匹配引擎，第三篇对应字节码、启发式判定与扫描引擎资源边界，第四篇对应文件格式解析层，第五篇对应守护进程、客户端、签名更新与测试入口。每处节选的讲解都标注了机制含义、输入边界、失败路径与可观测后果，可与主文相应章节交叉阅读。

## 使用说明

归档共 90 个文件、4,605,420 字节、125,572 行，全部为合法 UTF-8、无 BOM、无 CR、非空、末尾有换行，且与固定提交对象逐字节一致；归档中无末尾换行的文件为 0 个。

归档中有 44 个文件共 258 行包含禁用字面量，逐文件逐行登记见 `上游原文/README.md` 第七节；五篇注释的节选区间均已避开这些行。

SHA-256 清单 `上游原文/SHA256SUMS.txt` 共 90 行、8,995 字节，自身 SHA-256 为 `f8437c01901bd2c3abfc375b2c2bafd4034eed5e82bdefc9047f0bffe1e47dca`；首行为 `0cc3c3db21ec3b65351997167d76e48dd9f86bfbc52a8169e7b78a4dfd1e2eea  clamav-1.5.5/CMakeLists.txt`，末行为 `cfad0c6914aff5eabde517bcea08fc0e502131fef2711a229dded50ce728103b  clamav-1.5.5/unit_tests/check_matchers.c`。

## 复验方法

1. 在工作区根执行 `python -m b14_sha --slug clamav` 可重新生成并核对清单；
2. 执行 `python -m b14_validate --slug clamav` 可复核归档、节选内容、索引表与全部链接；
3. 逐处节选可按注释中标记行给出的归档路径与 1-based 闭区间行号在归档中直接对照。

<!-- kb-navigation:start -->

- [01-许可版本构建与配置文档注释.md](01-许可版本构建与配置文档注释.md)
- [02-签名库加载与匹配引擎注释.md](02-签名库加载与匹配引擎注释.md)
- [03-字节码启发式与扫描引擎注释.md](03-字节码启发式与扫描引擎注释.md)
- [04-文件格式解析层注释.md](04-文件格式解析层注释.md)
- [05-守护进程客户端与签名更新注释.md](05-守护进程客户端与签名更新注释.md)

<!-- kb-navigation:end -->
