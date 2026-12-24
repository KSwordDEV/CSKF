# UWB 测距与定位安全：IEEE 802.15.4z、FiRa MAC/UCI 与 ToF/TDoA/AoA（R-DEEP-051）

证据状态：静态摘录

本文整理超宽带（UWB）测距与定位在物理层与 MAC/UCI 配置层的机制与攻击前提，覆盖 IEEE 802.15.4z IR-UWB 脉冲无线电与加扰时间戳序列（STS）、FiRa MAC/UCI 会话与测距参数、ToF（TWR 双向测距）/TDoA（到达时间差）/AoA（到达角）三类定位手段，以及中继转发、测距缩短与测距放大的物理前提和可观测边界。本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 R-DEEP-051 行，补足 BLE/Zigbee/Matter 之外的定位物理层视角。

证据状态说明：`静态摘录` 仅指 2026-12-24 浅克隆并归档的两个开源项目源码与常量定义（Google `pica` UWB/FiRa UCI 空间仿真器、`thotro/arduino-dw1000` DW1000 驱动与测距实现）的可离线复核内容。IEEE 802.15.4-2020、IEEE 802.15.4z-2020 与 FiRa Consortium Core/MAC 规范全文未归档，规范条款名与协议时序中的未归档部分按公开摘要补充并明确标「写卡时核对」；未进行真实 UWB 射频收发或中继台架实测。归档清单与哈希见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 1. 范围、术语与边界

- 覆盖频段/PHY 概念：UWB 脉冲无线电（IR-UWB）在超宽频谱上以极短脉冲工作；IEEE 802.15.4z-2020 对 HRP（High-Rate Pulse，高数据率脉冲）UWB 物理层做增强，引入 BPRF（基础脉冲重复频率）/HPRF（高脉冲重复频率）配置与 STS（Scrambled Timestamp Sequence，加扰时间戳序列）用于抗时序篡改的距离边界保护。
- 术语说明：待办行写有「IEEE 802.15.4z HRPP/IR-UWB」。公开标准与开源代码中的主术语是 **HRP UWB / IR-UWB**（及 BPRF/HPRF）；`HRPP` 若指特定厂商或文献中的 HRP 测距配置缩写，其精确定义写卡时对照 IEEE 802.15.4z-2020 条款号核对，本文不编造 `HRPP` 标准章节号。
- FiRa 层：FiRa Consortium 基于 IEEE 802.15.4z 制定 UWB 测距 Profile 与设备间控制接口规范，Android 等生态通过 UCI（UWB Command Interface，UWB 命令接口）配置会话、下发 MAC/PHY 参数并接收测距结果通知（NTF）。`google/pica` 正是实现该 UCI 接口的空间仿真器，可直接核对其 TLV 参数与默认值。
- 对照参考边界：本地归档的 `arduino-dw1000` 面向 DW1000 芯片（IEEE 802.15.4-2011 代 HRP UWB，**不支持 802.15.4z STS**）。它用于核对传统未加扰时间戳 TWR 的计算链路与可篡改点，不能把它的寄存器行为当作 802.15.4z STS 芯片的行为。
- 安全边界：所有中继/测距放大分析仅限授权屏蔽室、有线衰减耦合台架或数字空间仿真器（如 `pica` 本地仿真）原理核对；不对真实门禁、车钥匙（PKES）、支付终端或第三方定位系统进行中继或干扰测试。
- 相邻链接：UWB 接收机 USB/串口或 IQ 前端的通用采样与回放边界参见 [SDR接收.md](../../无线与射频安全/命令卡/无线命令卡/SDR接收.md)（R-RF-14）。

## 2. 物理层基础：IR-UWB、码片速率与调度时间单位

### 2.1 499.2 MHz 基本码片速率与 RSTU

`pica` 的 [ranging.rs](上游原文/pica/src/ranging.rs) 第 25–29 行直接给出 IEEE 802.15.4z 基本码片速率与测距调度时间单位（RSTU，Ranging Scheduling Time Unit）常量：

