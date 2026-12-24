# 上游原文说明

本目录保存专题 [内核回调与驱动检测](../README.md) 引用的公开上游文本。原文未作改动，另页中文注释与行号对照见 [拆解注释/](../拆解注释/)。

## 一、已归档来源

| 子目录 | 上游仓库 | 固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- | --- |
| [MicrosoftDocs-windows-driver-docs-ddi/](MicrosoftDocs-windows-driver-docs-ddi/) | <https://github.com/MicrosoftDocs/windows-driver-docs-ddi> | `7515063cea4c9e98db6a92986c5b4ddb0463fd16` | 文档 `LICENSE` 为 CC BY 4.0；代码 `LICENSE-CODE` 为 MIT | `wdk-ddi-src/content/ntddk/` 下进程、线程、映像通知例程及 `PS_CREATE_NOTIFY_INFO`、`IMAGE_INFO`、`IMAGE_INFO_EX` 共 16 篇；`wdk-ddi-src/content/fltkernel/` 下 `FltRegisterFilter`、`FltStartFiltering`、`FltUnregisterFilter`、`FLT_REGISTRATION`、`FLT_OPERATION_REGISTRATION`、pre/post 回调、实例安装与卸载回调共 9 篇；两份许可文件 |
| [MicrosoftDocs-sdk-api/](MicrosoftDocs-sdk-api/) | <https://github.com/MicrosoftDocs/sdk-api> | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 `LICENSE` 为 CC BY 4.0；代码 `LICENSE-CODE` 为 MIT | `sdk-api-src/content/evntrace/` 下 `EnableTraceEx2`、`StartTraceW`、`OpenTraceW`、`ProcessTrace`、`ControlTraceW`、`CloseTrace` 共 6 篇；两份许可文件 |
| [Windows-driver-samples/](Windows-driver-samples/) | <https://github.com/microsoft/Windows-driver-samples> | `bc620750290b6bd463a8168ade5e54255ab9cac7` | Microsoft Public License（MS-PL），根目录 `LICENSE` | `filesys/miniFilter/minispy/` 的 `README.md`、`filter/RegistrationData.c`、`filter/minispy.c`、`filter/mspyKern.h`、`filter/mspyLib.c`、`inc/minispy.h`；`general/obcallback/` 的 `README.md`、`driver/callback.c`、`driver/tdriver.c`、`driver/shared.h`；`LICENSE` |
| [EtwTiViewer/](EtwTiViewer/) | <https://github.com/adanto/EtwTiViewer> | `0edc7e2ac174e5c354c45c3c4bef404f757b9891` | MIT，`LICENSE`（Copyright (c) 2026 Adrian Anton） | `LICENSE`、`README.md`、`EtwTiDriver/EtwTiDriver.c`、`EtwTiDriver/EtwTiShared.h`、`EtwTiViewer/EtwConsumer.cpp`、`EtwTiViewer/EtwConsumer.h` |

说明：

- Microsoft 文档仓库根目录同时放了两份许可：`LICENSE`（CC BY 4.0，适用于文档正文）与 `LICENSE-CODE`（MIT，适用于示例代码）。本目录两份原样保留。
- `EtwTiViewer/EtwTiDriver/EtwTiDriver.c` 文件头注释称驱动通过延迟到 IOCTL 的 `EtwRegister` 订阅 ETW-TI；同仓库 `EtwTiViewer/EtwConsumer.h` 的注释与 `EtwConsumer.cpp` 的实现则表明 `EtwRegister` 只把驱动注册为提供程序（provider），ETW-TI 事件由用户态实时会话消费。本库按代码本身描述，差异见 [拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md](../拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)。
- `EtwTiViewer/README.md` 提到的“修改目标进程 `EPROCESS->Protection` 为 0x31 后由用户态会话订阅 ETW-TI”属于上游作者的自述方法，本库未编译、未运行、未验证。

## 二、仅登记、未复制正文的来源

| 上游 | 固定提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| <https://github.com/repnz/etw-providers-docs> | `d5f68e8acda5da154ab44e405b610dd8c2ba1164` | 仓库无 `LICENSE` 文件，许可不明 | 在来源说明与拆解注释中登记 URL；ETW-TI 清单文件 `Manifests-Win10-17134/18990/Microsoft-Windows-Threat-Intelligence.xml` 未复制，事件 Task 与 Keyword 位定义仅在 [拆解注释/04](../拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) 中转述 `EtwConsumer.cpp` 内的对照表，并标注为“上游作者依据该清单整理、本库未核对官方清单” |
| fluxsec.red 的 ETW-TI 用户态消费者文章（<https://fluxsec.red/>） | 无 Git 提交 | 网页文章未核实许可 | 仅在来源说明登记，正文未复制 |
| <https://github.com/0xflux/Sanctum> | 未固定（未取得副本） | 未核实许可，未取得副本 | 仅在来源说明登记 |

## 三、未保存的范围

- 未复制 `.git`、编译产物（`.sys`、`.exe`、`.pdb`、`.obj`、`.lib`）、Visual Studio 解决方案与工程文件（`.sln`、`.vcxproj`、`.inf` 等）、测试脚本与安装脚本。
- 未复制与专题无关的其它样例和文档；未复制超过 5 MB 的单文件（本次所选文件最大为 `minispy.c`，38,170 字节）。
- 未保存任何真实凭据、证书或个人信息。

## 四、取得方式与校验

- 取得日期：2026-12-20。方式：`git clone --depth 1 <仓库地址>` 取得浅克隆工作副本，提交号由 `git rev-parse HEAD` 记录；许可文件与选定文件从克隆目录复制到本目录，未携带 `.git`。
- `SHA256SUMS.txt` 列出本目录下 52 个上游文件的 SHA-256，路径相对本目录。校验：在本目录执行 `sha256sum -c SHA256SUMS.txt`，52 项全部返回 `OK`。
- 体量：52 个上游文件合计 442,019 字节。

## 五、与注释的对应

| 拆解注释 | 主要绑定的上游文件 |
| --- | --- |
| [01-进程与映像通知回调-文档对照.md](../拆解注释/01-进程与映像通知回调-文档对照.md) | `MicrosoftDocs-windows-driver-docs-ddi/wdk-ddi-src/content/ntddk/` 下各 Ps* 与结构体文档 |
| [02-obcallback-句柄保护回调.md](../拆解注释/02-obcallback-句柄保护回调.md) | `Windows-driver-samples/general/obcallback/driver/callback.c`、`tdriver.c` |
| [03-minispy-微过滤器注册与回调.md](../拆解注释/03-minispy-微过滤器注册与回调.md) | `Windows-driver-samples/filesys/miniFilter/minispy/filter/RegistrationData.c`、`minispy.c`、`mspyKern.h` 与 fltkernel 文档 |
| [04-EtwTiViewer-ETW-TI消费与驱动转发.md](../拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) | `EtwTiViewer/EtwTiViewer/EtwConsumer.cpp`、`EtwTiDriver/EtwTiDriver.c`、`EtwTiShared.h` 与 evntrace 文档 |

<!-- kb-navigation:start -->

- [EtwTiViewer/](EtwTiViewer/README.md)
- [MicrosoftDocs-sdk-api/](MicrosoftDocs-sdk-api/)
- [MicrosoftDocs-windows-driver-docs-ddi/](MicrosoftDocs-windows-driver-docs-ddi/)
- [Windows-driver-samples/](Windows-driver-samples/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
