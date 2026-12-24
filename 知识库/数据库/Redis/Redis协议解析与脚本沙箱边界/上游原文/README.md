# 上游原文说明：Redis 8.8.6

本目录保存从 `redis/redis` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 Redis、redis-server、redis-cli、Lua 运行时、构建工具、测试或任何依赖，未运行任何命令、脚本、服务或网络探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/redis/redis>
- 标签：`8.8.6`（lightweight tag；`git cat-file -t 8.8.6` 返回 `commit`，`show-ref --tags` 直接指向提交，没有独立 tag 对象）
- 标签对象：无（lightweight tag 不创建独立对象；`8.8.6` 直接指向提交 `2c30c4009b0ff2aa7f848e420508f80769d37881`）
- 标签者、标签时间、标签消息：无（lightweight tag 不记录这些字段）
- 标签与提交签名状态：无独立标签签名文本；提交对象未见 PGP 签名头；签名未验证
- 固定提交：`2c30c4009b0ff2aa7f848e420508f80769d37881`
- 提交树：`b90259e3cfd5a2b64633a01ce85325f3a68819a8`；父提交：`14dd0fe94d584b41e3d11e882f7e9ce0711c8e54`
- 作者与作者时间：`debing.sun <debing.sun@redis.com>`，`1796651955 +0800`（`2026-12-07T21:59:15+08:00`）
- 提交者与提交时间：`debing.sun <debing.sun@redis.com>`，`1796714021 +0800`（`2026-12-08T15:13:41+08:00`）
- 提交主题：`Redis 8.8.6`
- 取得与归档日期：2026-12-23
- 版本声明：`00-RELEASENOTES` L24 标注 `Redis 8.8.6    Released Tue 8 Dec 2026 10:00:00 IST`，L1 为 `Redis Open Source 8.8 release notes`；归档裁剪不含 `src/version.h`，因此版本号以发布说明与提交主题为准
- 许可：`LICENSE.txt` 首段声明 Redis 8 起采用三许可模式，用户可在 RSALv2、SSPLv1 与 AGPLv3 之间选择，7.2 及更早版本仍为 BSD 三条款（见 `REDISCONTRIBUTIONS.txt`）；`deps/hiredis/COPYING` 为 BSD 三条款，`deps/lua/COPYRIGHT` 为 Lua 的 MIT 许可
- 捆绑依赖与来源：仓库在 `deps/` 内随源码分发 hiredis、Lua 5.1.5、hdr_histogram、jemalloc、linenoise、fpconv、fast_float、xxhash、crcspeed 等组件（`deps/README.md` 有说明）

## 全树统计

固定提交下仓库对象树共 1814 个树条目，全部为 blob 文件（模式 `100644` 共 1,767 个、`100755` 共 47 个），0 个符号链接、0 个 gitlink；原始内容合计 20,660,881 字节、576,029 行（按 Python `splitlines()` 口径）。其中 11 个文件含 CR、1 个空文件（`deps/jemalloc/config.stamp.in`）、15 个不是合法 UTF-8、41 个原始字节没有末尾换行、0 个不小于 5 MB；按“无 CR、非空、小于 5 MB”筛选后的合规候选为 1,802 个。全树共 53 个文件、252 行含上游自带的禁用语汇，按类别码统计为 K1 158 行、K2 9 行、K3 4 行、K5 10 行、K6 71 行，K4 与 K7 均为 0 行。本目录归档其中 90 个文件，共 4,164,823 字节、105,374 行；其余 1,724 个路径仅登记未复制，范围见下一节。单文件最大为 `src/commands.def`（508,767 字节、12,653 行）。

顶层分布（全树 / 已归档 / 未归档）：`deps` 712 / 18 / 694；`src` 667 / 60 / 607；`tests` 291 / 0 / 291；`modules` 63 / 0 / 63；`utils` 40 / 0 / 40；`.github` 15 / 0 / 15；`.codespell` 3 / 0 / 3；`tools` 1 / 0 / 1；根目录 22 / 12 / 10。`src/commands/` 下共 443 个命令 JSON 与说明文件，本专题归档其中 5 个（`README.md`、`get.json`、`set.json`、`eval.json`、`fcall.json`）。

## 选取与排除

