# Falco 规则引擎与运行时检测边界 上游原文说明（0.45.2，固定提交归档）

本页记录 Falco 规则引擎与运行时检测边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `falco-0.45.2` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/falcosecurity/falco>
- 固定标签：`0.45.2`（该标签是 lightweight commit tag（`git cat-file -t 0.45.2` 返回 `commit` 而非 `tag`），没有独立标签对象、tagger、标签时间与标签消息；`0.45.2^{commit}` 直接指向提交。）
- 解引用提交：`7625e203c17c88c91fa1b1b8e2937907f22a1523`
- 提交树：`fc07a55250b5de73dd202df898f8fb8f9ab9405b`；父提交：`3f41051858fa2a719643c5d7d25b6c41e8dfb9f0`
- 作者与提交者：作者 `Leonardo Grasso <me@leonardograsso.com>`（2026-10-29T12:24:19+01:00，UTC 2026-10-29T11:24:19Z）；提交者 `poiana <51138685+poiana@users.noreply.github.com>`（2026-10-29T14:11:54+01:00，UTC 2026-10-29T13:11:54Z）
- 提交主题：`docs: add Falco 0.45.2 changelog`；正文：`Signed-off-by: Leonardo Grasso <me@leonardograsso.com>`；commit 对象不含签名头
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：标签 `0.45.2` 为 lightweight commit tag；归档内 `CHANGELOG.md` L3 为 `## v0.45.2`，`userspace/engine/falco_engine_version.h` L21-24 声明引擎版本 0.65.0（与 Falco 发行版本分别编号）
- 归档体量：90 个文件、1,201,622 字节、25,265 行；单文件最大 `CHANGELOG.md`（347,712 字节、3,521 行）

## 二、许可与项目声明

- `COPYING`（11,348 字节、202 行）
- `LICENSE`（11,348 字节、202 行）
- `LICENSE` 与 `COPYING` 各 11,348 字节、202 行，均为 Apache License 2.0 全文
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **411** 个条目（blob 410 个，gitlink 1 个，符号链接 1 个）；blob 总字节 **9,435,622**，合法 UTF-8 文本按 `splitlines()` 计 **63,703** 行
- 全树属性：空文件 1 个；含 CR 9 个；非合法 UTF-8 9 个；非空且无末尾换行 24 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 0 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **400** 个；本专题归档 **90** 个，未选合规候选 **310** 个；未选条目合计 **321** 个（含 11 个非合规条目）
- 归档体量：90 个文件、1,201,622 字节、25,265 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 10 个、17 行；归档内含禁用字面量的文件 5 个、5 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本许可与默认配置 | 8 | 463,179 | 5,974 |
| 2. 应用入口与生命周期 | 11 | 45,351 | 1,275 |
| 3. 启动动作与规则加载流程 | 11 | 78,058 | 2,076 |
| 4. 配置解析与输出通道 | 11 | 97,946 | 2,900 |
| 5. 指标重载与事件丢弃统计 | 10 | 84,131 | 2,288 |
| 6. 规则引擎与索引规则集 | 11 | 103,186 | 2,805 |
| 7. 规则加载器与宏展开 | 11 | 124,757 | 3,692 |
| 8. 规则数据模型与格式化工具 | 9 | 36,608 | 1,098 |
| 9. 设计提案与部署配置 | 8 | 168,406 | 3,157 |
| 合计 | 90 | 1,201,622 | 25,265 |

## 五、90 个归档文件清单

### 5.1 版本许可与默认配置

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `COPYING` | 11,348 | 202 |
| `LICENSE` | 11,348 | 202 |
| `README.md` | 12,611 | 145 |
| `OWNERS` | 234 | 18 |
| `CHANGELOG.md` | 347,712 | 3,521 |
| `falco.yaml` | 66,833 | 1,434 |
| `CMakeLists.txt` | 9,249 | 339 |
| `Makefile` | 3,844 | 113 |

