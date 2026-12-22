# .NET 程序集分析（R-BIN-13）

- 适用系统与版本：Linux；实测 Mono `monodis`、`ikdasm`（IKVM 的 ildasm）、`strings`。dnSpy/ILSpy 本机没有（.NET 反编译器文档核对）。
- 前提：`.NET` 程序集（`file` 显示 `Mono/.Net assembly`，导入只有 `mscoree.dll`）。
- 占位符：`<DOTNET_EXE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261229/raw/run1.txt` 第 354–444、`raw/run2.txt` 第 309–382 行）。

## 元数据容器与结构

```bash
# 确认是 .NET：第二个 32 位段、CLR 头、BSJB 魔数、mscoree.dll
file <DOTNET_EXE>
strings <DOTNET_EXE> | grep -E 'BSJB|v4\.0|mscorlib|mscoree'
# 程序集、类型定义、方法表
monodis --assembly <DOTNET_EXE>
monodis --typedef <DOTNET_EXE>
monodis --method <DOTNET_EXE>
# 引用程序集
monodis --assemblyref <DOTNET_EXE>
```

实测（`run1.txt:354-371`）：`monodis --assembly` 输出 `Name: dotnet`、`Version 0.0.0.0`、`PublicKey: Zero sized public key`；`--typedef` 列出 `Program`（`extends=0x9`）；`--method` 列出 `.ctor` 与 `Main(string[] args)`。`run2.txt:320-342`：`mscorlib 4.0.0.0`、`publickeytoken B7 7A 5C 56 19 34 E0 89`、字符串里有 `BSJB`、`v4.0.30319`、`#Strings/#GUID/#Blob`、`Console.WriteLine`。判读：`BSJB` 是 CLI 头签名，`#Strings` 等是元数据流；只有 `Main` 与 `.ctor` 说明逻辑很简单。

## IL 反汇编

```bash
# ikdasm 直接输出 IL（管道截断时可能报 write fault，重定向到文件更稳）
ikdasm <DOTNET_EXE> > il.txt
head -60 il.txt
# 看方法体里的 IL 指令
grep -nE 'IL_[0-9a-f]+:' il.txt | head -30
```

实测（`run1.txt:372-444`）：`ikdasm` 输出 `.assembly extern mscorlib`、`.assembly dotnet`、`.corflags 0x00000001 // ILONLY`、`.class private auto ansi beforefieldinit Program`；`Main` 方法体只给出签名与 `// Code size`，下一步是看指令（本样本输出到此处因管道/写入故障中断，`System.IO.IOException: Write fault on path ...`，`run1.txt:414-444`）。`run2.txt:344-382` 的同类输出确认 `Main` 里 `WriteLine` 与 `args` 相关。判读：`ILONLY` 表示纯 IL、不需要混合模式；`.corflags` 里的 `32BITREQUIRED` 等位可以判断架构要求。

## 混淆与手工核对

- 混淆特征：类/方法名被重命名为 `a`/`Ā`/不可打印字符、字符串一律从 `byte[]` 还原（`System.Convert::FromBase64String` 或 XOR 循环）、大量 `ldstr` 后跟字符变换、代理类型 `--typedef` 数量异常多。
- 没有 dnSpy/ILSpy 时：`ikdasm` 输出 IL + `strings` 看常量即可；遇到反射 `Assembly.Load(byte[])` 要跟到被加载的资源（`.resources` 节）。
- 检查资源：`monodis --mresources <DOTNET_EXE>` 列出托管资源；`7z l` 看内嵌 zip/PE（`.NET` 样本常藏第二段载荷）。

## 失败输出与下一分支

- `monodis` 报 `not a valid CLR assembly` → 不是 .NET 或文件被截断；先 `file` 确认。
- `ikdasm` 管道报 `Write fault on path /tmp/...`（`run1.txt:414-444`）→ 不要用管道 `| head`，改成重定向到文件再读前几行。
- `--typedef` 里 `(null)` → 空类型/模块行，正常；从 `extends=0x9` 这种编号要对照 `--typeref` 解读。

## 对应检测观测

- .NET 程序集执行会加载 CLR（`mscoree.dll`、`clr.dll`）；AMSI 会扫描加载的 IL 与脚本（见 [检测响应/终端检测机制深挖/AMSI架构与绕过](../../检测响应/终端检测机制深挖/AMSI架构与绕过/README.md)）。
- 内嵌 PE/zip 的 .NET 样本在 EDR 里表现为进程加载非磁盘镜像，关注 `ProcessHacker`/`pe-sieve` 的内存扫描思路。

## 来源与许可

- `monodis`/`ikdasm` 实测；dnSpy/ILSpy 部分为通用文档；项目自行补写，许可 MIT。原始输出 `work/redteam/lab-20261229/raw/run1.txt`、`raw/run2.txt`（本地）。
