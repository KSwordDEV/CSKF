# Trivy 漏洞扫描与依赖解析边界 上游原文说明（v0.77.0，固定提交归档）

本页记录 Trivy 漏洞扫描与依赖解析边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `trivy-v0.77.0` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/aquasecurity/trivy>
- 固定标签：`v0.77.0`（该标签是 lightweight commit tag（`git cat-file -t v0.77.0` 返回 `commit` 而非 `tag`），没有独立标签对象、tagger、标签时间与标签消息；`v0.77.0^{commit}` 直接指向提交。）
- 解引用提交：`4443afacf0ed5869ea54462418ba06d9aaecdc0d`
- 提交树：`2a5c9d5e1989515acf26f823902d230853229f6f`；父提交：`3485811d90375450bfcced7afd3a1b85b34f5476`
- 作者与提交者：作者 `repo-trivy-write-33ed3c[bot] <283413663+repo-trivy-write-33ed3c[bot]@users.noreply.github.com>`（2026-12-01T10:00:58Z，UTC 2026-12-01T10:00:58Z）；提交者 `GitHub <noreply@github.com>`（2026-12-01T10:00:58Z，UTC 2026-12-01T10:00:58Z）
- 提交主题：`release: v0.77.0 [main] (#11421)`；正文：`Co-authored-by: repo-trivy-write-33ed3c[bot] <283413663+repo-trivy-write-33ed3c[bot]@users.noreply.github.com>`；commit 对象含 `gpgsig` 签名块（未验证）
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：标签 `v0.77.0` 为 lightweight commit tag；归档内 `CHANGELOG.md` L3 为 `## [0.77.0]... (2026-12-01)`，`go.mod` L3 声明 `go 1.27.0`
- 归档体量：90 个文件、1,092,110 字节、26,684 行；单文件最大 `CHANGELOG.md`（175,297 字节、1,127 行）

## 二、许可与项目声明

- `LICENSE`（11,357 字节、201 行）
- `NOTICE`（137 字节、4 行）
- `LICENSE` 11,357 字节、201 行，为 Apache License 2.0 全文；`NOTICE` 137 字节、4 行，保留 Aqua Security 版权声明
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **3,478** 个条目（blob 3,478 个，gitlink 0 个，符号链接 3 个）；blob 总字节 **93,485,163**，合法 UTF-8 文本按 `splitlines()` 计 **625,555** 行
- 全树属性：空文件 27 个；含 CR 90 个；非合法 UTF-8 96 个；非空且无末尾换行 792 个（含非 UTF-8 原始字节）；含 BOM 4 个；大小不低于 5,000,000 字节 3 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **3,345** 个；本专题归档 **90** 个，未选合规候选 **3,255** 个；未选条目合计 **3,388** 个（含 133 个非合规条目）
- 归档体量：90 个文件、1,092,110 字节、26,684 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 122 个、205 行；归档内含禁用字面量的文件 18 个、32 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本许可与模块元数据 | 8 | 343,645 | 3,303 |
| 2. 命令入口、选项与扫描服务 | 10 | 109,781 | 3,615 |
| 3. 镜像与文件系统制品分析 | 10 | 59,673 | 1,979 |
| 4. Fanal分析器与文件遍历 | 10 | 72,804 | 2,615 |
| 5. 漏洞检测器与版本约束 | 10 | 47,546 | 1,435 |
| 6. 多生态依赖解析器 | 12 | 154,244 | 4,631 |
| 7. 结果过滤与报告导出 | 8 | 55,293 | 1,758 |
| 8. SBOM、VEX与供应链文档 | 12 | 134,557 | 4,514 |
| 9. 缓存、数据库与使用文档 | 10 | 114,567 | 2,834 |
| 合计 | 90 | 1,092,110 | 26,684 |

## 五、90 个归档文件清单

### 5.1 版本许可与模块元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `LICENSE` | 11,357 | 201 |
| `NOTICE` | 137 | 4 |
| `README.md` | 5,590 | 147 |
| `SECURITY.md` | 2,244 | 28 |
| `Dockerfile` | 347 | 8 |
| `CHANGELOG.md` | 175,297 | 1,127 |
| `go.mod` | 25,574 | 493 |
| `go.sum` | 123,099 | 1,295 |