> /// IEEE 802.15.4z fundamental UWB chipping rate (`499.2 MHz`).（第 25 行注释原文）
> `pub const CHIPS_PER_MS: u64 = 499_200;`（第 26 行）
> /// UWB chips per Ranging Scheduling Time Unit (`1 RSTU = 416 chips ≈ 0.833 µs`).（第 27 行注释原文）
> `pub const CHIPS_PER_RSTU: u64 = 416;`（第 28 行）
> `pub const RSTU_PER_MS: u64 = CHIPS_PER_MS / CHIPS_PER_RSTU;`（第 29 行）

由这三行可直接计算：

- 码片周期为 `1 / 499.2 MHz ≈ 2.003 ns`；对应电磁波在真空中传播距离约 `0.6 m`（光速约 `3×10^8 m/s` × `2.003 ns`）。因此码片级时间精度本身不等于厘米级测距精度——实际测距精度来自窄脉冲首径相关峰的精细时延估计、插值和多次测量，而不是把 1 个码片当作距离分辨率极限。
- `1 RSTU = 416 chips`，按 499.2 MHz 折算为 `416 / 499200 ms = 1 / 1200 ms ≈ 0.8333 µs`。RSTU 是 UCI 中表达时隙长度、跳时（hopping slot）或测距调度参数的时间刻度；在 UCI 配置或协议日志中读到以 RSTU 计的数字时，不能误当成毫秒或秒。

### 2.2 传统 DW1000 时间戳分辨率（用于对照 ToF 误差来源）

在未使用 STS 的 DW1000 参考实现 [DW1000Time.h](上游原文/arduino-dw1000/src/DW1000Time.h) 第 45–56 行给出寄存器时间戳刻度：

> `// Each bit in a timestamp counts for a period of approx. 15.65ps`（第 47 行注释）
> `static constexpr float TIME_RES = 0.000015650040064103f;`（第 48 行，单位 µs）
> `static constexpr float DISTANCE_OF_RADIO = 0.0046917639786159f;`（第 52 行，单时间单位对应米数）
> `static constexpr uint8_t LENGTH_TIMESTAMP = 5;`（第 56 行，40-bit 时间戳占 5 字节）

要点：每时间戳刻度约 15.65 ps，乘光速后单程距离约 4.69 mm（`DISTANCE_OF_RADIO` 常量）。这解释了为何时钟晶振频偏（ppm）在数十到数百微秒的帧间隔内累积的时钟误差会被放大为厘米至分米级距离偏差；也是 TWR 使用「回复间隔差」抵消晶振偏差的根本原因（见第 4.1 节公式）。

## 3. STS 与 FiRa MAC / UCI 配置机制

### 3.1 STS（加扰时间戳序列）的作用与配置项

STS 的核心目的（公开 802.15.4z 标准摘要 + 本页源码配置项交叉核对）是把接收机用于计算到达时间戳的那段信号序列，从攻击者可任意复制/提前构造的普通同步前导，变为由共享密钥和会话/帧上下文派生的伪随机序列。攻击者若不知道 STS 密钥或无法预测下一帧的 STS 比特/相位，就无法轻易伪造一个「合法且更早到达」的 STS 片段来压缩测得的飞行时间。

在 `pica` 的 [app_config.rs](上游原文/pica/src/app_config.rs) 中，UCI `AppConfigTlvType` 默认值表（第 136–310 行）展示了 FiRa 会话中与测距调度和 STS 直接相关的配置键：

- `AppConfigTlvType::ChannelNumber`（第 136 行）：默认 `ChannelNumber9`（`app_config.rs:52` 第 52 行 `DEFAULT_CHANNEL_NUMBER: uci::ChannelNumber = uci::ChannelNumber::ChannelNumber9`）。UWB 常用信道号如 Channel 9 的具体中心频率/带宽 MHz 值按 IEEE 802.15.4z 表核对（写卡时核对）。
- `AppConfigTlvType::StsIndex`（第 148 行）与 `AppConfigTlvType::StsConfig`（第 197–198 行）：默认 STS 配置为 `StsConfig::Static`（`app_config.rs:51` `const DEFAULT_STS_CONFIG: uci::StsConfig = uci::StsConfig::Static;`）。
- 前导与脉冲参数：`PreambleCodeIndex`（第 160 行）、`PreambleDuration`（第 229–230 行，默认 `PreambleDuration::Duration64Symbols`）、`PrfMode`（第 245–246 行，默认 `PrfMode::BprfMode`）、`BprfPhrDataRate`（第 301–302 行，默认 `DataRate850k`）。
- STS 细化参数：`StaticStsIv`（第 273 行）、`NumberOfStsSegments`（第 277 行）和 `StsLength`（第 309–310 行，默认 `StsLength::Length64Symbols`）。这对应 802.15.4z STS 在帧中分段、每段长度与初始向量（IV）的可配置性——`Static` STS 与 `StaticStsIv` 强调固定参数，适用于互操作测试或特定模式，若 IV/索引长期不变且被攻击者观测累积，重放窗口控制必须结合 STS Index 单调推进机制。

