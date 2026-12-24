# 上游原文说明（R-DEEP-158 ATM、保险柜锁具与自助终端机制拆解）

本目录归档四个开源项目的源码与许可原件，用于 CEN/XFS CDM 出钞与防拆互锁、PIN Pad 明文 PIN 边界与 ISO 9564 Format 0、CCID `SecurePINVerify`/`SecurePINModify`、HSM 密钥层级与 PIN 转换、USB 转串口枚举面的静态核对。**GPL/AGPL/LGPL/BSD 等非 MIT 材料独立归档，不并入自写 MIT 内容。** 逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定 commit、许可与文件清单

### 1. ATM-XFS-Simulator（MIT）

- 仓库：<https://github.com/0xbassiouny1337/ATM-XFS-Simulator>
- 固定 commit：`4d7c50d410a7619cc42f3e52d89fb217acd78472`
- 取得时间：2026-12-24
- 许可：MIT（[LICENSE](ATM-XFS-Simulator/LICENSE)）。注意：上游 LICENSE 原文版权行为占位文本 `Copyright (c) 2026 <YOUR NAME OR HANDLE>`，本库原样保留，不擅自填写权利人姓名。
- 适用条件与局限：这是教学型闭环路模拟器，非生产 XFS SP 实现；目录名虽为 `xfs3x`，部分接口与常量来自教学简化（如 `xfs_cdm.h` 自带注释声明 `WFSCDMDISPENSE` 为 SIMPLIFIED），错误码数值与真实 CWA 规范需对照厂商正式 CWA 文本（写卡时核对）。`pin_firmware.cpp` 的 ISO-0 组块格式真实但 `eppEncrypt` 是教学用 XOR+`0x11` 假加密且 PIN/PAN/PEK 为硬编码演示值，正文引用时已明确警示。模拟器自身仅绑定回环地址；本库只静态归档源码，不编译运行。
- 文件：[atm_native/atm.cpp](ATM-XFS-Simulator/atm_native/atm.cpp)、[xfs3x/include/xfs_cdm.h](ATM-XFS-Simulator/xfs3x/include/xfs_cdm.h)、[xfs3x/src/sp_cdm.cpp](ATM-XFS-Simulator/xfs3x/src/sp_cdm.cpp)、[xfs3x/src/cdm_firmware.cpp](ATM-XFS-Simulator/xfs3x/src/cdm_firmware.cpp)、[xfs3x/src/pin_firmware.cpp](ATM-XFS-Simulator/xfs3x/src/pin_firmware.cpp)。

### 2. jPOS（AGPL-3.0，非 MIT）

- 仓库：<https://github.com/jpos/jPOS>
- 固定 commit：`c81f47daa6b5fce11d9b3d3c91fd4985167a122b`
- 取得时间：2026-12-24
- 许可：GNU Affero General Public License v3（AGPL-3.0，[LICENSE](jpos/LICENSE)）。**独立归档，不并入自写 MIT 内容。**
- 文件：[SMAdapter.java](jpos/jpos/src/main/java/org/jpos/security/SMAdapter.java)（ZMK/ZPK/TMK/TPK/TAK/PVK/CVK/BDK 定义，`encryptPIN`/`translatePIN` 接口与明文 PIN 安全告警）、[BaseSMAdapter.java](jpos/jpos/src/main/java/org/jpos/security/BaseSMAdapter.java)（安全模块适配器基类与 `NameRegistrar` 注册）、[EncryptedPIN.java](jpos/jpos/src/main/java/org/jpos/security/EncryptedPIN.java)（PIN 块、格式号与账号关联，`dump` 输出 `<pin-block>` 十六进制的日志泄露面）。

### 3. ccid（LGPL-2.1，非 MIT）

- 仓库：<https://github.com/LudovicRousseau/ccid>
- 固定 commit：`45509529f2fdf33d6de420fede9d03a38bd34bb9`
- 取得时间：2026-12-24
- 许可：GNU Lesser General Public License v2.1（LGPL-2.1，[COPYING](ccid/COPYING)）。**独立归档，不并入自写 MIT 内容。**（源码具体文件若头部另有声明，以文件头为准。）
- 文件：[src/commands.c](ccid/src/commands.c)（`SecurePINVerify`/`SecurePINModify` 组帧、`ulDataLength` 与 19 字节头长一致性检查、`bEntryValidationCondition` 与 `bNumberMessage` 修正）、[src/ccid.h](ccid/src/ccid.h)（`PC_to_RDR_Secure = 0x69` 等 USB CCID 命令常量）、[examples/scardcontrol.c](ccid/examples/scardcontrol.c)（`PIN_VERIFY_STRUCTURE` 调用示例与 `bEntryValidationCondition` 位标志注释；文件内自带「非测试工具」提示，本库只读摘录不执行）。

### 4. pyserial（BSD-3-Clause，非 MIT）

- 仓库：<https://github.com/pyserial/pyserial>
- 固定 commit：`a5c48d445fbc1943d4fabf8d9090a50fda3172fd`
- 取得时间：2026-12-24
- 许可：BSD 3-Clause（[LICENSE.txt](pyserial/LICENSE.txt)）。**独立归档，不并入自写 MIT 内容。**
- 文件：[list_ports_common.py](pyserial/serial/tools/list_ports_common.py)（`ListPortInfo` 的 `vid`、`pid`、`serial_number`、`location`、`interface` 等字段与 `usb_info()`）、[list_ports_linux.py](pyserial/serial/tools/list_ports_linux.py)（Linux 下从 sysfs/udev 读取 USB VID/PID/序列号生成端口信息）。

## 未取得的上游原件说明

机械/电子保险柜锁具厂商维修手册全文、UL 768 标准正文与 ISO 9564 / CWA 16926（XFS）正式收费规范正文**未在本批取得**（厂商站点手册 PDF 需客户端动态加载或未公开直链，UL 768 与 ISO/CWA 正式文本为收费版权文件）。主文档对锁具双控/超时/审计条款与 UL 768 具体参数只作边界性说明并标注「上游原文未取得」与「写卡时核对」，不编造条款数值或页码。
