# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、编译、导入、签名、验签、启动或运行 Sparkle、任何 XPC 服务、安装器、launchd job、命令行工具、Appcast、密钥或更新包，未执行任何检测步骤。代码块为上游原文行节选（构建脚本从归档原文按行抽取，仅去掉行尾回车符以保持 Markdown 为 LF），未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `sparkle-project/Sparkle`，标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`，许可 MIT（根目录 `LICENSE` 附第三方组件条款），取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-更新周期调度与Appcast获取注释.md](01-更新周期调度与Appcast获取注释.md) | `Sparkle/SPUUpdater.m`；`Sparkle/SPUUpdaterSettings.m`；`Sparkle/SPUUpdaterTimer.m`；`Sparkle/SPUStandardUpdaterController.m`；`Sparkle/SUSystemProfiler.m` | `SPUUpdater.m` L148-193、L234-267、L334-361、L426-494、L531-620、L631-671、L712-767、L808-893、L895-952、L1170-1219、L1261-1344；`SPUUpdaterSettings.m` L65-80、L220-227、L325-352、L377-429；`SPUUpdaterTimer.m` L31-49；`SPUStandardUpdaterController.m` L36-102；`SUSystemProfiler.m` L34-86、L88-130 | 启动入口与主线程约束、XPC 服务嵌入与公钥配置校验、权限提示与首次启动标记、下一次检查间隔（续装 MIN/MAX）、后台/用户主动检查与驱动选择、驱动生命周期与完成回调、Feed URL 来源优先级、参数化 URL 转义、每周系统档案节流、设置默认值与 UserDefaults 监听、计时器挂钟时间、标准控制器启动失败提示、系统档案采集字段 |
| 02 | [02-Appcast解析版本比较与更新选择注释.md](02-Appcast解析版本比较与更新选择注释.md) | `Sparkle/SUAppcast.m`；`Sparkle/SUAppcastItem.m`；`Sparkle/SPUAppcastItemStateResolver.m`；`Sparkle/SUStandardVersionComparator.m`；`Sparkle/SUAppcastDriver.m` | `SUAppcast.m` L36-47、L67-78、L80-140、L144-258、L260-316；`SUAppcastItem.m` L302-388、L455-505、L597-641、L691-750、L752-815、L816-890；`SPUAppcastItemStateResolver.m` L42-125、L127-180；`SUStandardVersionComparator.m` L32-95、L97-131、L134-181、L183-273；`SUAppcastDriver.m` L36-44、L71-84、L86-187、L190-266、L204-266、L246-266、L268-316、L331-447、L449-530、L533-584 | XML 外部实体禁用与命名空间 URI 归一化、节点归类与本地化选择、条目字段与失败 Feed 能力限制、安装类型与增量元数据、状态判定（最小更新版本/系统上下界/主要升级/关键更新/信息更新/ARM64）、版本比较的切分/补齐/逐段规则、Feed 验签与 20 天宽限、渠道/系统/增量/分阶段/跳过过滤、委托选择、主备项与增量可用性检查 |
| 03 | [03-签名验证代码签名与密钥工具注释.md](03-签名验证代码签名与密钥工具注释.md) | `Sparkle/SUSignatures.h`；`Sparkle/SUSignatures.m`；`Sparkle/SPUSecureCoding.m`；`Sparkle/SPUExtractSignedFeed.m`；`Autoupdate/SUSignatureVerifier.m`；`Sparkle/SUUpdateValidator.m`；`Autoupdate/SUCodeSigningVerifier.m`；`common_cli/Signing.swift`；`sign_update/main.swift`；`generate_keys/main.swift` | `SUSignatures.h` L13-23；`SUSignatures.m` L34-94、L96-139、L147-198；`SPUSecureCoding.m` L15-35；`SPUExtractSignedFeed.m` L15-60；`SUSignatureVerifier.m` L123-211、L233-300；`SUUpdateValidator.m` L45-113、L116-169、L170-236、L238-294、L304-375、L377-417；`SUCodeSigningVerifier.m` L26-137、L352-411、L412-472；`Signing.swift` L37-87、L203-217；`sign_update/main.swift` L13-86、L88-168；`generate_keys/main.swift` L15-30、L43-90、L92-157 | 签名/公钥三态（Absent/Invalid/Present）、Base64 与 32/64 字节约束、安全编码、Feed 签名块抽取、EdDSA/DSA 验证分支与长度/版本差异诊断、预验与代码签名回退、解压后定位安装源与策略检查、旧公钥优先与密钥轮换、Apple 代码签名 designated requirement 与 Developer ID team 校验、Keychain 条目与密钥生成/签名工具 |
| 04 | [04-下载缓存解压与增量更新注释.md](04-下载缓存解压与增量更新注释.md) | `Sparkle/SPUDownloadDriver.m`；`Downloader/SPUDownloader.m`；`Sparkle/SPULocalCacheDirectory.m`；`Autoupdate/SUUnarchiver.m`；`Autoupdate/SUPipedUnarchiver.m`；`Autoupdate/SUDiskImageUnarchiver.m`；`Autoupdate/SUBinaryDeltaUnarchiver.m`；`Autoupdate/SUBinaryDeltaApply.m`；`Autoupdate/SPUSparkleDeltaArchive.m`；`BinaryDelta/main.swift`；`generate_appcast/Appcast.swift` | `SPUDownloadDriver.m` L52-113、L120-190、L221-292；`SPUDownloader.m` L65-121、L145-205、L207-242、L253-300；`SPULocalCacheDirectory.m` L15-105；`SUUnarchiver.m` L21-43；`SUPipedUnarchiver.m` L24-92；`SUDiskImageUnarchiver.m` L31-57；`SUBinaryDeltaUnarchiver.m` L24-79；`SUBinaryDeltaApply.m` L33-130；`SPUSparkleDeltaArchive.m` L55-60、L366-425、L562-627；`BinaryDelta/main.swift` L12-128；`Appcast.swift` L26-70 | XPC 下载服务与进程内下载器选择、请求头与完成/失败/书签回调、URL 协议白名单、持久/临时下载路径、书签与随机 token、缓存目录命名与 10 天清理、解压器分派与 `mustValidateBeforeExtraction`/`needsVerifyBeforeExtractionKey`、增量版本/树哈希/路径穿越/符号链接检查、BinaryDelta 参数与压缩校验、Appcast 生成工具入口 |
| 05 | [05-更新驱动安装XPC与CLI注释.md](05-更新驱动安装XPC与CLI注释.md) | `Sparkle/SPUBasicUpdateDriver.m`；`Sparkle/SPUCoreBasedUpdateDriver.m`；`Sparkle/SPUAutomaticUpdateDriver.m`；`Sparkle/SPUScheduledUpdateDriver.m`；`Sparkle/SPUUserInitiatedUpdateDriver.m`；`Sparkle/SPUInstallerDriver.m`；`InstallerConnection/SUInstallerConnection.m`；`InstallerLauncher/SUInstallerLauncher.m`；`Autoupdate/AppInstaller.m`；`Autoupdate/SUInstaller.m`；`Autoupdate/SUPlainInstaller.m`；`sparkle-cli/main.m` | `SPUBasicUpdateDriver.m` L69-114、L143-175、L177-278；`SPUCoreBasedUpdateDriver.m` L82-140、L166-262、L302-320、L362-400；`SPUAutomaticUpdateDriver.m` L82-153；`SPUScheduledUpdateDriver.m` L31-58、L100-109；`SPUUserInitiatedUpdateDriver.m` L60-76、L134-147；`SPUInstallerDriver.m` L151-225、L240-320、L320-376、L464-557；`SUInstallerConnection.m` L74-153；`SUInstallerLauncher.m` L117-180、L236-307；`AppInstaller.m` L131-229、L247-335、L430-510、L511-620、L717-789、L792-858；`SUInstaller.m` L35-166；`SUPlainInstaller.m` L128-321；`sparkle-cli/main.m` L14-178 | 只读卷/转移位置保护、发现与无更新通知、核心驱动下载/解压/回退/收尾、自动/调度/用户主动驱动的策略包装、安装驱动 XPC 连接与消息状态机、7 秒首消息超时、连接封装与进程内回退、自定义授权权限与 launchd job 提交、安装器单连接代码签名校验、输入数据解析与路径安全检查、三阶段安装、安装源定位与链接/别名过滤、跨卷搬运/原子交换/回滚、防降级、`sparkle-cli` 参数与退出码约定 |

