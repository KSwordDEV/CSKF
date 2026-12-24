# BLE 智能锁与密码锁（R-DEEP-143）

- 服务：BLE 智能锁配对/GATT 特征枚举与自有电子密码锁键盘时序记录、机械锁芯等级核对 ｜ 端口：无 IP 端口（BLE GATT over L2CAP；电子密码锁为人机键盘） ｜ 动作：BLE 扫描/配对/断开、GATT 服务与特征枚举、只读读取与授权配置备份、键盘输入间隔记录与统计、锁芯等级对照 ｜ 工具：`bluetoothctl`（BlueZ 5.87）、`gatttool`（BlueZ 5.87，已弃用但可用）、`btmon`、`python3` ｜ 适用系统与版本：Linux + BlueZ 5.87（文档核对，本机无蓝牙适配器）；电子密码锁时序采集需符合授权的计时设备 ｜ 前提：仅限自有或书面授权锁具与隔离测试门；不进行未授权开锁、绕过或对第三方门禁的测试；所有写配置先备份原值并准备恢复原凭据/机械复位方案 ｜ 占位符：`<TIMEOUT_SEC>`、`<LOCK_MAC>`、`<ADAPTER>`、`<ADDR_TYPE>`、`<HANDLE>`、`<HEX_VALUE>`、`<UUID>`、`<CAPTURE_FILE>`、`<TIMING_LOG>` ｜ 证据状态：文档核对

## BLE 扫描、配对与 GATT 枚举

`bluetoothctl --version`
条件：首次使用或更换系统后，需要确认 BlueZ/bluetoothctl 版本与命令语法时使用。
作用：打印客户端版本；本卡按 BlueZ 5.87 文档核对，其他版本子命令可能不同。
`bluetoothctl --timeout <TIMEOUT_SEC> scan le`
条件：授权适配器可用且只需发现自有 BLE 锁的广播时使用。
作用：限时 LE 扫描；结束后用 `devices` 查看结果，避免长期收集无关广播。
`bluetoothctl --timeout <TIMEOUT_SEC> devices`
条件：扫描结束后需要列出缓存中的设备地址与名称时使用。
作用：输出地址与广播名称；BLE 智能锁可能使用随机地址，需在 `info` 中核对地址类型。
`bluetoothctl --timeout <TIMEOUT_SEC> info <LOCK_MAC>`
条件：已从列表获得目标地址，需要查看 RSSI、Paired、Trusted、Connected 与 UUID 时使用。
作用：读取设备属性；地址变化或未广播时旧地址可能不可用。
`bluetoothctl --timeout <TIMEOUT_SEC> pair <LOCK_MAC>`
条件：仅对自有锁具、且已记录原配对/管理员凭据并确认可恢复时使用。
作用：发起配对；可能消耗一次性配对窗口或改变锁的绑定状态，测试后按「恢复原凭据」处理。
`bluetoothctl --timeout <TIMEOUT_SEC> connect <LOCK_MAC>`
条件：仅连接自有/授权锁具且目标正在广播时使用。
作用：建立连接；未配对、地址类型不匹配或已被其他主机连接时失败。
`gatttool -i <ADAPTER> -b <LOCK_MAC> -t <ADDR_TYPE> --primary`
条件：已确认适配器与地址类型（`public`/`random`），需要列出 Primary Service 时使用。
作用：连接并输出服务 Handle 范围与 UUID；地址类型错误通常连接失败或超时。
`gatttool -i <ADAPTER> -b <LOCK_MAC> -t <ADDR_TYPE> --characteristics`
条件：已获取服务范围，需要查看 Characteristic 的 Handle、属性与 UUID 时使用。
作用：输出特征声明；据此确定后续 `--char-read`/`--char-write-req` 的 Handle。
`gatttool -i <ADAPTER> -b <LOCK_MAC> -t <ADDR_TYPE> --char-read -a <HANDLE>`
条件：已枚举 Handle 且只需读取当前 Characteristic 值（先确认属性允许读）时使用。
作用：发送 GATT Read 并以十六进制显示；需要认证/加密的特征返回权限或认证错误。
`gatttool -i <ADAPTER> -b <LOCK_MAC> -t <ADDR_TYPE> --char-write-req -a <HANDLE> -n <HEX_VALUE>`
条件：仅对自有锁具、已确认属性可写、已备份原值且已准备恢复原凭据时使用。
作用：发送带响应 Write Request；写入可能改动锁配置/绑定/管理员码，执行前确认 `<HEX_VALUE>` 含义与回滚方式。
`btmon -w <CAPTURE_FILE>`
条件：需要记录自有锁具测试期间的 HCI 日志以核对连接、配对与 GATT 时序时使用。
作用：把 HCI 事件写入抓包文件；抓包可能含地址与配对数据，按敏感信息保存并在测试后清理。
`bluetoothctl --timeout <TIMEOUT_SEC> disconnect <LOCK_MAC>`
条件：测试完成或需要释放连接以重新枚举时使用。
作用：断开目标；完成后核对 `info` 的 Connected 状态。
`bluetoothctl --timeout <TIMEOUT_SEC> remove <LOCK_MAC>`
条件：测试结束、需要清除测试主机上的临时配对/绑定缓存时使用。
作用：移除本机保存的配对信息；不会自动恢复锁端绑定，锁端恢复按后文执行。

