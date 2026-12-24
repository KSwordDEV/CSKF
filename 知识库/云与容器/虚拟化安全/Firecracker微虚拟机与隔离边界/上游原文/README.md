# Firecracker 上游原文说明（v1.19.0，固定提交归档）

本页记录 Firecracker 专题所归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行 Firecracker、jailer、seccompiler、Cargo、Rust 编译器、libseccomp、KVM 或任何依赖，未运行任何 microVM、API 调用、快照、测试或模糊任务，全部结论未执行、未实测。行号均为相对归档根目录 `firecracker-v1.19.0` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/firecracker-microvm/firecracker>
- 固定标签：`v1.19.0`（annotated tag 对象 `70df2d2d9f934895f3bf04e563f4c3fa6bd14dfb`，标签者 `Ilias Stamatis <ilstam@amazon.com>`，标签时间戳 `1797441411 +0000` 即 `2026-12-16T17:16:51Z`，标签消息为 1.19.0 发布说明，对象中未见签名块，签名未验证）
- 解引用提交：`2877ca690fcb45557ec9322bd5cca36a5883d941`
- 提交树：`ae2908c27423ea7bbec307bd7a37b7d78e916842`；父提交：`30a6f731fece8e8f44e3687cb4dfac49dad7331a`
- 作者与提交者：`Ilias Stamatis <ilstam@amazon.com>`；作者时间 `1797433131 +0000`（`2026-12-16T14:58:51Z`），提交时间 `1797439124 +0000`（`2026-12-16T16:38:44Z`）
- 提交主题：`chore: Release v1.19.0`；正文为 `Update version number / CHANGELOG / CREDITS` 与 `Signed-off-by` 行；commit 对象未见签名
- 取得与归档日期：2026-12-23；取得方式为在工作目录外浅克隆并核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：`CHANGELOG.md` L9 为 `## [1.19.0]`；`src/jailer/Cargo.toml` L3 与 `src/seccompiler/Cargo.toml` L3 均为 `version = "1.19.0"`；`src/firecracker/swagger/firecracker.yaml` L8 为 `version: 1.19.0`；`Cargo.toml` L1-L52 为工作区声明，`members = ["src/*"]`，default-members 含 7 个成员（jailer 被注释排除），dev/release 配置 `panic = "abort"`，ci 配置 `panic = "unwind"`，release 配置 LTO、`codegen-units = 1` 与 `strip = "none"`
- 完整哈希与字节统计：归档 90 个文件、2,213,248 字节、57,673 行；单文件最大 `CHANGELOG.md`（130,755 字节、2,559 行）

## 二、许可与项目声明

- `LICENSE`（11,358 字节、202 行）：Apache License 2.0 全文；L1 为空行，L2 为 `Apache License`，归档保留原始字节与末尾换行
- `NOTICE`（535 字节、12 行）：声明 Firecracker 版权归 Amazon 并以 Apache-2.0 发布；保留来自 Chromium OS 的 BSD 风格片段并指向 `THIRD-PARTY`；说明发布包含 LGPLv2.1 的 libseccomp，用于在构建期由 seccompiler 生成随二进制嵌入的 cBPF 字节码
- `THIRD-PARTY`（1,562 字节、27 行）：Chromium OS 版权与 BSD 风格许可声明
- `README.md` L12-L40 说明项目定位（KVM 微虚拟机、Nitro Sandbox 基础）、极简设计、Apache 2.0 许可与 Kata/Flintlock 集成；`SPECIFICATION.md` L13-L60 给出启动延迟、内存开销、API 兼容与遥测丢失等量化承诺；`SECURITY.md` L1-L9 说明安全问题通过 AWS/Amazon 私下渠道报告
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实 Apache-2.0、BSD 风格片段与 libseccomp 构建期依赖的许可义务

## 三、全树统计与选取范围