STS Index 变更的副作用在 [session_config.rs](上游原文/pica/src/device/session_config.rs) 中有明确代码体现：

- 第 183–186 行：检查 `cmd` 的配置列表中是否包含 `cfg_id == AppConfigTlvType::StsIndex`，若是则置 `resets_ccc_sts`。
- 第 266–267 行：`if resets_ccc_sts { session.ccc_last_sts_index_used = None; }` —— 更新 `StsIndex` 会清空记录的上次已用 CCC STS 索引，避免继续用旧索引上下文解释后续测距。

### 3.2 FiRa UCI 会话、多播控制端与子会话密钥

FiRa UCI 会话生命周期（OPEN_SESSION / SET_APP_CONFIG / START_RANGING / STOP_RANGING / CLOSE_SESSION 等命令名按 UCI 规范通用命名概述，具体 opcode 数值写卡时核对）在 `pica` 会话管理代码里可看到核心约束：

- 多播与控制端列表：`session_config.rs` 第 409–460 行处理 `UpdateMulticastListAction`：`AddControlee`/`RemoveControlee`（第 410–411 行）更新控制端列表并重算 `controlee_status`（第 390、403 行字段名）；同时支持带短期会话子密钥添加控制端的动作（第 428 行 `AddControleeWithShortSubSessionKey`、第 447 行 `AddControleeWithExtendedSubSessionKey`），并区分短 MAC 地址（ShortAddress，2 字节）与扩展 MAC 地址（ExtendedAddress，8 字节）的 TWR 测量结构（`ranging.rs:57-59` `enum TwoWayRangingMeasurement { Short(...), Extended(...) }`）。
- 密钥与索引不匹配的表现：会话虽处于活动状态，但对端 STS 密钥、子会话密钥或当前 STS 索引不一致时，PHY 无法通过 STS 校验得到可信首径时间戳，UCI 上报的测距结果状态字段会返回非成功状态（如超时/失败码），而不是有效的距离值。第 6 节的 `status` 字段正是判读这一点的第一入口。
- `RangingTimeStruct`（`app_config.rs:241–242`）默认 `RangingTimeStruct::BlockBasedScheduling`（块式调度）：测距按块（Block）→ 轮（Round）→ 时隙（Slot）组织；控制器需在 `START_RANGING` 前确认所有参与设备在测距块/时隙上的对齐参数一致，否则表现为部分参与者成功、部分参与者 `RangingRxTimeout`（超时状态枚举见 `ranging.rs:123/138` `uci::Status::RangingRxTimeout`）。

## 4. ToF / TDoA / AoA 定位机制与公式核对

### 4.1 ToF 与双向测距（SS-TWR / DS-TWR）

单向 ToF（单程飞行时间）在未知收发双方钟差时不可直接用接收时间减发送时间：1 ns 时钟差对应约 30 cm 距离误差。双向测距（Two-Way Ranging，TWR）用同一方或双方自时钟的时间间隔相减消去钟差：

- 在 `arduino-dw1000` 中，TWR 状态机交换三类短 MAC 测距消息与初始化帧：[DW1000Ranging.cpp](上游原文/arduino-dw1000/src/DW1000Ranging.cpp) 消息类型判定（第 388 行检查 `POLL_ACK`、`POLL`、`RANGE`），发端通过 `DW1000.getTransmitTimestamp(...)` 记录发送时刻（第 404 行 `timePollSent`、第 423 行 `timeRangeSent`），收端通过 `DW1000.getReceiveTimestamp(...)` 记录接收时刻（第 543 行 `timePollReceived`、第 574 行 `timeRangeReceived`），并支持显式回复延迟配置 `setReplyTime`（第 305 行 `_replyDelayTimeUS = replyDelayTimeUs`）。
- 该实现选用非对称双边双向测距（asymmetric double-sided TWR，`computeRangeAsymmetric`，第 941–948 行）：

