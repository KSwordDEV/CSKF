# HSM 与 PKCS#11：上游原文归档说明

取得日期：2026-12-24。本目录保存「HSM 与 PKCS#11」专题选定的 `SoftHSMv2` 2.6.1、`OpenSC` 0.25.0 源码与许可证，供离线核对。文件按上游相对路径原样保存，未改写；单文件均小于 5 MB。校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源总表

| 归档目录 | 上游与固定版本 | 许可依据 | 数量 |
| --- | --- | --- | --- |
| `SoftHSMv2/` | [opendnssec/SoftHSMv2](https://github.com/opendnssec/SoftHSMv2)，标签 `2.6.1`，提交 `7f99bedae002f0dd04ceeb8d86d59fc4a68a69a0` | BSD 2-Clause（`SoftHSMv2/LICENSE`） | 1 许可 + 4 源码 |
| `OpenSC/` | [OpenSC/OpenSC](https://github.com/OpenSC/OpenSC)，标签 `0.25.0`，提交 `67986eda93a3a359a897f0b0be97f4315dde8d42` | LGPL-2.1（`OpenSC/COPYING`） | 1 许可 + 3 源码 |

数量不计本说明与 `SHA256SUMS.txt`。两个上游均为非 MIT 许可，独立归档，不并入自写 MIT 内容；OpenSC 的 LGPL-2.1 原文随目录保留。

## 文件说明

```text
SoftHSMv2/LICENSE
SoftHSMv2/src/lib/SoftHSM.cpp
SoftHSMv2/src/lib/P11Attributes.cpp
SoftHSMv2/src/lib/session_mgr/SessionManager.cpp
SoftHSMv2/src/lib/slot_mgr/SlotManager.cpp
OpenSC/COPYING
OpenSC/src/tools/pkcs11-tool.c
OpenSC/src/pkcs11/slot.c
OpenSC/src/pkcs11/pkcs11-display.c
```

- `SoftHSM.cpp`：`C_Initialize`/`C_Finalize`、`C_GetInfo` 与 `C_GetSlotList`、`C_OpenSession`、`C_Login`、`C_CreateObject`、`C_DestroyObject`、`C_GetAttributeValue`、`C_FindObjects*`、`C_GenerateKeyPair` 等 PKCS#11 入口，配置加载、对象存储与并发模型。
- `P11Attributes.cpp`：属性读取/更新与敏感、可提取判定；`retrieve()` 按 PKCS#11 2.40 表 10 在 `CKA_SENSITIVE` 或不可提取时返回 `CKR_ATTRIBUTE_SENSITIVE` 并置 `CK_UNAVAILABLE_INFORMATION`。
- `SessionManager.cpp`：会话数组/句柄分配、`CKF_SERIAL_SESSION` 检查、只读会话与 SO 登录互斥、最后一个会话关闭时登出。
- `SlotManager.cpp`：槽位加载、令牌存在性与槽位枚举。
- `pkcs11-tool.c`：OpenSC 的 PKCS#11 检查工具，含 `--show-info`、`--list-slots`、`--list-mechanisms`、`--list-objects`、`--login`/`--login-type`、`--pin`、`--private`、`--extractable`/`--never-extractable` 等选项。
- `slot.c`、`pkcs11-display.c`：OpenSC 的虚拟槽位初始化/查找与属性/对象类型显示。

## 排除范围与版本差异

- 未复制两个仓库的测试、构建脚本、文档站点、硬件驱动与第三方子模块；未复制任何真实 PIN、密钥、令牌数据库或生产配置。
- SoftHSMv2 2.6.1 的 `pkcs11.h` 声明 `CRYPTOKI_VERSION_MAJOR/MINOR` 为 `2/40`；OpenSC 0.25.0 同时导出 `CK_FUNCTION_LIST_3_0` 与 `C_GetInterfaceList`/`C_GetInterface`。专题正文按各自源码标注，不把 OpenSC 的 3.0 接口能力外推到 SoftHSM。
- `SoftHSM.cpp` 体积较大（355,424 字节），保留是为了核对入口函数与配置加载顺序；专题正文只引用其中相关行号。
- 校验方式：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，逐行比对 9 个文件。