### 5.2 应用入口与生命周期

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/falco/falco.cpp` | 1,776 | 71 |
| `userspace/falco/app/app.cpp` | 4,571 | 125 |
| `userspace/falco/app/app.h` | 934 | 34 |
| `userspace/falco/app/options.cpp` | 11,392 | 175 |
| `userspace/falco/app/options.h` | 2,430 | 88 |
| `userspace/falco/app/state.h` | 5,987 | 188 |
| `userspace/falco/app/restart_handler.cpp` | 9,839 | 316 |
| `userspace/falco/app/restart_handler.h` | 2,186 | 81 |
| `userspace/falco/app/reload_state.cpp` | 2,533 | 81 |
| `userspace/falco/app/reload_state.h` | 2,369 | 77 |
| `userspace/falco/app/signals.h` | 1,334 | 39 |

### 5.3 启动动作与规则加载流程

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/falco/app/actions/actions.h` | 2,897 | 62 |
| `userspace/falco/app/actions/load_config.cpp` | 3,750 | 95 |
| `userspace/falco/app/actions/load_plugins.cpp` | 2,749 | 72 |
| `userspace/falco/app/actions/load_rules_files.cpp` | 6,659 | 169 |
| `userspace/falco/app/actions/validate_rules_files.cpp` | 4,925 | 163 |
| `userspace/falco/app/actions/init_falco_engine.cpp` | 5,831 | 162 |
| `userspace/falco/app/actions/init_inspectors.cpp` | 7,557 | 208 |
| `userspace/falco/app/actions/init_outputs.cpp` | 2,652 | 74 |
| `userspace/falco/app/actions/process_events.cpp` | 25,293 | 721 |
| `userspace/falco/app/actions/configure_interesting_sets.cpp` | 13,746 | 290 |
| `userspace/falco/app/actions/select_event_sources.cpp` | 1,999 | 60 |

### 5.4 配置解析与输出通道

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/falco/configuration.cpp` | 33,950 | 809 |
| `userspace/falco/configuration.h` | 15,000 | 502 |
| `userspace/falco/config_json_schema.h` | 21,457 | 699 |
| `userspace/falco/falco_outputs.cpp` | 10,655 | 338 |
| `userspace/falco/falco_outputs.h` | 4,128 | 134 |
| `userspace/falco/outputs.h` | 2,231 | 96 |
| `userspace/falco/outputs_file.cpp` | 1,622 | 59 |
| `userspace/falco/outputs_http.cpp` | 5,194 | 137 |
| `userspace/falco/outputs_program.cpp` | 1,682 | 66 |
| `userspace/falco/outputs_stdout.cpp` | 1,198 | 36 |
| `userspace/falco/outputs_syslog.cpp` | 829 | 24 |

### 5.5 指标重载与事件丢弃统计

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/falco/falco_metrics.cpp` | 23,113 | 547 |
| `userspace/falco/falco_metrics.h` | 1,355 | 41 |
| `userspace/falco/stats_writer.cpp` | 23,897 | 688 |
| `userspace/falco/stats_writer.h` | 5,377 | 167 |
| `userspace/falco/reload_control.cpp` | 11,588 | 334 |
| `userspace/falco/reload_control.h` | 1,621 | 49 |
| `userspace/falco/webserver.cpp` | 4,433 | 125 |
| `userspace/falco/webserver.h` | 1,467 | 50 |
| `userspace/falco/event_drops.cpp` | 9,116 | 217 |
| `userspace/falco/event_drops.h` | 2,164 | 70 |