> `DW1000Time round1 = (myDistantDevice->timePollAckReceived-myDistantDevice->timePollSent).wrap();`（第 943 行）
> `DW1000Time reply1 = (myDistantDevice->timePollAckSent-myDistantDevice->timePollReceived).wrap();`（第 944 行）
> `DW1000Time round2 = (myDistantDevice->timeRangeReceived-myDistantDevice->timePollAckSent).wrap();`（第 945 行）
> `DW1000Time reply2 = (myDistantDevice->timeRangeSent-myDistantDevice->timePollAckReceived).wrap();`（第 946 行）
> `myTOF->setTimestamp((round1*round2-reply1*reply2)/(round1+round2+reply1+reply2));`（第 948 行）

  第 948 行的代数式用双方往返间隔 `round` 与应答处理间隔 `reply` 组合出纯传播时间，降低了单方晶振误差对方程的线性放大（注释第 942 行也写明 `more computation intense, less error prone`）。计算后 `myTOF.getAsMeters()` 转为米（第 588 行），可选一维滤波（第 590–595 行 `_useRangeFilter` 与 `_rangeFilterValue`，默认第 52–53 行 `_useRangeFilter = false`、`_rangeFilterValue = 15`）后写入 `setRange`（第 598 行），同时记录 `setRXPower`（接收功率）、`setFPPower`（首径功率，第 600 行）与 `setQuality`（接收质量，第 601 行）。

- 观测重点：首径功率（First Path Power）与总接收功率（RX Power）的比值反映信道首径显著程度。非视距（NLOS）遮挡或前导污染下首径功率下降、距离正偏；若攻击者转发信号或注入伪早到信号，首径/总功率比、FP 索引和 RX 质量会偏离纯多径特征。`pica` 仿真器中 RSSI 字段也有编码常量可核对：[ranging.rs](上游原文/pica/src/ranging.rs) 第 46–47 行注释 `// -50 dBm in UCI's unsigned Q7.1 (-dBm * 2) RSSI encoding.` 与 `const DEFAULT_RSSI: u8 = 100;`，即 UCI RSSI 采用无符号 Q7.1（数值为 `-dBm × 2`）编码。

### 4.2 DL-TDoA（下行到达时间差）

DL-TDoA（Downlink TDoA）让多个锚点（Anchor）在同步/协调的时间基准上发送带时间戳的测距消息，标签端只接收（不发射或极少发射），通过计算不同锚点信号的到达时间差（`T_i - T_j`）解双曲线交点求位置。对照普通 TWR 的差异是：TDoA 的关键误差源变成了**锚点间时钟同步误差**、**锚点位置误差**和**接收端对首径到达时刻的判别一致性**；锚点几何构型（基线长度与标签所在位置相对几何分布，即 GDOP）差时，微小 TDoA 误差被放大为大位置误差。

本地归档的 [dl_tdoa.rs](上游原文/pica/src/dl_tdoa.rs) 第 37–55 行给出 UCI DL-TDoA 的默认参数：

> `const DEFAULT_DL_TDOA_TX_TIMESTAMP_CONF: uci::DlTdoaTxTimestampConf`（第 46 行声明）字段含 `timestamp_type: uci::DlTdoaTxTimestampType::CommonTimeBase`（第 47 行，公共时间基准）与 `timestamp_length: uci::DlTdoaTimestampLength::SixtyFourBit`（第 48 行，64 位时间戳长度）：
> `const DEFAULT_DL_TDOA_RANGING_METHOD: uci::DlTdoaRangingMethod = uci::DlTdoaRangingMethod::DsTwr;`（第 50 行）
> `const DEFAULT_DL_TDOA_ANCHOR_CFO: uci::DlTdoaAnchorCfo = uci::DlTdoaAnchorCfo::AnchorCfoIncluded;`（第 52 行，携带锚点载波频偏 CFO）