- 固定提交对象树共 **880** 个条目，全部为 blob 文件（`100644` 847 个、`100755` 33 个），0 个 gitlink、0 个符号链接；blob 总字节 **37,948,929**，可解码文本 `splitlines()` 总行数 **319,437**
- 全树属性：空文件 0 个；含 CR 23 个；非合法 UTF-8 24 个；合法 UTF-8 文本中无末尾换行 38 个（若把非 UTF-8 二进制一并按原始字节统计则为 62 个）；大小不小于 5,000,000 字节 1 个（`src/vmm/src/test_utils/mock_resources/test_noisy_elf.bin`）
- 合规候选（非空、无 CR、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **856** 个；本专题归档 **90** 个，未选合规候选 **766** 个；未选条目合计 790 个（含 24 个非合规条目）
- 全树含禁用字面量的文件 62 个、106 行；路径含禁用字面量的条目 0 个，未选取
- 未选合规候选按顶层分布：`src` 342 个；`tests` 274 个；`docs` 45 个；`resources` 30 个；`tools` 28 个；`(根目录)` 20 个；`.github` 15 个；`.buildkite` 11 个；`.cargo` 1 个。未选条目合计按顶层分布：`src` 346 个；`tests` 274 个；`docs` 65 个；`resources` 30 个；`tools` 28 个；`(根目录)` 20 个；`.github` 15 个；`.buildkite` 11 个；`.cargo` 1 个
- 选取原则：以“入口、API 控制面、隔离与 seccomp、jailer 沙箱、VMM 构建与内存、vCPU 与快照、VirtIO 队列与设备、MMDS 与限速、运维与安全文档、许可与构建元数据”为主线，共选 90 个文件；`tests/`、`tools/`、`.github/`、`.buildkite/`、`.cargo/` 与未涉及的构建/测试脚本未归档，测试与 CI 行为未核对

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录元数据、许可与构建声明 | 8 | 159,900 | 3,135 |
| 设计与运维文档 | 20 | 256,293 | 5,797 |
| Firecracker 入口、API 服务器与 OpenAPI | 12 | 239,451 | 6,572 |
| Jailer 沙箱 | 5 | 62,895 | 1,724 |
| Seccompiler 与 BPF 编译入口 | 5 | 20,304 | 602 |
| 默认 seccomp 策略资源 | 1 | 81,699 | 2,343 |
| 通用校验器与参数解析工具 | 2 | 36,467 | 1,149 |
| ACPI 表构造 | 3 | 9,512 | 301 |
| VMM 核心、设备模型、快照与 MMDS | 34 | 1,346,727 | 36,050 |
| 合计 | 90 | 2,213,248 | 57,673 |

## 五、90 个归档文件清单

### 5.1 根目录元数据、许可与构建声明

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `CHANGELOG.md` | 130,755 | 2,559 |
| `Cargo.toml` | 1,489 | 52 |
| `LICENSE` | 11,358 | 202 |
| `NOTICE` | 535 | 12 |
| `README.md` | 9,861 | 204 |
| `SECURITY.md` | 524 | 9 |
| `SPECIFICATION.md` | 3,816 | 70 |
| `THIRD-PARTY` | 1,562 | 27 |

### 5.2 设计与运维文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `docs/ballooning.md` | 23,995 | 530 |
| `docs/block.md` | 14,654 | 428 |
| `docs/cpu_templates/cpu-templates.md` | 11,548 | 280 |
| `docs/cpu_templates/cpuid-normalization.md` | 5,458 | 55 |
| `docs/design.md` | 10,570 | 221 |
| `docs/device-hotplug.md` | 4,865 | 140 |
| `docs/jailer.md` | 18,003 | 330 |
| `docs/metrics.md` | 12,452 | 218 |
| `docs/mmds/mmds-design.md` | 13,339 | 244 |
| `docs/mmds/mmds-user-guide.md` | 16,300 | 458 |
| `docs/nitro-sandboxes/how-it-works.md` | 6,827 | 135 |
| `docs/pmem.md` | 12,124 | 313 |
| `docs/prod-host-setup.md` | 25,497 | 537 |
| `docs/seccomp.md` | 3,743 | 86 |
| `docs/seccompiler.md` | 7,150 | 193 |
| `docs/snapshotting/shared-memfd.md` | 14,100 | 308 |
| `docs/snapshotting/snapshot-editor.md` | 3,005 | 141 |
| `docs/snapshotting/snapshot-support.md` | 37,215 | 796 |
| `docs/snapshotting/versioning.md` | 6,744 | 149 |
| `docs/vsock.md` | 8,704 | 235 |

