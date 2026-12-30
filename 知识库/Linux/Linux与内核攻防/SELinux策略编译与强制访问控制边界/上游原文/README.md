# SELinux 策略编译与强制访问控制边界 上游原文说明（v3.12.2，固定提交归档）

本页记录 SELinux 策略编译与强制访问控制边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `selinux-v3.12.2` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/SELinuxProject/selinux>
- 固定标签：`v3.12.2`（该标签是 annotated tag，标签对象 `d47d7517b4454e12af055dbdaec3cb4c3a040847`，tagger 为 `Petr Lautrbach <lautrbach@redhat.com>`，标签消息首行为 `Release 3.12.2`，对象中未见签名块，签名未验证。）
- 解引用提交：`3894302f28eb5f199ad7c0322c4df470f228f9fb`
- 提交树：`f932ef9e7d5cd6768a1618a5680c8e8d7b9abbb8`；父提交：`90dffb5587f55c2b9c1dd90f7bf88434429e8fe3`
- 作者与提交者：作者 `Petr Lautrbach <lautrbach@redhat.com>`（2026-12-29T11:09:29+01:00，UTC 2026-12-29T10:09:29Z）；提交者 `Petr Lautrbach <lautrbach@redhat.com>`（2026-12-29T11:09:29+01:00，UTC 2026-12-29T10:09:29Z）
- 提交主题：`Update VERSIONs to 3.12.2 for release.`；正文：`Signed-off-by: Petr Lautrbach <lautrbach@redhat.com>`；commit 对象含 `gpgsig` 签名块（未验证）
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：根目录 VERSION 第 1 行为 3.12.2，libsepol/VERSION 第 1 行同为 3.12.2；标签对象 v3.12.2 的标签消息首行为 Release 3.12.2；固定提交主题为 Update VERSIONs to 3.12.2 for release.
- 归档体量：90 个文件、2,432,677 字节、94,346 行；单文件最大 `libsepol/cil/src/cil_build_ast.c`（169,670 字节、6,867 行）

## 二、许可与项目声明

- `LICENSE`（289 字节、5 行）
- `checkpolicy/LICENSE`（18,009 字节、345 行）
- `libselinux/LICENSE`（1,034 字节、21 行）
- `libsemanage/LICENSE`（26,421 字节、504 行）
- `libsepol/LICENSE`（26,432 字节、513 行）
- `policycoreutils/LICENSE`（18,009 字节、345 行）
- `restorecond/LICENSE`（18,009 字节、345 行）
- `sandbox/LICENSE`（18,009 字节、345 行）
- `secilc/LICENSE`（1,738 字节、32 行）
- `semodule-utils/LICENSE`（18,009 字节、345 行）
- 根 LICENSE（289 字节、5 行）只声明各子目录各自携带许可信息；libsepol 与 libsemanage 归档的许可是 LGPL-2.1 全文，libselinux 归档的许可是公有领域声明加免责条款，checkpolicy、policycoreutils、restorecond、sandbox、semodule-utils 归档的许可是 GPL-2 全文，secilc 归档的许可是 FreeBSD 许可文本；本专题只登记许可文本，未作法律解释。
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **2,467** 个条目（blob 2,467 个，gitlink 0 个，符号链接 2 个）；blob 总字节 **34,225,087**，合法 UTF-8 文本按 `splitlines()` 计 **1,027,434** 行
- 全树属性：空文件 4 个；含 CR 43 个；非合法 UTF-8 48 个；非空且无末尾换行 53 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 0 个；路径含禁用字面量 1 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **2,414** 个；本专题归档 **90** 个，未选合规候选 **2,324** 个；未选条目合计 **2,377** 个（含 53 个非合规条目）
- 归档体量：90 个文件、2,432,677 字节、94,346 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 33 个、162 行；归档内含禁用字面量的文件 8 个、11 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本、许可与顶层构建元数据 | 15 | 161,869 | 3,188 |
| 2. libsepol 策略数据库、序列化与模块链接 | 12 | 446,769 | 17,829 |
| 3. libsepol 断言、条件、MLS、约束与决策服务 | 7 | 152,798 | 6,159 |
| 4. libsepol CIL 编译链与二进制策略生成 | 10 | 746,176 | 30,187 |
| 5. checkpolicy 策略语言前端与模块编译 | 7 | 267,291 | 11,459 |
| 6. libselinux 访问向量缓存与决策客户端 | 10 | 93,746 | 3,953 |
| 7. libselinux 配置、进程属性与未知类型处理 | 4 | 25,233 | 1,122 |
| 8. libsemanage 策略存储、事务与配置解析 | 8 | 285,724 | 10,773 |
| 9. secilc 前端与 CIL 语言文档 | 5 | 54,887 | 1,620 |
| 10. policycoreutils、semodule-utils、restorecond 与 sandbox 运行时边界 | 12 | 198,184 | 8,056 |
| 合计 | 90 | 2,432,677 | 94,346 |