第 37–38 行注释说明活动测距轮上限 `DT_ANCHOR_MAX_ACTIVE_RR` / `DT_TAG_MAX_ACTIVE_RR` 与 4-bit 计数字段（16 轮中非当前轮最多 15 个）的关系；第 58–60 行定义锚点位置 `DlTdoaAnchorLocation` 可为 `Wgs84(uci::Wgs84Location)`（经纬度大地坐标）或 `Relative(uci::RelativeLocation)`（局部相对坐标）。对防御核对而言：

- `CommonTimeBase` 强调时间戳基于统一时间基准；如果攻击者向标签注入伪造的锚点位置或伪造公共时间基准下的 TX 时间戳，标签自身收到的到达时刻（RX 本地时间戳）虽真实，解算坐标仍会被拉向攻击者设定的假锚点几何中心。
- `AnchorCfoIncluded` 表示消息携带锚点 CFO 校正信息：频率源偏差若被伪造或温度漂移异常，会传导到距离差估计中。评估 TDoA 时必须把「锚点坐标与锚点时间源完整性」和「标签射频测量」分开核查。

### 4.3 AoA / PDoA（到达角）与角度上报字段

AoA 通过阵列天线或多天线相位差（PDoA，Phase Difference of Arrival）估计来波方向；多径环境下非直达径叠加会造成相位差偏移，产生角度抖动或固定偏置。`pica` 的 `ranging.rs` 第 31–43 行给出了 UCI 角度结果编码与配置映射的直接实现：

> `const fn degrees_to_q9_7(deg: i16) -> i16 { deg.saturating_mul(128) }`（第 31–33 行，Q9.7 定点角度编码：1° = 128 个单位）
> `pub fn encode_aoa(measurement: RangingMeasurement, req: uci::AoaResultReq) -> (u16, u8, u16, u8)`（第 35 行）
> `uci::AoaResultReq::AoaDisabled => (0, 0, 0, 0),`（第 39 行）
> `uci::AoaResultReq::AoaEnabled => (azimuth, 100, elevation, 100),`（第 40 行）
> `uci::AoaResultReq::AoaEnabledAzimuthOnly => (azimuth, 100, 0, 0),`（第 41 行）
> `uci::AoaResultReq::AoaEnabledElevationOnly => (0, 0, elevation, 100),`（第 42 行）

这段静态摘录还给出两个对实验判读非常重要的边界：

1. `AoaResultReq` 控制上报哪些角度分量（关、全开、仅方位角、仅俯仰角），未启用的分量直接置 `0`，角度为 `0` 不一定代表真实来波正前方（必须同时看 `AoaResultReq` 配置）。
2. `pica` 仿真器返回元组中的第 2、第 4 个值（对应角度质量/置信度字段）被**硬编码为 `100`**（第 40–42 行字面量 `100`）。在真实硬件中该值应反映测角质量；在 `pica` 仿真里质量恒定 100，因此**不能用仿真器输出的置信度恒高来推断真实环境中的抗多径/抗欺骗能力**。

## 5. 中继、测距放大与测距缩短的前提

### 5.1 中继转发（Wormhole / Relay）为什么对传统 TWR 有效

距离边界（Distance Bounding）测距的安全假设是「攻击者不能让信号传播得比光速更快，且不能在不可信间隔里替合法一方作答」。但经典 TWR 只测量往返时间与：

1. 物理层转发链：攻击者在合法标签附近接收测距请求帧，经放大/下变频-上变频/数字再生（解码重调制）后低延迟转发给远处的锚点，再把应答转发回来。若只做模拟直放，转发延迟通常只有几十至几百纳秒，等效引入数米至数十米距离偏差；若做存储再生，还伴随协议处理延迟，容易被响应超时窗口排除，除非调整合法协议允许的回复窗口（如 `replyDelayTimeUs` 上限）。
2. 缺少物理层到达时间认证时的纯报文伪造：在 [DW1000Ranging.cpp](上游原文/arduino-dw1000/src/DW1000Ranging.cpp) 第 580–582 行，发起方计算的 ToF 中有三个时间戳是**直接从对端回复帧载荷的字节流解析出来的**：

