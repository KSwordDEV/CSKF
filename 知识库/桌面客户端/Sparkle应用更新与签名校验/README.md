# Sparkle 2.11.0 应用更新与签名校验机制：调度、Appcast、签名、下载、增量、安装器与 XPC

本专题以开源 macOS 应用更新框架 Sparkle 的固定版本 **2.11.0** 为样本，拆解“更新检查 → Appcast 拉取与过滤 → 版本与状态判定 → 签名/代码签名验证 → 下载与持久化缓存 → 解压与增量更新 → XPC 安装器与 launchd 提交 → 三阶段安装与原子替换”的完整机制，并记录更新器在权限分离、密钥轮换、失败 Feed 降级、路径安全与令牌/书签传递上的设计取舍。全部内容固定到 `sparkle-project/Sparkle` 标签 `2.11.0`（提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`，许可 MIT，仓库根许可文件为 `LICENSE` 并附第三方许可条款），代码、随仓库文档与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装、编译、导入、签名、验签、启动或运行 Sparkle、任何 XPC 服务、安装器、launchd job、命令行工具、Appcast、密钥或更新包；未执行任何检测步骤。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档边界、整体架构与更新数据流、启动与调度周期、Appcast 拉取解析与选择、版本比较与状态判定、签名模型与 Feed 信任、更新包验证与代码签名轮换、下载与持久化缓存、解压与增量更新路径安全、安装器与 XPC 权限分离、安装流程与原子替换、更新驱动分层与状态机、工程接口与检测运营、证据边界与缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-更新周期调度与Appcast获取注释.md](拆解注释/01-更新周期调度与Appcast获取注释.md) | `SPUUpdater.m`、`SPUUpdaterSettings.m`、`SPUUpdaterTimer.m`、`SPUStandardUpdaterController.m`、`SUSystemProfiler.m`：启动与配置校验、权限提示、周期调度、驱动选择、Feed URL 与参数化、默认间隔、计时器与系统档案 |
| [拆解注释/02-Appcast解析版本比较与更新选择注释.md](拆解注释/02-Appcast解析版本比较与更新选择注释.md) | `SUAppcast.m`、`SUAppcastItem.m`、`SPUAppcastItemStateResolver.m`、`SUStandardVersionComparator.m`、`SUAppcastDriver.m`：XML 解析与本地化、字段与失败 Feed 降级、状态判定、版本比较算法、Feed 验签与候选过滤/增量选择 |
| [拆解注释/03-签名验证代码签名与密钥工具注释.md](拆解注释/03-签名验证代码签名与密钥工具注释.md) | `SUSignatures.*`、`SPUExtractSignedFeed.m`、`SUSignatureVerifier.m`、`SUUpdateValidator.m`、`SUCodeSigningVerifier.m`、`SPUSecureCoding.m`、`Signing.swift`、`sign_update/main.swift`、`generate_keys/main.swift`：签名/公钥三态、安全编码、Feed 签名块、EdDSA/DSA 状态机、预验与解压后验证、密钥轮换策略、Apple 代码签名、Keychain 与签名工具 |
| [拆解注释/04-下载缓存解压与增量更新注释.md](拆解注释/04-下载缓存解压与增量更新注释.md) | `SPUDownloadDriver.m`、`Downloader/SPUDownloader.m`、`SPULocalCacheDirectory.m`、`SUUnarchiver.m`、`SUPipedUnarchiver.m`、`SUDiskImageUnarchiver.m`、`SUBinaryDeltaUnarchiver.m`、`SUBinaryDeltaApply.m`、`SPUSparkleDeltaArchive.m`、`BinaryDelta/main.swift`、`generate_appcast/Appcast.swift`：XPC 下载、协议白名单、持久/临时下载、缓存目录与 10 天清理、解压分派、增量格式/树哈希/路径检查、增量生成约束 |
| [拆解注释/05-更新驱动安装XPC与CLI注释.md](拆解注释/05-更新驱动安装XPC与CLI注释.md) | `SPUBasicUpdateDriver.m`、`SPUCoreBasedUpdateDriver.m`、四种驱动、`SPUInstallerDriver.m`、`SUInstallerConnection.m`、`SUInstallerLauncher.m`、`AppInstaller.m`、`SUInstaller.m`、`SUPlainInstaller.m`、`sparkle-cli/main.m`：只读卷保护、发现/无更新通知、下载解压与回退、驱动包装、XPC 消息状态机、授权与 launchd job、连接校验、路径安全、三阶段安装、安装源定位、原子交换与防降级、CLI |
| [检测映射.md](检测映射.md) | Sparkle 更新运营观测面（文件、偏好键、Keychain、进程/服务、网络、日志）、字段判据、9 条行为链 C1～C9、查询方向与盲区（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../参考资料/来源说明/红队与对抗/Sparkle应用更新与签名校验.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、MIT 许可与第三方许可条款、90 个文件的归档边界（根目录 2、`Sparkle/` 46、`Autoupdate/` 20、`Downloader/` 3、`InstallerConnection/` 3、`InstallerLauncher/` 2、`InstallerStatus/` 1、`common_cli/` 2、`generate_appcast/` 4、`generate_keys/` 1、`sign_update/` 1、`sparkle-cli/` 2、`BinaryDelta/` 1、`Documentation/` 2）以及主线：`SPUUpdater → 更新驱动 → AppcastDriver → SUAppcast/SUAppcastItem → 过滤/选择 → 下载 → 预验/解压后验证 → 安装驱动 → XPC/launchd → AppInstaller → SUInstaller → 三阶段安装`。
2. 读第 3 章并对照 [拆解注释/01-更新周期调度与Appcast获取注释.md](拆解注释/01-更新周期调度与Appcast获取注释.md)，核对主线程启动、XPC 服务与公钥配置校验、权限提示、检查间隔计算（常规/最小/不耐烦、续装更新的 MIN/MAX）、计时器挂钟时间、Feed URL 优先级、每周系统档案节流与 `= & +` 转义、设置默认值与 KVO 监听、系统档案字段。
3. 读第 4、5 章并对照 [拆解注释/02-Appcast解析版本比较与更新选择注释.md](拆解注释/02-Appcast解析版本比较与更新选择注释.md)，核对 XML 外部实体禁用、命名空间 URI 与节点归一化、本地化选择、版本号提取来源、失败 Feed 的能力限制、安装类型与增量元数据、状态判定（最小更新版本/系统上下界/主要升级/关键更新/信息更新/ARM64）、版本比较的切分/补齐/比较规则、Feed 签名失败 20 天宽限、两轮过滤与增量可用性检查。
4. 读第 6、7 章并对照 [拆解注释/03-签名验证代码签名与密钥工具注释.md](拆解注释/03-签名验证代码签名与密钥工具注释.md)，核对签名/公钥三态、Base64 与 32/64 字节约束、Feed 签名块抽取、`SUSignatureVerifier` 的 EdDSA/DSA 分支与诊断、`SUUpdateValidator` 的预验/解压后验证、旧公钥优先、代码签名 designated requirement 匹配与 Developer ID team 回退、不得移除密钥/代码签名的策略、Keychain 条目与签名工具参数。
5. 读第 8、9 章并对照 [拆解注释/04-下载缓存解压与增量更新注释.md](拆解注释/04-下载缓存解压与增量更新注释.md)，核对下载服务的 XPC/进程内选择、URL 协议白名单、持久/临时下载路径、书签与下载 token、10 天旧项清理、解压器分派与 `mustValidateBeforeExtraction`、增量主/次版本与安全提取限制、树哈希、路径穿越与符号链接检查。
6. 读第 10、11、12 章并对照 [拆解注释/05-更新驱动安装XPC与CLI注释.md](拆解注释/05-更新驱动安装XPC与CLI注释.md)，核对只读卷/转移位置保护、驱动分层与续装恢复、XPC 消息状态机与 7 秒超时、`SUInstallerLauncher` 的自定义授权权限与 launchd job、`AppInstaller` 的单连接/代码签名校验/输入解析/路径检查/随机化文件名、三阶段安装、`SUPlainInstaller` 的跨卷搬运与交换/回滚、防降级以及 `sparkle-cli` 的退出码约定。
7. 读第 13、14 章与 [检测映射.md](检测映射.md)，把配置键、偏好键、缓存路径、Keychain、XPC/launchd 与网络特征对应到 9 条行为链 C1～C9；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、随仓库文档与许可文件按固定版本取得并保留原始字节，90 个文件、1,103,181 字节、23,736 行，SHA-256 清单已逐项复算（90/90 一致）。所有对象、分支、默认值、阈值与行号描述来自静态阅读；五篇注释的代码块由构建脚本从归档原文按行抽取（共 116 处节选），未改动代码字符（仅去掉行尾回车符以保持 Markdown 为 LF；归档原文为 CRLF）。`上游原文/SHA256SUMS.txt` 共 9,919 字节、90 行，SHA-256 为 `6e8b2db4d44ab90fcac4d0107d465015f6f58c3b2ba1950e9f40a1d41fc73a80`。
- **未执行**：未安装、编译、导入或启动 Sparkle、任何 XPC 服务（Downloader、InstallerConnection、InstallerLauncher、InstallerStatus）、`Autoupdate`、进度代理或 `sparkle-cli`；未运行 `generate_keys`、`sign_update`、`generate_appcast`、`BinaryDelta`；未访问 Keychain、生成密钥、签名或验签任何文件；未请求任何 Appcast 或更新 URL；未解压、增量应用、安装、提权、提交 launchd job、替换应用或读取真实偏好设置/缓存目录；未部署或执行检测映射中的任何 Sigma/YARA/Suricata 规则、查询或隔离验证步骤。
- **未实测**：调度周期在真实睡眠/唤醒/时钟回拨下的触发时间、续装更新的 `MIN/MAX` 交互、XPC 连接在沙盒与非沙盒应用中的实际行为、`SMJobSubmit` 提交与授权提示文案、Apple 代码签名校验对各类证书/架构/公证应用的结果、Keychain 在新旧系统上的读写与交互限制、增量补丁在不同文件系统（如 exFAT/fat32）与权限变化下的表现、路径安全检查对真实符号链接/别名/大小写不敏感卷的效果、`AppInstaller` 在特权/非特权域下的文件权限与退出行为、`sparkle-cli` 的退出码与重启动行为均未在运行环境验证。文中标注“方向”“草稿”“示意”的查询与验证设计不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [sparkle-project/Sparkle](https://github.com/sparkle-project/Sparkle) | 标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f` | MIT（根目录 `LICENSE` 随附；另含 bsdiff 4.3、sais-lite、Ed25519 与 `SUSignatureVerifier.m` 第三方许可条款） | [上游原文（90 个文件）](上游原文/Sparkle-2.11.0/LICENSE) |
| 本库补写的机制文、五篇注释、索引、检测映射与说明 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头与 `LICENSE` 保留原样。取得日期为 2026-12-21。引用或再分发本专题原文/派生内容前请阅读 `LICENSE` 全文与第三方许可条款；本专题不构成法律意见。

## 相邻目录

- 上级：[知识库](../../README.md)、[桌面客户端](../README.md)
- 来源登记：[Sparkle 应用更新与签名校验](../../参考资料/来源说明/红队与对抗/Sparkle应用更新与签名校验.md)

## 出处

- 上游仓库：<https://github.com/sparkle-project/Sparkle>，标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`，取得日期 2026-12-21，许可 MIT（附第三方许可条款）。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