### 5.2 命令入口、选项与扫描服务

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/commands/app.go` | 48,092 | 1,523 |
| `pkg/commands/run.go` | 962 | 33 |
| `pkg/commands/signal.go` | 1,309 | 46 |
| `pkg/flag/options.go` | 22,546 | 861 |
| `pkg/flag/scan_flags.go` | 10,649 | 332 |
| `pkg/flag/image_flags.go` | 4,615 | 156 |
| `pkg/flag/vulnerability_flags.go` | 3,716 | 119 |
| `pkg/flag/report_flags.go` | 10,352 | 321 |
| `pkg/scan/service.go` | 6,717 | 186 |
| `pkg/clock/clock.go` | 823 | 38 |

### 5.3 镜像与文件系统制品分析

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/fanal/artifact/image/image.go` | 20,184 | 641 |
| `pkg/fanal/artifact/image/remote_sbom.go` | 5,989 | 188 |
| `pkg/fanal/artifact/local/fs.go` | 12,896 | 385 |
| `pkg/fanal/artifact/repo/git.go` | 4,862 | 189 |
| `pkg/fanal/artifact/sbom/sbom.go` | 3,706 | 123 |
| `pkg/fanal/image/image.go` | 4,098 | 139 |
| `pkg/fanal/image/oci.go` | 2,152 | 82 |
| `pkg/fanal/image/remote.go` | 2,496 | 100 |
| `pkg/fanal/image/archive.go` | 1,932 | 74 |
| `pkg/fanal/image/daemon.go` | 1,358 | 58 |

### 5.4 Fanal分析器与文件遍历

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/fanal/analyzer/analyzer.go` | 19,083 | 645 |
| `pkg/fanal/analyzer/const.go` | 6,278 | 288 |
| `pkg/fanal/analyzer/language/analyze.go` | 4,405 | 135 |
| `pkg/fanal/analyzer/pkg/dpkg/dpkg.go` | 13,925 | 452 |
| `pkg/fanal/analyzer/pkg/apk/apk.go` | 6,983 | 251 |
| `pkg/fanal/analyzer/pkg/rpm/rpm.go` | 8,668 | 310 |
| `pkg/fanal/analyzer/os/release/release.go` | 3,792 | 153 |
| `pkg/fanal/analyzer/os/redhatbase/redhatbase.go` | 2,380 | 104 |
| `pkg/fanal/walker/fs.go` | 4,744 | 161 |
| `pkg/fanal/walker/tar.go` | 2,546 | 116 |

### 5.5 漏洞检测器与版本约束

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/detector/library/detect.go` | 1,422 | 50 |
| `pkg/detector/library/driver.go` | 6,865 | 192 |
| `pkg/detector/ospkg/detect.go` | 6,116 | 170 |
| `pkg/detector/ospkg/driver/driver.go` | 1,679 | 46 |
| `pkg/detector/ospkg/version/compare.go` | 2,265 | 88 |
| `pkg/detector/ospkg/version/constraint.go` | 5,093 | 195 |
| `pkg/detector/ospkg/debian/debian.go` | 4,169 | 128 |
| `pkg/detector/ospkg/ubuntu/ubuntu.go` | 6,917 | 182 |
| `pkg/detector/ospkg/alpine/alpine.go` | 6,380 | 177 |
| `pkg/detector/ospkg/redhat/redhat.go` | 6,640 | 207 |

### 5.6 多生态依赖解析器

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/dependency/parser/golang/mod/parse.go` | 10,813 | 326 |
| `pkg/dependency/parser/golang/binary/parse.go` | 12,250 | 347 |
| `pkg/dependency/parser/nodejs/npm/parse.go` | 14,298 | 448 |
| `pkg/dependency/parser/nodejs/pnpm/parse.go` | 14,403 | 409 |
| `pkg/dependency/parser/nodejs/packagejson/parse.go` | 2,569 | 88 |
| `pkg/dependency/parser/python/pip/parse.go` | 4,709 | 170 |
| `pkg/dependency/parser/python/packaging/parse.go` | 3,319 | 100 |
| `pkg/dependency/parser/python/poetry/parse.go` | 4,465 | 155 |
| `pkg/dependency/parser/java/pom/parse.go` | 44,788 | 1,267 |
| `pkg/dependency/parser/java/jar/parse.go` | 30,167 | 940 |
| `pkg/dependency/parser/rust/cargo/parse.go` | 3,595 | 131 |
| `pkg/dependency/parser/dotnet/core_deps/parse.go` | 8,868 | 250 |

### 5.7 结果过滤与报告导出

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/result/filter.go` | 10,917 | 352 |
| `pkg/result/ignore.go` | 9,136 | 329 |
| `pkg/report/writer.go` | 4,937 | 156 |
| `pkg/report/json.go` | 1,075 | 49 |
| `pkg/report/sarif.go` | 16,659 | 488 |
| `pkg/report/template.go` | 2,400 | 86 |
| `pkg/types/report.go` | 7,469 | 227 |
| `pkg/types/vulnerability.go` | 2,700 | 71 |