说明：

- 五篇注释共 116 处代码块节选：19 + 27 + 24 + 18 + 28。每处代码块前的“原文件 `路径` L起-止”标注与节选范围一一对应；“覆盖行范围”列按原文件出现顺序汇总同一篇内的全部范围，个别范围在原文中因讲解顺序或避开遗留标记行而分段或有重叠。
- 部分原文件未纳入代码块但以文字说明引用（例如 `SPUProbingUpdateDriver.m`、`SPUProbeInstallStatus.m`、`SPUUserAgent+Private.m`、`SUConstants.*`、`SUHost.m`、`SUFileManager.m`、`SPUStandardUpdaterController.h`、`SPUUpdater.h`、`SUAppcast.h`、`SUAppcastItem.h`、`SUInstaller.h`、`SUSignatureVerifier.h`、`SUCodeSigningVerifier.h`、`SPUSparkleDeltaArchive.m` 链接项其它区域、`SPUSecureCoding.m` 之外的安装器/状态服务实现、`generate_appcast` 其余 Swift 文件等）；它们已归档但未逐段注释，主文与来源说明“已知缺口”列明范围。
- 为使代码块由归档原文逐行抽取且不含上游遗留标记注释，少量节选范围避开或分段：`SUSystemProfiler.m` 避开 L87 而取 L34-86 与 L88-130；`common_cli/Signing.swift` 避开 L88 与 L104 的签名块字面量行；`sign_update/main.swift` 避开 L247/L249/L283；`SPUExtractSignedFeed.m` 避开 L13/L64 的前缀/警告注释字面量行。代码字符未改动，需要完整上下文时请直接查阅原文对应文件。
- 注释 01～05 中标注的“未覆盖范围”与静态观察（例如 `SUAppcastItem` 状态为空时的回退值、版本比较器对连字符与字符串片段的处理、`SPUSecureCoding` 的白名单、`AppInstaller` 书签 stale 条件与注释文字相反、`SPUInstallerDriver` 立即回调的时序说明、`generate_appcast` 增量算法未逐段阅读等）均来自静态源码阅读，未运行验证。