### 5.6 规则引擎与索引规则集

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/engine/falco_engine.cpp` | 35,441 | 1,016 |
| `userspace/engine/falco_engine.h` | 19,701 | 493 |
| `userspace/engine/falco_engine_version.h` | 1,795 | 38 |
| `userspace/engine/evttype_index_ruleset.cpp` | 3,090 | 96 |
| `userspace/engine/evttype_index_ruleset.h` | 2,794 | 84 |
| `userspace/engine/filter_ruleset.cpp` | 868 | 26 |
| `userspace/engine/filter_ruleset.h` | 8,907 | 220 |
| `userspace/engine/indexable_ruleset.h` | 11,604 | 373 |
| `userspace/engine/indexed_vector.h` | 3,698 | 122 |
| `userspace/engine/falco_load_result.cpp` | 10,555 | 193 |
| `userspace/engine/falco_load_result.h` | 4,733 | 144 |

### 5.7 规则加载器与宏展开

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/engine/rule_loader.cpp` | 16,103 | 548 |
| `userspace/engine/rule_loader.h` | 16,327 | 546 |
| `userspace/engine/rule_loader_collector.cpp` | 12,052 | 378 |
| `userspace/engine/rule_loader_collector.h` | 3,347 | 111 |
| `userspace/engine/rule_loader_compiler.cpp` | 21,933 | 598 |
| `userspace/engine/rule_loader_compiler.h` | 3,272 | 89 |
| `userspace/engine/rule_loader_reader.cpp` | 38,639 | 1,026 |
| `userspace/engine/rule_loader_reader.h` | 2,783 | 82 |
| `userspace/engine/rule_loader_compile_output.h` | 1,274 | 42 |
| `userspace/engine/filter_macro_resolver.cpp` | 4,265 | 141 |
| `userspace/engine/filter_macro_resolver.h` | 4,762 | 131 |

### 5.8 规则数据模型与格式化工具

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `userspace/engine/falco_common.cpp` | 2,386 | 75 |
| `userspace/engine/falco_common.h` | 2,365 | 71 |
| `userspace/engine/falco_rule.h` | 3,801 | 117 |
| `userspace/engine/falco_source.h` | 2,583 | 78 |
| `userspace/engine/falco_utils.cpp` | 9,425 | 272 |
| `userspace/engine/falco_utils.h` | 1,395 | 47 |
| `userspace/engine/field_formatter.cpp` | 3,880 | 122 |
| `userspace/engine/field_formatter.h` | 2,887 | 102 |
| `userspace/engine/formats.cpp` | 7,886 | 214 |

### 5.9 设计提案与部署配置

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `proposals/20210501-plugin-system.md` | 31,857 | 613 |
| `proposals/20230620-anomaly-detection-framework.md` | 18,060 | 112 |
| `proposals/20251205-multi-thread-falco-design.md` | 20,383 | 186 |
| `chart/falco/values.yaml` | 76,686 | 1,615 |
| `chart/falco/templates/pod-template.tpl` | 14,990 | 397 |
| `scripts/systemd/falco-modern-bpf.service` | 605 | 27 |
| `scripts/systemd/falco-kmod.service` | 697 | 30 |
| `cmake/modules/falcosecurity-libs.cmake` | 5,128 | 177 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、10,207 字节；自身 SHA-256 为 `744856416a40f986c54db5f5b91485d8808929f3edd3b2da1e32fedc2a42b765`
- 首行：`9d4f9c54bb72ac02dbf82d6d86b76ce16affa39820389dc4abc203f8d4787c57  falco-0.45.2/CHANGELOG.md`
- 末行：`740ce508de7737f934dc184afa4c2869bcb86cb8496e01ad04fedcf687716ccd  falco-0.45.2/userspace/falco/webserver.h`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `CMakeLists.txt`：第 104 行
- `userspace/engine/rule_loader_collector.cpp`：第 233 行
- `userspace/engine/rule_loader_compiler.cpp`：第 44 行
- `userspace/engine/rule_loader_reader.cpp`：第 876 行
- `userspace/falco/app/actions/load_rules_files.cpp`：第 148 行

以上 5 个文件共 5 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[Falco规则引擎与运行时检测边界](../../../../参考资料/来源说明/红队与对抗/Falco规则引擎与运行时检测边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [falco-0.45.2/](falco-0.45.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