选取原则是保留“许可与发布声明 → 协议解析与连接缓冲 → 命令表与 ACL/配置边界 → 脚本与 Lua 沙箱 → RDB/AOF 持久化与校验 → 复制与集群总线 → TLS/日志/超时/跟踪 → 客户端与 Lua 依赖对照”这条分析链上可直接引用的文件，并避免测试语料、二进制资产、平台工程与体量过大的与主题弱相关源码。90 个归档文件分为八组：
1. 根目录、许可、发布说明与配置模板（13 个）：`LICENSE.txt`、`README.md`、`SECURITY.md`、`CONTRIBUTING.md`、`00-RELEASENOTES`、`MANIFESTO`、`REDISCONTRIBUTIONS.txt`、`TLS.md`、`redis.conf`、`redis-full.conf`、`sentinel.conf`、`Makefile`、`src/Makefile`。
2. 协议解析、网络连接与缓冲区（10 个）：`src/resp_parser.c`、`resp_parser.h`、`networking.c`、`connection.c`、`connection.h`、`connhelpers.h`、`server.c`、`server.h`、`sds.c`、`sds.h`。
3. 命令表、参数边界、配置解析与 ACL（11 个）：`src/commands.c`、`commands.h`、`commands.def`、`commands/README.md`、`commands/get.json`、`commands/set.json`、`commands/eval.json`、`commands/fcall.json`、`acl.c`、`config.c`、`config.h`。
4. 脚本、Functions 与 Lua 沙箱（18 个）：`src/script.c`、`script.h`、`script_lua.c`、`script_lua.h`、`function_lua.c`、`functions.c`、`functions.h`、`eval.c`、`deps/lua/COPYRIGHT`、`deps/lua/src/lua.h`、`lualib.h`、`lbaselib.c`、`liolib.c`、`loadlib.c`、`ldo.c`、`lstate.c`、`lapi.c`、`lvm.c`。
5. RDB/AOF 持久化加载与校验（9 个）：`src/rdb.c`、`rdb.h`、`aof.c`、`rio.c`、`rio.h`、`redis-check-rdb.c`、`redis-check-aof.c`、`listpack.c`、`crc64.c`。
6. 复制、集群总线与校验（10 个）：`src/replication.c`、`cluster.c`、`cluster.h`、`cluster_legacy.c`、`cluster_legacy.h`、`cluster_asm.c`、`cluster_asm.h`、`cluster_slot_stats.c`、`crc16.c`、`crcspeed.c`。
7. 客户端阻塞、内存、日志、TLS 与跟踪（11 个）：`src/timeout.c`、`blocked.c`、`zmalloc.c`、`zmalloc.h`、`tls.c`、`logreqres.c`、`slowlog.c`、`slowlog.h`、`latency.c`、`latency.h`、`tracking.c`。
8. 客户端依赖与 RESP 对照（8 个）：`deps/README.md`、`deps/hiredis/COPYING`、`README.md`、`read.c`、`read.h`、`hiredis.c`、`hiredis.h`、`sds.c`。

未归档的 1,724 个路径按顶层分布为：`deps/` 694 个（jemalloc 的各平台构建文件、Lua 测试与文档资源、hdr_histogram 与其余第三方依赖、hiredis 未选的例子与测试等）；`src/` 607 个（除已归档 60 个外的其余 C 源文件、多数头文件与 `src/commands/` 其余 438 个命令 JSON）；`tests/` 291 个（单元、集成、集群、哨兵测试与 RDB/AOF 资产）；`modules/` 63 个（模块示例与模块 API 测试）；`utils/` 40 个（脚本、生成器与请求响应校验工具）；`.github/` 15 个（工作流与模板）；`.codespell/` 3 个；`tools/` 1 个；根目录 10 个（`.gitattributes`、`.gitignore`、`BUGS`、`CODE_OF_CONDUCT.md`、`INSTALL`、`codecov.yml` 等）。未归档内容不影响本专题对协议解析、脚本沙箱与边界检查的主链路核对；但完整测试套件与资产、`src/` 其余命令实现与多数模块、命令 JSON 全集、平台构建细节与第三方组件全量源码无法逐项核对。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、发布说明与配置模板 | 13 | 331980 | 7136 |
| 协议解析、网络连接与缓冲区 | 10 | 916948 | 21772 |
| 命令表、参数边界、配置解析与 ACL | 11 | 835305 | 20786 |
| 脚本、Functions 与 Lua 沙箱 | 18 | 351220 | 11141 |
| RDB/AOF 持久化加载与校验 | 9 | 535178 | 14038 |
| 复制、集群总线与校验 | 10 | 813610 | 19922 |
| 客户端阻塞、内存、日志、TLS 与跟踪 | 11 | 215786 | 5833 |
| 客户端依赖与 RESP 对照 | 8 | 164796 | 4746 |
| 合计 | 90 | 4,164,823 | 105,374 |

