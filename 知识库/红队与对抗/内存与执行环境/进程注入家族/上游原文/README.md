# 上游原文说明：进程注入家族

本目录保存专题 [进程注入家族](../README.md) 引用/拆解所依据的 8 个公开上游仓库的选定文件。文件按固定提交原样复制，未改动字节；本库补写的中文逐段注释位于 `../拆解注释/`，机制说明位于 `../机制与源码拆解.md`。取得日期为 2026-12-21。

## 来源与固定提交

| 目录 | 上游 URL | 发布者 | 固定提交 | 许可 | 文件数 | 字节 |
| --- | --- | --- | --- | --- | ---: | ---: |
| `COFFLoader/` | <https://github.com/trustedsec/COFFLoader> | TrustedSec | `edfa7639a137bee639e535732a1aa67cc2b33549` | BSD 风格（`LICENSE.txt`） | 10 | 61,830 |
| `donut/` | <https://github.com/TheWover/donut> | TheWover、Odzhan | `47758d787209dd1744f58c140102ac91b649df16` | BSD-3-Clause（`LICENSE`） | 6 | 89,266 |
| `herpaderping/` | <https://github.com/hasherezade/herpaderping> | hasherezade（原 PoC 作者 Johnny Shaw） | `3d4c5ffc6b8cf9977705d2d81bd1f4cf6e493709` | MIT（`LICENSE`） | 9 | 125,446 |
| `ProcessInjection/` | <https://github.com/3xpl01tc0d3r/ProcessInjection> | 3xpl01tc0d3r | `2fec1c56b0a956b17c81f9b5f2fb12664ea6bf9d` | GPL-3.0（`LICENSE`） | 12 | 111,245 |
| `process_ghosting/` | <https://github.com/hasherezade/process_ghosting> | hasherezade | `1b2c607902d0c98380469741f9d34b9001e7bea1` | MIT（`LICENSE`） | 14 | 128,509 |
| `ReflectiveDLLInjection/` | <https://github.com/stephenfewer/ReflectiveDLLInjection> | Stephen Fewer（Harmony Security） | `178ba2a6a9feee0a9d9757dcaa65168ced588c12` | BSD-3-Clause 风格（`LICENSE.txt`） | 12 | 65,802 |
| `sRDI/` | <https://github.com/monoxgas/sRDI> | monoxgas（Nick Landers） | `9fdd5c44383039519accd1e6bac4acd5a046a92c` | 组合许可，含 PIC_BindShell（Matthew Graeber）等（`LICENSE`） | 7 | 99,115 |
| `transacted_hollowing/` | <https://github.com/hasherezade/transacted_hollowing> | hasherezade | `d180e247c9870787979ea7104beb97cfd568e051` | MIT（`LICENSE`） | 16 | 125,890 |

合计上游文件 86 个、807,103 字节；另有本目录自写的 `README.md` 与本库生成的 `SHA256SUMS.txt`（清单不计自身）。

固定提交来自 `work/redteam/a6-inject/tmp/` 下按提交拉取的稀疏克隆（`git rev-parse HEAD` / `packed-refs` 记录）；克隆 URL 与上表相同。

## 各仓库选取范围

