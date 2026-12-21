# Sparkle 应用更新与签名校验机制：来源说明

本说明登记“Sparkle 应用更新与签名校验”专题（库内位置：[桌面客户端/Sparkle应用更新与签名校验](../../../桌面客户端/Sparkle应用更新与签名校验/README.md)）的来源、取得方式、校验结果、未执行声明与已知缺口。专题全部内容为静态阅读、源码文本分析与 SHA-256 校验；未安装、编译、导入、签名、验签、启动或运行 Sparkle、任何宿主应用、XPC 服务、安装器、launchd job、进度代理或命令行工具，未生成或使用密钥、Appcast、更新包、增量包或测试样本，未运行任何检测查询或隔离验证。

## 一、已归档来源与选取原则

| 来源 | 固定版本 | 许可 | 库内位置 | 选取范围与原则 |
| --- | --- | --- | --- | --- |
| [sparkle-project/Sparkle](https://github.com/sparkle-project/Sparkle) | 标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`（提交信息 `Update Package management files for version 2.11.0`，提交日期 2026-12-13），取得日期 2026-12-21 | MIT（根目录 `LICENSE` 随附；另含第三方组件条款：bsdiff 4.3 的 `bspatch.c`/`bsdiff.c`（L31-55）、sais-lite 的 `sais.c`/`sais.h`（L59-84）、Ed25519 便携实现声明（L88-105）以及 `SUSignatureVerifier.m` 的版权与 BSD 风格条款（L109-134）） | [上游原文](../../../桌面客户端/Sparkle应用更新与签名校验/上游原文/README.md) | 围绕“更新检查 → Appcast 解析与过滤 → 版本/状态判定 → 签名与代码签名验证 → 下载与持久化缓存 → 解压与增量更新 → XPC/launchd 安装器 → 三阶段安装与原子替换 → 工具链与 CLI”主线选取 90 个文件：根目录 2 个（`LICENSE`、`README.markdown`）；`Sparkle/` 46 个（更新器、设置、计时器、标准控制器、Appcast 与条目/状态解析/版本比较/Appcast 驱动、签名模型/验证/安全编码、下载驱动、缓存目录、解压器接口、安装驱动、状态探测、四种更新驱动、UI 驱动基类、宿主/文件管理/错误/常量/用户代理/兼容 `SUUpdater` 与框架头文件）；`Autoupdate/` 20 个（`main.m`/`AgentConnection.m`/`AppInstaller.*`、`SUInstaller.*`/`SUPlainInstaller.m`/`SUGuidedPackageInstaller.m`、解压器、增量应用与增量归档、签名验证器、代码签名验证器）；`Downloader/` 3 个；`InstallerConnection/` 3 个；`InstallerLauncher/` 2 个；`InstallerStatus/` 1 个；`common_cli/` 2 个；`generate_appcast/` 4 个；`generate_keys/` 1 个；`sign_update/` 1 个；`sparkle-cli/` 2 个；`BinaryDelta/` 1 个；`Documentation/` 2 个（`Security.md`、`Installation.md`）。 |
| 本库补写的机制文、五篇逐段注释、注释索引、检测映射、上游原文说明与来源说明 | 本项目 | MIT | 专题目录各 Markdown 与本文件 | 共 11 个 Markdown：专题 `README.md`、`机制与源码拆解.md`（14 章）、`检测映射.md`（7 节、9 条行为链 C1～C9）、`拆解注释/README.md`、`拆解注释/01`～`05` 五篇注释（共 116 处原文节选：19 + 27 + 24 + 18 + 28）、`上游原文/README.md`、本来源说明。代码块为上游原文逐行节选（构建脚本从归档文件按行抽取并断言范围与禁用标记；仅去掉行尾回车符以保持 Markdown 为 LF，代码字符未改动）；正文中的行号与行为描述均来自固定提交原文件。 |

选取原则：

- 版本固定到标签 `2.11.0` 的提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`（轻量标签，取得日 2026-12-21 通过 GitHub 标签列表确认 2.x 系列最新稳定标签），不引用其它分支、预发布或未合并提交；`README.markdown`、`Documentation/Security.md`、`Documentation/Installation.md` 仅作为文档参照归档。
- 只保留用于机制说明与行号核对的源码/文档/许可；不保存测试目录与测试数据、界面资源与本地化字符串（`.strings`/`.nib`/`.xib`/`.storyboard`）、图像/图标、二进制与工具产物、Xcode 工程（`Sparkle.xcodeproj`）、Swift Package 清单/锁文件、CI 配置（`.github/`）、打包发布脚本、工程配置、第三方子模块或任何检测规则。
- 单文件均小于 5 MB；最大文件 `Sparkle-2.11.0/Sparkle/SPUUpdater.m`（65,106 字节）；归档共 90 个文件、1,103,181 字节、23,736 行（按 LF 分行统计）。
- 每个上游文件原始字节不改（复制自固定提交工作树，未编辑）；`SHA256SUMS.txt` 按归档原始字节逐项生成并复算。归档工作树文本为 CRLF 行尾（Git 检出环境所致），字节哈希与行数统计以原始字节为准（行数按 LF 分行，不把回车符计为分隔）。
- 主题边界为 Sparkle 更新框架自身；宿主应用的界面/业务配置、macOS 系统内部实现（XPC、launchd、授权、代码签名、Keychain、文件系统交换语义）只按源码调用点与随仓库文档描述，未进行系统级实现核对。

## 二、仅登记未复制来源

| 来源/材料 | 固定版本/位置 | 未归档原因 | 影响范围 |
| --- | --- | --- | --- |
| 测试目录与测试数据、界面资源（XIB/Storyboard/nib、本地化 `.strings`）、图像/图标、二进制与签名工具产物 | 标签 `2.11.0` 仓库中存在，未归档 | 非更新/验证/安装机制主线，且体积、二进制或资源属性不适合文本逐行分析 | 不核对界面文案、警告弹窗布局、本地化字符串与测试用例；主文只按源码调用的错误/提示文本与 `SPUStandardUpdaterController` 的警告行为描述，不验证界面表现 |
| Xcode 工程（`Sparkle.xcodeproj`）、`Package.swift`/Swift Package 清单与锁文件、`Config/`/`Sparkle.pch`、CI 配置（`.github/`）、打包/发布脚本 | 标签 `2.11.0` 仓库中存在，未归档 | 构建与发布配置不属于机制主线；本次只做静态源码阅读，未复现构建 | 不核对编译宏（如 `SPARKLE_BUNDLE_IDENTIFIER`、`SPARKLE_VERSION` 等具体取值）、条件编译全集、部署目标、链接的私有/系统框架、公证与打包流程；DEBUG 构建下的间隔缩短等行为只按源码分支说明，未实测构建产物 |
| 其它文档与发布说明（除 `Documentation/Security.md`、`Documentation/Installation.md` 之外的文档、CHANGELOG、GitHub Release 说明、Wiki/网站文档） | 标签 `2.11.0` 仓库或外部站点中可能存在，未归档 | 只保留两份与安全/安装角色直接相关的随仓库文档 | 不核对历史版本行为差异、迁移指南、API 弃用时间表与发行说明中的全部变更；版本兼容性描述只限源码注释与已归档文档明确处 |
| 未归档的被引用实现与旧版/辅助组件（如 `SUFlatPackageUnarchiver`、`SPUStandardUserDriver`、`SPUUserAgent+Private` 之外的界面与工具实现、其它 `SPU*` 界面/进度工具、部分 `Sparkle/` 头文件与 `.xib` 等） | 标签 `2.11.0` 仓库中存在，未归档或未在 90 个文件清单内 | 90 个文件聚焦核心链路；部分类仅在调用点被引用，未纳入即无法逐行核对 | 不描述其内部字段、分支、错误处理与行号；主文与注释中只按调用点、文件名与功能角色提及，并在第 14 章列为缺口 |
| 已归档但未逐段注释的文件（`Sparkle/SPUProbeInstallStatus.m`、`SPUUserAgent+Private.m`、`SPUUIBasedUpdateDriver.m`、`SUConstants.*`、`SUErrors.h`、`SUFileManager.*`、`SUHost.m`、`SUUpdater.*`、`Sparkle.h`、`SUAppcast.h`、`SUAppcastItem.h`、`SPUUpdater.h`/`SPUUpdaterDelegate.h`、`SPUUpdaterSettings.h`、`SPUUpdaterTimer.h`、`SPUStandardUpdaterController.h`、`SUAppcastDriver.m` 部分方法、`AppInstaller.h`、`SUInstaller.h`、`SUSignatureVerifier.h`、`SUCodeSigningVerifier.h`、`SUDiskImageUnarchiver.m` 部分分支、`SPUSparkleDeltaArchive.m` 链接项处理、`AgentConnection.m`、`main.m`、`sparkle-cli/SPUCommandLineDriver.m`、`generate_appcast/ArchiveItem.swift`/`FeedXML.swift`/`main.swift`、`common_cli/Secret.swift` 等） | 标签 `2.11.0` 仓库中存在，已归档 | 逐段注释聚焦主链路关键文件与安全相关段落；部分方法未逐行展开 | 不逐行核对未注释部分的行号与边界；主文或检测映射中仅按方法调用点/公开文档概述，涉及的具体内部算法（如分阶段推送随机分组、跳过版本存储格式、`SUFileManager` 的交换/权限实现、`AgentConnection`/`SPUCommandLineDriver` 完整流程、`generate_appcast` 增量生成/清理算法）列为未覆盖范围 |
| 任何检测规则（Sigma/YARA/Suricata）、检测查询、隔离验证脚本与测试样本、密钥/签名/更新包/Appcast 产物 | 无（未取得、未固定） | 检测规则与样本不属于本专题固定归档的源码仓库；任务约束下不部署、不执行、不生成签名或更新物料 | 仅在 [检测映射](../../../桌面客户端/Sparkle应用更新与签名校验/检测映射.md) 第 5 节以“方向草稿”列出查询方向与验证原则，未写成可部署规则，未执行；密钥、Appcast、归档与增量样本均未生成 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `sparkle-project/Sparkle` 标签 `2.11.0` 的提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`。取得方式为经本地代理浅克隆并稀疏检出（`--depth 1 --branch 2.11.0`，仅取固定提交工作树），取得日期 2026-12-21；未使用标签压缩包归档，因为需要按路径选取子集并逐文件校验；逐文件从固定提交工作树复制到 `上游原文/Sparkle-2.11.0/`。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `Sparkle-2.11.0/Autoupdate/AgentConnection.m`），两空格分隔、UTF-8 无 BOM、LF 换行，不含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 本身 9,919 字节、90 行，SHA-256 为 `6e8b2db4d44ab90fcac4d0107d465015f6f58c3b2ba1950e9f40a1d41fc73a80`；首行为 `dd03a1d80fa48877962695da0cad7117a48bf6c756674186f019338ca9f73f6f  Sparkle-2.11.0/Autoupdate/AgentConnection.m`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：共 90 个内容文件、23,736 行、1,103,181 字节；分组为根目录 2 个/11,067 字节（197 行）、`Sparkle/` 46 个/553,222 字节（12,537 行）、`Autoupdate/` 20 个/267,262 字节（5,749 行）、`generate_appcast/` 4 个/114,101 字节（2,205 行）、`InstallerLauncher/` 2 个/29,126 字节（564 行）、`Documentation/` 2 个/28,032 字节（173 行）、`sparkle-cli/` 2 个/24,858 字节（496 行）、`Downloader/` 3 个/16,287 字节（388 行）、`sign_update/` 1 个/15,202 字节（295 行）、`generate_keys/` 1 个/13,769 字节（284 行）、`common_cli/` 2 个/11,191 字节（296 行）、`BinaryDelta/` 1 个/9,639 字节（228 行）、`InstallerConnection/` 3 个/6,009 字节（198 行）、`InstallerStatus/` 1 个/3,416 字节（126 行）。逐文件明细见 [上游原文/README.md](../../../桌面客户端/Sparkle应用更新与签名校验/上游原文/README.md)。
- 归档说明：复制文件保留 Git 工作树原始字节；本机检出环境使文本文件行尾为 CRLF，`SHA256SUMS.txt` 按归档原始字节计算；专题 Markdown 中的代码块由构建脚本按行抽取时去掉行尾回车符以保持 LF，代码字符未改动。五篇注释的 116 处节选均避开上游含遗留标记或特殊签名块字面量的行（如 `SUSystemProfiler.m` L87、`Signing.swift` L88/L104、`sign_update/main.swift` L247/L249/L283、`SPUExtractSignedFeed.m` L13/L64）。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制主文、五篇逐段注释、注释索引、检测映射、上游原文 README、本来源说明）；发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记、机制主文汉字数与章节数、本地相对链接（含空格路径 URL 解码与真实存在性）、SHA-256 逐项复算与上游文件体量，结果记录在提交说明与 `work/` 下的 handoff（该路径被版本库忽略，不在知识库正文中建立链接）。
- 许可提示：根 `LICENSE` 除 Sparkle 主体 MIT 文本外，还包含 bsdiff 4.3、sais-lite、Ed25519 与 `SUSignatureVerifier.m` 的第三方条款；引用/再分发上游原文或基于其的派生内容（包括注释中展示的代码节选）前，应阅读 `LICENSE` 全文并评估合规义务；本专题不构成法律意见。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、随仓库文档核对与 SHA-256 校验。没有安装、编译、导入或启动 Sparkle、任何宿主应用、XPC 服务（Downloader、InstallerConnection、InstallerLauncher、InstallerStatus）、`Autoupdate`、进度代理或 `sparkle-cli`；没有运行 `generate_keys`、`sign_update`、`generate_appcast`、`BinaryDelta`；没有访问 Keychain、生成或读取私钥、签名或验签任何文件；没有请求任何 Appcast、发行说明或更新 URL，没有建立网络连接或 TLS 握手；没有解压、应用增量、启动安装器、提权、提交/移除 launchd job、请求管理员授权、替换应用、读取或修改真实偏好设置/缓存目录/状态服务；没有执行代码签名校验、文件系统交换、回滚或重启动；没有部署 Sigma/YARA/Suricata 规则，没有执行 [检测映射](../../../桌面客户端/Sparkle应用更新与签名校验/检测映射.md) 第 5 节的查询方向与隔离验证步骤。检测映射中的观测点、字段判据、C1～C9 行为链、查询方向与隔离验证步骤是依据固定源码推理的设计，不是实测结果。

## 五、已知缺口

- **未归档/未逐行核对代码造成的缺口**：`SUFlatPackageUnarchiver`、`SPUStandardUserDriver` 等未归档类的实现细节；已归档但未逐段注释的 `Sparkle/SPUProbeInstallStatus.m` 完整探测流程、`SPUUserAgent+Private.m`、`SPUUIBasedUpdateDriver.m`、`SUConstants.*`、`SUErrors.h`、`SUFileManager.*` 的底层交换/权限/隔离属性实现、`SUHost.m`、`SUUpdater.*` 兼容层、`Sparkle.h`/各类公开头文件、`SPUAppcastItemStateResolver.m` 中 ARM64 要求之外的分支、`SUAppcastDriver.m` 分阶段推送与跳过版本算法（`itemIsReadyForPhasedRollout:...`、`item:containsSkippedUpdate:...`）、`SPUUpdater.m` 未节选的委托调用点、`SPUUpdaterSettings.m` 的 `SUAllowsAutomaticUpdatesKey` 读取部分、`SPUDownloader.m` 的临时下载清理与 `NSURLSession` 委托回调完整实现、`SUPipedUnarchiver.m` 的流式 pipe 执行与错误处理、`SUDiskImageUnarchiver.m` 的命令调用与附加挂载/解密细节、`SPUSparkleDeltaArchive.m` 的链接项/扩展属性/文件命令完整实现、`SUBinaryDeltaApply.m` 的压缩/权限/时间/校验边界、`SUPlainInstaller.m` 的 `SUFileManager` 交换条件与 Gatekeeper 扫描条件（L345 起）、`SUGuidedPackageInstaller.m` 的更多失败分支、`AppInstaller.m` 的 `cleanupAndExitWithStatus:` 全部清理分支与 `performFinalInstallation` 细节、`SUInstallerConnection.m` 的协议方法列表、`SUInstallerLauncher.m` 的图标授权环境与条件编译分支、`AgentConnection.m`、`Autoupdate/main.m`、`sparkle-cli/SPUCommandLineDriver.m`、`generate_appcast/ArchiveItem.swift`/`FeedXML.swift`/`main.swift`、`common_cli/Secret.swift`。正文只按已节选调用点、文件结构与文档明确处描述，不推断其内部行号与边界。
- **源码观察与差异（专题保留差异并以源码为准）**：
  - `SUStandardVersionComparator` 的语义反直觉：连字符及其后内容被截断（`1.0-beta` 与 `1.0` 视为相等）；类型不同时非字符串片段胜过字符串片段（`1.0a` 小于 `1.0`）；补齐规则只统计开头的数字/句点片段。这些结论仅来自静态阅读，未以测试向量验证。
  - `SUSignatures` 的 `decodeStatus` 只检查枚举上界而不检查负值；`SUSignatures` 的归档编码/解码与 `SPUSecureCoding` 白名单相关细节只按节选描述，未构造恶意归档验证后续分支。
  - `SPUExtractAppcastContent` 从 Feed 末尾向前搜索签名块前缀；签名块的具体前缀/后缀/警告注释字面量位于未节选行，正文不以字面量复制。
  - Feed 验签失败时默认宽限期 20 天（1,728,000 秒）；`Failed` 状态仍解析 Feed 并按多项能力限制降级，但带有效 EdDSA 签名的普通应用更新仍可继续，不能把 Feed 失败等同于更新链完全阻断。
  - `SUUpdateValidator` 的“安全关键段”明确要求旧应用有公钥时必须用旧公钥验签；旧公钥失败时才用新公钥复验；接受条件是“旧公钥通过或代码签名匹配”任一成立；包更新强制 EdDSA 签名；代码签名预验回退仅在 `verifyBeforeExtraction && !mustValidateBeforeExtraction && 普通应用 && allowsKeyRotationBeforeExtraction` 窄条件下允许。
  - `AppInstaller` 对书签 stale 的判断条件与邻近注释文字相反（注释称 stale 只记录错误并继续，条件写法需按完整上下文核对），属静态观察，未实测。
  - `SPUInstallerDriver` 在 `launchAutoUpdateSilently:` 成功后立即完成回调（注释说明为避免安装器消息先到导致断言崩溃）；`SPUInstallerDriver` 首消息超时 7 秒、`SPUProbeInstallStatus` 探测超时 7 秒均来自常量定义，未测量实际超时行为。
  - `SPUDownloader` 删除目录时只取下载 token 最后路径分量并自行拼接缓存根路径，不信任绝对路径；`AppInstaller` 对下载 URL 的路径分量检查要求同时含 `SPARKLE_BUNDLE_IDENTIFIER` 与 `PersistentDownloads` 且无 `..`；下载归档移入缓存后要求是常规文件而非符号链接。
  - `SPULocalCacheDirectory` 的缓存命名对以 `.app`/`.service`/`.xpc`/`.appex`/`.bundle`/`.plugin`/`.saver`/`.kext` 结尾的 bundle identifier 追加 `.sparkle`；旧项清理窗口为 10 天（864,000 秒），清理在持久下载写盘前触发；`AppInstaller` 的安装缓存与解压目录使用随机命名。
  - `SUGuidedPackageInstaller` 直接调用 `/usr/sbin/installer -pkg <packagePath> -target /` 并需 root，设置 `HOME`/`USER`；`SUInstallerLauncher` 使用已弃用的 `SMJobSubmit` 提交非永久 launchd job，label 为 `<bundleId>-sparkle-updater`，安装器服务与进度代理服务由 `MachServices` 声明；授权权限名为 `<bundleId>.sparkle2-auth` 或 `<updaterId>.<bundleId>.sparkle2-auth`，权限名会缓存，改变提示文案需改变权限名（源码注释）。
  - `SPUUpdater` 在启动时校验 XPC 服务嵌入与公钥规则；无公钥/仅旧 DSA 公钥的拒绝或告警取决于 Feed scheme、代码签名、预验开关与是否更新主 bundle；`SUFeedURLKey` 的 UserDefaults 覆盖已弃用但仍被读取；`SPUAppcastItemStateResolver` 的 ARM64 要求仅在 `TARGET_CPU_X86_64` 构建下检查 `sysctl.proc_translated`；`Info.plist` 的 `SUSignedFeedFailureExpirationIntervalKey` 为 0 或无效视为不可恢复。
  - `sparkle-cli` 的 `--probe` 与 `--application`/`--defer-install`/`--check-immediately`/`--interactive` 互斥，`--interactive` 不允许以 root 运行；退出码 0/2/3/5/6/8 来自 `printUsage` 的行为约定说明，未运行验证；`generate_appcast` 仅在已注释的 `makeAppcasts` 入口处节选，增量/清理/签名细节未核对。
  - 已知含遗留标记或特殊字面量而未节选的上游行（`SUSystemProfiler.m` L87、`Signing.swift` L88/L104、`sign_update/main.swift` L247/L249/L283、`SPUExtractSignedFeed.m` L13/L64）未复制到专题正文；需要完整上下文时直接查阅归档原文。
- **运行时行为全部未实测**：启动与主线程约束、XPC 服务嵌入/缺失检测、非 HTTPS 警告与 ATS 判断、公钥 `Invalid`/缺失/旧 DSA 的拒绝分支、首次启动权限提示与 `SUHasLaunchedBeforeKey` 写入、检查间隔与续装 `MIN/MAX`、挂钟计时器在睡眠/唤醒/时钟回拨下的行为、委托回调顺序与重入、Appcast XML 外部实体禁用效果、节点本地化选择、失败 Feed 降级与 20 天宽限期、版本比较器的实际比较结果、分阶段推送与跳过版本、渠道过滤、增量可用性检查（权限/大小/本地化）、Appcast/发行说明/归档下载与 HTTP 状态码、书签与 token 传递、10 天清理、解压器分派与各外部命令（`/usr/bin/ditto`、`/usr/bin/tar`、`/usr/bin/aa` 等）的可用性、增量版本/树哈希/路径安全、`SUInstallerLauncher` 授权与 launchd job 提交、XPC 单连接与阶段前代码签名校验、安装输入路径检查、三阶段安装、原子交换/回滚、`/usr/sbin/installer` 引导包安装、`sparkle-cli` 退出码与重启动行为均未在运行环境验证。
- **检测映射未验证**：观测层次、字段判据、C1～C9 行为链、查询方向与隔离验证步骤均未执行；未部署任何 Sigma/YARA/Suricata 规则；日志文本、偏好键位置、缓存路径、进程/XPC/授权/launchd 事件、网络遥测与 Keychain 审计的可用性取决于 macOS 版本、应用沙盒/签名配置、MDM/EDR/日志采集能力与企业策略，本专题不作断言。误报/覆盖范围需在隔离环境用合法测试数据评估。
- **元数据与构建细节**：`SPARKLE_BUNDLE_IDENTIFIER`、`SPARKLE_VERSION` 等编译期宏的具体取值、DEBUG 构建开关（`_enableDebugUpdateCheckIntervals`）是否启用、部署目标与架构（x86_64/arm64/通用二进制）、XPC 服务是否嵌入以及系统版本差异均未核对；引用具体阈值（7 天系统档案节流、20 天 Feed 失败宽限、10 天旧项清理、7 秒超时、1 小时/1 天/1 周默认间隔、15 秒 leeway、Sparkle 可执行文件 0755 权限要求等）与错误码/日志文本时，以实际部署版本、构建配置与系统环境为准。
