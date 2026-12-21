# .NET 载荷基础（R-SHC-11）

- 适用系统与版本：Windows .NET Framework / .NET；Linux 可跑 .NET Core。
- 前提：目标有对应运行时。
- 占位符：`<ASSEMBLY_B64>`。
- 证据状态：文档核对（本批未执行 .NET 载荷）。

## 内存加载程序集

```csharp
// 程序集以字节数组读入内存后 Assembly.Load，再调用入口点；不落盘
byte[] asmBytes = Convert.FromBase64String("<ASSEMBLY_B64>");
var asm = System.Reflection.Assembly.Load(asmBytes);
asm.EntryPoint.Invoke(null, new object[] { new string[] { } });
```

判读：`.NET` 程序集是托管 PE，`Assembly.Load(byte[])` 只加载到运行时、在磁盘上不留文件（但 ETW/.NET 事件与 AMSI 仍可观测）；入口点参数可为 `string[]`。

## 编译与运行前提

```bash
# Linux 上用 dotnet 交叉编译或运行同源码
dotnet --version
# C# 单文件编译示例命令形态（mcs 或 csc 依可用编译器）
```

判读：`Assembly.Load` 只能加载托管程序集；要执行原生 shellcode 需要 P/Invoke (`VirtualAlloc`/`VirtualProtect`/`CreateThread`) 或 `Marshal.Copy` + 委托调用——这与 [Windows加载器.md](Windows加载器.md) 的 API 顺序相同。

## 失败输出与下一分支

- `FileLoadException`/`BadImageFormatException`：字节不是有效程序集或位数/框架不匹配。
- `EntryPoint` 为 null：类库没有入口点，改为反射调用指定方法。
- AMSI 扫描到内存程序集：见 [检测观测.md](检测观测.md)。

## 对应检测观测

- .NET 事件（加载程序集）、进程内的可执行匿名内存、AMSI 对托管载荷的扫描；命令行含 `Assembly.Load` 等特征。

## 来源与许可

- .NET API 说明来自 Microsoft 文档；本批文档核对。