| 目录 | 选取文件 | 排除范围 |
| --- | --- | --- |
| `COFFLoader/` | `COFFLoader.c`、`COFFLoader.h`、`beacon.h`、`beacon_compatibility.c/.h`、`beacon_generate.py`、`test.c`、`Makefile`、`README.md`、`LICENSE.txt` | 无（仓库本身文件很少） |
| `donut/` | `include/donut.h`、`loader/loader.c`、`loader/loader.h`、`loader/clr.h`、`loader/inmem_dotnet.c`、`LICENSE` | `donut.c` 构建器源码、`include/` 其余头文件、`payload/`、`docs/`、构建脚本 |
| `herpaderping/` | `source/ProcessHerpaderping/` 的 `herpaderp.cpp/.hpp`、`main.cpp`、`utils.cpp/.hpp`、`pch.hpp`；`README.md`、`res/DivingDeeper.md`、`LICENSE` | Visual Studio 工程（`.sln`/`.vcxproj`） |
| `ProcessInjection/` | `ProcessInjection/PInvoke/Injection/` 的 `CreateRemoteThread.cs`、`DLLInjection.cs`、`APCQueue.cs`、`ProcessHollowing.cs`、`KernelCallBackTable.cs`、`PPIDSpoofing.cs`；`Native/` 的 `Constants.cs`、`Enum.cs`、`Structs.cs`；`PInvoke/Win32API.cs`；`README.md`、`LICENSE` | 其余注入方法（D/Invoke、Direct/Indirect Syscalls 变体）、`Utils/`、工程文件与文档资源 |
| `process_ghosting/` | `main.cpp`、`process_env.cpp/.h`、`ntddk.h`、`ntdll_types.h`、`ntdll_undoc.cpp/.h`、`pe_hdrs_helper.cpp/.h`、`util.cpp/.h`、`CMakeLists.txt`、`README.md`、`LICENSE` | 构建输出与工程文件以外的资源 |
| `ReflectiveDLLInjection/` | `dll/src/` 的 `ReflectiveLoader.c/.h`、`ReflectiveDll.c`、`ReflectiveDLLInjection.h`；`inject/src/` 的 `Inject.c`、`LoadLibraryR.c/.h`、`GetProcAddressR.c/.h`、`ReflectiveDLLInjection.h`；`Readme.md`、`LICENSE.txt` | Visual Studio 工程、`inject/src/` 之外的示例、其他头文件 |
| `sRDI/` | `ShellcodeRDI/ShellcodeRDI.c`、`ShellcodeRDI/GetProcAddressWithHash.h`、`ShellcodeRDI/function_link_order.txt`、`Python/ShellcodeRDI.py`、`Python/ConvertToShellcode.py`、`README.md`、`LICENSE` | 其他语言的转换脚本、C# 实现、工程文件 |
| `transacted_hollowing/` | `main.cpp`、`transacted_file.cpp/.h`、`delete_pending_file.cpp/.h`、`hollowing_parts.cpp/.h`、`kernel32_undoc.h`、`ntddk.h`、`pe_hdrs_helper.cpp/.h`、`util.cpp/.h`、`CMakeLists.txt`、`README.md`、`LICENSE` | 构建产物与 IDE 配置 |

选取原则：只保留理解各类注入机制、关键 API 序列与检测对比所必需的源码与说明；预编译二进制、演示动画、示例载荷、IDE 工程未保存。

## 与拆解注释、主文的对应

| 上游目录 | 对应拆解注释 | 主文小节 |
| --- | --- | --- |
| `sRDI/` | [拆解注释/sRDI-反射加载Shellcode转换.md](../拆解注释/sRDI-反射加载Shellcode转换.md) | 第 4 节 |
| `ReflectiveDLLInjection/` | [拆解注释/ReflectiveDLLInjection-反射加载器.md](../拆解注释/ReflectiveDLLInjection-反射加载器.md) | 第 4 节 |
| `donut/` | [拆解注释/donut-壳代码与CLR载入.md](../拆解注释/donut-壳代码与CLR载入.md) | 第 5 节 |
| `COFFLoader/` | [拆解注释/COFFLoader-BOF加载与重定位.md](../拆解注释/COFFLoader-BOF加载与重定位.md) | 第 5 节 |
| `ProcessInjection/` | [拆解注释/ProcessInjection-五种注入CSharp实现.md](../拆解注释/ProcessInjection-五种注入CSharp实现.md) | 第 2 节 |
| `process_ghosting/`、`transacted_hollowing/`、`herpaderping/` | [拆解注释/进程幽灵化-hollowing家族.md](../拆解注释/进程幽灵化-hollowing家族.md) | 第 3 节 |

## 校验

- `SHA256SUMS.txt` 由 Python `hashlib.sha256` 生成，每行为 `sha256值  相对路径`（相对本目录），共 87 行：86 个上游文件 + 本目录自写的 `README.md`；清单不包含自身。
- 在本目录可用 `sha256sum -c SHA256SUMS.txt` 或在仓库根目录用 Python 逐行重算核对；本库合入前复验全部一致。
- 单文件最大为 `transacted_hollowing/ntddk.h` 与 `process_ghosting/ntddk.h` 一类的结构定义头文件，均远小于 5 MB。

## 许可提示

八份许可原文均随目录保留、未翻译、未改写。其中 `ProcessInjection/` 为 GPL-3.0，`sRDI/` 为含多段条款的组合许可，`COFFLoader/`、`ReflectiveDLLInjection/` 为 BSD 风格条款；任何再利用请先阅读各目录许可原文。本库仅作静态学习归档，未编译或运行其中任何代码。