## 五、90 个归档文件清单

### 5.1 版本、许可与顶层构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `README.md` | 9,340 | 232 |
| `LICENSE` | 289 | 5 |
| `VERSION` | 7 | 1 |
| `Makefile` | 1,903 | 69 |
| `SECURITY.md` | 4,653 | 85 |
| `libsepol/VERSION` | 7 | 1 |
| `libsepol/LICENSE` | 26,432 | 513 |
| `libselinux/LICENSE` | 1,034 | 21 |
| `libsemanage/LICENSE` | 26,421 | 504 |
| `checkpolicy/LICENSE` | 18,009 | 345 |
| `secilc/LICENSE` | 1,738 | 32 |
| `policycoreutils/LICENSE` | 18,009 | 345 |
| `restorecond/LICENSE` | 18,009 | 345 |
| `sandbox/LICENSE` | 18,009 | 345 |
| `semodule-utils/LICENSE` | 18,009 | 345 |

### 5.2 libsepol 策略数据库、序列化与模块链接

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `libsepol/include/sepol/policydb/policydb.h` | 26,513 | 826 |
| `libsepol/include/sepol/policydb/avtab.h` | 4,750 | 154 |
| `libsepol/include/sepol/policydb/conditional.h` | 4,810 | 145 |
| `libsepol/include/sepol/policydb/constraint.h` | 2,491 | 81 |
| `libsepol/include/sepol/policydb/mls_types.h` | 5,220 | 192 |
| `libsepol/include/sepol/policydb/services.h` | 8,548 | 247 |
| `libsepol/src/policydb.c` | 95,373 | 4,260 |
| `libsepol/src/write.c` | 53,762 | 2,044 |
| `libsepol/src/expand.c` | 100,278 | 3,998 |
| `libsepol/src/link.c` | 70,245 | 2,607 |
| `libsepol/src/module.c` | 24,830 | 1,022 |
| `libsepol/src/policydb_validate.c` | 49,949 | 2,253 |

### 5.3 libsepol 断言、条件、MLS、约束与决策服务

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `libsepol/src/assertion.c` | 26,980 | 956 |
| `libsepol/src/conditional.c` | 21,303 | 922 |
| `libsepol/src/constraint.c` | 1,547 | 51 |
| `libsepol/src/mls.c` | 18,697 | 782 |
| `libsepol/src/optimize.c` | 13,137 | 541 |
| `libsepol/src/services.c` | 57,534 | 2,365 |
| `libsepol/src/avtab.c` | 13,600 | 542 |

### 5.4 libsepol CIL 编译链与二进制策略生成

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `libsepol/cil/include/cil/cil.h` | 3,948 | 88 |
| `libsepol/cil/src/cil.c` | 74,234 | 3,064 |
| `libsepol/cil/src/cil_build_ast.c` | 169,670 | 6,867 |
| `libsepol/cil/src/cil_resolve_ast.c` | 124,958 | 5,124 |
| `libsepol/cil/src/cil_post.c` | 76,682 | 3,146 |
| `libsepol/cil/src/cil_verify.c` | 56,915 | 2,418 |
| `libsepol/cil/src/cil_binary.c` | 154,179 | 6,341 |
| `libsepol/cil/src/cil_binary.h` | 19,383 | 526 |
| `libsepol/cil/src/cil_lexer.l` | 2,850 | 94 |
| `libsepol/cil/src/cil_policy.c` | 63,357 | 2,519 |

### 5.5 checkpolicy 策略语言前端与模块编译

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `checkpolicy/checkpolicy.c` | 32,774 | 1,392 |
| `checkpolicy/checkmodule.c` | 10,532 | 422 |
| `checkpolicy/policy_parse.y` | 34,962 | 1,014 |
| `checkpolicy/policy_scan.l` | 9,916 | 417 |
| `checkpolicy/policy_define.c` | 138,651 | 6,584 |
| `checkpolicy/module_compiler.c` | 36,941 | 1,531 |
| `checkpolicy/checkpolicy.8` | 3,515 | 99 |