### 5.3 Firecracker 入口、API 服务器与 OpenAPI

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/firecracker/src/api_server/mod.rs` | 19,769 | 501 |
| `src/firecracker/src/api_server/parsed_request.rs` | 47,898 | 1,150 |
| `src/firecracker/src/api_server/request/actions.rs` | 2,628 | 80 |
| `src/firecracker/src/api_server/request/machine_configuration.rs` | 12,084 | 332 |
| `src/firecracker/src/api_server/request/net.rs` | 5,132 | 154 |
| `src/firecracker/src/api_server/request/snapshot.rs` | 21,129 | 601 |
| `src/firecracker/src/api_server_adapter.rs` | 11,348 | 291 |
| `src/firecracker/src/lib.rs` | 135 | 4 |
| `src/firecracker/src/main.rs` | 26,201 | 703 |
| `src/firecracker/src/metrics.rs` | 3,695 | 117 |
| `src/firecracker/src/seccomp.rs` | 7,352 | 207 |
| `src/firecracker/swagger/firecracker.yaml` | 82,080 | 2,432 |

### 5.4 Jailer 沙箱

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/jailer/Cargo.toml` | 726 | 27 |
| `src/jailer/src/cgroup.rs` | 33,681 | 912 |
| `src/jailer/src/chroot.rs` | 3,835 | 101 |
| `src/jailer/src/main.rs` | 16,918 | 460 |
| `src/jailer/src/resource_limits.rs` | 7,735 | 224 |

### 5.5 Seccompiler 与 BPF 编译入口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/seccompiler/Cargo.toml` | 791 | 29 |
| `src/seccompiler/build.rs` | 233 | 7 |
| `src/seccompiler/src/bin.rs` | 1,418 | 47 |
| `src/seccompiler/src/bindings.rs` | 6,326 | 176 |
| `src/seccompiler/src/types.rs` | 11,536 | 343 |

### 5.6 默认 seccomp 策略资源

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `resources/seccomp/x86_64-unknown-linux-musl.json` | 81,699 | 2,343 |

### 5.7 通用校验器与参数解析工具

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/utils/src/arg_parser.rs` | 34,358 | 1,086 |
| `src/utils/src/validators.rs` | 2,109 | 63 |

### 5.8 ACPI 表构造

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/acpi-tables/src/fadt.rs` | 5,266 | 161 |
| `src/acpi-tables/src/rsdp.rs` | 2,189 | 68 |
| `src/acpi-tables/src/xsdt.rs` | 2,057 | 72 |

