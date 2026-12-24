# .NET 程序集分析（R-BIN-13）

- 服务：本地 .NET/Mono 程序集（静态分析） ｜ 端口：— ｜ 动作：确认 .NET 容器、枚举元数据表、反汇编 IL、识别混淆与内嵌资源 ｜ 工具：`file`、`strings`、`monodis`、`ikdasm`、`7z`；`dnSpy`/`ILSpy`（Windows，文档核对） ｜ 适用系统与版本：Linux；Mono 工具链（`monodis`）与 IKVM `ikdasm`；`dnSpy`/`ILSpy` 仅文档核对 ｜ 前提：目标为 .NET 程序集（`file` 显示 `Mono/.Net assembly`，导入仅 `mscoree.dll`） ｜ 占位符：`<DOTNET_EXE>`、`<OUT>` ｜ 证据状态：靶场实测

## 元数据容器与结构

`file <DOTNET_EXE>`
条件：拿到 PE 后先确认是否为 .NET 程序集时使用。
作用：按魔数与 PE 目录输出类型；`Mono/.Net assembly` 表示含 CLR 头、托管代码。

`strings <DOTNET_EXE> | grep -E 'BSJB|v4\.0|mscorlib|mscoree'`
条件：`file` 判为 .NET 或疑似时，用特征串复核 CLI 头与运行时版本。
作用：`BSJB` 是 CLI 元数据头签名，`v4.0` 指运行时版本，`mscorlib`/`mscoree` 指核心库与 CLR 导出。

`monodis --assembly <DOTNET_EXE>`
条件：需要读取程序集名、版本与公钥信息时使用。
作用：`--assembly` 输出元数据 `Assembly` 表（`Name`、`Version`、`PublicKey` 等）。

`monodis --typedef <DOTNET_EXE>`
条件：需要枚举类型定义及其基类引用时使用。
作用：`--typedef` 列出 `TypeDef` 表，含类型名与 `extends` 引用。

`monodis --method <DOTNET_EXE>`
条件：需要看方法表（入口点、构造函数等）时使用。
作用：`--method` 列出 `MethodDef` 表与签名。

`monodis --assemblyref <DOTNET_EXE>`
条件：需要确认依赖的外部程序集（如 `mscorlib`）时使用。
作用：`--assemblyref` 列出 `AssemblyRef` 表（名称、版本、公钥标记）。

判读：典型输出如 `Name: dotnet`、`Version 0.0.0.0`、`PublicKey: Zero sized public key`；`--typedef` 可能只有 `Program`（`extends=0x9`）；`--method` 常见 `.ctor` 与 `Main(string[] args)`，方法极少说明逻辑很简单。依赖里出现 `mscorlib 4.0.0.0`、公钥标记 `B7 7A 5C 56 19 34 E0 89` 指向 .NET Framework 4.x；`strings` 中可见 `BSJB`、`v4.0.30319`、`#Strings`/`#GUID`/`#Blob`、`Console.WriteLine`，其中 `#Strings` 等是元数据堆名。

## IL 反汇编

`ikdasm <DOTNET_EXE> > <OUT>`
条件：需要把程序集反汇编为 IL 文本时使用；输出较长且管道截断时可能报 write fault，重定向到文件更稳。
作用：`ikdasm` 输出 IL 汇编（`.assembly extern`、`.corflags`、`.class`、方法体等），`>` 写入 `<OUT>`。

`head -60 <OUT>`
条件：反汇编完成后先看程序集头、模块与类定义。
作用：取文件前 60 行，可见 `.assembly extern mscorlib`、`.corflags`、`.class ... Program` 等指令。

`grep -nE 'IL_[0-9a-f]+:' <OUT> | head -30`
条件：需要定位方法体内的 IL 指令行时使用。
作用：`-n` 带行号，`-E` 用扩展正则匹配 `IL_xxxx:` 标号，`head -30` 只取前若干条。

判读：`.corflags 0x00000001 // ILONLY` 表示纯 IL、不需要混合模式；`.corflags` 里的 `32BITREQUIRED` 等位可判断架构要求。`Main` 方法体先给签名与 `// Code size`，随后是 `IL_xxxx:` 指令；其中出现 `call ... WriteLine`、`ldarg` 等即可看出行为。

## 混淆与手工核对

- 混淆特征：类/方法名被重命名为 `a`、`Ā` 或不可打印字符；字符串一律从 `byte[]` 还原（`System.Convert::FromBase64String` 或 XOR 循环）；大量 `ldstr` 后跟字符变换；`--typedef` 的数量异常多。
- 没有 dnSpy/ILSpy 时：`ikdasm` 输出 IL + `strings` 看常量即可；遇到反射 `Assembly.Load(byte[])` 要跟到被加载的资源（`.resources` 节）。

`monodis --mresources <DOTNET_EXE>`
条件：怀疑程序集内嵌资源（反射加载、第二阶段载荷）时使用。
作用：`--mresources` 列出托管资源表条目与名称。

`7z l <DOTNET_EXE>`
条件：需要查看嵌入的 zip/PE 等附加数据时使用。
作用：`7z l` 列出可识别容器中的条目；.NET 样本常在内嵌资源里藏第二段载荷。

## 预期输出与失败分支

- `monodis` 报 `not a valid CLR assembly` → 不是 .NET 或文件被截断；先用 `file` 确认。
- `ikdasm` 管道报 `Write fault on path ...` → 不要用管道接 `head`，改成重定向到文件（`> <OUT>`）再读前几行。
- `--typedef` 输出里出现 `(null)` → 空类型/模块行，属正常；`extends=0x9` 这类编号要对照 `--typeref` 解读。

## 对应检测观测

- .NET 程序集执行会加载 CLR（`mscoree.dll`、`clr.dll`）；AMSI 会扫描加载的 IL 与脚本（见 [检测响应/终端检测机制深挖/AMSI架构与绕过](../../检测响应/终端检测机制深挖/AMSI架构与绕过/README.md)）。
- 内嵌 PE/zip 的 .NET 样本在 EDR 里表现为进程加载非磁盘镜像，可关注 `Process Hacker`/`pe-sieve` 的内存扫描思路。

## 来源与许可

- `monodis`/`ikdasm` 实测；dnSpy/ILSpy 部分为通用文档核对；项目自行补写，许可 MIT。