## BLE 智能锁 GATT 配置拆解模板

测试前把锁厂公开的 GATT 表与实测枚举结果对齐，记录到自有测试表（不写入真实凭据）：

| 字段 | 记录内容 | 核对要点 |
| --- | --- | --- |
| Service UUID | `<SERVICE_UUID>`（如锁服务/电池/OTA/配网服务） | 区分标准 GATT 服务与厂商自定义 128-bit UUID |
| Characteristic | `<CHAR_UUID>`、`<HANDLE>`、properties | `read`/`write`/`write-no-response`/`notify` 决定读写方式 |
| 安全要求 | 明文可读 / 需配对 / 需绑定加密 / 需管理员认证 | 未认证可写特征优先视为高风险配置缺陷 |
| 当前值备份 | 原值十六进制或厂商 App 导出配置 | 写入前必须备份，记录恢复命令或 App 路径 |
| 写入影响 | 绑定键、管理员 PIN、开锁策略、日志/OTA 状态 | 区分可逆配置与一次性/永久变更 |
| 恢复方式 | 厂商 App 恢复 / 锁体重置按钮 / 机械复位 | 测试前确认门仍可从内侧正常开启，不破坏逃生功能 |

示例判断：若某自定义特征在未绑定主机上允许 `write` 并改变开锁策略，属于授权评估要记录的问题；只读测试不应写入该特征。若特征仅在绑定加密后可读，先核对 `pair`/绑定流程与恢复方案，再决定是否继续。

## 电子密码锁键盘时序记录与分析

仅对自有锁具，使用授权计时设备（如电流探头/示波器或经批准的采集工具）记录按键事件时间戳，每行一个单调时间戳（秒），写入 `<TIMING_LOG>`；不要用本卡对第三方锁具构造开锁利用。

`python3 -c "import sys; t=[float(x) for x in open(sys.argv[1]) if x.strip()]; d=[b-a for a,b in zip(t,t[1:])]; print('\n'.join(f'{x:.6f}' for x in d))" <TIMING_LOG>`
条件：已有授权采集的按键时间戳文件、仅用于分析自有锁具按键间隔分布时使用。
作用：计算相邻时间戳差值并逐行打印；用于对照输入序列观察按键间隔是否有可区分模式。
`python3 -c "import sys,statistics as s; t=[float(x) for x in open(sys.argv[1]) if x.strip()]; d=[b-a for a,b in zip(t,t[1:])]; print('n',len(d),'min',min(d),'median',s.median(d),'max',max(d))" <TIMING_LOG>`
条件：需要快速查看间隔样本数量、最小值、中位数与最大值时使用。
作用：输出统计量；样本量太小或环境节拍/电源噪声会影响结果，结论需重复采集验证。

时序结论只用于评估自有锁具的侧信道风险（如固定节拍、按键扫描轮询、错误处理耗时差异），不能把单次样本当作普适结论；涉及真实门禁的风险评估应另行授权并记录环境、固件版本与采样方法。

## 机械锁芯与锁具等级核对（ANSI/BHMA A156）

以下标准名称与分级按公开目录/产品资料归纳，**未取得标准全文**；引用具体条款、测试项与等级前需核对标准原文或认证证书：

| 标准 | 常见范围 | 核对要点 |
| --- | --- | --- |
| ANSI/BHMA A156.2 | 球型/圆柱锁（bored and preassembled locks and latches） | 按使用场景核对 Grade 与测试项；室内门与出入口要求不同 |
| ANSI/BHMA A156.5 | 锁芯与输入装置（cylinders and input devices） | 锁芯钻孔/防撬/钥匙系统；机械复位指恢复原锁芯弹子/钥匙或更换回原锁芯 |
| ANSI/BHMA A156.13 | 插芯锁（mortise locks and latches） | 商用门常用；核对锁体、锁舌与 Grade 标识 |
| ANSI/BHMA A156.25 | 电动锁闭装置（electrified locking devices） | 断电状态、逃生/消防联动与故障安全/故障闭合；测试不得破坏逃生功能 |
| ANSI/BHMA A156.30 | 高安全锁芯（high security cylinders） | 防钻/防撬/防复制等增强项；以标准原文与证书核对 |

Grade 1/2/3 的级别含义与测试项目随标准而异；不要只凭外壳标识判定等级，应核对认证标签、证书编号与标准版本。测试自有机械锁时不得破坏门体或消防/逃生结构；拆装锁芯后必须按原钥匙重新装回或换回原锁芯，并验证门内外均可正常启闭。

