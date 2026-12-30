# 拆解注释索引：SELinux 策略编译与强制访问控制边界

本目录包含五篇逐段拆解注释，围绕 标签 `v3.12.2`（tag tag，解引用提交 `3894302f28eb5f199ad7c0322c4df470f228f9fb`） 的归档原文做 1-based 闭区间节选与导读。五篇共 84 处节选，覆盖 61 个归档文件，全部节选由构建脚本从 `上游原文/selinux-v3.12.2/` 逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，未运行任何被分析服务或载荷，结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-版本许可与策略库结构注释.md](01-版本许可与策略库结构注释.md) | 17 | 11 | `LICENSE` L1-L5（节选 1-5）<br>`Makefile` L1-L55（节选 1-4、47-55）<br>`README.md` L174-L190（节选 174-190）<br>`SECURITY.md` L16-L30（节选 16-30）<br>`VERSION` L1-L1（节选 1-1）<br>`libselinux/LICENSE` L1-L21（节选 1-21）<br>`libsepol/VERSION` L1-L1（节选 1-1）<br>`libsepol/include/sepol/policydb/policydb.h` L516-L787（节选 516-542、760-787）<br>`libsepol/src/policydb.c` L617-L3901（节选 617-650、1425-1475、3859-3901）<br>`libsepol/src/policydb_validate.c` L66-L2229（节选 66-106、120-162、2177-2229）<br>`libsepol/src/write.c` L1868-L1925（节选 1868-1925） |
| [02-CIL编译链与二进制生成注释.md](02-CIL编译链与二进制生成注释.md) | 16 | 8 | `libsepol/cil/src/cil.c` L547-L2015（节选 547-578、580-622、765-790、1971-2015）<br>`libsepol/cil/src/cil_binary.c` L5337-L6160（节选 5337-5360、6111-6160）<br>`libsepol/cil/src/cil_build_ast.c` L229-L6866（节选 229-284、6838-6866）<br>`libsepol/cil/src/cil_lexer.l` L46-L94（节选 46-66、69-94）<br>`libsepol/cil/src/cil_policy.c` L2401-L2445（节选 2401-2445）<br>`libsepol/cil/src/cil_post.c` L3116-L3146（节选 3116-3146）<br>`libsepol/cil/src/cil_resolve_ast.c` L301-L4670（节选 301-367、4607-4670）<br>`libsepol/cil/src/cil_verify.c` L97-L782（节选 97-158、744-782） |
| [03-checkpolicy前端模块链接与neverallow注释.md](03-checkpolicy前端模块链接与neverallow注释.md) | 15 | 12 | `checkpolicy/checkmodule.c` L151-L215（节选 151-215）<br>`checkpolicy/checkpolicy.8` L1-L60（节选 1-60）<br>`checkpolicy/checkpolicy.c` L394-L436（节选 394-436）<br>`checkpolicy/module_compiler.c` L1324-L1374（节选 1324-1374）<br>`checkpolicy/policy_define.c` L302-L344（节选 302-344）<br>`checkpolicy/policy_parse.y` L168-L523（节选 168-213、489-523）<br>`checkpolicy/policy_scan.l` L97-L150（节选 97-150）<br>`libsepol/src/assertion.c` L40-L956（节选 40-75、902-956）<br>`libsepol/src/expand.c` L3423-L3490（节选 3423-3490）<br>`libsepol/src/link.c` L2501-L2560（节选 2501-2560）<br>`libsepol/src/module.c` L890-L1022（节选 890-940、1011-1022）<br>`libsepol/src/optimize.c` L522-L541（节选 522-541） |
| [04-决策服务AVC与上下文边界注释.md](04-决策服务AVC与上下文边界注释.md) | 19 | 15 | `libselinux/src/avc.c` L16-L912（节选 16-50、823-898、900-912）<br>`libselinux/src/checkAccess.c` L29-L87（节选 29-87）<br>`libselinux/src/compute_av.c` L13-L70（节选 13-70）<br>`libselinux/src/compute_create.c` L111-L149（节选 111-149）<br>`libselinux/src/compute_relabel.c` L66-L91（节选 66-91）<br>`libselinux/src/policyvers.c` L12-L42（节选 12-42）<br>`libselinux/src/procattr.c` L200-L245（节选 200-245）<br>`libselinux/src/reject_unknown.c` L12-L38（节选 12-38）<br>`libselinux/src/selinux_config.c` L117-L160（节选 117-160）<br>`libsepol/src/avtab.c` L136-L176（节选 136-176）<br>`libsepol/src/conditional.c` L209-L260（节选 209-260）<br>`libsepol/src/constraint.c` L28-L51（节选 28-51）<br>`libsepol/src/mls.c` L239-L285（节选 239-285）<br>`libsepol/src/services.c` L948-L1212（节选 948-1015、1131-1156、1204-1212）<br>`policycoreutils/sestatus/sestatus.c` L335-L385（节选 335-385） |
| [05-策略存储工具链与运行时边界注释.md](05-策略存储工具链与运行时边界注释.md) | 17 | 15 | `libsemanage/src/conf-parse.y` L86-L105（节选 86-105）<br>`libsemanage/src/direct_api.c` L457-L1525（节选 457-493、1456-1525）<br>`libsemanage/src/semanage.conf` L1-L42（节选 1-42）<br>`libsemanage/src/semanage_store.c` L3483-L3553（节选 3483-3492、3494-3553）<br>`policycoreutils/load_policy/load_policy.c` L27-L89（节选 27-89）<br>`policycoreutils/newrole/newrole.c` L1717-L1726（节选 1717-1726）<br>`policycoreutils/semodule/semodule.c` L132-L170（节选 132-170）<br>`policycoreutils/setfiles/setfiles.c` L241-L300（节选 241-300）<br>`policycoreutils/setsebool/setsebool.c` L95-L135（节选 95-135）<br>`restorecond/restorecond.c` L165-L215（节选 165-215）<br>`sandbox/seunshare.c` L1575-L1602（节选 1575-1602）<br>`secilc/secil2conf.c` L135-L145（节选 135-145）<br>`secilc/secilc.c` L300-L345（节选 300-345）<br>`secilc/secilcheck.c` L252-L300（节选 252-300）<br>`semodule-utils/semodule_package/semodule_package.c` L226-L280（节选 226-280） |
| 合计 | 84 | 61 | 五篇合计覆盖 61 个不同归档文件 |

