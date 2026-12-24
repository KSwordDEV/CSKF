# PIV 只读枚举命令卡（R-DEEP-145）

## 1. 标题与范围

本卡对应 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的 R-DEEP-145 行，面向自有测试 PIV 卡提供 PC/SC 与四个证书槽位的只读枚举：只列读卡器、卡名、序列号、CHUID 与公开证书，不验证 PIN、不解锁、不导出私钥、不写对象。数据对象结构与 CAC 差异见 [PIV与CAC数据对象.md](../证件/拆解注释/PIV与CAC数据对象.md)。证据状态：**文档核对**。

服务：PIV/CAC（PC/SC 智能卡） ｜ 端口：本地 PC/SC 读卡器（无网络端口，读卡器 `<READER>`） ｜ 动作：只读枚举读卡器、卡标识、CHUID 与 9A/9C/9D/9E 证书对象 ｜ 工具：`opensc-tool`、`piv-tool`、`pcsc_scan`、`pkcs15-tool` ｜ 适用系统与版本：OpenSC 0.23+ / `pcsc-lite` 2.x，Linux 与 Windows 均需 PC/SC 服务与接触式或 NFC 读卡器 ｜ 前提：仅限自有测试卡、已知授权范围；只读操作，不输入 PIN、不调用 `-A`/`-G`/`-O`/`-C` 写命令 ｜ 占位符：`<READER>` ｜ 证据状态：文档核对

## 2. 机制与材料拆解

