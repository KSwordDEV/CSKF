# macOS dylib 注入/劫持与桌面应用加载链（R-AUDIT-34）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 92 行，补齐 `DYLD` 环境变量与运行时限制、弱链接/搜索路径、签名与 hardened runtime 影响、版本差异与检测。上游 dyld4 源码与设计文档归档见 [上游原文/README.md](上游原文/README.md)，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**静态摘录**。仅对照固定提交的 dyld 源码摘录环境变量分派、AMFI 限制位、弱链接与搜索路径逻辑；未编译 dyld、未在任何 macOS 主机执行注入或劫持，未做版本差异实测。具体 macOS 主版本分界、签名标志与第三方应用加载链结论一律标「写卡时核对」。

## 1. 加载链与入口总览

| 入口 | 机制 | 受约束条件 | 证据口径 |
| --- | --- | --- | --- |
| `DYLD_INSERT_LIBRARIES` | 在目标进程启动时插入指定 dylib，可覆盖符号 | 受 `allowInsertFailures`、`allowInterposing` 与受限进程裁剪控制 | 2.1、2.2 有原文依据 |
| `DYLD_LIBRARY_PATH` / `DYLD_FRAMEWORK_PATH` | 覆盖 dylib/framework 搜索路径 | 受 `allowEnvVarsPath` 与共享缓存覆盖策略控制 | 2.1、2.3 |
| `DYLD_FALLBACK_*` / `DYLD_VERSIONED_*` / `DYLD_IMAGE_SUFFIX` | 回退路径、版本化覆盖与镜像后缀选择 | 同样受 `allowEnvVarsPath` 控制；影响预构建 loader 使用 | 2.1、2.3 |
| `@rpath` / `@loader_path` / `@executable_path` 与弱链接 | 桌面应用安装名与依赖解析，`weakLink` 允许依赖缺失 | 受 `LC_RPATH` 栈、共享缓存与签名/hardened runtime 影响 | 2.4 |
| 加载命令嵌入 `LC_DYLD_ENVIRONMENT` | 可执行文件中嵌入的 `DYLD_*` 变量，与环境来源分开处理 | 受 `allowEmbeddedVars` 与 `allowDevelopmentVars` 控制 | 2.1、2.5 |

## 2. 机制与材料拆解

### 2.1 AMFI 限制位决定环境变量是否被采纳

上游 [DyldProcessConfig.cpp](上游原文/apple-dyld/dyld/DyldProcessConfig.cpp) 第 69–82 行定义 AMFI 输出限制位，第 893–903 行把它们映射到 `Security` 成员：

> `AMFI_DYLD_OUTPUT_ALLOW_PATH_VARS                = (1 << 1),`
> `AMFI_DYLD_OUTPUT_ALLOW_FAILED_LIBRARY_INSERTION = (1 << 5),`
> `AMFI_DYLD_OUTPUT_ALLOW_LIBRARY_INTERPOSING      = (1 << 6),`
> `AMFI_DYLD_OUTPUT_ALLOW_EMBEDDED_VARS            = (1 << 7),`
> `AMFI_DYLD_OUTPUT_ALLOW_DEVELOPMENT_VARS         = (1 << 8),`
> `AMFI_DYLD_OUTPUT_ALLOW_LIBSYSTEM_OVERRIDE       = (1 << 9),`
> `const uint64_t amfiFlags = getAMFI(process, syscall);`
> `this->allowEnvVarsPath          = (amfiFlags & AMFI_DYLD_OUTPUT_ALLOW_PATH_VARS);`
> `this->allowInsertFailures       = (amfiFlags & AMFI_DYLD_OUTPUT_ALLOW_FAILED_LIBRARY_INSERTION);`
> `this->allowInterposing          = (amfiFlags & AMFI_DYLD_OUTPUT_ALLOW_LIBRARY_INTERPOSING);`
> `this->allowEmbeddedVars         = (amfiFlags & AMFI_DYLD_OUTPUT_ALLOW_EMBEDDED_VARS);`

第 960–981 行 `getAMFI()` 将主可执行文件 `isRestricted()` 与 FairPlay 加密标志传给 `sys.amfiFlags(...)`，且 `DYLD_AMFI_FAKE` 覆盖仅在内部安装且有 boot-arg 时生效；这说明 hardened runtime/受限进程的环境变量裁剪是内核/AMFI 判定的结果，不是 dyld 自行猜测。第 941–955 行 `pruneEnvVars()` 进一步写明：

