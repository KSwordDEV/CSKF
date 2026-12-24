# 上游原文归档说明

本目录保存“终端篡改与驱动滥用”专题的公开上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[拆解注释](../拆解注释/) 与 [检测映射](../检测映射.md) 的行号引用。取得日期统一记为 **2026-12-20**；只做静态阅读与源码分析，未编译、未运行、未加载驱动、未实测。

## 1. 来源、固定提交与许可

| 来源 | 仓库地址 | 固定提交 | 许可与依据 | 保存范围（相对本目录） |
| --- | --- | --- | --- | --- |
| KDU | https://github.com/hfiref0x/KDU | `0827d72e2dd0dad314d6a95f520320ec283178e4` | MIT；保存 `KDU/LICENSE.txt` | `KDU/LICENSE.txt`、`KDU/README.md`、`KDU/Help/providers.md`、`KDU/Source/Hamakaze/kduprov.h`、`KDU/Source/Hamakaze/kduprov.cpp`、`KDU/Source/Hamakaze/sup.cpp`、`KDU/Source/Hamakaze/main.cpp`、`KDU/Source/Hamakaze/idrv/rtcore.cpp`、`KDU/Source/Hamakaze/idrv/dell.cpp` |
| EDRSandblast | https://github.com/wavestone-cdt/EDRSandblast | `0710fad92dbcdf373ed30c536b99012fcd46dbcc` | CC BY 4.0；仓库根目录无独立 `LICENSE` 文件，许可声明在 `EDRSandblast/README.md:807-809`（“Licence”小节：CC BY 4.0），另存本目录自行编写的 `EDRSandblast/LICENSE-NOTE.txt` 摘录该声明与定位 | `EDRSandblast/README.md`、`EDRSandblast/EDRSandblast/Utils/DriverOps.c`、`EDRSandblast/EDRSandblast/Drivers/DriverRTCore.c`、`EDRSandblast/EDRSandblast/Drivers/DriverDBUtil.c`、`EDRSandblast/EDRSandblast/LSASSProtectionBypass/RunAsPPL.c`、`EDRSandblast/EDRSandblast/Includes/KernelMemoryPrimitives.h` |
| LOLDrivers | https://github.com/magicsword-io/LOLDrivers | `59c904e1c3f7b6cc4bc600e96950f980a91bd8c5` | Apache-2.0；保存 `LOLDrivers/LICENSE` | `LOLDrivers/LICENSE`、`LOLDrivers/README.md`、`LOLDrivers/docs/indicator-safety.md`、`LOLDrivers/yaml/a4eabc75-edf6-4b74-9a24-6a26187adabf.yaml`、`LOLDrivers/yaml/275c80c5-a67c-4536-b29e-4e481242cb01.yaml`、`LOLDrivers/yaml/0567c6c4-282f-406f-9369-7f876b899c25.yaml`、`LOLDrivers/yaml/e5f12b82-8d07-474e-9587-8c7b3714d60c.yaml` |
| MicrosoftDocs/win32（Win32-docs） | https://github.com/MicrosoftDocs/win32 | `bc82a65f74ef2c4f2f44a43d7db5f7cfebfdc3583` | CC BY 4.0；保存 `Win32-docs/LICENSE` | 原路径 `desktop-src/Services/` 下的 13 篇文档，平铺保存为 `Win32-docs/<文件名>.md`：`protecting-anti-malware-services-.md`、`service-control-manager.md`、`database-of-installed-services.md`、`service-control-requests.md`、`service-security-and-access-rights.md`、`modifying-the-dacl-for-a-service.md`、`service-changes-for-windows-vista.md`、`service-status-transitions.md`、`scm-handles.md`、`controlling-a-service-using-sc.md`、`stopping-a-service.md`、`querying-a-service-s-configuration.md`、`changing-a-service-configuration.md` |
| MicrosoftDocs/sdk-api（sdk-api） | https://github.com/MicrosoftDocs/sdk-api | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0（`sdk-api/LICENSE`）；代码样例 MIT（`sdk-api/LICENSE-CODE`） | 原路径 `sdk-api-src/content/winsvc/` 下的 5 篇文档：`sdk-api/ns-winsvc-service_launch_protected_info.md`、`sdk-api/nf-winsvc-changeserviceconfig2w.md`、`sdk-api/nf-winsvc-queryserviceconfig2w.md`、`sdk-api/nf-winsvc-controlservice.md`、`sdk-api/nf-winsvc-controlserviceexw.md`，以及 `sdk-api/LICENSE`、`sdk-api/LICENSE-CODE` |