八个分组合计 90 个文件、4,164,823 字节、105,374 行；单文件最大 `src/commands.def`（508,767 字节、12,653 行）。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。五篇注释共节选 136 处，覆盖 57 个不同归档文件；其余 33 个归档文件只在主文、检测映射或本说明中按路径引用。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、8,482 字节，自身 SHA-256 为 `172022dbb94ac836439d56401e98520c309f5057fca0bbd3907057abcbc96134`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `redis-8.8.6/LICENSE.txt`；首行为 `d9ce4b6e4d118fdba44162bee99337254c1e81e19b431f9c9234a4bf85fae543  redis-8.8.6/00-RELEASENOTES`，末行为 `aa6474b805e82de1ca637d5424d6dfe807dac4cdb221a3d5bd81748194639686  redis-8.8.6/src/zmalloc.h`，按路径 Unicode 码点排序。清单不包含本说明文件与自身；90 个文件全部为合法 UTF-8、LF 换行、无 CR、无空文件、全部小于 5 MB，且均以 LF 结尾（无末尾换行 0 个）。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

本专题对自写 Markdown 规定七类禁用字面量，类别码为 K1（待办标记词一）、K2（待办标记词二）、K3（待决标记词）、K4（中文补充标记类词）、K5（HTML 注释起始符）、K6（双艾特符号）、K7（节选标记前缀）；为避免在自写文档中复现原词，本说明只使用类别码。全树 53 个文件、252 行含这些字面量；归档的 90 个文件中，有 6 个文件、共 103 行含上游自带的禁用字面量，逐文件逐行（行号为 1-based，类别码在前）如下：
- `src/cluster_asm.c`：K1:L1319。
- `src/cluster_legacy.c`：K1:L691、K1:L721、K1:L843、K1:L844、K1:L899、K1:L914、K1:L936、K1:L940、K1:L943、K1:L1140、K1:L1141、K1:L1142、K1:L1731、K1:L1732、K1:L1733、K1:L1800、K1:L1933、K1:L1952、K1:L1967、K1:L2332、K1:L2333、K1:L2423、K1:L2424、K1:L2425、K1:L2478、K1:L2479、K1:L2480、K1:L2481、K1:L2497、K1:L2498、K1:L2499、K1:L2500、K1:L2710、K1:L2711、K1:L2890、K1:L2891、K1:L2905、K1:L2937、K1:L2963、K1:L2993、K1:L2994、K1:L3009、K1:L3026、K1:L3048、K1:L3049、K1:L3065、K1:L3066、K1:L3134、K1:L3135、K1:L3150、K1:L3216、K1:L3252、K1:L3253、K1:L3298、K1:L3337、K1:L3338、K1:L4169、K1:L4305、K1:L4330、K1:L4410、K1:L4465、K1:L4466、K1:L4467、K1:L4603、K1:L4604、K1:L4605、K1:L4682、K1:L4685、K1:L4973、K1:L4981、K1:L4988、K1:L4992、K1:L4993、K1:L4998、K1:L5181、K1:L6026、K1:L6054、K1:L6093、K1:L6207、K1:L6208、K1:L6209、K1:L6210、K1:L6233、K1:L6240、K1:L6277、K1:L6278、K1:L6315、K1:L6316、K1:L6317、K1:L6418、K1:L6419、K1:L6584。
- `src/cluster_legacy.h`：K1:L37、K1:L38、K1:L39、K1:L40、K1:L41、K1:L42。
- `src/config.c`：K1:L899。
- `src/rdb.c`：K1:L2800、K1:L4565。
- `src/rdb.h`：K3:L16。