> `// env vars are only pruned on macOS`
> `// env vars are only pruned when process is restricted`
> `if ( this->allowEnvVarsPrint || this->allowEnvVarsPath || this->allowEnvVarsSharedCache ) return;`
> `this->pruneEnvVars(process);`

结论：未受限进程（如未签名或开发构建）与受限/hardened runtime 进程对同一 `DYLD_*` 变量的采纳结果不同；具体签名标志与 macOS 版本的对应关系「写卡时核对」。

### 2.2 环境变量分派与插入列表

上游 [DyldProcessConfig.cpp](上游原文/apple-dyld/dyld/DyldProcessConfig.cpp) 第 2073–2084 行 `forEachEnvVar()`：

> `handleEnvVar("DYLD_LIBRARY_PATH",             _dylibPathOverridesEnv,        handler);`
> `handleEnvVar("DYLD_FRAMEWORK_PATH",           _frameworkPathOverridesEnv,    handler);`
> `handleEnvVar("DYLD_FALLBACK_FRAMEWORK_PATH",  _frameworkPathFallbacksEnv,    handler);`
> `handleEnvVar("DYLD_FALLBACK_LIBRARY_PATH",    _dylibPathFallbacksEnv,        handler);`
> `handleEnvVar("DYLD_VERSIONED_FRAMEWORK_PATH", _versionedFrameworkPathsEnv,   handler);`
> `handleEnvVar("DYLD_VERSIONED_LIBRARY_PATH",   _versionedDylibPathsEnv,       handler);`
> `handleEnvVar("DYLD_INSERT_LIBRARIES",         _insertedDylibs,               handler);`
> `handleEnvVar("DYLD_IMAGE_SUFFIX",             _imageSuffix,                  handler);`
> `handleEnvVar("DYLD_ROOT_PATH",                _simRootPath,                  handler);`

第 1890–1895 行 `PathOverrides` 构造函数先检查 `if ( security.allowEnvVarsPath )` 再遍历 `process.envp`；第 2176–2185 行对 `DYLD_INSERT_LIBRARIES` 按 `:` 计数 `_insertedDylibCount`。第 2683–2700 行 `dontUsePrebuiltForApp()` 表明这些变量会禁用应用 prebuilt loader，改用 JIT 加载：

> `// DYLD_LIBRARY_PATH and DYLD_FRAMEWORK_PATH disable building PrebuiltLoader for app`
> `// DYLD_INSERT_LIBRARIES and DYLD_IMAGE_SUFFIX disable building PrebuiltLoader for app`

因此启动时出现 `DYLD_*` 不仅影响加载路径，还会改变 dyld 加载策略（可从 `DYLD_PRINT_*` 诊断输出侧观察，但打印变量本身同样受 `allowEnvVarsPrint` 控制，见第 1023–1033 行）。

### 2.3 共享缓存覆盖与签名影响

上游 [DyldProcessConfig.cpp](上游原文/apple-dyld/dyld/DyldProcessConfig.cpp) 第 1812–1830 行 `isOverridablePath()`：

> `// rdar://121937452 (hardened apps cannot have libSystem overridden)`
> `if ( !this->allowLibSystemOverrides && DyldCache::isProtectedLibSystemPath(dylibPath) ) return false;`
> `// rdar://148536517 (dyld should require developer mode be enable to override shared cache libraries with disk ones)`
> `if ( !this->allowAnyOverrides ) return false;`
> `return DyldCache::isAlwaysOverridablePath(dylibPath);`

即 hardened 应用不能覆盖受保护的 `libSystem` 路径，覆盖共享缓存库还受开发者模式限制；签名与开发者模式的具体启用命令和版本差异「写卡时核对」。

### 2.4 弱链接、rpath 与加载链搜索

上游 [JustInTimeLoader.cpp](上游原文/apple-dyld/dyld/JustInTimeLoader.cpp) 第 478–517 行：

> `if ( depAttrs.reExport && depAttrs.weakLink ) depAttrs.weakLink = false;`
> `if ( this->dylibInDyldCache && depAttrs.weakLink ) { ...`
> `    state.log("Skipping shared cache weak-linked dylib '%s' from '%s'\n", loadPath, this->path(state));`
> `LoadChain   nextChain { options.rpathStack, this };`
> `depOptions.rpathStack   = &nextChain;`
> `depOptions.canBeMissing = depAttrs.weakLink;`

弱链接依赖允许缺失（`canBeMissing`），`@rpath` 栈沿加载链逐层传递；若应用或其依赖把可写目录放入 `LC_RPATH`，或存在未签名弱依赖占位，就形成加载链劫持面（dylib hijacking）。上游 [Loader.cpp](上游原文/apple-dyld/dyld/Loader.cpp) 提供加载器基类与依赖解析公共入口，[doc/dyld4.md](上游原文/apple-dyld/doc/dyld4.md) 说明 dyld4 的 JIT 加载与 prebuilt loader 角色：