### 5.6 libselinux 访问向量缓存与决策客户端

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `libselinux/src/avc.c` | 30,219 | 1,267 |
| `libselinux/src/avc_internal.c` | 8,440 | 396 |
| `libselinux/src/avc_internal.h` | 5,708 | 208 |
| `libselinux/src/checkAccess.c` | 2,922 | 135 |
| `libselinux/src/compute_av.c` | 3,392 | 154 |
| `libselinux/src/compute_create.c` | 3,058 | 150 |
| `libselinux/src/compute_relabel.c` | 1,637 | 91 |
| `libselinux/src/load_policy.c` | 10,752 | 423 |
| `libselinux/src/stringrep.c` | 15,944 | 653 |
| `libselinux/src/sestatus.c` | 11,674 | 476 |

### 5.7 libselinux 配置、进程属性与未知类型处理

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `libselinux/src/selinux_config.c` | 16,230 | 711 |
| `libselinux/src/procattr.c` | 7,558 | 331 |
| `libselinux/src/policyvers.c` | 743 | 42 |
| `libselinux/src/reject_unknown.c` | 702 | 38 |

### 5.8 libsemanage 策略存储、事务与配置解析

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `libsemanage/src/direct_api.c` | 92,131 | 3,522 |
| `libsemanage/src/semanage_store.c` | 125,592 | 4,592 |
| `libsemanage/src/semanage_store.h` | 5,708 | 183 |
| `libsemanage/src/modules.c` | 25,922 | 1,149 |
| `libsemanage/src/database.c` | 4,332 | 185 |
| `libsemanage/src/database_llist.c` | 8,602 | 377 |
| `libsemanage/src/conf-parse.y` | 21,509 | 723 |
| `libsemanage/src/semanage.conf` | 1,928 | 42 |

### 5.9 secilc 前端与 CIL 语言文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `secilc/secilc.c` | 12,569 | 430 |
| `secilc/secil2conf.c` | 6,859 | 246 |
| `secilc/secilcheck.c` | 7,690 | 305 |
| `secilc/docs/cil_reference_guide.md` | 15,752 | 318 |
| `secilc/docs/cil_access_vector_rules.md` | 12,017 | 321 |

### 5.10 policycoreutils、semodule-utils、restorecond 与 sandbox 运行时边界

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `policycoreutils/semodule/semodule.c` | 22,972 | 961 |
| `policycoreutils/load_policy/load_policy.c` | 2,096 | 89 |
| `policycoreutils/sestatus/sestatus.c` | 11,176 | 550 |
| `policycoreutils/setsebool/setsebool.c` | 6,918 | 309 |
| `policycoreutils/setfiles/setfiles.c` | 14,748 | 593 |
| `policycoreutils/newrole/newrole.c` | 50,310 | 1,800 |
| `semodule-utils/semodule_package/semodule_package.c` | 8,024 | 337 |
| `semodule-utils/semodule_link/semodule_link.c` | 4,276 | 192 |
| `semodule-utils/semodule_expand/semodule_expand.c` | 4,755 | 216 |
| `restorecond/restorecond.c` | 6,433 | 279 |
| `restorecond/watch.c` | 12,709 | 589 |
| `sandbox/seunshare.c` | 53,767 | 2,141 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,881 字节；自身 SHA-256 为 `049842d6c2f435e5e1ac03cf8dd93fe3ac3032983d00a383fe898e4045e2b7a7`
- 首行：`44bdcd6907872cfa80e0fbcc9851d6bec707c91beb1de0b7347f131f5542f300  selinux-v3.12.2/LICENSE`
- 末行：`e79560a7ea1667bcc291a6326d89b6fcbc66c583a03cb32163adb1e11a5ead49  selinux-v3.12.2/semodule-utils/semodule_package/semodule_package.c`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `libsemanage/src/semanage_store.c`：第 3834 行
- `libsemanage/src/semanage_store.h`：第 93 行
- `libsepol/cil/src/cil_binary.c`：第 4057 行
- `libsepol/cil/src/cil_build_ast.c`：第 1123、4302 行
- `libsepol/cil/src/cil_verify.c`：第 1410、2007、2011 行
- `libsepol/include/sepol/policydb/policydb.h`：第 793 行
- `libsepol/src/link.c`：第 1583 行
- `libsepol/src/optimize.c`：第 421 行

以上 8 个文件共 11 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[SELinux策略编译与强制访问控制边界](../../../../参考资料/来源说明/红队与对抗/SELinux策略编译与强制访问控制边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [selinux-v3.12.2/](selinux-v3.12.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