## 恢复原凭据与机械复位

1. **测试前备份**：记录原管理员 PIN、用户 PIN/指纹/卡片绑定关系（只记索引，不记明文凭据）、原手机绑定、锁固件版本、GATT 原值、门禁控制器配置与授权方恢复流程；确认锁的本地重置按钮/电池仓位置。
2. **BLE 锁恢复**：测试结束先 `disconnect`/`remove <LOCK_MAC>` 清理测试主机绑定；用厂商 App 或锁体按键恢复管理员 PIN 与用户凭据备份；恢复原手机绑定并验证原凭据可开锁；必要时按手册执行本地恢复出厂后重新录入原凭据，并核对时间/日志/网络配置。
3. **电子密码锁恢复**：恢复原管理员码与用户码，删除测试期间新增的临时码与一次性码；核对自动锁死/错误计数/防拆状态是否复位；更换测试电池并确认低电提示正常。
4. **机械复位**：若拆装锁芯或更换弹子，按原钥匙重新配回原弹子/装回原锁芯，润滑并测试钥匙全程顺畅；若使用临时锁芯，换回原锁芯并核对外侧饰盖/防钻片复位；确认门锁、逃生把手与消防联动未被改动。
5. **无法恢复时**：立即停止测试并书面报告授权方，保留备份与现场状态；不得用「再写一次配置」或反复重置掩盖问题，必要时由授权方更换锁具或重新发卡。

## 预期输出与失败分支

- BLE 正常时 `info` 显示 Paired/Connected 状态，`--primary`/`--characteristics` 输出 UUID/Handle；`gatttool` 读写返回十六进制值或明确错误码。
- `No default controller available`/`Index list with 0 items`：无适配器或未直通；检查 `bluetoothctl list`、`btmgmt info` 与 USB。
- `connect` 超时/`Device not available`：未广播、随机地址变化、已被其他主机连接或地址类型错误；重新短时扫描核对。
- `Insufficient Authentication`/`Request Not Supported`：特征需配对/加密/管理员认证或不支持写；不要反复强写，先核对 GATT 表与授权。
- `pair` 失败或要求输入 PIN：锁端配对窗口过期、已有绑定或需要管理员确认；停止重试，避免耗尽配对窗口或触发防暴力锁定。
- 时序分析样本异常：采样率不足、时间戳非单调、环境噪声或按键抖动；增加重复采集与控制环境，不得据此下结论。
- 锁具无法回连/原凭据失效/门无法正常启闭：立即停止并执行上述恢复步骤；无法恢复时上报，不继续写入或拆装。

## 对应检测观测

- 锁具/网关日志：BLE 连接与配对事件、GATT 写入记录、管理员认证失败、临时码/PIN 变更、重置与防拆事件；自有锁具可通过厂商日志或调试接口核对。
- 主机与 BlueZ：`journalctl -u bluetooth`、HCI 抓包（`<CAPTURE_FILE>`）、`bluetoothctl`/`gatttool`/`btmon` 进程与命令行审计；USB 蓝牙适配器热插拔。
- 物理与门禁：测试人员、锁具编号、拆装记录、门禁控制器授权窗口；测试前后核对门状态与逃生功能。
- 数据保护：配对密钥、PIN、指纹模板、HCI 抓包与厂商配置备份属于敏感凭据，按授权加密保存并脱敏报告；日志不记录真实 PIN。
- ATT&CK 技术 ID：写卡时核对（硬件介质/凭据访问映射需按实际场景选择），本文不猜测编号。

## 来源与许可

- 工具文档核对：BlueZ 5.87 `bluetoothctl`/`gatttool`/`btmon` 帮助与既有 [BLE 与 GATT 分析（R-RF-09）](../../../网络流量/无线与射频安全/命令卡/无线命令卡/BLE分析.md) 卡片（本机无蓝牙适配器，2026-12-23/24 文档核对）；`python3` 标准库用法。
- 标准与行业资料：ANSI/BHMA A156.2/A156.5/A156.13/A156.25/A156.30 公开标准目录与产品资料轮廓（全文未取得，条款待核对）；电子密码锁键盘侧信道按公开研究方法归纳，未针对任何第三方产品实测。
- 上游源码：本卡为方法论/配置拆解与命令卡，未归档上游源码；相关门禁机制与卡片源码见同目录 [机制与源码拆解.md](../机制与源码拆解.md)、[机制与源码拆解-MIFARE与DESFire.md](../机制与源码拆解-MIFARE与DESFire.md) 与 [上游原文/README.md](../上游原文/README.md)。
- 许可：BlueZ 为 GPL-2.0；本卡文字与组织采用 MIT。仅用于授权自有锁具、隔离测试门与防御评估；不提供未授权开锁或第三方目标步骤。证据状态：文档核对。
