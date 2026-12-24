# 上游原文：sparkle-project/Sparkle 2.11.0

本目录保存本专题引用的 Sparkle 上游原文、文档与许可文件，供静态复核使用。所有文件取自 `sparkle-project/Sparkle` 标签 `2.11.0`（提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`），许可为 MIT 并附第三方组件条款（根目录 `LICENSE`，详见下文），取得日期 2026-12-21。未安装、编译、导入、签名、验签、启动或运行 Sparkle、任何 XPC 服务、安装器、launchd job、命令行工具、Appcast、密钥或更新包；本目录仅作原文归档与校验。

## 固定版本与取得方式

- 仓库：<https://github.com/sparkle-project/Sparkle>，标签 `2.11.0`，提交 `bef2743ccad93e1c04e70c44cd80252d90d2637f`（提交信息 `Update Package management files for version 2.11.0`，提交日期 2026-12-13），取得日期 2026-12-21。该标签是直接指向提交的轻量标签。
- 取得方式：经本地代理稀疏/浅克隆（`--depth 1 --branch 2.11.0`，仅检出固定提交工作树并设置稀疏检出路径），从工作树逐文件原样复制，未修改原始字节，未使用标签压缩包；未检出历史与其它分支。
- 行尾说明：归档文件保留 Git 工作树原始字节；本机检出环境使文本文件行尾为 CRLF。本专题 Markdown 中展示的代码块在抽取时去掉行尾回车符以保持 LF，代码字符未改动。`SHA256SUMS.txt` 按归档文件原始字节计算。

## 许可提示

- 根目录 `LICENSE` 为 Sparkle 主体与第三方组件的许可集合：Sparkle 自身为 MIT 文本（L1-25）；其后依次为 bsdiff 4.3 的 `bspatch.c`/`bsdiff.c` 再分发条款（L31-55）、sais-lite 的 `sais.c`/`sais.h` MIT 文本（L59-84）、Ed25519 便携实现的 zlib 风格声明（L88-105）以及 `SUSignatureVerifier.m` 的版权与 BSD 风格条款（L109-134）。
- 引用或再分发本目录文件或注释中的派生内容前，应先阅读 `LICENSE` 全文并履行相应条款；本专题不提供法律意见。

## 选取与排除范围

- 选取（共 90 个文件）：根目录 `LICENSE`、`README.markdown`；`Sparkle/` 46 个（更新器与设置/计时器/标准控制器、Appcast 与条目/状态解析/版本比较/Appcast 驱动、签名模型与验证器/代码签名验证/安全编码、下载驱动与缓存目录、解压器接口、安装驱动、探测安装状态、四种更新驱动、UI 驱动基类、宿主/文件管理/错误/常量/用户代理/兼容 `SUUpdater` 与框架头文件）；`Autoupdate/` 20 个（安装器主程序与 `AppInstaller`、`SUInstaller`/`SUPlainInstaller`/`SUGuidedPackageInstaller`、解压器与增量应用、增量归档实现与协议头、签名验证器与代码签名验证器、安装器入口 `main.m`、XPC 监听代理连接 `AgentConnection.m`）；`Downloader/` 3 个；`InstallerConnection/` 3 个；`InstallerLauncher/` 2 个；`InstallerStatus/` 1 个；`common_cli/` 2 个；`generate_appcast/` 4 个；`generate_keys/` 1 个；`sign_update/` 1 个；`sparkle-cli/` 2 个；`BinaryDelta/` 1 个；`Documentation/` 2 个（`Security.md`、`Installation.md`）。
- 排除（未归档）：测试目录与测试资源、界面资源与本地化字符串（`.strings`/`.nib`/`.xib`/`.storyboard`）、图像与图标、二进制与签名工具产物、`Sparkle.xcodeproj`、`Package.swift`/Swift Package 清单与锁文件、CI 配置（`.github/`）、打包与发布脚本、`Config`/`Sparkle.pch` 等工程配置、外部依赖子模块与工作区说明文件。
- 归档存在少量“被引用但未纳入”的类与文件（例如 `SUFlatPackageUnarchiver` 的实现、`SPUStandardUserDriver`、`SPUUserAgent+Private` 之外的界面/工具实现，以及 `Sparkle/SPUUserAgent+Private.m` 已归档但未逐段注释）；它们不在 90 个文件清单内或未逐段阅读，主文第 14 章与来源说明统一列为缺口。
- 单个文件均小于 5 MB；最大文件为 `Sparkle-2.11.0/Sparkle/SPUUpdater.m`（65,106 字节）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `根目录` | 2 | 11,067 | 197 |
| `Sparkle/` | 46 | 553,222 | 12,537 |
| `Autoupdate/` | 20 | 267,262 | 5,749 |
| `generate_appcast/` | 4 | 114,101 | 2,205 |
| `Documentation/` | 2 | 28,032 | 173 |
| `InstallerLauncher/` | 2 | 29,126 | 564 |
| `sparkle-cli/` | 2 | 24,858 | 496 |
| `Downloader/` | 3 | 16,287 | 388 |
| `InstallerConnection/` | 3 | 6,009 | 198 |
| `common_cli/` | 2 | 11,191 | 296 |
| `InstallerStatus/` | 1 | 3,416 | 126 |
| `BinaryDelta/` | 1 | 9,639 | 228 |
| `generate_keys/` | 1 | 13,769 | 284 |
| `sign_update/` | 1 | 15,202 | 295 |
| 合计 | 90 | 1,103,181 | 23,736 |

## 校验文件

- [SHA256SUMS.txt](SHA256SUMS.txt)：90 行，9,919 字节，SHA-256 为 `6e8b2db4d44ab90fcac4d0107d465015f6f58c3b2ba1950e9f40a1d41fc73a80`。路径相对本目录（形如 `Sparkle-2.11.0/Autoupdate/AgentConnection.m`），两空格分隔，UTF-8 无 BOM、LF，不含 `README.md` 与自身。
- 首行示例：`dd03a1d80fa48877962695da0cad7117a48bf6c756674186f019338ca9f73f6f  Sparkle-2.11.0/Autoupdate/AgentConnection.m`。
- 复验：在本目录（`上游原文/`）执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。生成后已逐项复算，90/90 一致，0 个不匹配。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `Sparkle-2.11.0/Autoupdate/AgentConnection.m` | 4,535 | 141 | `dd03a1d80fa48877` |
| 2 | `Sparkle-2.11.0/Autoupdate/AppInstaller.h` | 698 | 24 | `491952e36ffe85f4` |
| 3 | `Sparkle-2.11.0/Autoupdate/AppInstaller.m` | 47,358 | 893 | `e3fa210d51df9a72` |
| 4 | `Sparkle-2.11.0/Autoupdate/SPUDeltaArchiveProtocol.h` | 5,018 | 113 | `8605ade8c81647bb` |
| 5 | `Sparkle-2.11.0/Autoupdate/SPUSparkleDeltaArchive.m` | 60,661 | 1,292 | `50c3577cb9d69705` |
| 6 | `Sparkle-2.11.0/Autoupdate/SUBinaryDeltaApply.h` | 441 | 17 | `4726836b2bacccc6` |
| 7 | `Sparkle-2.11.0/Autoupdate/SUBinaryDeltaApply.m` | 27,473 | 562 | `ba1c381e4eaba0b3` |
| 8 | `Sparkle-2.11.0/Autoupdate/SUBinaryDeltaUnarchiver.m` | 2,375 | 81 | `4a4ce336af218e77` |
| 9 | `Sparkle-2.11.0/Autoupdate/SUCodeSigningVerifier.h` | 1,938 | 54 | `a8d1c5f7f81186d9` |
| 10 | `Sparkle-2.11.0/Autoupdate/SUCodeSigningVerifier.m` | 25,548 | 558 | `ecb7735e17d90364` |
| 11 | `Sparkle-2.11.0/Autoupdate/SUDiskImageUnarchiver.m` | 12,229 | 313 | `f4d99e236e04bb2f` |
| 12 | `Sparkle-2.11.0/Autoupdate/SUGuidedPackageInstaller.m` | 2,625 | 87 | `6b84a9399f8e9dc6` |
| 13 | `Sparkle-2.11.0/Autoupdate/SUInstaller.h` | 978 | 28 | `6b60e255382a36b5` |
| 14 | `Sparkle-2.11.0/Autoupdate/SUInstaller.m` | 16,302 | 312 | `5b444654630c30d8` |
| 15 | `Sparkle-2.11.0/Autoupdate/SUPipedUnarchiver.m` | 13,047 | 302 | `ff0c9fbff3bd27c0` |
| 16 | `Sparkle-2.11.0/Autoupdate/SUPlainInstaller.m` | 19,391 | 409 | `8fc0e067bfe239d0` |
| 17 | `Sparkle-2.11.0/Autoupdate/SUSignatureVerifier.h` | 1,823 | 50 | `4bd64fde7d05d5c9` |
| 18 | `Sparkle-2.11.0/Autoupdate/SUSignatureVerifier.m` | 21,089 | 426 | `890d9e9434504b4d` |
| 19 | `Sparkle-2.11.0/Autoupdate/SUUnarchiver.m` | 1,791 | 43 | `532136a1277cfd9d` |
| 20 | `Sparkle-2.11.0/Autoupdate/main.m` | 1,942 | 44 | `3a02587f0c3653a5` |
| 21 | `Sparkle-2.11.0/BinaryDelta/main.swift` | 9,639 | 228 | `fce28f3ecfcfd9d1` |
| 22 | `Sparkle-2.11.0/Documentation/Installation.md` | 22,667 | 135 | `715e7d054e8337e6` |
| 23 | `Sparkle-2.11.0/Documentation/Security.md` | 5,365 | 38 | `f291cfaa37979315` |
| 24 | `Sparkle-2.11.0/Downloader/SPUDownloader.h` | 776 | 21 | `490955ee3984d769` |
| 25 | `Sparkle-2.11.0/Downloader/SPUDownloader.m` | 14,386 | 333 | `7de9badeb7be0a33` |
| 26 | `Sparkle-2.11.0/Downloader/SPUDownloaderDelegate.h` | 1,125 | 34 | `dc90f3f325b310a6` |
| 27 | `Sparkle-2.11.0/InstallerConnection/SUInstallerCommunicationProtocol.h` | 390 | 19 | `ffa65494288f517d` |
| 28 | `Sparkle-2.11.0/InstallerConnection/SUInstallerConnection.h` | 865 | 24 | `b26efb439990599a` |
| 29 | `Sparkle-2.11.0/InstallerConnection/SUInstallerConnection.m` | 4,754 | 155 | `8fc3ea2186d3d9a0` |
| 30 | `Sparkle-2.11.0/InstallerLauncher/SUInstallerLauncher.h` | 548 | 18 | `17f913e3280f8b1c` |
| 31 | `Sparkle-2.11.0/InstallerLauncher/SUInstallerLauncher.m` | 28,578 | 546 | `ab90a376354c00e3` |
| 32 | `Sparkle-2.11.0/InstallerStatus/SUInstallerStatus.m` | 3,416 | 126 | `5cca31bd616a5efa` |
| 33 | `Sparkle-2.11.0/LICENSE` | 6,288 | 134 | `8bf42cb4f442e1fa` |
| 34 | `Sparkle-2.11.0/README.markdown` | 4,779 | 63 | `5c8afd35e23e24e6` |
| 35 | `Sparkle-2.11.0/Sparkle/SPUAppcastItemState.m` | 4,479 | 79 | `b666099f8f8f8aa6` |
| 36 | `Sparkle-2.11.0/Sparkle/SPUAppcastItemStateResolver.m` | 8,361 | 182 | `3ca65cc8d86f338d` |
| 37 | `Sparkle-2.11.0/Sparkle/SPUAutomaticUpdateDriver.m` | 5,718 | 155 | `1ebba39b65b09384` |
| 38 | `Sparkle-2.11.0/Sparkle/SPUBasicUpdateDriver.m` | 14,995 | 292 | `2d0e7ca952766143` |
| 39 | `Sparkle-2.11.0/Sparkle/SPUCoreBasedUpdateDriver.m` | 15,625 | 402 | `6908b9c53f707b95` |
| 40 | `Sparkle-2.11.0/Sparkle/SPUDownloadDriver.m` | 12,892 | 304 | `47496d38f63d6ead` |
| 41 | `Sparkle-2.11.0/Sparkle/SPUExtractSignedFeed.m` | 4,247 | 95 | `4f13af609f5d3ed1` |
| 42 | `Sparkle-2.11.0/Sparkle/SPUInstallerDriver.m` | 29,026 | 584 | `db14d1a4974ccef7` |
| 43 | `Sparkle-2.11.0/Sparkle/SPULocalCacheDirectory.m` | 4,864 | 107 | `a7e9a959ff317603` |
| 44 | `Sparkle-2.11.0/Sparkle/SPUProbeInstallStatus.m` | 5,614 | 156 | `2b0ad0e1349e43fc` |
| 45 | `Sparkle-2.11.0/Sparkle/SPUProbingUpdateDriver.m` | 2,409 | 90 | `5e56fcff1174f1ab` |
| 46 | `Sparkle-2.11.0/Sparkle/SPUScheduledUpdateDriver.m` | 2,777 | 109 | `d1be2d6ec544471d` |
| 47 | `Sparkle-2.11.0/Sparkle/SPUSecureCoding.m` | 1,058 | 35 | `ca57526a8434852a` |
| 48 | `Sparkle-2.11.0/Sparkle/SPUStandardUpdaterController.h` | 5,731 | 127 | `41c1e3f089455bff` |
| 49 | `Sparkle-2.11.0/Sparkle/SPUStandardUpdaterController.m` | 4,419 | 119 | `109869a95637a9ed` |
| 50 | `Sparkle-2.11.0/Sparkle/SPUUIBasedUpdateDriver.m` | 21,936 | 507 | `57a40442b92cffa3` |
| 51 | `Sparkle-2.11.0/Sparkle/SPUUpdater.h` | 20,665 | 403 | `a9fabf6a5f67f2fd` |
| 52 | `Sparkle-2.11.0/Sparkle/SPUUpdater.m` | 65,106 | 1,396 | `be3bdf07e00ca2ce` |
| 53 | `Sparkle-2.11.0/Sparkle/SPUUpdaterDelegate.h` | 24,022 | 485 | `1bf8d085fd1ba859` |
| 54 | `Sparkle-2.11.0/Sparkle/SPUUpdaterSettings.h` | 3,526 | 98 | `a3575cf6c677a639` |
| 55 | `Sparkle-2.11.0/Sparkle/SPUUpdaterSettings.m` | 14,852 | 444 | `c2eefd14fc546ccd` |
| 56 | `Sparkle-2.11.0/Sparkle/SPUUpdaterTimer.h` | 772 | 31 | `8917a5655f671074` |
| 57 | `Sparkle-2.11.0/Sparkle/SPUUpdaterTimer.m` | 1,592 | 59 | `b601d788600501e6` |
| 58 | `Sparkle-2.11.0/Sparkle/SPUUserAgent+Private.m` | 1,405 | 38 | `b9eb36fa04ee8df5` |
| 59 | `Sparkle-2.11.0/Sparkle/SPUUserInitiatedUpdateDriver.m` | 4,330 | 149 | `b3c28779054f0cea` |
| 60 | `Sparkle-2.11.0/Sparkle/SUAppcast.h` | 1,381 | 54 | `e42c5c9457ac6fda` |
| 61 | `Sparkle-2.11.0/Sparkle/SUAppcast.m` | 14,642 | 318 | `8587e8cf1f17a089` |
| 62 | `Sparkle-2.11.0/Sparkle/SUAppcastDriver.m` | 36,739 | 675 | `f382f31259d788de` |
| 63 | `Sparkle-2.11.0/Sparkle/SUAppcastItem.h` | 19,283 | 448 | `c219d6a6a5e49fd2` |
| 64 | `Sparkle-2.11.0/Sparkle/SUAppcastItem.m` | 44,192 | 892 | `e013f69c5cb0390f` |
| 65 | `Sparkle-2.11.0/Sparkle/SUConstants.h` | 5,157 | 117 | `f2fac9f13b2085be` |
| 66 | `Sparkle-2.11.0/Sparkle/SUConstants.m` | 6,354 | 104 | `296279633397f1a0` |
| 67 | `Sparkle-2.11.0/Sparkle/SUErrors.h` | 3,400 | 111 | `5ba5b436b397e523` |
| 68 | `Sparkle-2.11.0/Sparkle/SUFileManager.h` | 13,422 | 204 | `e3618e35c8bef971` |
| 69 | `Sparkle-2.11.0/Sparkle/SUFileManager.m` | 33,188 | 691 | `857e9d24b2c53b73` |
| 70 | `Sparkle-2.11.0/Sparkle/SUHost.m` | 15,817 | 460 | `f5879a260ecca698` |
| 71 | `Sparkle-2.11.0/Sparkle/SUSignatures.h` | 2,286 | 71 | `78f2b817a4d31f6d` |
| 72 | `Sparkle-2.11.0/Sparkle/SUSignatures.m` | 6,312 | 198 | `84fc7c99c7d5017c` |
| 73 | `Sparkle-2.11.0/Sparkle/SUStandardVersionComparator.h` | 1,908 | 63 | `21cafd50947e0a82` |
| 74 | `Sparkle-2.11.0/Sparkle/SUStandardVersionComparator.m` | 10,227 | 276 | `a1bf8bec80e76639` |
| 75 | `Sparkle-2.11.0/Sparkle/SUSystemProfiler.m` | 9,126 | 168 | `f7e89b1052117563` |
| 76 | `Sparkle-2.11.0/Sparkle/SUUpdateValidator.h` | 1,063 | 36 | `95cc16bfc3a1a2b8` |
| 77 | `Sparkle-2.11.0/Sparkle/SUUpdateValidator.m` | 21,236 | 419 | `21c4d3aff621c92b` |
| 78 | `Sparkle-2.11.0/Sparkle/SUUpdater.h` | 7,086 | 212 | `0e6e7fca81a982e7` |
| 79 | `Sparkle-2.11.0/Sparkle/SUUpdater.m` | 18,773 | 535 | `2d0250d08b2def6f` |
| 80 | `Sparkle-2.11.0/Sparkle/Sparkle.h` | 1,209 | 39 | `6ca5599760dde11a` |
| 81 | `Sparkle-2.11.0/common_cli/Secret.swift` | 2,694 | 79 | `c786b58fb4b959cb` |
| 82 | `Sparkle-2.11.0/common_cli/Signing.swift` | 8,497 | 217 | `01b842d983402950` |
| 83 | `Sparkle-2.11.0/generate_appcast/Appcast.swift` | 31,051 | 608 | `59905841a1b92365` |
| 84 | `Sparkle-2.11.0/generate_appcast/ArchiveItem.swift` | 25,796 | 554 | `7676d414110c466d` |
| 85 | `Sparkle-2.11.0/generate_appcast/FeedXML.swift` | 33,867 | 675 | `df60b949146ea220` |
| 86 | `Sparkle-2.11.0/generate_appcast/main.swift` | 23,387 | 368 | `60fcaaa45cede523` |
| 87 | `Sparkle-2.11.0/generate_keys/main.swift` | 13,769 | 284 | `d20a7cab51ddef72` |
| 88 | `Sparkle-2.11.0/sign_update/main.swift` | 15,202 | 295 | `c823917608cc06b4` |
| 89 | `Sparkle-2.11.0/sparkle-cli/SPUCommandLineDriver.m` | 12,388 | 296 | `11708c57a06ef88b` |
| 90 | `Sparkle-2.11.0/sparkle-cli/main.m` | 12,470 | 200 | `5cc81c8439b2e59a` |

说明：

- 行数按 LF 分行统计；CRLF 文件的回车符不计入行分隔。归档字节与行尾以此目录实际文件为准，SHA-256 清单按原始字节计算。完整 SHA-256 以 `SHA256SUMS.txt` 为准，表中只列前 16 位便于快速核对。
- 原文版权头与 `LICENSE`（MIT 及第三方条款）保留原样；引用或再分发请遵守该许可。
- 本目录 `README.md` 由项目自行补写（许可 MIT），不在 `SHA256SUMS.txt` 中。

<!-- kb-navigation:start -->

- [Sparkle-2.11.0/](Sparkle-2.11.0/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