其中 `src/cluster_legacy.h` 的 L37-L42 为连续的 6 行 K1，`src/rdb.c` 的 L2800 与 L4565 各为 1 行 K1，`src/config.c` L899 为 1 行 K1，`src/rdb.h` L16 为 1 行 K3，`src/cluster_asm.c` L1319 为 1 行 K1；`src/cluster_legacy.c` 的 92 行全部为 K1，行号为：691、721、843、844、899、914、936、940、943、1140、1141、1142、1731、1732、1733、1800、1933、1952、1967、2332、2333、2423、2424、2425、2478、2479、2480、2481、2497、2498、2499、2500、2710、2711、2890、2891、2905、2937、2963、2993、2994、3009、3026、3048、3049、3065、3066、3134、3135、3150、3216、3252、3253、3298、3337、3338、4169、4305、4330、4410、4465、4466、4467、4603、4604、4605、4682、4685、4973、4981、4988、4992、4993、4998、5181、6026、6054、6093、6207、6208、6209、6210、6233、6240、6277、6278、6315、6316、6317、6418、6419、6584。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词；归档原文保持原样，未改动任何字符。若后续手工继续摘录，需要继续避开相应行。

## 无末尾换行与编码边界

归档的 90 个文件全部为合法 UTF-8、LF 换行、无 CR、非空、小于 5 MB，且 0 个文件缺少末尾换行；因此 `SHA256SUMS.txt` 中每个文件的原始字节都以换行结束。全树中另有 41 个文件原始字节无末尾换行（均未选入归档，归档时未改动它们）：`.codespell/wordlist.txt`、`deps/hiredis/hiredis.targets`、`deps/jemalloc/doc_internal/jemalloc.svg`、`deps/jemalloc/msvc/projects/vc2015/jemalloc/jemalloc.vcxproj`、`deps/jemalloc/msvc/projects/vc2015/jemalloc/jemalloc.vcxproj.filters`、`deps/jemalloc/msvc/projects/vc2015/test_threads/test_threads.vcxproj`、`deps/jemalloc/msvc/projects/vc2015/test_threads/test_threads.vcxproj.filters`、`deps/jemalloc/msvc/projects/vc2017/jemalloc/jemalloc.vcxproj`、`deps/jemalloc/msvc/projects/vc2017/jemalloc/jemalloc.vcxproj.filters`、`deps/jemalloc/msvc/projects/vc2017/test_threads/test_threads.vcxproj`、`deps/jemalloc/msvc/projects/vc2017/test_threads/test_threads.vcxproj.filters`、`deps/lua/doc/cover.png`、`deps/lua/doc/logo.gif`、`deps/lua/etc/lua.ico`、`src/commands/hexpireat.json`、`src/commands/hpexpire.json`、`src/commands/hpexpireat.json`、`tests/assets/array-32bit.rdb`、`tests/assets/corrupt_empty_keys.rdb`、`tests/assets/corrupt_ziplist.rdb`、`tests/assets/encodings.rdb`、`tests/assets/hash-ziplist.rdb`、`tests/assets/hash-zipmap.rdb`、`tests/assets/list-quicklist.rdb`、`tests/assets/nodefaultuser.acl`、`tests/assets/scriptbackup.rdb`、`tests/assets/userwithselectors.acl`、`tests/assets/zset-ziplist.rdb`、`tests/cluster/tests/15-cluster-slots.tcl`、`tests/cluster/tests/16-transactions-on-replica.tcl`、`tests/cluster/tests/25-pubsubshard-slot-migration.tcl`、`tests/cluster/tests/includes/utils.tcl`、`tests/modules/moduleauthtwo.c`、`tests/modules/moduleconfigstwo.c`、`tests/sentinel/tests/08-hostname-conf.tcl`、`tests/sentinel/tests/includes/start-init-tests.tcl`、`tests/unit/moduleapi/datatype2.tcl`、`tests/unit/moduleapi/scan.tcl`、`tests/unit/pubsubshard.tcl`、`tests/unit/replybufsize.tcl`、`utils/req-res-validator/requirements.txt`。全树 15 个非合法 UTF-8 文件为：`deps/lua/doc/cover.png`、`deps/lua/doc/logo.gif`、`deps/lua/etc/lua.ico`、`deps/lua/test/life.lua`、`deps/tre/tests/retest.c`、`tests/assets/array-32bit.rdb`、`tests/assets/corrupt_empty_keys.rdb`、`tests/assets/corrupt_ziplist.rdb`、`tests/assets/encodings.rdb`、`tests/assets/hash-ziplist.rdb`、`tests/assets/hash-zipmap.rdb`、`tests/assets/list-quicklist.rdb`、`tests/assets/rdb-preamble.aof`、`tests/assets/scriptbackup.rdb`、`tests/assets/zset-ziplist.rdb`；11 个含 CR 文件为：`deps/lua/doc/cover.png`、`deps/lua/doc/logo.gif`、`deps/lua/etc/luavs.bat`、`tests/assets/array-32bit.rdb`、`tests/assets/corrupt_empty_keys.rdb`、`tests/assets/corrupt_ziplist.rdb`、`tests/assets/encodings.rdb`、`tests/assets/hash-ziplist.rdb`、`tests/assets/list-quicklist.rdb`、`tests/assets/rdb-preamble.aof`、`tests/assets/scriptbackup.rdb`；1 个空文件为 `deps/jemalloc/config.stamp.in`。这些未选文件的字节特征不影响归档 90 个文件的统一换行口径。