### 5.8 SBOM、VEX与供应链文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/sbom/sbom.go` | 9,402 | 346 |
| `pkg/sbom/core/bom.go` | 14,198 | 498 |
| `pkg/sbom/cyclonedx/marshal.go` | 18,224 | 609 |
| `pkg/sbom/cyclonedx/unmarshal.go` | 9,074 | 339 |
| `pkg/sbom/spdx/marshal.go` | 22,007 | 696 |
| `pkg/sbom/spdx/unmarshal.go` | 9,541 | 342 |
| `pkg/sbom/io/encode.go` | 19,266 | 600 |
| `pkg/sbom/io/decode.go` | 14,156 | 475 |
| `pkg/vex/vex.go` | 6,513 | 219 |
| `pkg/vex/document.go` | 2,781 | 106 |
| `pkg/vex/csaf.go` | 5,962 | 184 |
| `pkg/vex/openvex.go` | 3,433 | 100 |

### 5.9 缓存、数据库与使用文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `pkg/db/db.go` | 7,495 | 251 |
| `pkg/cache/fs.go` | 6,310 | 224 |
| `pkg/cache/key.go` | 2,574 | 95 |
| `pkg/cache/remote.go` | 2,866 | 89 |
| `pkg/cache/redis.go` | 7,425 | 249 |
| `pkg/purl/purl.go` | 15,226 | 526 |
| `pkg/mapfs/fs.go` | 8,456 | 297 |
| `pkg/version/version.go` | 2,724 | 96 |
| `docs/guide/configuration/filtering.md` | 35,403 | 547 |
| `docs/guide/scanner/vulnerability.md` | 26,088 | 460 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,663 字节；自身 SHA-256 为 `1afa3ad34859e09e7747ebfd67a581a46f8cb97cd8113fd2fcf18497c1cac765`
- 首行：`cabd95b7112c3203b6847bd039205369ec488a637323dcea7c1e3618be813ddf  trivy-v0.77.0/CHANGELOG.md`
- 末行：`63b80548c4a901aa4c55f1cb7508c979ed7ba12d5ebb2cb3fce11fd82e7027ab  trivy-v0.77.0/pkg/vex/vex.go`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `pkg/commands/app.go`：第 355、414、481、715、1184 行
- `pkg/dependency/parser/java/jar/parse.go`：第 245、305、458 行
- `pkg/dependency/parser/python/poetry/parse.go`：第 60 行
- `pkg/detector/ospkg/alpine/alpine.go`：第 82 行
- `pkg/fanal/analyzer/language/analyze.go`：第 105 行
- `pkg/fanal/analyzer/pkg/apk/apk.go`：第 225 行
- `pkg/fanal/analyzer/pkg/dpkg/dpkg.go`：第 190、260 行
- `pkg/fanal/analyzer/pkg/rpm/rpm.go`：第 187 行
- `pkg/fanal/artifact/image/image.go`：第 204、277 行
- `pkg/fanal/artifact/local/fs.go`：第 350 行
- `pkg/fanal/artifact/sbom/sbom.go`：第 106 行
- `pkg/flag/options.go`：第 484 行
- `pkg/mapfs/fs.go`：第 149 行
- `pkg/report/writer.go`：第 96 行
- `pkg/sbom/io/decode.go`：第 225、258、382 行
- `pkg/sbom/io/encode.go`：第 243、284、296、517 行
- `pkg/version/version.go`：第 76 行
- `pkg/vex/openvex.go`：第 30、36 行

以上 18 个文件共 32 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[Trivy漏洞扫描与依赖解析边界](../../../../参考资料/来源说明/红队与对抗/Trivy漏洞扫描与依赖解析边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [trivy-v0.77.0/](trivy-v0.77.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