文件总数：本目录含有 **43 个上游文件**（含各来源的 `LICENSE`、README/文档与选取源码）、1 个本地出处说明 `EDRSandblast/LICENSE-NOTE.txt`，以及 `README.md`、`SHA256SUMS.txt`。43 个上游文件均列入校验清单；本地说明与清单文件不列入。

## 2. 未复制、只登记 URL 的来源

| 来源 | 地址 / 固定提交 | 许可情况 | 处理方式 |
| --- | --- | --- | --- |
| Backstab | https://github.com/Yaxser/Backstab；固定提交 `ed1fd61beb995a83cb359f216ab297e01b985339` | 在该提交的文件树中未发现 `LICENSE`/`COPYING` 文件 | 只在 [来源说明](../../../../参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md) 登记 URL、提交与 README 机理摘要；本目录不保存源码正文 |
| Terminator | https://github.com/ZeroMemoryEx/Terminator；固定提交 `a844482c947f29c345c3bfd333958d09bdd789fc` | 在该提交的文件树中未发现 `LICENSE`/`COPYING` 文件 | 只在 [来源说明](../../../../参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md) 登记 URL、提交与 README 机理摘要；本目录不保存源码正文 |
| Microsoft recommended driver block rules | https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/design/microsoft-recommended-driver-block-rules；网页 `ms.date` 为 `2026-05-01T00:00:00Z`，无 Git 提交 | 未检索到明确的内容许可声明 | 只在 [来源说明](../../../../参考资料/来源说明/红队与对抗/终端篡改与驱动滥用.md) 登记 URL 与静态阅读摘要；本目录不保存页面正文 |
| 上游 README 中引用的外部博客、检测规则链接、LOLDrivers `Detection[]`/`Resources[]` 指向的仓库 | 以已归档文件中出现的链接为准 | 各有其自身许可，未逐一确认 | 只作为已归档文件的引用文本保留，未单独抓取正文或复制外部样本 |

## 3. 选取与排除范围

- **选取原则**：与以下四条主线直接相关：SCM 服务控制与安全描述符、受保护反恶意软件服务/PPL、漏洞驱动加载与 IOCTL 读写原语、LOLDrivers 指标/规则契约与四类样本记录。仅复制为行号注释和检测分析所需的文件，不保存完整仓库。
- **KDU**：选取驱动服务注册/加载/卸载和 RTCore、Dell DBUtil 驱动实现，以及 README 与 providers 帮助页；其余 `Source/Shared`、`Source/Hamakaze` 中未直接引用的模块、构建文件和二进制未复制。
- **EDRSandblast**：选取驱动服务安装/枚举、RTCore 与 DBUtil 读写原语、内核内存原语头、RunAsPPL 和说明全貌的 README；其余用户态钩子、其他驱动与回调移除模块未复制。README 中引用的博客与外部资源未单独抓取。
- **LOLDrivers**：只选 4 个与专题直接对应的 YAML（Dell `DBUtil_2_3.sys`、MSI `RTCore64.sys`、Process Explorer `procexp.Sys`、Zemana `zam64.sys`），以及 `indicator-safety.md`、README 与 LICENSE；其余 YAML、脚本、生成文件和站点工程未复制。
- **Win32-docs / sdk-api**：只选服务控制管理、保护服务与 winsvc API 参考；其余 API 族、示例工程、二进制与站点构建文件未复制。
- **统一排除**：`.git/`、编译产物、二进制/驱动样本本体、>.git 数据、超过 5 MB 的单文件、真实凭据、个人数据、未确认许可的外部正文。没有保存任何驱动样本二进制；YAML 中的哈希、URL、样本元数据是公开目录文本，不应被当作可执行样本。
- **本地补写**：`EDRSandblast/LICENSE-NOTE.txt` 是本目录自行编写的许可出处说明，不属于上游文件，未纳入 `SHA256SUMS.txt`；本 README 为归档索引，也不纳入。

## 4. 取得与校验