## 取得方式与静态边界

取得方式为在只读上游克隆 `sub_redis` 中核对标签 `8.8.6` 指向的固定提交，用只读 Git 对象命令（`rev-parse`、`show-ref`、`cat-file -t/-p`、`ls-tree`、`cat-file blob`）读取对象元数据与选定路径的 blob 原始字节，写入本目录，并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核；没有检出其它分支、没有修改上游仓库、没有向 Git 写入任何引用。除只读 Git 对象访问、Python 文本统计与 SHA-256 计算、本地自检外，本专题没有安装任何依赖，没有调用构建工具、编译器或测试，没有运行 Redis、redis-server、redis-cli、Lua 运行时或任何脚本，没有进行任何网络探测，也没有访问上游 issue/PR 页面。所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与更早或更晚版本做差异比较。

## 完整文件清单

下面按八个分组列出全部 90 个归档文件的相对路径（相对 `redis-8.8.6/`）、字节数与行数；行数按 `splitlines()` 口径统计。90 个文件均以 LF 结尾、无 CR、为合法 UTF-8；哈希按原始字节计算。

### 根目录、许可、发布说明与配置模板（13 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `00-RELEASENOTES` | 25330 | 436 |
| `CONTRIBUTING.md` | 7218 | 118 |
| `LICENSE.txt` | 72266 | 1399 |
| `MANIFESTO` | 6888 | 106 |
| `Makefile` | 426 | 19 |
| `README.md` | 39263 | 940 |
| `REDISCONTRIBUTIONS.txt` | 1853 | 31 |
| `SECURITY.md` | 3690 | 72 |
| `TLS.md` | 5608 | 136 |
| `redis-full.conf` | 13221 | 376 |
| `redis.conf` | 122596 | 2577 |
| `sentinel.conf` | 14835 | 361 |
| `src/Makefile` | 18786 | 565 |

### 协议解析、网络连接与缓冲区（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/connection.c` | 5947 | 209 |
| `src/connection.h` | 16938 | 471 |
| `src/connhelpers.h` | 2032 | 68 |
| `src/networking.c` | 238278 | 5911 |
| `src/resp_parser.c` | 7723 | 206 |
| `src/resp_parser.h` | 3722 | 74 |
| `src/sds.c` | 54159 | 1589 |
| `src/sds.h` | 10670 | 339 |
| `src/server.c` | 343896 | 8277 |
| `src/server.h` | 233583 | 4628 |

### 命令表、参数边界、配置解析与 ACL（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/acl.c` | 132067 | 3347 |
| `src/commands.c` | 756 | 13 |
| `src/commands.def` | 508767 | 12653 |
| `src/commands.h` | 1101 | 40 |
| `src/commands/README.md` | 1121 | 15 |
| `src/commands/eval.json` | 1892 | 69 |
| `src/commands/fcall.json` | 1889 | 69 |
| `src/commands/get.json` | 1366 | 56 |
| `src/commands/set.json` | 5643 | 180 |
| `src/config.c` | 168981 | 3957 |
| `src/config.h` | 11722 | 387 |

### 脚本、Functions 与 Lua 沙箱（18 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `deps/lua/COPYRIGHT` | 1528 | 34 |
| `deps/lua/src/lapi.c` | 23458 | 1109 |
| `deps/lua/src/lbaselib.c` | 17064 | 654 |
| `deps/lua/src/ldo.c` | 14859 | 519 |
| `deps/lua/src/liolib.c` | 13466 | 556 |
| `deps/lua/src/loadlib.c` | 19216 | 666 |
| `deps/lua/src/lstate.c` | 5674 | 214 |
| `deps/lua/src/lua.h` | 11825 | 391 |
| `deps/lua/src/lualib.h` | 1026 | 53 |
| `deps/lua/src/lvm.c` | 23329 | 769 |
| `src/eval.c` | 64697 | 1762 |
| `src/function_lua.c` | 17932 | 513 |
| `src/functions.c` | 37418 | 1138 |
| `src/functions.h` | 4728 | 127 |
| `src/script.c` | 26761 | 703 |
| `src/script.h` | 3643 | 95 |
| `src/script_lua.c` | 62174 | 1770 |
| `src/script_lua.h` | 2422 | 68 |