> `myDistantDevice->timePollSent.setTimestamp(data+SHORT_MAC_LEN+4+17*i);`（第 580 行）
> `myDistantDevice->timePollAckReceived.setTimestamp(data+SHORT_MAC_LEN+9+17*i);`（第 581 行）
> `myDistantDevice->timeRangeSent.setTimestamp(data+SHORT_MAC_LEN+14+17*i);`（第 582 行）

  随后第 586 行把这组来自远端报文的数据喂给 `computeRangeAsymmetric` 并在第 588 行 `myTOF.getAsMeters()` 转成距离写入 `setRange`。虽然 MAC 帧有硬件 FCS（帧校验序列）保证比特传输完整性，**但 FCS 不提供消息来源认证**：任何能构造合法帧格式、短地址与消息序号 `data[...]` 的发射源（未开启 STS 验证时）都可以自行编造 `timePollSent`、`timePollAckReceived`、`timeRangeSent` 字段，直接代入第 948 行公式改变算出的距离。这就是「测距缩短」和「测距放大」在传统未认证 TWR 上无需破解射频编码也能成立的代码级原因。

### 5.2 距离缩短 vs 距离放大：前提与后果区分

- 距离缩短（distance reduction，让远处设备显得更近）：
  - 前提：加速应答回路（降低 `reply`）、转发时抵消协议固定延迟，或在未认证报文里篡改对端时间戳字段使 `reply` 变小/负向补偿。若篡改 `round` 与 `reply` 使第 948 行分子增大或分母减小，也会推高 `TOF`（即放大距离）；反之让算出的 ToF 变小即为缩短。
  - 典型影响面：距离准入类系统（门禁区距、车辆无感进入信任圈、近场配对距离门限）误判「目标就在附近」。防御方不能仅检查坐标距离值，应核对 PHY 时间戳来源（STS 保护）与回复时间窗口分布。
- 测距放大 / 位置拉远（distance inflation / ranging amplification，让设备显得更远或位置被推离）：
  - 前提：在传播路径上引入额外固定或时变延迟（有源延迟转发、干扰导致接收端只锁住较晚的相关峰旁瓣、NLOS 遮挡诱导首径能量下降使接收机选择后径），或在未认证回复载荷里让 `round` 相对 `reply` 组合偏大。
  - 典型影响面：室内定位标签的位置被推向某个锚点反方向或边界外（触发越界告警）、多锚点定位解不一致导致定位引擎不断重选锚点组合、RTLS（实时定位系统）资产跟踪出现跳点与滞留假轨迹。
  - 误报边界（极易混淆，必须写入核对清单）：真实金属/人体遮挡造成的 NLOS 正偏差通常表现为**距离偏大且方差变大、首径功率 FP Power 相对 RX Power 降低、非首径信道能量上升**；而低延迟相干欺骗/精确时间戳篡改可在首径功率比值保持正常甚至更高的情况下产生稳定距离偏移。单纯设「距离跳变告警」会把人员走过遮挡、货架移动或机器人转弯引起的 NLOS 变化大量误报为攻击。
- 802.15.4z STS 对上述两类问题的约束边界（公开标准机制说明，写卡时核对芯片实现）：STS 保护的是**用于计算距离的首径相关时间戳所对应的那段序列真实性**，使攻击者难以在不改变 STS 比特对齐的前提下伪造「更早的合法首径」。但 STS 本身不能阻止能量级压制干扰（Jamming）让链路完全失败，也不能单独保证上层 UCI 下发的锚点坐标、会话参数或弱静态 STS 配置本身可信。

## 6. 检测观测与核对清单

### 6.1 信号、UCI/日志字段与误报边界