- **取得方式**：各仓库经浅克隆（`git clone --depth 1`）或 `raw.githubusercontent.com` 固定路径取得，按上述提交核对后只复制选中文件；原仓库目录不打包。取得日期记为 2026-12-20。
- **最大文件**：已归档上游文件中最大者为 `LOLDrivers/yaml/275c80c5-a67c-4536-b29e-4e481242cb01.yaml`（289,601 字节），所有文件均小于 5 MB。
- **SHA-256 清单**：`SHA256SUMS.txt` 覆盖全部 43 个上游文件，格式为 `sha256sum` 标准两空格格式。校验方式：

```bash
cd 知识库/检测响应/终端检测机制深挖/终端篡改与驱动滥用/上游原文
sha256sum -c SHA256SUMS.txt
```

- **校验结果**：43 行全部为 `OK`，`sha256sum -c` 退出码 0（最近一次在 2026-12-21 核对）。`EDRSandblast/LICENSE-NOTE.txt`、本 README 与 `SHA256SUMS.txt` 自身不在清单中；清单校验只需重跑上述命令，失败项按固定提交重新核对。
- **许可文件的完整性**：KDU 的 `LICENSE.txt`、LOLDrivers 的 `LICENSE`、Win32-docs 与 sdk-api 的 `LICENSE`/`LICENSE-CODE` 均随文件保存。EDRSandblast 仓库根目录没有独立许可文件，故以 README 声明为依据并保存 `LICENSE-NOTE.txt`；该声明为 CC BY 4.0。Backstab、Terminator 与 Microsoft Learn 页面未复制正文，详见来源说明。

## 5. 与拆解注释、检测映射的对应

| 本目录来源 | 对应拆解与检测文档 | 重点对应点 |
| --- | --- | --- |
| KDU（`KDU/`） | [KDU-服务加载与漏洞驱动IOCTL链注释.md](../拆解注释/KDU-服务加载与漏洞驱动IOCTL链注释.md) | `sup.cpp:825-924` 服务项字段；`sup.cpp:937-1083` 加载/卸载入口；`kduprov.cpp` 驱动加载与请求结构；`idrv/rtcore.cpp`、`idrv/dell.cpp` 驱动处理 |
| EDRSandblast（`EDRSandblast/`） | [EDRSandblast-内存原语与PPL保护字段注释.md](../拆解注释/EDRSandblast-内存原语与PPL保护字段注释.md) | `DriverOps.c` 服务安装/枚举；`DriverRTCore.c`、`DriverDBUtil.c` 设备与 IOCTL；`RunAsPPL.c` 保护字段写入；`README.md:199-222` ETW-TI 段 |
| LOLDrivers（`LOLDrivers/`） | [LOLDrivers-指标安全边界与样本记录对照.md](../拆解注释/LOLDrivers-指标安全边界与样本记录对照.md) | `indicator-safety.md:126-153` 规则契约；4 个 YAML 的身份字段、哈希、Commands、Detection/Resources 与 HVCI 字段 |
| Win32-docs、sdk-api（`Win32-docs/`、`sdk-api/`） | [Microsoft-服务保护与SCM文档摘注.md](../拆解注释/Microsoft-服务保护与SCM文档摘注.md) | 受保护反恶意服务/ELAM（`protecting-anti-malware-services-.md`）、SCM 数据库/控制请求/DACL、`SERVICE_LAUNCH_PROTECTED_INFO` 与错误码 |
| 以上全部 | [检测映射.md](../检测映射.md) | Sysmon/System/Security/ETW 观测点、Sigma/YARA/Suricata 方向、覆盖条件、盲区与隔离验证设计；所有实测项均为空 |

## 6. 边界声明

- 所有上游文件保持原样，未修改原文；本专题的补写、拆解与检测判断在正文中单独成文。
- 未执行任何上游脚本、构建命令、载荷、驱动加载、IOCTL、服务停止、注册表或安全描述符修改。
- 未保存真实凭据、个人数据、二进制驱动样本；YAML 中的样本哈希只用于检测研究对照。
- 本机实测：无。若需在隔离环境复现检测，先读 [检测映射.md](../检测映射.md) 第 8 节的验证设计；本专题未运行其中任何步骤。

<!-- kb-navigation:start -->

- [EDRSandblast/](EDRSandblast/README.md)
- [KDU/](KDU/README.md)
- [LOLDrivers/](LOLDrivers/README.md)
- [Win32-docs/](Win32-docs/)
- [sdk-api/](sdk-api/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