上表“覆盖文件与行号范围”先给出该文件在本篇涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中重复出现时按篇目分别统计，合计行是去重后的归档文件数。所有行号均相对于归档根目录 `上游原文/selinux-v3.12.2/`，不是相对于专题目录。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01-版本许可与策略库结构注释.md](01-版本许可与策略库结构注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [02-CIL编译链与二进制生成注释.md](02-CIL编译链与二进制生成注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [03-checkpolicy前端模块链接与neverallow注释.md](03-checkpolicy前端模块链接与neverallow注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [04-决策服务AVC与上下文边界注释.md](04-决策服务AVC与上下文边界注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |
| [05-策略存储工具链与运行时边界注释.md](05-策略存储工具链与运行时边界注释.md) | 专题主文相关章节 | 见该篇导语与逐段讲解；均为静态阅读，未执行、未实测 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口；[检测映射.md](../检测映射.md) 把注释中的机制链路整理为 C1～C9 观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行号、字节与内容保持原样；若节选原文包含反引号围栏，外层围栏会自动加长。归档中原本含禁用字面量的行均已登记在 [上游原文说明](../上游原文/README.md) 第七节，五篇节选区间均由构建脚本校验避开。

## 复验方法

1. 核对归档完整性：按 `上游原文/SHA256SUMS.txt` 对 90 个归档路径计算 SHA-256；清单自身哈希与首末行见 [上游原文说明](../上游原文/README.md) 第六节。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/selinux-v3.12.2/` 读取 1-based 闭区间，逐行与代码块比较。
3. 核对节选数量与索引：五篇导语分别声明各自节选数，应能数出对应数量的“原文件”标记行，并与本页表格的节选数、覆盖文件数和合计一致。
4. 核对格式约束：自写 Markdown 为 UTF-8 无 BOM、LF、末尾有换行，不含零宽字符；正文含“静态阅读”“未安装”“未执行”“未实测”声明词。
5. 核对范围边界：本目录不包含可执行程序、构建脚本、测试或数据载荷；所有机制判断均为静态阅读，未执行、未实测。

- 归档清单 `上游原文/SHA256SUMS.txt` 共 90 行、9,881 字节，自身 SHA-256 为 `049842d6c2f435e5e1ac03cf8dd93fe3ac3032983d00a383fe898e4045e2b7a7`，首行为 `44bdcd6907872cfa80e0fbcc9851d6bec707c91beb1de0b7347f131f5542f300  selinux-v3.12.2/LICENSE`，末行为 `e79560a7ea1667bcc291a6326d89b6fcbc66c583a03cb32163adb1e11a5ead49  selinux-v3.12.2/semodule-utils/semodule_package/semodule_package.c`；可在 `上游原文/` 目录下用 `sha256sum -c` 或等价工具复验。

<!-- kb-navigation:start -->

- [01-版本许可与策略库结构注释.md](01-版本许可与策略库结构注释.md)
- [02-CIL编译链与二进制生成注释.md](02-CIL编译链与二进制生成注释.md)
- [03-checkpolicy前端模块链接与neverallow注释.md](03-checkpolicy前端模块链接与neverallow注释.md)
- [04-决策服务AVC与上下文边界注释.md](04-决策服务AVC与上下文边界注释.md)
- [05-策略存储工具链与运行时边界注释.md](05-策略存储工具链与运行时边界注释.md)

<!-- kb-navigation:end -->