| 观测面 | 信号 / 字段名（代码可核对） | 正常/异常判据 | 主要误报边界与排除方法 |
| --- | --- | --- | --- |
| UCI 测距结果状态 | `status`（`ranging.rs:159-162` 返回 `m.status`；超时值 `uci::Status::RangingRxTimeout` 见第 123/138 行）与 `is_within_bounds`（第 186–188 行 `status == uci::Status::Ok` 加 `is_within_bounds(app_config)` 判断） | 测距失败率、超时比例突然升高；`status` 正常但距离值被边界检查判超界 | 弱覆盖区（标签远离锚点）、信道被大量其他 UWB 会话占用、会话刚启动的前几个测距周期尚未同步完 STS/时隙 |
| 距离与距离滤波 | `distance`（`ranging.rs:165-170` 原样返回 `m.distance`；UCI 距离单位按 UCI 规范核对）、DW1000 `myTOF.getAsMeters()` 与 `setRange`（`DW1000Ranging.cpp:588/598`） | 距离长期偏离物理真值（单向固定正偏或负偏）、跨多锚点距离不自洽、加速度变化与距离变化率不符 | 人体/货架/墙体 NLOS 导致正偏（尤其伴随方差增大）、天线延迟（antenna delay）校准参数未写入或写错型号值、时间戳 40-bit 回绕处理边界（`.wrap()` 计算依赖间隔小于回绕半周期） |
| 信号功率与首径特征 | `setRXPower`、`setFPPower`、`setQuality`（`DW1000Ranging.cpp:597-601`）；UCI RSSI（`ranging.rs:46-52` Q7.1 编码） | FP Power / RX Power 比骤降（NLOS/遮挡）或异常上升且距离不变（直达链路干净）；RSSI 突变伴随距离不变/跳变 | 自动发射功率控制或不同锚点发射功率档位不同、标签姿态变化引起天线方向图增益变化 |
| 会话配置与密钥状态 | `StsConfig`（`Static` 等）、`StsIndex`、`StaticStsIv`（`app_config.rs:197/273`）、`session_config.rs` 中 `ccc_last_sts_index_used` 重置（第 266–267 行）与 `SubSessionKey` 更新事件（第 428/447 行） | 运行中意外重配 `StsIndex`/`ChannelNumber`/`PreambleCodeIndex`、频繁重置 STS 上下文、会话密钥参数被非管理端下发 | 上层设备固件正常重启会话、CCC/车钥匙协议按业务周期主动轮换 STS 索引或子密钥（属于正常安全行为，要看操作发起方身份） |
| AoA 输出 | `encode_aoa` 返回的 `(azimuth, 置信度/质量, elevation, 质量)` 与 `AoaResultReq`（`ranging.rs:35-42`） | 多天线位置固定的设备角度在静止标签下持续大幅摆动，或 AoA 方向与多锚点 TWR 解算方向长期矛盾 | `AoaResultReq` 未启用对应分量时字段恒为 `0`（非真实正前方）；`pica` 仿真置信度恒为 `100`（仿真伪象）；多径强反射与天线罩遮挡 |
| TDoA 锚点基准 | `timestamp_type`（`CommonTimeBase`）、`timestamp_length`（64-bit）、`AnchorCfoIncluded`、`DlTdoaAnchorLocation`（WGS84/Relative，`dl_tdoa.rs:46-60`） | 锚点位置配置被修改、锚点公共时间基准失锁、锚点间 CFO 估计漂移突增 | 锚点 GPSDO/PTP 上游时钟正常切换或失锁保持（holdover）模式、锚点重新勘测坐标后未同步更新所有标签配置 |

### 6.2 主机与物理层辅助日志

- 主机侧：UWB 适配器驱动加载、USB/UART 接口插拔、`pica` 进程或 UCI 控制守护进程的会话打开/配置变更命令记录（`SET_APP_CONFIG` 类写配置动作的发起方 PID/uid）；仅看距离 NTF 无法区分「合法新配置导致的正常测距偏移」与「异常配置篡改」。
- 定位引擎侧：锚点几何矩阵（参与解算的锚点数、GDOP/几何残差、RANSAC/最小二乘剔除记录）与飞控/业务侧位置平滑残差；单一维度越界告警必须与首径功率比、会话 STS 配置版本和锚点心跳时钟状态做时间窗对齐。
- ATT&CK technique ID：UWB 测距中继、STS 配置篡改或距离放大在 ATT&CK Enterprise 中没有已核实的一对一专用技术编号（不要直接把 T1557 Adversary-in-the-Middle 或无线局域网 T1669 当作精确等价映射而不加核对）。ATT&CK ID 统一写 **写卡时核对**，由写规则/卡的维护者对照官方矩阵确定行为分类。