> `The goal of dyld4 is to improve on dyld3 by keeping the same mach-o parsers, but do better in the non-customer case by supporting just-in-time loading that does not require a pre-built closures.`

### 2.5 版本差异核对项

| 核对项 | 需核对内容 | 本批证据 |
| --- | --- | --- |
| macOS 主版本 | dyld3/dyld4 分界、AMFI 限制位与开发者模式行为在各版本的差异 | 写卡时核对 |
| 签名与 hardened runtime | `codesign -dv` / `csflags` 输出中的 runtime 标志、库验证标志与受限标志 | 写卡时核对 |
| 加载命令 | `LC_LOAD_WEAK_DYLIB`、`LC_RPATH`、`LC_DYLD_ENVIRONMENT` 的实际组合 | 写卡时核对 |
| 隔离边界 | 仅在自备 macOS 授权靶场与自建签名测试应用中验证；不对真实第三方应用执行注入或劫持 | 静态摘录 |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 启动进程携带 `DYLD_INSERT_LIBRARIES` / `DYLD_LIBRARY_PATH` | macOS Endpoint Security `ES_EVENT_TYPE_NOTIFY_EXEC`（`cmd`/`env` 若采集）、`os_log` 中 dyld 诊断、进程 `dyld` 加载库列表与可执行文件签名对照 | 开发调试、Homebrew 与测试工具常用 `DYLD_*`；须按签名/hardened runtime 与进程白名单收敛 | 写卡时核对（注入类） |
| 应用加载链出现非签名或签名不匹配的 dylib | `vmmap`/`image list` 类只读快照中的加载路径、`codesign` 验证结果、进程加载库哈希与基线差异 | 插件体系、输入法与辅助功能组件会加载第三方 dylib；按应用基线建立白名单 | T1574.006（Dynamic Linker Hijacking） |
| `LC_RPATH` 指向可写目录或弱依赖解析到非预期路径 | 可执行/依赖 Mach-O 的 `LC_RPATH`、`LC_LOAD_WEAK_DYLIB` 列表与目录权限；启动时 `DYLD_PRINT_SEARCHING`（仅受限放开时） | 开发构建与自包含 App Bundle 常含 `@loader_path`/`@executable_path` 相对路径；需核对路径所有权与写权限 | T1574.006 |
| 预构建 loader 被绕过的 JIT 加载 | 出现 `DYLD_*` 覆盖变量时 `dontUsePrebuiltForApp()` 为真，可与启动耗时和库加载顺序变化关联 | 调试与性能测试也会触发 JIT 加载；单独不可作为恶意证据 | 写卡时核对 |

核对清单（仅在授权隔离靶场/自备测试应用上执行）：

- [ ] 盘点桌面应用的签名状态、hardened runtime 标志与 `LC_RPATH`/`LC_LOAD_WEAK_DYLIB` 列表。
- [ ] 核对 `DYLD_*` 环境变量来源（父进程继承、launchd 配置或 `LC_DYLD_ENVIRONMENT`），并记录是否被 AMFI 裁剪。
- [ ] 检查应用可写依赖目录（应用包内、用户可写 `Application Support` 等）是否被加入加载搜索路径。
- [ ] 确认 Endpoint Security 进程执行事件与 dyld 加载库基线已启用，输出脱敏且不记录真实凭据。
- [ ] 版本差异与签名标志解释按现场 macOS 版本「写卡时核对」，不将静态摘录写成实测结论。

## 4. 来源与许可

- 来源项目：`apple-oss-distributions/dyld`，<https://github.com/apple-oss-distributions/dyld>，固定提交 `fd8d0c4d52320ebf64db34f3cb280310d905c5ae`；取得时间 2026-12-24；许可 Apple Public Source License 2.0（`APPLE_LICENSE` 全文）；库内原文 [上游原文/apple-dyld/](上游原文/apple-dyld/)。
- 许可边界：APSL 2.0 非 MIT，**独立归档，不并入自写 MIT 内容**；原文许可全文原样保留，本文中文补写为项目原创、采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- 适用条件：仅作 dyld4 加载链、环境变量限制与检测线索的静态核对；macOS 版本差异、签名标志与第三方应用行为「写卡时核对」，不对真实第三方部署执行注入或劫持。
- 证据状态：**静态摘录**（无编译、无实机加载或注入输出）。