## 与 `机制与源码拆解.md` 的对应

- 第 1、2 章（研究对象、版本固定、归档边界、整体架构与数据流）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 3 章（更新器配置、启动与调度周期）：对应注释 01 第 1～8 节（启动校验、权限提示、间隔计算、驱动选择、Feed URL 与参数化、设置与计时器）。
- 第 4 章（Appcast 拉取、解析与更新选择）：对应注释 02 第 1～3、5 节与注释 01 第 7 节（系统档案参数化）。
- 第 5 章（版本比较与状态判定）：对应注释 02 第 4 节。
- 第 6 章（签名模型、Feed 签名与信任状态）：对应注释 02 第 5 节（Feed 验签与 20 天宽限）与注释 03 第 1、2、6 节。
- 第 7 章（更新包验证、代码签名与密钥轮换）：对应注释 03 第 3～5 节。
- 第 8 章（下载与持久化缓存）：对应注释 04 第 1～3 节。
- 第 9 章（解压、增量更新与路径安全）：对应注释 04 第 4、5 节与注释 03 第 6 节（签名工具）。
- 第 10 章（安装器、XPC 与权限分离）：对应注释 05 第 4～6 节。
- 第 11 章（安装流程、原子替换与失败回退）：对应注释 05 第 7 节与注释 03 第 4 节（防降级比较与策略检查）。
- 第 12 章（更新驱动分层与状态机）：对应注释 05 第 1～3 节与注释 01 第 4、5 节。
- 第 13 章（工程接口、CLI 与检测运营）：对应注释 01 第 8 节、注释 02 第 2 节、注释 03 第 6 节、注释 04 第 5 节、注释 05 第 8 节与 [`../检测映射.md`](../检测映射.md)。
- 第 14 章（证据边界、未验证与归档缺口）：对应各篇末尾“未覆盖范围”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `Sparkle-2.11.0/Sparkle/SPUUpdater.m`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身；其自身 9,919 字节、90 行，SHA-256 为 `6e8b2db4d44ab90fcac4d0107d465015f6f58c3b2ba1950e9f40a1d41fc73a80`。
2. 需要与上游仓库比对时，使用固定提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`（标签 `2.11.0`）核对 `sparkle-project/Sparkle`，按文中相对路径与行号定位；`上游原文/Sparkle-2.11.0/<路径>` 应与该提交同路径文件逐字节一致（本专题归档文件为 Git 工作树原始字节，实际为 CRLF 行尾；代码块展示时由构建脚本去掉行尾回车符，代码字符未变）。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、XPC 通信、授权对话框、launchd 提交、代码签名校验、解压/增量应用、安装替换、缓存清理与检测查询均未在运行环境验证；各篇末尾的“未覆盖范围与静态观察”、主文第 13、14 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-更新周期调度与Appcast获取注释.md](01-更新周期调度与Appcast获取注释.md)
- [02-Appcast解析版本比较与更新选择注释.md](02-Appcast解析版本比较与更新选择注释.md)
- [03-签名验证代码签名与密钥工具注释.md](03-签名验证代码签名与密钥工具注释.md)
- [04-下载缓存解压与增量更新注释.md](04-下载缓存解压与增量更新注释.md)
- [05-更新驱动安装XPC与CLI注释.md](05-更新驱动安装XPC与CLI注释.md)

<!-- kb-navigation:end -->
