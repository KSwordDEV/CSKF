# 拆解注释索引：Firecracker 微虚拟机与隔离边界

本目录包含五篇逐段拆解注释，对 Firecracker 标签 `v1.19.0`（annotated tag 对象 `70df2d2d9f934895f3bf04e563f4c3fa6bd14dfb`，解引用提交 `2877ca690fcb45557ec9322bd5cca36a5883d941`，提交日期 2026-12-16）的构建与入口文本、HTTP API 解析与控制面、seccomp 与 jailer 隔离配置、VMM 构建/内存/vCPU/快照/信号、VirtIO 设备与队列、块/网络/VSOCK/Balloon/PCI、MMDS 与限速、设计/加固/Nitro/许可文档做原文节选和导读。五篇共 135 处节选，覆盖 72 个归档文件，全部节选由构建脚本从 `上游原文/firecracker-v1.19.0/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Firecracker、jailer、seccompiler、Cargo、Rust 编译器或任何依赖，未运行任何 microVM、API 调用、快照或测试，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-构建入口配置与资源校验注释.md](01-构建入口配置与资源校验注释.md) | 28 | 18 | `CHANGELOG.md` L9-L63（节选 9-63）<br>`Cargo.toml` L1-L52（节选 1-52）<br>`NOTICE` L1-L12（节选 1-12）<br>`README.md` L12-L40（节选 12-40）<br>`SPECIFICATION.md` L13-L60（节选 13-60）<br>`src/firecracker/src/api_server_adapter.rs` L54-L291（节选 54-109、170-231、240-291）<br>`src/firecracker/src/main.rs` L48-L703（节选 48-57、95-119、380-419、458-472、476-522、644-703）<br>`src/firecracker/src/metrics.rs` L13-L54（节选 13-54）<br>`src/firecracker/swagger/firecracker.yaml` L1-L40（节选 1-40）<br>`src/utils/src/arg_parser.rs` L9-L34（节选 9-34）<br>`src/utils/src/validators.rs` L6-L33（节选 6-33）<br>`src/vmm/src/lib.rs` L188-L226（节选 188-226）<br>`src/vmm/src/resources.rs` L102-L467（节选 102-125、428-452、455-467）<br>`src/vmm/src/vmm_config/balloon.rs` L27-L75（节选 27-75）<br>`src/vmm/src/vmm_config/drive.rs` L36-L207（节选 36-89、162-207）<br>`src/vmm/src/vmm_config/machine_config.rs` L368-L384（节选 368-384）<br>`src/vmm/src/vmm_config/net.rs` L112-L175（节选 112-175）<br>`src/vmm/src/vmm_config/snapshot.rs` L16-L63（节选 16-63） |
| [02-API解析控制面与隔离配置注释.md](02-API解析控制面与隔离配置注释.md) | 27 | 14 | `resources/seccomp/x86_64-unknown-linux-musl.json` L1-L30（节选 1-30）<br>`src/firecracker/src/api_server/mod.rs` L65-L199（节选 65-122、125-148、150-199）<br>`src/firecracker/src/api_server/parsed_request.rs` L70-L377（节选 70-158、198-262、278-296、310-329、364-377）<br>`src/firecracker/src/api_server/request/actions.rs` L14-L40（节选 14-40）<br>`src/firecracker/src/api_server/request/machine_configuration.rs` L16-L42（节选 16-42）<br>`src/firecracker/src/api_server/request/net.rs` L11-L40（节选 11-40）<br>`src/firecracker/src/api_server/request/snapshot.rs` L16-L129（节选 16-44、62-129）<br>`src/firecracker/src/seccomp.rs` L10-L108（节选 10-63、67-108）<br>`src/jailer/src/chroot.rs` L19-L101（节选 19-101）<br>`src/jailer/src/main.rs` L161-L361（节选 161-236、259-301、327-361）<br>`src/jailer/src/resource_limits.rs` L12-L115（节选 12-24、78-115）<br>`src/seccompiler/src/bin.rs` L1-L47（节选 1-47）<br>`src/seccompiler/src/types.rs` L62-L134（节选 62-85、87-134）<br>`src/vmm/src/seccomp.rs` L12-L138（节选 12-80、83-138） |
| [03-VMM构建内存vCPU快照与信号注释.md](03-VMM构建内存vCPU快照与信号注释.md) | 26 | 12 | `src/acpi-tables/src/fadt.rs` L109-L160（节选 109-160）<br>`src/acpi-tables/src/rsdp.rs` L26-L56（节选 26-56）<br>`src/acpi-tables/src/xsdt.rs` L19-L72（节选 19-72）<br>`src/vmm/src/arch/x86_64/mod.rs` L74-L303（节选 74-163、239-303）<br>`src/vmm/src/builder.rs` L161-L640（节选 161-230、382-446、570-640）<br>`src/vmm/src/lib.rs` L594-L632（节选 594-632）<br>`src/vmm/src/persist.rs` L145-L664（节选 145-210、283-371、398-507、600-664）<br>`src/vmm/src/signal_handler.rs` L17-L170（节选 17-74、134-170）<br>`src/vmm/src/snapshot/mod.rs` L41-L232（节选 41-80、135-232）<br>`src/vmm/src/vstate/memory.rs` L38-L1456（节选 38-47、1045-1146、1158-1200、1428-1456）<br>`src/vmm/src/vstate/vcpu.rs` L36-L700（节选 36-74、551-612、644-700）<br>`src/vmm/src/vstate/vm.rs` L55-L228（节选 55-80、172-228） |
| [04-VirtIO设备队列块网VSOCK与MMDS注释.md](04-VirtIO设备队列块网VSOCK与MMDS注释.md) | 28 | 14 | `src/vmm/src/devices/pci/pci_segment.rs` L78-L150（节选 78-150）<br>`src/vmm/src/devices/virtio/balloon/device.rs` L41-L538（节选 41-64、420-471、493-538）<br>`src/vmm/src/devices/virtio/block/virtio/device.rs` L63-L337（节选 63-110、278-337）<br>`src/vmm/src/devices/virtio/block/virtio/request.rs` L98-L310（节选 98-141、211-310）<br>`src/vmm/src/devices/virtio/device.rs` L28-L311（节选 28-110、277-311）<br>`src/vmm/src/devices/virtio/net/device.rs` L500-L789（节选 500-592、712-789）<br>`src/vmm/src/devices/virtio/net/tap.rs` L119-L185（节选 119-185）<br>`src/vmm/src/devices/virtio/queue.rs` L22-L680（节选 22-55、89-175、338-377、607-680）<br>`src/vmm/src/devices/virtio/vsock/device.rs` L265-L299（节选 265-299）<br>`src/vmm/src/devices/virtio/vsock/packet.rs` L199-L268（节选 199-268）<br>`src/vmm/src/mmds/data_store.rs` L158-L184（节选 158-184）<br>`src/vmm/src/mmds/mod.rs` L72-L330（节选 72-109、165-197、242-330）<br>`src/vmm/src/mmds/token.rs` L13-L216（节选 13-33、102-154、157-216）<br>`src/vmm/src/rate_limiter/mod.rs` L166-L485（节选 166-250、448-485） |
| [05-文档信任边界主机加固与许可注释.md](05-文档信任边界主机加固与许可注释.md) | 26 | 15 | `LICENSE` L2-L22（节选 2-22）<br>`THIRD-PARTY` L1-L27（节选 1-27）<br>`docs/block.md` L101-L130（节选 101-130）<br>`docs/cpu_templates/cpu-templates.md` L25-L40（节选 25-40）<br>`docs/design.md` L71-L221（节选 71-109、174-221）<br>`docs/jailer.md` L114-L322（节选 114-169、274-287、305-322）<br>`docs/metrics.md` L1-L8（节选 1-8）<br>`docs/mmds/mmds-design.md` L3-L180（节选 3-52、159-180）<br>`docs/nitro-sandboxes/how-it-works.md` L26-L76（节选 26-76）<br>`docs/prod-host-setup.md` L24-L160（节选 24-28、30-48、62-71、73-97、145-160）<br>`docs/seccomp.md` L3-L86（节选 3-17、39-60、62-86）<br>`docs/snapshotting/shared-memfd.md` L109-L190（节选 109-137、173-190）<br>`docs/snapshotting/snapshot-support.md` L94-L113（节选 94-113）<br>`docs/snapshotting/versioning.md` L43-L64（节选 43-64）<br>`docs/vsock.md` L50-L109（节选 50-109） |
| 合计 | 135 | 72 | 五篇合计覆盖 72 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 72 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/firecracker-v1.19.0/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01-构建入口配置与资源校验注释.md](01-构建入口配置与资源校验注释.md) | 第 2、4、5 章 | `Cargo.toml`、`README.md`、`SPECIFICATION.md`、`NOTICE`、`CHANGELOG.md` 的构建与版本声明；`main.rs` 的参数、退出码、fd 表调整、JSON 启动与无 API 分支；`api_server_adapter.rs` 的微虚拟机循环与 API 线程；`src/vmm/src/lib.rs`、`resources.rs`、`vmm_config/*` 的配置结构与约束；`validators.rs` 与 `arg_parser.rs`；`metrics.rs` 与 `firecracker.yaml` |
| [02-API解析控制面与隔离配置注释.md](02-API解析控制面与隔离配置注释.md) | 第 3、4、6、7 章 | API server 循环、请求处理与延迟指标；`parsed_request.rs` 的路由、响应映射、描述脱敏与 ID 校验；actions、snapshot、net、machine-config 请求解析；`src/firecracker/src/seccomp.rs` 与 `src/vmm/src/seccomp.rs` 的过滤器装配、反序列化与安装；`seccompiler` 条件转换与命令行；seccomp JSON 策略头部；jailer 参数、清理、chroot 与资源限制 |
| [03-VMM构建内存vCPU快照与信号注释.md](03-VMM构建内存vCPU快照与信号注释.md) | 第 5、8、9、14 章 | microVM 启动构建与快照构建；VM/vCPU 常量、事件与线程控制；内存对齐、memfd 与脏页接口；快照创建、sanity 检查、恢复与 SharedMemfd 握手；快照头、版本与 CRC64；信号处理器；x86_64 内存区域、启动配置与 ACPI 表 |
| [04-VirtIO设备队列块网VSOCK与MMDS注释.md](04-VirtIO设备队列块网VSOCK与MMDS注释.md) | 第 10、11、12、13 章 | virtio 设备状态与队列/描述符链、used ring 与通知；块设备请求解析、磁盘属性与拓扑；网络 MMDS 转发、TX 循环与 TAP；vsock 包头与解析、传输复位；balloon 统计与 inflate；PCI 段；MMDS 补丁、令牌与数据上限；令牌桶限速 |
| [05-文档信任边界主机加固与许可注释.md](05-文档信任边界主机加固与许可注释.md) | 第 15 章及第 3、6、13 章文档依据 | `docs/design.md` 线程模型、威胁边界与进程隔离；`docs/seccomp.md` 与 `docs/jailer.md` 的加载时机、操作序列与信任前提；`docs/prod-host-setup.md` 的 serial、日志信号、快照与磁盘限制；`docs/mmds-design.md`、`docs/snapshotting/*`、`docs/cpu_templates/*`、`docs/nitro-sandboxes/how-it-works.md`、`docs/vsock.md`、`docs/block.md`、`docs/metrics.md` 的边界陈述；`THIRD-PARTY` 与 `LICENSE` 许可文本 |

主文第 1、2、16 章提供版本、归档取舍、总体架构、检测衔接与缺口；五篇注释分别覆盖主文第 3 至 15 章的核心源码与文档；[检测映射.md](../检测映射.md) 的 C1～C9 把注释中的 API 请求、配置校验、jailer 启动、seccomp 策略、MMDS 令牌、VirtIO 队列、设备 I/O、快照与主机外围转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行号、字节与内容保持原样；若节选原文中包含反引号代码围栏，则外层围栏会自动加长，避免提前闭合。因此如果要在本地复核，建议直接对 `上游原文/firecracker-v1.19.0/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、常量值与分支描述都来自这一固定提交；在阅读 [上游原文/README.md](../上游原文/README.md) 时可以对照分组与体量说明，判断某个源文件是否完整归档。

需要特别留意归档边界与禁用标记词：本专题归档 90 个文件、2,213,248 字节、57,673 行，覆盖根目录、文档、firecracker 可执行入口、jailer、seccompiler、工具与 ACPI、VMM 核心与设备模型等分组；五篇注释对其中一部分文件做代表性节选。归档中 `src/vmm/src/rpc_interface.rs`（L332、L1031）、`src/vmm/src/vmm_config/machine_config.rs`（L130）、`src/vmm/src/mmds/token.rs`（L57）、`src/vmm/src/devices/virtio/device.rs`（L266）、`src/vmm/src/devices/virtio/queue.rs`（L1194）、`src/vmm/src/devices/virtio/block/virtio/device.rs`（L520）、`src/vmm/src/vstate/memory.rs`（L811）与`src/vmm/src/vstate/vm.rs`（L871）共 8 个文件 9 行含有上游自带的禁用标记词，五篇节选均已避开对应行，讲解也未引用原词。归档的 90 个文件全部有末尾换行，无 CR、无 BOM、合法 UTF-8。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、10,413 字节，自身 SHA-256 为 `4198207f1303f44f98c2870423c16c409c478bb68808d2f964f3de0ebdc59f5a`，首行为 `9aae1298f8b18b9e9afcfa2d79a1228bee9399620789490b5881ddcd29f8068e  firecracker-v1.19.0/CHANGELOG.md`，末行为 `2d559eb263c15752a16fe26d6d0d39d29559caf66340f8833e76c5af239e388a  firecracker-v1.19.0/src/vmm/src/vstate/vm.rs`；在 `上游原文/` 目录下用 `sha256sum -c` 或等价工具校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/firecracker-v1.19.0/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 LF 换行、无 CR，构建脚本只按同一行区间抽取。归档的 90 个文件全部有末尾换行，不存在无末尾换行文件。
3. 核对节选数量与索引：五篇导语分别声明 28、27、26、28、26 处，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 135 处、去重覆盖 72 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装或运行 Firecracker、jailer、seccompiler、Cargo、Rust 编译器或任何依赖，未执行任何 microVM、API 调用、快照恢复、模糊测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-构建入口配置与资源校验注释.md](01-构建入口配置与资源校验注释.md)
- [02-API解析控制面与隔离配置注释.md](02-API解析控制面与隔离配置注释.md)
- [03-VMM构建内存vCPU快照与信号注释.md](03-VMM构建内存vCPU快照与信号注释.md)
- [04-VirtIO设备队列块网VSOCK与MMDS注释.md](04-VirtIO设备队列块网VSOCK与MMDS注释.md)
- [05-文档信任边界主机加固与许可注释.md](05-文档信任边界主机加固与许可注释.md)

<!-- kb-navigation:end -->
