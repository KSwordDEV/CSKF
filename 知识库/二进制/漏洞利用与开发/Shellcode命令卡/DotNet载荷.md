# .NET 载荷基础（R-SHC-11）

- 服务：.NET 程序集内存加载（托管载荷，本地） ｜ 端口：— ｜ 动作：把托管程序集以字节数组读入内存并反射调用入口点 ｜ 工具：`.NET`（`Convert.FromBase64String`、`Assembly.Load`）、`dotnet` ｜ 适用系统与版本：Windows .NET Framework 4.x / .NET 6+；Linux 可运行 .NET（Core/6+） ｜ 前提：目标具备对应 .NET 运行时，程序集已 Base64 编码 ｜ 占位符：`<ASSEMBLY_B64>` ｜ 证据状态：文档核对

## 内存加载程序集

```csharp
// 程序集以字节数组读入内存后 Assembly.Load，再调用入口点；不落盘
byte[] asmBytes = Convert.FromBase64String("<ASSEMBLY_B64>");
var asm = System.Reflection.Assembly.Load(asmBytes);
asm.EntryPoint.Invoke(null, new object[] { new string[] { } });
```
条件：目标有对应 .NET 运行时，且已持有 Base64 编码的托管程序集字节时使用。
作用：`FromBase64String` 还原字节；`Assembly.Load(byte[])` 只在运行时加载程序集、磁盘上不落文件（ETW/.NET 事件与 AMSI 仍可观测）；`EntryPoint.Invoke` 以空字符串数组调用入口点。

判读：`.NET` 程序集是托管 PE，`Assembly.Load(byte[])` 只加载到运行时、在磁盘上不留文件；入口点参数可为 `string[]`。

## 编译与运行前提

`dotnet --version`
条件：准备在 Linux 上用 dotnet 交叉编译或运行同一份 C# 源码时使用。
作用：打印已安装的 .NET SDK 版本；C# 单文件编译可用 `mcs` 或 `csc`，依可用编译器而定。

判读：`Assembly.Load` 只能加载托管程序集；要执行原生 shellcode 需要 P/Invoke (`VirtualAlloc`/`VirtualProtect`/`CreateThread`) 或 `Marshal.Copy` + 委托调用——这与 [Windows加载器.md](Windows加载器.md) 的 API 顺序相同。

## 预期输出与失败分支

- 加载成功：入口点被调用执行，无异常；磁盘上没有新的程序集文件。
- `FileLoadException` / `BadImageFormatException`：字节不是有效程序集或位数/框架不匹配。
- `EntryPoint` 为 null：类库没有入口点，改为反射调用指定方法。
- AMSI 扫描到内存程序集：见 [检测观测.md](检测观测.md)。

## 对应检测观测

- .NET 事件（加载程序集）、进程内的可执行匿名内存、AMSI 对托管载荷的扫描；命令行含 `Assembly.Load` 等特征。

## 来源与许可

- 项目自行补写，MIT 许可；.NET API 说明依据 Microsoft 官方文档（CC BY 4.0），本卡为文档核对。
