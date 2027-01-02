# iOS Mach-O 结构、符号与架构检查（R-KALI-240）

- 服务：iOS App 的 Mach-O 静态结构、架构、依赖、符号、加密与签名检查 ｜ 端口：不适用（本地文件） ｜ 动作：读取架构/头/动态库/ObjC 段、未定义符号、加密标志、签名信息与 class-dump 头文件 ｜ 工具：`lipo`、`otool`、`nm`、`codesign`、`class-dump` ｜ 适用系统与版本：macOS + Xcode Command Line Tools（`otool`/`nm`/`lipo`/`codesign`）；class-dump 3.5（提交 `5369b246d8`） ｜ 前提：仅分析书面授权的 IPA/App 副本；只读，不运行、不重签、不注入；App Store 加密（FairPlay）、arm64e、Swift-only 或加固样本可能无法完整解析 ｜ 占位符：`<APP_BINARY>`、`<OUT_DIR>`、`<ARCH>` ｜ 证据状态：文档核对

## 架构与 Mach-O 头

`lipo -info <APP_BINARY>`
条件：需要确认 App 二进制是单架构还是 universal/fat，以及包含哪些架构时使用；只读。
作用：输出架构列表（如 `arm64`、`arm64e`、`x86_64`）；单架构时明确显示，后续 `class-dump`/`otool` 的 `--arch` 选择以此为依据。

`otool -h <APP_BINARY>`
条件：需要读取 Mach-O header（magic、CPU 类型、文件类型、load command 数量）时使用；只读。
作用：显示 Mach-O 头字段；不同架构/文件类型（可执行、dylib、bundle）字段不同，不能仅凭 header 判断是否加密或签名有效。

`otool -L <APP_BINARY>`
条件：需要查看动态库依赖与版本时使用；只读。
作用：列出 LC_LOAD_DYLIB 等依赖、路径与兼容/当前版本；系统库、私有框架和弱链接可辅助判断能力面，但依赖存在不代表可调用。

`otool -O <APP_BINARY>`
条件：需要查看 Objective-C 段中的类/方法/协议等结构时使用；只读。
作用：输出 ObjC 段内容；Swift-only 或 strip 后信息有限，复杂样本可结合 `class-dump` 与 `nm` 交叉核对。

## 符号、加密与签名

`nm -u <APP_BINARY>`
条件：需要查看未定义（导入）符号，判断使用的系统/私有 API 时使用；只读。
作用：列出 undefined symbols；strip 或动态解析会减少可见符号，空/少结果不能证明没有相关 API 调用；符号名需结合 SDK/框架文档解读。

`otool -l <APP_BINARY> | grep -A4 cryptid`
条件：需要检查 LC_ENCRYPTION_INFO/_64 的 `cryptid` 时使用；只读。
作用：显示加密标志：`cryptid 0` 通常未加密，`cryptid 1` 表示 FairPlay/加密二进制；加密样本的字符串/符号可能不可读，需使用授权设备导出的解密副本，不能尝试绕过 FairPlay。

`codesign -dv --verbose=4 <APP_BINARY>`
条件：需要只读查看代码签名主体、TeamIdentifier、CDHash、flags 与签名类型时使用；只读，不重签。
作用：输出签名详情；ad-hoc/未签名、提取后签名损坏或嵌套签名不一致会报错，需回到原始 `.app` 或授权 IPA 核对；entitlements 可用 `codesign -d --entitlements :-` 另行查看（本卡不执行修改）。

`class-dump -H -o <OUT_DIR> <APP_BINARY>`
条件：需要对 Objective-C 类/分类/协议生成可读头文件时使用；class-dump 仅覆盖 ObjC，Swift/加密/arm64e 可能失败。
作用：把 ObjC 声明导出到 `<OUT_DIR>`；通用二进制可用 `--arch <ARCH>`，`-H` 生成头文件、`-o` 指定目录；结果只用于授权的静态分析，不重新签名或注入。

## 预期输出与失败分支

- `xcrun: error: unable to find utility "otool"`/`nm: command not found`：安装 Xcode Command Line Tools（`xcode-select --install`），或用 `xcrun otool`/`xcrun nm`；不要在未安装 CLT 的 Linux 上伪造 macOS 工具结果。
- `class-dump: command not found` 或版本过旧：安装 class-dump 3.5；该工具只解析 ObjC，Swift-only、arm64e、加密或加固样本可能无输出，改用 `otool`/`nm`/`strings` 与符号化工具。
- `cryptid 1`：二进制被 FairPlay 加密，静态字符串/符号不可靠；只能使用授权设备导出的解密副本，禁止尝试绕过 DRM。
- `lipo -info` 显示非 universal：单架构是正常结果，不代表文件损坏；`class-dump` 不需要 `--arch`，`otool`/`nm` 按该架构分析。
- `codesign` 报签名无效：提取/重打包可能破坏签名；回到原始 `.app`/IPA 核对，`-dv` 只读展示，不要为分析而重签。
- `nm -u` 输出为空/符号很少：strip、Swift 或动态解析导致，不能据此判断没有敏感 API；结合 ObjC 段、字符串、导入表和运行时行为（另行授权）核对。
- 路径含空格/特殊字符：对 `<APP_BINARY>`/`<OUT_DIR>` 加引号；确认分析的是 `.app` 内实际可执行文件而不是资源文件。
- 导出内容敏感：class-dump 头文件、符号与签名信息可能暴露内部 API/团队标识；按授权材料保存，报告脱敏，测试后清理。

## 对应检测观测

- 主机：`lipo`、`otool`、`nm`、`codesign`、`class-dump` 进程与命令行、文件读取与 `<OUT_DIR>` 写入；静态分析通常不联网，若出现网络访问应排查工具链或样本。
- 样本/供应链：签名主体、TeamIdentifier、CDHash、entitlements 与架构变化；与原始 IPA 的哈希/签名对比，发现异常重签或替换。
- 终端/EDR：分析机上的工具执行与输出目录访问；不要把静态分析结果当成运行时行为证据，动态验证需单独授权设备/沙箱。
- 本卡只做本地只读静态分析，不映射为攻击执行；若后续出现重签、注入或动态调试，应按相应移动安全检测面另行记录。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在 macOS 上运行 `lipo`/`otool`/`nm`/`codesign`/`class-dump`，未分析真实 App。
- Apple Xcode Command Line Tools 的 `lipo`、`otool`、`nm`、`codesign` man pages：`-info`、`-h`/`-L`/`-O`/`-l`、`-u`、`-dv --verbose=4` 选项。
- class-dump 3.5（tag `3.5`，提交 `5369b246d8`）README：`class-dump [options] <mach-o-file>`、`-H`/`-o`/`--arch`；仓库未提供标准 LICENSE 文件，仅用于授权分析。
- 取得 2027-01-01 UTC；仅限书面授权的 IPA/App 副本，其他 Xcode/class-dump 版本与架构需按本机帮助复核。