## 7. 授权仿真/台架核对清单（纯防御验证步骤）

1. **基线仿真核对**：在 `pica` 自建会话（固定 `ChannelNumber`、`PreambleCodeIndex` 与测距区间）中记录无遮挡直线真值下的 `distance`、`aoa_azimuth`/`aoa_elevation` 与 `status`；识别出 `pica` 仿真中的固定伪象（如 `encode_aoa` 的质量字段恒为 `100`、`DEFAULT_RSSI` 固定为 `100` 即 -50 dBm Q7.1），在报告中单独注明「仿真器常量」，避免写进通用检测阈值。
2. **传统时间戳链路对照**：在离线代码或屏蔽室有线台架上（自有 DW1000 开发板，不接外部真实门禁/车辆系统）核对 `DW1000Ranging.cpp` 第 580–588 行从远端载荷解析时间戳的路径，确认未认证 TWR 的距离计算输入确实包含远端自报时间；验证天线延迟校准改变量与测距误差之间的线性关系（每个固定延迟单位对应 `DISTANCE_OF_RADIO` 米的单向距离刻度）。
3. **多参数一致性核对模板**：每次测试记录会话 ID、`ChannelNumber`、`StsConfig`、`StsIndex`、`PrfMode`、`PreambleDuration`、各锚点坐标/ID 与测量时间戳，并同步保存 `status` 与首径/接收功率字段；只有具备完整配置上下文后，距离偏移才能与配置变更（如切换 STS 模式、重启会话、换信道）对应起来。

## 8. 来源与许可

- 来源项目 1：`google/pica`（UWB 与 FiRa UCI 空间仿真器），<https://github.com/google/pica>，默认分支浅克隆，固定提交 `e10f57608453b199c45f6863137595e260c1ebd4`；取得时间 2026-12-24；许可 Apache-2.0（[上游原文/pica/LICENSE](上游原文/pica/LICENSE)）。Apache-2.0 上游独立归档，不并入自写 MIT 内容。库内原文：[ranging.rs](上游原文/pica/src/ranging.rs)、[session_config.rs](上游原文/pica/src/device/session_config.rs)、[app_config.rs](上游原文/pica/src/app_config.rs)、[dl_tdoa.rs](上游原文/pica/src/dl_tdoa.rs)。
- 来源项目 2：`thotro/arduino-dw1000`（DW1000 驱动与 TWR 参考实现），<https://github.com/thotro/arduino-dw1000>，默认分支浅克隆，固定提交 `922ca3e227d7e6aecf841e9b0f9c79eb6036c42f`；取得时间 2026-12-24；许可 Apache-2.0（[上游原文/arduino-dw1000/LICENSE.md](上游原文/arduino-dw1000/LICENSE.md)）。Apache-2.0 上游独立归档，不并入自写 MIT 内容。库内原文：[DW1000Ranging.cpp](上游原文/arduino-dw1000/src/DW1000Ranging.cpp)、[DW1000Time.h](上游原文/arduino-dw1000/src/DW1000Time.h)、[DW1000Mac.cpp](上游原文/arduino-dw1000/src/DW1000Mac.cpp)。适用范围仅限无 STS 的传统 UWB 测距对照，不代表 IEEE 802.15.4z STS 芯片内部硬件实现。
- 规范与标准核对说明：IEEE 802.15.4-2020（HRP UWB 基础）与 IEEE 802.15.4z-2020（STS、BPRF/HPRF 增强）标准原文需 IEEE 获取，未下载归档；FiRa Consortium 物理层/MAC/UCI 规范为成员或公开摘要渠道文档，未归档原文。正文中 STS 的密码学保护原理与 UCI 命令名称为公开标准机制概述，具体 STS 密钥派生细节、BPRF/HPRF 帧结构字段、UCI 命令 opcode、距离单位与信道频率表在写代码卡或命令卡时对照官方规范核对（标「写卡时核对」）。
- 自写正文与组织：MIT；适用条件：仅用于隔离仿真、授权屏蔽室/有线台架研究与防御性监测规则开发，不得对第三方距离门禁、无钥匙进入或定位系统实施干扰、中继或伪造信号。
- 证据状态：静态摘录。
