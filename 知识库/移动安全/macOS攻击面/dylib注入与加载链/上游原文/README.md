# 上游原文：apple-oss-distributions/dyld（macOS 动态加载器与加载链）

本目录保存 dyld4 对 `DYLD_*` 环境变量、AMFI 限制位、共享缓存覆盖与弱链接/rpath 搜索路径的实现原文及 dyld4 设计文档，原文未改写、未翻译，保留上游 `APPLE_LICENSE`。取得日期 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。仅静态保存与阅读，未编译或运行 dyld，未对任何 macOS 主机执行注入或劫持。

## 来源

| 项目 | 来源 URL | 固定提交 | 许可 | 文件说明 |
| --- | --- | --- | --- | --- |
| `apple-dyld/` | <https://github.com/apple-oss-distributions/dyld> | `fd8d0c4d52320ebf64db34f3cb280310d905c5ae` | Apple Public Source License 2.0（`APPLE_LICENSE` 全文） | `APPLE_LICENSE` 与 4 个源文件/设计文档 |

选取文件：

- `dyld/DyldProcessConfig.cpp`：`AMFI_DYLD_OUTPUT_*` 限制位与 `Security` 构造（第 69–82、880–903 行）、`pruneEnvVars()` 仅在受限进程裁剪（第 941–955 行）、`getAMFI()`（第 960–981 行）、`isOverridablePath()`（第 1812–1830 行）、`PathOverrides` 的 `DYLD_*` 环境变量表（第 2073–2084 行）与 `addEnvVar()` 分派（第 2158–2189 行）、`dontUsePrebuiltForApp()`（第 2683–2700 行）。
- `dyld/JustInTimeLoader.cpp`：`weakLink` / `depOptions.canBeMissing` / `rpathStack` 与弱定义覆盖处理（第 478–545、714–835 行）。
- `dyld/Loader.cpp`：加载器基类的依赖路径解析与加载链公共实现。
- `doc/dyld4.md`：dyld4 设计说明（JIT 加载、共享缓存与 prebuilt loader 角色）。

## 许可说明

- 上游为 APSL 2.0，非 MIT：**独立归档，不并入自写 MIT 内容**。原文保留原 `APPLE_LICENSE` 全文，中文补写按本项目 MIT 许可撰写，不对上游代码做改写或再授权。
- 单个源文件均小于 5 MB；未复制 `.git`、二进制、Xcode 工程文件与 >5 MB 文件。

## 取得与校验

- 取得方式：`git clone --depth 1 https://github.com/apple-oss-distributions/dyld.git` 到 `work/20261223-orchestrator/tmp/b07/dyld`，按上表复制 4 个文件 + `APPLE_LICENSE`，未携带 Git 历史。
- 校验：在 `上游原文/` 目录用 PowerShell `Get-FileHash -Algorithm SHA256` 生成 `SHA256SUMS.txt`，格式 `<hash>  ./相对路径`；类 Unix 环境可用 `sha256sum -c SHA256SUMS.txt` 复验。
- 状态：仅静态摘录与阅读，无实机版本差异对照或注入实测输出。