### RDB/AOF 持久化加载与校验（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/aof.c` | 122905 | 3177 |
| `src/crc64.c` | 14573 | 371 |
| `src/listpack.c` | 128673 | 3486 |
| `src/rdb.c` | 195549 | 4946 |
| `src/rdb.h` | 8892 | 181 |
| `src/redis-check-aof.c` | 18834 | 589 |
| `src/redis-check-rdb.c` | 16915 | 460 |
| `src/rio.c` | 22365 | 640 |
| `src/rio.h` | 6472 | 188 |

### 复制、集群总线与校验（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/cluster.c` | 89747 | 2354 |
| `src/cluster.h` | 18626 | 357 |
| `src/cluster_asm.c` | 152652 | 3823 |
| `src/cluster_asm.h` | 2727 | 70 |
| `src/cluster_legacy.c` | 268472 | 6605 |
| `src/cluster_legacy.h` | 19595 | 385 |
| `src/cluster_slot_stats.c` | 16139 | 373 |
| `src/crc16.c` | 4438 | 88 |
| `src/crcspeed.c` | 13623 | 410 |
| `src/replication.c` | 227591 | 5457 |

### 客户端阻塞、内存、日志、TLS 与跟踪（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/blocked.c` | 35599 | 812 |
| `src/latency.c` | 30027 | 721 |
| `src/latency.h` | 3205 | 88 |
| `src/logreqres.c` | 11064 | 347 |
| `src/slowlog.c` | 7158 | 190 |
| `src/slowlog.h` | 916 | 28 |
| `src/timeout.c` | 6741 | 183 |
| `src/tls.c` | 44194 | 1315 |
| `src/tracking.c` | 27211 | 667 |
| `src/zmalloc.c` | 42447 | 1308 |
| `src/zmalloc.h` | 7224 | 174 |

### 客户端依赖与 RESP 对照（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `deps/README.md` | 5582 | 106 |
| `deps/hiredis/COPYING` | 1588 | 29 |
| `deps/hiredis/README.md` | 35844 | 821 |
| `deps/hiredis/hiredis.c` | 37158 | 1219 |
| `deps/hiredis/hiredis.h` | 14325 | 362 |
| `deps/hiredis/read.c` | 23497 | 788 |
| `deps/hiredis/read.h` | 4918 | 129 |
| `deps/hiredis/sds.c` | 41884 | 1292 |

## 复验方法

1. 在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价脚本，核对 90 个路径的 SHA-256；清单应 90 行、8,482 字节，自身 SHA-256 为 `172022dbb94ac836439d56401e98520c309f5057fca0bbd3907057abcbc96134`。
2. 逐文件核对归档字节：`git -C sub_redis cat-file blob 2c30c4009b0ff2aa7f848e420508f80769d37881:<路径>` 的输出应与归档文件逐字节一致（本专题以 Python 计算 SHA-256 与 blob SHA-1 双重比对）。
3. 核对全树与选中边界：全树 1,814 条目、20,660,881 字节、576,029 行，选中 90 个 4,164,823 字节、105,374 行，未选 1,724 个；全树禁用字面量 53 个文件 252 行，选中 6 个文件 103 行，均在“标记词与禁用语汇说明”逐文件逐行列出。
4. 核对自写文档：11 个自写 Markdown 均为 UTF-8 无 BOM、LF、末尾有换行、无零宽字符、禁用字面量 0，且均含“静态阅读”“未安装”“未执行”“未实测”；五篇注释的节选区间、标记行与代码块由生成脚本按归档原文逐行核对。
5. 边界声明：以上校验只证明文本字节与行号一致；本专题未安装、未编译、未执行 Redis 或任何依赖，未运行任何测试、探测或服务，所有机制结论未执行、未实测。

<!-- kb-navigation:start -->

- [redis-8.8.6/](redis-8.8.6/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