### 5.9 VMM 核心、设备模型、快照与 MMDS

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/vmm/src/arch/x86_64/mod.rs` | 32,199 | 891 |
| `src/vmm/src/builder.rs` | 65,615 | 1,845 |
| `src/vmm/src/devices/pci/pci_segment.rs` | 24,021 | 666 |
| `src/vmm/src/devices/virtio/balloon/device.rs` | 75,820 | 2,077 |
| `src/vmm/src/devices/virtio/block/virtio/device.rs` | 113,297 | 2,900 |
| `src/vmm/src/devices/virtio/block/virtio/request.rs` | 44,312 | 1,190 |
| `src/vmm/src/devices/virtio/block/virtio/worker.rs` | 32,479 | 890 |
| `src/vmm/src/devices/virtio/device.rs` | 16,754 | 526 |
| `src/vmm/src/devices/virtio/net/device.rs` | 106,186 | 2,749 |
| `src/vmm/src/devices/virtio/net/tap.rs` | 13,343 | 364 |
| `src/vmm/src/devices/virtio/queue.rs` | 70,802 | 1,909 |
| `src/vmm/src/devices/virtio/vsock/device.rs` | 30,266 | 774 |
| `src/vmm/src/devices/virtio/vsock/packet.rs` | 24,694 | 712 |
| `src/vmm/src/lib.rs` | 39,852 | 1,035 |
| `src/vmm/src/mmds/data_store.rs` | 20,497 | 595 |
| `src/vmm/src/mmds/mod.rs` | 37,140 | 951 |
| `src/vmm/src/mmds/token.rs` | 17,109 | 440 |
| `src/vmm/src/persist.rs` | 43,653 | 1,125 |
| `src/vmm/src/rate_limiter/mod.rs` | 49,671 | 1,278 |
| `src/vmm/src/resources.rs` | 80,656 | 2,193 |
| `src/vmm/src/rpc_interface.rs` | 59,449 | 1,522 |
| `src/vmm/src/seccomp.rs` | 7,399 | 225 |
| `src/vmm/src/signal_handler.rs` | 5,655 | 171 |
| `src/vmm/src/snapshot/crc.rs` | 2,371 | 92 |
| `src/vmm/src/snapshot/mod.rs` | 13,876 | 386 |
| `src/vmm/src/vmm_config/balloon.rs` | 6,588 | 198 |
| `src/vmm/src/vmm_config/drive.rs` | 30,989 | 895 |
| `src/vmm/src/vmm_config/machine_config.rs` | 20,494 | 538 |
| `src/vmm/src/vmm_config/mod.rs` | 8,993 | 271 |
| `src/vmm/src/vmm_config/net.rs` | 13,521 | 376 |
| `src/vmm/src/vmm_config/snapshot.rs` | 8,984 | 227 |
| `src/vmm/src/vstate/memory.rs` | 123,391 | 3,216 |
| `src/vmm/src/vstate/vcpu.rs` | 48,507 | 1,261 |
| `src/vmm/src/vstate/vm.rs` | 58,144 | 1,562 |

以上路径均相对 `上游原文/firecracker-v1.19.0/`，文件按固定提交对象原始字节写入，未转码、未补换行、未改动任何字符。

## 六、SHA-256 清单与校验

- `SHA256SUMS.txt` 共 90 行、10,413 字节；每行由 64 位小写十六进制 SHA-256、两个空格与相对 `上游原文/` 的路径（以 `firecracker-v1.19.0/` 开头）组成，按路径码点排序；UTF-8 无 BOM、LF 换行、有末尾换行；不包含 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身
- 自身 SHA-256：`4198207f1303f44f98c2870423c16c409c478bb68808d2f964f3de0ebdc59f5a`
- 首行：`9aae1298f8b18b9e9afcfa2d79a1228bee9399620789490b5881ddcd29f8068e  firecracker-v1.19.0/CHANGELOG.md`
- 末行：`2d559eb263c15752a16fe26d6d0d39d29559caf66340f8833e76c5af239e388a  firecracker-v1.19.0/src/vmm/src/vstate/vm.rs`
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `src/vmm/src/rpc_interface.rs`：第 332、1031 行
- `src/vmm/src/vmm_config/machine_config.rs`：第 130 行
- `src/vmm/src/mmds/token.rs`：第 57 行
- `src/vmm/src/devices/virtio/device.rs`：第 266 行
- `src/vmm/src/devices/virtio/queue.rs`：第 1194 行
- `src/vmm/src/devices/virtio/block/virtio/device.rs`：第 520 行
- `src/vmm/src/vstate/memory.rs`：第 811 行
- `src/vmm/src/vstate/vm.rs`：第 871 行

以上 8 个文件共 9 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[Firecracker微虚拟机与隔离边界.md](../../../../参考资料/来源说明/红队与对抗/Firecracker微虚拟机与隔离边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问 GitHub 页面、CVE 公告或任何外部签名验证服务。

<!-- kb-navigation:start -->

- [firecracker-v1.19.0/](firecracker-v1.19.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