[piv-tool.c L77-91](上游原文/OpenSC/src/tools/piv-tool.c#L77-L91) 的 `options[]` 列出只读开关 `--serial`、`-n/--name`、`-r/--reader`、`-s/--send-apdu`、`-v/--verbose`，其余 `-A/--admin`、`-G/--genkey`、`-O/--object`、`-C/--cert` 为写操作，本卡一律不使用。[piv-tool.c L94-108](上游原文/OpenSC/src/tools/piv-tool.c#L94-L108) 的 `option_help[]` 对 `-s` 给出格式约定：

```c
		"Sends an APDU in format AA:BB:CC:DD:EE:FF...",
		"Uses reader number <arg> [0]",
```

[piv-tool.c L674-703](上游原文/OpenSC/src/tools/piv-tool.c#L674-L703) 将冒号分隔十六进制串解析为 APDU、发送并按 `%02X ` 打印响应字节，最后输出 `Received (SW1=0x%02X, SW2=0x%02X)`。

对象 tag 来自 [card-piv.c L673-709](../证件/拆解注释/上游原文/OpenSC/src/libopensc/card-piv.c#L673-L709)：`CHUID` 为 `5F:C1:02`（容器 `3000`），`9A` PIV Auth 证书为 `5F:C1:05`（`0101`），`9C` 签名证书为 `5F:C1:0A`（`0100`），`9D` 密钥管理证书为 `5F:C1:0B`（`0102`），`9E` 卡认证证书为 `5F:C1:01`（`0500`）。[piv_get_data（card-piv.c L3122-3169）](../证件/拆解注释/上游原文/OpenSC/src/libopensc/card-piv.c#L3122-L3169) 把这些 tag 编码为 `5C 03 <tag>` 并以 `GET DATA`（`INS=0xCB, P1=0x3F, P2=0xFF`）发送，因此等价 APDU 为 `00:CB:3F:FF:05:5C:03:<tag>`。`PIV_OBJECT_NEEDS_PIN`（`0x10`）与 `PIV_OBJECT_NEEDS_VCI`（`0x20`）标志见 [card-piv.c L653-659](../证件/拆解注释/上游原文/OpenSC/src/libopensc/card-piv.c#L653-L659)；带这些标志的对象在非接触式或策略收紧时返回 `6982`，不得通过命令绕过。

## 3. 命令单元（同卡连续排布）

`opensc-tool --list-readers`
条件：PC/SC 服务已启动，用于确认读卡器编号与名称，不接触卡内数据。
作用：列出可用读卡器，`<READER>` 取输出中的序号或读卡器名。

`pcsc_scan`
条件：需要观察卡片插入、ATR 与读卡器热插拔时运行，按 `Ctrl+C` 退出。
作用：打印插入事件与 ATR 十六进制串，用于核对卡片是否被 PC/SC 正确识别。

`piv-tool --reader <READER> -n`
条件：已插入自有 PIV 测试卡，仅需识别卡型（如 `PIV-II` / `OpenFIPS201`）。
作用：`-n` 触发 `do_print_name`，输出卡片名称而不改卡内状态。

`piv-tool --reader <READER> --serial`
条件：卡型为 PIV 且允许读取卡序列号。
作用：`--serial` 触发 `do_print_serial`，输出卡片唯一序列号线索。

`piv-tool --reader <READER> -s 00:CB:3F:FF:05:5C:03:5F:C1:02`
条件：默认策略下 CHUID 标志为 `0`，可明文读取。
作用：以 `GET DATA` 取 CHUID（含 FASC-N/GUID 等自报字段），不验证其归属。

`piv-tool --reader <READER> -s 00:CB:3F:FF:05:5C:03:5F:C1:05`
条件：读 9A PIV Authentication 公开证书，默认策略可读。
作用：返回 DER 编码 X.509 证书字节，可用于核对指纹与证书链（Cosign PIV 签名对应同一槽位）。

`piv-tool --reader <READER> -s 00:CB:3F:FF:05:5C:03:5F:C1:0A`
条件：读 9C Digital Signature 公开证书。
作用：返回 `53` 标签包裹的 DER 证书；若返回 `6982` 表示策略/VCI 限制，不重试解锁。

`piv-tool --reader <READER> -s 00:CB:3F:FF:05:5C:03:5F:C1:0B`
条件：读 9D Key Management 公开证书。
作用：返回 `53` 标签包裹的 DER 证书，只读不导出对应私钥。

`piv-tool --reader <READER> -s 00:CB:3F:FF:05:5C:03:5F:C1:01`
条件：读 9E Card Authentication 公开证书；非接触式常无需 PIN。
作用：返回卡片认证证书，用于非接触式门禁/登录场景的证书核对。

`pkcs15-tool --reader <READER> --list-certificates`
条件：OpenSC PKCS#15 模拟层可初始化；不涉及 PIN 输入。
作用：按容器 ID 列出证书对象（`0100`/`0101`/`0102`/`0500`），交叉验证上述 APDU 结果。

## 4. 预期输出与失败分支

`opensc-tool --list-readers` 输出读卡器列表与序号；`pcsc_scan` 输出 `ATR:` 十六进制串；`piv-tool -n` 输出 `PIV-II` 或 `OpenFIPS201` 等卡名；`-s` 输出十六进制响应字节与 `Received (SW1=0x90, SW2=0x00)` 表示成功，响应开头为 `53`（证书/CHUID 的 BER-TLV 标签）。无读卡器或无卡时 `opensc-tool`/`piv-tool` 报错退出（`rc!=0`）；对象不存在或响应标签不符返回 `SW1=0x6A`/`SW2=0x82` 或 `0x88`；策略/VCI/PIN 未满足返回 `Received (SW1=0x69, SW2=0x82)`，属预期拒绝，不继续尝试 PIN 或管理密钥。CAC 卡不适用上述 `GET DATA` 对象 tag，需改用 `INS=0x52` 的 TLV 文件读取流程（见 [PIV与CAC数据对象.md](../证件/拆解注释/PIV与CAC数据对象.md) 第 2.4 节）。

## 5. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| `00:CB:3F:FF:05:5C:03:5F:C1:02` 及 4 个证书 tag 连续出现 | `pcscd` 调试 APDU 行、`piv-tool -v` 日志；Windows `Microsoft-Windows-SmartCard/Card` 的插入/ATR 事件 | 正常登录、PKCS#11 证书选择、Cosign PIV 签名均读取 9A 证书；连续读取对象本身不等于凭证窃取，须结合进程与授权上下文 | 写卡时核对 |
| `Received (SW1=0x69, SW2=0x82)` 重试序列 | 应用侧退出码与失败日志；读卡器侧无中央审计字段 | 卡片策略变更、非接触式 VCI 限制、插卡角度不良均产生 `6982` | 写卡时核对 |

核对清单：仅对自有测试卡执行；记录 `<READER>`、卡型、SP 800-73 修订与读卡器型号；不读取 `CHF`/`PI`/`CHFI`（`5FC103`/`5FC109`/`5FC108`）与私钥；命令只在隔离授权环境核对，不针对他人证件或生产门禁卡使用。

## 6. 来源与许可

- 来源项目：`OpenSC/OpenSC`（`src/tools/piv-tool.c`、`COPYING`），<https://github.com/OpenSC/OpenSC>；固定提交 `c86fbc11451738020ad0e9bb3a088df9fc1dd231`；取得时间 2026-12-24；许可 LGPL-2.1-or-later（含 OpenSSL 例外，见 [COPYING](上游原文/OpenSC/COPYING)）。
- 上游原文归档：[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；对象 tag 拆解见 [PIV与CAC数据对象.md](../证件/拆解注释/PIV与CAC数据对象.md) 及其 [上游原文](../证件/拆解注释/上游原文/README.md)。
- 标准依据：FIPS 201-2、NIST SP 800-73（对象与 `GET DATA` 语义）、NIST SP 800-78（密码算法）；标准条款号写卡时核对。
- 适用条件：第三方原文独立归档，不并入自写 MIT 内容；命令卡为项目原创、采用 MIT 许可（见 [本项目自写片段](../../参考资料/来源说明/本项目自写片段.md)），仅限自有测试卡只读核对，不含 PIN 绕过或私钥导出。
- 证据状态：**文档核对**（仅对照固定提交源码核对选项与 APDU，未在 PC/SC 读卡器或实体卡片上运行）。
