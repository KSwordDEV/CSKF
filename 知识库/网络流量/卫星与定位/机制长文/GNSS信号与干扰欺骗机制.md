# GNSS 信号与干扰/欺骗/转发机制及案例边界（R-DEEP-049）

证据状态：来源报告

本文面向导航授时安全分析、射频异常监测与隔离实验设计，拆解 GPS L1 C/A、Galileo E1 OS（E1-B/E1-C）、北斗 B1I 与 B1C 的信号和导航电文结构，对照 Jamming（压制干扰）、Spoofing（生成式欺骗）与 Meaconing（转发式欺骗）的前提与影响，并把无人机场景的结论收敛到 OWASP Drone Security Cheat Sheet 的防护核对项。本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 R-DEEP-049 行，补齐 RED 扩展二「无线、射频与车联网」单行中仅一笔带过的 GNSS 机制（该行见 RED-HANDOFF 扩展二方向表），同时覆盖 OWASP Drone GPS spoofing 条目在本库的机制落点。

「证据状态：来源报告」含义：信号常量与帧结构来自 2026-12-24 浅克隆的 `gps-sdr-sim`（MIT）和 `gnss-sdr`（GPL-3.0-or-later）上游源码静态核对，OWASP 对策来自库内已归档的 CheatSheetSeries 原文；干扰/欺骗影响、功率量级与接收机行为综合公开研究文献和标准摘要形成来源报告，**未在本机连接天线、屏蔽室或 SDR 发射任何射频信号，未做靶场实测**。标准原文 PDF 未归档，标准具体字段位宽在写代码卡/规则卡时仍需对照官方 ICD 核对。

## 1. 范围与硬性安全边界

- 覆盖信号：GPS L1 C/A（1575.42 MHz，NAV 电文）；Galileo E1 OS（E1-B 数据 + E1-C 导频，I-NAV 电文，另简述 OSNMA 认证概念）；北斗 B1I（1561.098 MHz，D1NAV/D2NAV）与 B1C（1575.42 MHz，B-CNAV1 电文）。
- 覆盖机制：压制式干扰（Jamming，含窄带/扫频/带限噪声）、生成式欺骗（Spoofing）、中继转发欺骗（Meaconing）的信号条件、接收机捕获/跟踪环路影响与下游定位/授时影响。
- 案例边界：仅讨论自有接收机、软件接收机、射频屏蔽室（暗室）、有线衰减传导注入与仿真器闭环；**禁止在开放空间对非合作接收机发射 GPS/北斗/伽利略同频信号**，不给出针对野外无人机或第三方授时系统的实际诱骗航线参数与部署步骤。
- 实验前提占位符：`<CENTER_FREQ_HZ>`、`<SAMPLE_RATE>`、`<SIM_TX_TIME>`、`<RINEX_NAV>`、`<IQ_FILE>`、`<ATTENUATION_DB>`、`<USER>`、`<HOSTNAME>`；示例 IP 仅用回环 `127.0.0.1` 或文档网段 `192.0.2.0/24`。
- 上游原文归档与哈希：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 相邻专题：卫星下行链路 DVB-S2/VSAT 与 CCSDS 属另一专题（R-DEEP-047）；SDR 采样率、ppm 与增益物理层流图核对参见 [SDR 接收与 IQ 采集](../../无线与射频安全/命令卡/无线命令卡/SDR接收.md)（R-RF-14）及 GNU Radio 流图代码卡（R-DEEP-052，落点 `知识库/网络流量/专网与定位/代码卡/GNU_Radio物理层流图.md`）。若相邻并行卡片尚未合入，以各自目录 README 为准。

## 2. 信号与导航电文拆解

### 2.1 GPS L1 C/A 与 NAV 电文

GNSS-SDR 在 [GPS_L1_CA.h](上游原文/gnss-sdr/src/core/system_parameters/GPS_L1_CA.h) 第 34–40、59–67 行给出基础常量（载波 `FREQ1` 在上游 `gnss_frequencies.h:31` 定义为 `1.57542e9` Hz）：

> `constexpr double GPS_L1_FREQ_HZ = FREQ1;`（第 34 行）
> `constexpr double GPS_L1_CA_CODE_RATE_CPS = 1.023e6;`（第 35 行）
> `constexpr double GPS_L1_CA_CODE_LENGTH_CHIPS = 1023.0;`（第 36 行）
> `constexpr double GPS_L1_CA_CODE_PERIOD_S = 0.001;`（第 37 行）
> `constexpr double GPS_L1_CA_BIT_PERIOD_MS = 20U;`（第 40 行）
> `constexpr int32_t GPS_CA_TELEMETRY_RATE_BITS_SECOND = 50;`（第 63 行）

物理层结构由此直接确定：L1 载波 1575.42 MHz 上调制 C/A 码（BPSK(1)，码速率 1.023 Mcps，1023 码片周期 1 ms），导航数据比特速率 50 bps，1 个数据比特持续 20 ms，恰好等于 20 个 C/A 码周期。`gpssim.h` 第 27–36 行定义 `N_SBF = 5`（每帧 5 个子帧）、`N_DWRD_SBF = 10`（每子帧 10 个字）和 `CA_SEQ_LEN = 1023`；一帧 30 s、150 bit，前导码 8 bit 持续 160 ms（`GPS_L1_CA.h:59-62`）。

电文生成在 [gpssim.c](上游原文/gps-sdr-sim/gpssim.c) `eph2sbf`（第 492 行起，函数声明 `@param[out] sbf Array of five sub-frames, 10 long words each`）与子帧拼接函数 `generateNavMsg`（第 1522 行）中完成：`eph2sbf` 提取 `wn`（周数）、`toe`/`toc`、`iode`/`iodc`、轨道根数（`ecc`、`sqrta`、`m0`、`omg0`、`inc0`）、钟差（`af0/af1/af2`）、`tgd` 和 `svhlth` 并打包到子帧 1–3（代码第 596–634 行注释标记 `// Subframe 1`、`// Subframe 2`、`// Subframe 3`），第 634 行注释 `// Subframe 4, page 18` 处理历书页。C/A 伪随机码由 `codegen`（第 134 行）生成。

接收端电文同步不仅依赖前导码，还要靠奇偶校验与 TOW 不变量排除「伪前导对齐」。GNSS-SDR [gps_l1_ca_telemetry_decoder_gs.cc](上游原文/gnss-sdr/src/algorithms/telemetry_decoder/gnuradio_blocks/gps_l1_ca_telemetry_decoder_gs.cc) 第 78–87 行注释说明：

> "IS-GPS-200 provides two invariants to tell such a window from an actual subframe: bits 23 and 24 of words 2 (HOW) and 10 are solved so that the last two parity bits of those words, D29 and D30, are always zero; frames start at multiples of 30 s from the beginning of the week, so the TOW count of the HOW ... and the subframe ID fulfill TOW_count mod 5 == subframe_ID mod 5."

实现代码（第 96–101 行）对应检查 `(how & 3) != 0 || (word_10 & 3) != 0` 和 HOW 中 `tow_count` 与 `subframe_id` 的余数关系。这意味着欺骗源只复制前导码或拼接片段电文时，若未维持字奇偶与 HOW/TOW-子帧号一致，接收机将拒绝同步或报电文校验错误；但完整生成合法奇偶与 HOW 的仿真电文对无认证民用 L1 C/A 接收机仍具有欺骗前提。

### 2.2 Galileo E1 OS（E1-B 数据 / E1-C 导频）

[Galileo_E1.h](上游原文/gnss-sdr/src/core/system_parameters/Galileo_E1.h) 第 34–43、52 行给出 E1 参数：

> `constexpr double GALILEO_E1_CODE_CHIP_RATE_CPS = 1.023e6;`（第 35 行）
> `constexpr double GALILEO_E1_CODE_PERIOD_S = 0.004;`（第 36 行）
> `constexpr double GALILEO_E1_SUB_CARRIER_A_RATE_HZ = 1.023e6;`（第 37 行）
> `constexpr double GALILEO_E1_SUB_CARRIER_B_RATE_HZ = 6.138e6;`（第 38 行）
> `constexpr double GALILEO_E1_B_CODE_LENGTH_CHIPS = 4092.0;`（第 39 行）
> `constexpr double GALILEO_E1_B_SYMBOL_RATE_BPS = 250.0;`（第 40 行）

要点：

1. E1 载波同为 1575.42 MHz，采用 CBOC 复合二进制偏置载波调制（副载波频率 1.023 MHz 与 6.138 MHz），功率分配使部分能量在副载波 b 上；单用纯 GPS 式 BPSK 匹配滤波模型解调会损失能量。
2. E1-B 数据分量码长 4092 chips、码速率 1.023 Mcps，码周期 4 ms（`4092 / 1.023e6 = 0.004 s`），符号率 250 sps（1 个 4 ms 码周期对应 1 个符号）。E1-C 为无数据导频分量，含 25 码片次级码（`GALILEO_E1_C_SECONDARY_CODE = "0011100000001010110110010"`，第 43、52 行），导频通道常用于延长相干积分、提高弱信号跟踪稳定性。
3. 电文为 I-NAV（Also 在 E5b 有 F/NAV 之分；上游 `galileo_telemetry_decoder_gs.cc` 文件头第 3 行称其为 `Galileo unified INAV and FNAV message demodulator`）。I-NAV 包含星历、钟差、ALM、电离层模型、GST（Galileo System Time）与 UTC 转换参数，并带 CRC 校验；CRC 统计在 GNSS-SDR 解码器中通过 `Tlm_CRC_Stats`（上游 `galileo_telemetry_decoder_gs.cc:171-175`，该文件未复制到本地，仅在线核对）统计误帧。I-NAV 页具体位宽与 FEC/解交织参数按 Galileo OS SIS ICD 版本核对（写卡时核对）。
4. Galileo 公开服务提供 OSNMA（Open Service Navigation Message Authentication）机制用于验证广播电文来源而非保密内容；它是「电文密码学认证」，与信号功率/到达方向校验互补，不阻止物理层宽带压制干扰（Jamming）。OSNMA 的具体公钥/残差编码参数不在本批源码内，写卡时核对 Galileo OSNMA ICD。

### 2.3 北斗 B1I 与 B1C

[Beidou_B1I.h](上游原文/gnss-sdr/src/core/system_parameters/Beidou_B1I.h) 第 32–42 行给出 B1I 参数（`FREQ1_BDS` 在上游 `gnss_frequencies.h:43` 定义为 `1.561098e9` Hz，该频率表文件未复制）：

> `constexpr double BEIDOU_B1I_CODE_RATE_CPS = 2.046e6;`（第 33 行）
> `constexpr double BEIDOU_B1I_CODE_LENGTH_CHIPS = 2046.0;`（第 34 行）
> `constexpr double BEIDOU_B1I_CODE_PERIOD_S = 0.001;`（第 35 行）
> `constexpr uint32_t BEIDOU_B1I_PREAMBLE_LENGTH_BITS = 11;`（第 39 行）
> `constexpr int32_t BEIDOU_B1I_SECONDARY_CODE_LENGTH = 20;`（第 41 行）

B1I 载波 1561.098 MHz，码速率 2.046 Mcps（为 L1 C/A 的两倍），码长 2046 chips、周期 1 ms；前导 11 bit，并带 20 位 NH（Neumann–Hoffman）次级码，二次编码影响比特翻转与相干积分长度。B1I 播发 D1NAV（MEO/IGSO 卫星，速率与超帧组织不同于 GEO）与 D2NAV（GEO 卫星），两类电文速率、星历参数有效性和帧周期不同（D1NAV/D2NAV 具体帧比特数与速率按北斗公开服务信号接口控制文件核对，写卡时核对）。

B1C 与 GPS L1、Galileo E1 共享 1575.42 MHz 频点，但信号结构和电文完全不同。[Beidou_B1C.h](上游原文/gnss-sdr/src/core/system_parameters/Beidou_B1C.h) 文件头第 6 行注明参数来源 `Parameter values from BDS-SIS-ICD-B1C-1.0 (2017-12)`，第 29–39 行给出：

> `constexpr double BEIDOU_B1C_CODE_RATE_CPS = 1.023e6;`（第 30 行）
> `constexpr double BEIDOU_B1C_CODE_LENGTH_CHIPS = 10230.0;`（第 31 行）
> `constexpr double BEIDOU_B1C_CODE_PERIOD_S = 0.01;`（第 32 行）
> `constexpr int32_t BEIDOU_B1C_TELEMETRY_RATE_SPS = 100;`（第 36 行）
> `constexpr int32_t BEIDOU_B1C_FRAME_LENGTH_SYMBOLS = 1800;`（第 38 行）
> `constexpr int32_t BEIDOU_B1C_FRAME_PERIOD_S = 18;`（第 39 行）

B1C 码长 10230 chips（10 ms 周期）、数据与导频正交复用并带导频次级码（`BEIDOU_B1C_PILOT_SECONDARY_CODE_LENGTH = 1800`，第 35 行）。电文为 B-CNAV1，[Beidou_CNAV1.h](上游原文/gnss-sdr/src/core/system_parameters/Beidou_CNAV1.h) 第 28–40 行给出帧结构：1800 符号、18 s 帧周期、100 sps、子帧符号数 `72 / 1200 / 528`（合计 1800），交织块 `1728 = 36 × 48` 符号，子帧 2/3 数据位 `600/264` 位，CRC 为 `BEIDOU_CNAV1_CRC_BITS = 24`（24 位），SOH 最小粒度 18 s（`BEIDOU_CNAV1_SOH_LSB_S = 18`）。上游源码文件头标注的 LDPC 编码实现位于 `beidou_cnav1_ldpc.cc`（未复制），因此分析 B1C 误码时不能把 GPS 的逐字奇偶规则套到 B-CNAV1 上。

## 3. Jamming / Spoofing / Meaconing 机制与影响对照

| 维度 | Jamming（压制干扰） | Spoofing（生成式欺骗） | Meaconing（转发式欺骗） |
| --- | --- | --- | --- |
| 信号来源 | 本地振荡器/信号源产生 CW、扫频、chirp 或匹配带限噪声；无需真实星历 | 仿真器或代码生成器合成伪卫星伪码与电文（L1 C/A 用 1023 码/50 bps；B1I 用 2046 码；B1C 用 10230 码 + B-CNAV1） | 天线接收真实卫星下行信号，经低噪放/变频或直放、固定或可变延迟后重发 |
| 必要前提 | 到达目标接收机处的干扰功率超过信号与处理增益可承受门限；距离与视线/遮挡决定作用范围 | 伪码相位、多普勒与比特沿对齐，功率略高于真实信号（公开研究常称 1–数 dB 接管窗口）且不引起 AGC 跳变；电文 HOW/奇偶/CRC 合法 | 有通视转发链路、低延迟放大转发链路（延迟须小于码周期模糊度并避免环路自激）；转发链引入固定群延迟 |
| 捕获与跟踪影响 | 相关峰淹没，C/N0 下降、AGC 电平变化；捕获超时或跟踪 DLL/PLL 失锁，最终 `FIX LOST` | 先诱捕捕获环路再拖引码相位/多普勒（carry-off），位置/速度解平滑漂移到伪造值；也可直接强制重捕产生位置跳变 | 重发信号与直达信号形成多相关峰；强转发功率压制直达相关峰，伪距被附加固定转发链路时延与可变延迟 |
| 电文层表现 | 误比特率升高、子帧奇偶错误（GPS D29/D30 或 CRC 失败）增多，电文超时不更新（星历龄期增长） | 可播发自洽但虚假的星历、钟差或 HOW 时间；若不复制健康状态位（如 GPS `svhlth`）可能先触发健康告警 | 电文内容与真实卫星完全一致（透明转发），仅时间戳/伪距/多径特征异常；接收机难以靠 CRC 区分 |
| 下游影响 | 定位与测速不可用；GNSS 授时 1PPS/ToD 停止更新或保持最后已知时刻 | 位置被拖引、速度估计错误，授时相位被缓慢拉偏；基于位置的 geofence/航迹/RTH 逻辑被误导 | 位置向转发点伪中心偏移或产生恒定偏差；授时获得附加固定偏移，频率源短期仍似锁定真实卫星 |
| 可观测边界 | 频谱占用抬升、接收机 C/N0 同步下降、多频段多星座是否同时受影响（判断窄带还是宽带干扰源） | 多星 C/N0 异常整齐、伪距残差/RAIM 超限、钟漂突变、载波相位不连续、多天线到达角不一致 | 同码多径相关峰间距与幅度比异常、载波相位噪声恶化、天线阵列相位中心偏离、固定群延迟偏差 |

补充物理量级说明（来源报告口径）：L 波段 GNSS 到达地面的信号功率极弱（公开文献常引用约 -130 dBm 量级），因此小功率宽带噪声或同频 CW 在近距离内即可显著恶化相关峰，使「压制」在技术上容易实现但法律与电磁兼容风险极高；而「平滑欺骗」对功率抬升、多普勒连续性和环路带宽的要求远高于纯 jamming。多星座多频接收机（GPS L1 + Galileo E1 + B1C 共享 1575.42 MHz）面对针对 L1 频点的窄带压制时可能三个系统同时退化——共享频点既是兼容互操作优势，也是共因失效点。

## 4. 无人机案例边界与 OWASP Drone GPS spoofing 核对

库内已归档的 [Drone_Security_Cheat_Sheet.md](../../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Drone_Security_Cheat_Sheet.md)（OWASP CheatSheetSeries，固定提交 `53fd57a77a0a61e33fdffcb99268f639ee6aaa91`）直接给出两项上游依据：

1. 第 87 行传感器操纵风险原文：

> "Attackers can manipulate drone sensors (GPS, cameras, altimeters) to feed incorrect data. Think of this more like how stuxnet changed the speed of the Uranium centrifuges in Iran while still reporting the speed as normal."

这句话划定了案例边界：欺骗的成功判据不是「接收机死机」，而是「外部位置估计已被替换，但飞控或地面站部分自检指标仍显示正常」。因此不能仅凭 GCS 报告 `GPS fix=3D` 就判定定位可信。

2. 第 190 行对照表 `GPS spoofing` 项原文：

> "| GPS spoofing | Use navigation consistency checks and evaluate non-GPS navigation as a backup. Do not assume return-to-home is safe when its position estimate is untrusted; test the vehicle's navigation failsafes. |"

据此提炼防御核对清单（不写野外诱骗步骤）：

- **位置一致性**：比较 GNSS 位置/速度与 IMU 航位推算、气压高度计趋势、空速（固定翼）或视觉/激光里程计之间的可接受变化率；位置瞬跳或持续单向拖引而加速度计未观测到对应加速度时判为不一致。
- **非 GNSS 备份导航**：核对机型是否支持并启用非 GPS 导航源或视觉/光流/惯导回退，确认切换条件、最小速度和最大允许漂移距离（按机型手册核对，不在本文编数字）。
- **返航（RTH）边界**：当位置估计不可信时，RTH 目标点与自身估计位置同样受污染；测试应在系留、净空或室内运动捕捉/仿真环境中验证 failsafe 动作（悬停、降落、受控返航的触发条件），不得假定 RTH 一定安全。
- **飞控与伴飞计算机边界**：OWASP 同文第 41–43 行指出无人机通常包含主飞控 MCU 与伴飞 SoC（companion computer）两类计算单元；GPS 模块通过串口总线（如 CAN/UART，见第 87 行与无人机总线说明）向飞控供数，仿真或重放数据若只在伴飞侧模拟，还需确认数据链是否真正进入飞控 EKF 观测输入——实验前画出数据通路并只做自有机型验证。

## 5. 检测观测与核对清单

### 5.1 观测信号、日志与字段

| 观测面 | 具体信号 / 字段 | 异常特征 | 误报边界与排除条件 |
| --- | --- | --- | --- |
| 射频前端与频谱监测 | 频段 1561.098 MHz（B1I）、1575.42 MHz（L1/E1/B1C）功率谱密度、AGC 增益值、带外噪声抬升 | 带内底噪抬升、CW 谱线、扫频条纹、AGC 异常收缩 | 邻频大功率发射互调、合法 L 波段测试或航空/导航地面设施泄漏（按频谱法规处置）；宽频谱扫描仪自身本振泄漏需先排除 |
| 接收机状态（NMEA/厂商协议） | GGA `fix quality`、`numSV`、HDOP/VDOP；GSA 星座与 PRN；GSA/GST 残差；厂商 `C/N0`、A-GPS 状态 | `numSV` 突增且仰角分布反常、C/N0 多星高度一致或突然全降、fix quality 在差分/RTK 与单点间异常切换 | 开阔地与楼群遮挡交替、天线进水/馈线松动、车载/机载遮挡物转动、接收机固件自动选星重配 |
| 伪距/载波/导航解 | 伪距残差、RAIM/FDE 保护级 HPL/VPL、载波多普勒一致性、时钟漂移 `clockBias/clockDrift`、星历龄期 | 时钟漂移阶跃、伪距残差长期同号漂移、多星多普勒不符合同一刚体运动约束、星历数据长时间不更新或参数突变 | 电离层暴/地磁扰动（区域共同趋势）、电离层延迟模型切换、周跳未修复、接收机晶振温漂（温度剧变时先核对晶振补偿） |
| 电文完整性 | GPS 子帧奇偶/D29-D30、HOW `tow_count` 与 `subframe_id` 对齐；Galileo I-NAV CRC；B-CNAV1 24-bit CRC | 前导码命中但奇偶/CRC 连续失败，或位置解大幅变化而电文序列号/数据龄期不变 | 多径严重时的瞬时比特翻转（短时零星误码正常）；人为重放旧合法电文时 CRC 完全正常（不能据此排除重放） |
| 授时与系统时间 | 1PPS 与 GNSS ToD 对齐、NTP/PTP offset、系统时钟跳变、单调时钟差 | 1PPS 相位缓慢偏移但频率稳定、GNSS ToD 与本地可信时间源偏差增大、多源时钟交叉校验告警 | NTP 上游服务器重启或切换、闰秒预告配置错误、虚拟机时钟挂起恢复（宿主机时间同步导致跳变） |
| 无人机飞控与地面站 | EKF/GPS 健康标志、GPS glitch 计数、failsafe 触发原因、IMU 与 GNSS 速度/位置差值 | GPS 位置跳变触发飞控 EKF 拒绝、EKF 主源切换、GCS 报告坐标与实际观测点不符 | 高动态机动下弱信号失锁重捕、RTK 差分链路中断后回到浮点解/单点解、飞控参数中位置重置门限设置过严 |

### 5.2 ATT&CK 与规则映射边界

- ATT&CK technique ID：企业版 ATT&CK 对「GNSS 干扰 / GPS 欺骗」没有可确证的一对一专用技术编号（T1669 是无线局域网相关技术，不能套到 GNSS；对拒绝服务类射频干扰也不等同于网络侧 T1498/T1499 语义）。本条目 ATT&CK ID **写卡时核对** ATT&CK 官方矩阵与 ICS/移动/企业对应技术描述，不凭猜测回填 ID。
- 检测告警设计原则：单看「定位坐标偏离」容易把多径与误差算成攻击；应把「多源交叉（GNSS vs IMU/PTP）+ 射频前端（C/N0/AGC）+ 电文健康（CRC/星历龄期）」组合成多条件判定，记录时间窗、卫星数与星座分布，分别判断「命中（信号异常）」「拦截（接收机/飞控拒绝了欺骗源）」「影响（控制或时间服务实际偏离）」。

## 6. 仅屏蔽室/仿真器内的核对流程（高层设计，不发射到开放空间）

1. **离线基带生成**：在纯软件环境使用 `gps-sdr-sim`（`gpssim.c` 的 `readRinexNavAll` 第 828 行读取自备 `<RINEX_NAV>`，`main` 第 1731 行生成 `<IQ_FILE>`）生成固定仿真场景的基带 IQ，全程仅写磁盘文件，不接射频功放或天线。
2. **软件接收机回放**：用 `gnss-sdr` 以文件信号源（Signal Source 配置文件指向 `<IQ_FILE>`，采样率 `<SAMPLE_RATE>`）离线解调，核对 `GPS_L1_CA` 的星历解算、HOW/奇偶对齐和位置输出基线。此步骤完全无射频辐射。
3. **传导链路对照（仅在屏蔽室内）**：若需验证 SDR 回放链路对自有接收机的物理影响，信号必须经过屏蔽室内部衰减器与固定线缆，总衰减 `<ATTENUATION_DB>` 预先核算，确认屏蔽室外频谱探头在测试前后接收功率无变化；测试前后各做一次频谱泄漏核对并保留记录。
4. **对照记录**：记录基线（真实开路记录或标准场景仿真）与干扰/欺骗/转发模型的 C/N0、伪距残差、HPL/VPL、位置/授时偏差曲线，标注证据状态仍为「来源报告/模型推导」或「靶场实测」——只有本步骤真实执行并留存原始日志后才能标 `靶场实测`。

## 7. 来源与许可

- 来源项目 1：`osqzss/gps-sdr-sim`，<https://github.com/osqzss/gps-sdr-sim>，分支 `master` 浅克隆，固定提交 `28ca29a6719475195e3aabd5930c4ed02d67190f`；取得时间 2026-12-24；许可 MIT（[上游原文/gps-sdr-sim/LICENSE](上游原文/gps-sdr-sim/LICENSE)）。库内原文：[gpssim.c](上游原文/gps-sdr-sim/gpssim.c)、[gpssim.h](上游原文/gps-sdr-sim/gpssim.h)；`gpssim.c` 中 L1 C/A 信号生成仅用于仿真与测试，适用条件为遵守当地无线电管理法规。
- 来源项目 2：`GNSS-SDR/gnss-sdr`，<https://github.com/GNSS-SDR/gnss-sdr>，默认分支浅克隆，固定提交 `3fcb502aeb618968cd24492010fb8186f122efda`；取得时间 2026-12-24；许可 GPL-3.0-or-later（[上游原文/gnss-sdr/COPYING](上游原文/gnss-sdr/COPYING)）。**独立归档，不并入自写 MIT 内容**。库内原文见第 2 节各相对链接；`gnss_frequencies.h`、`galileo_telemetry_decoder_gs.cc`、`beidou_cnav1_ldpc.cc` 等未归档文件仅按同一提交在线核对引用。
- 来源文档 3：OWASP CheatSheetSeries *Drone Security Cheat Sheet*，上游原始地址 `https://github.com/OWASP/CheatSheetSeries`，固定提交 `53fd57a77a0a61e33fdffcb99268f639ee6aaa91`，库内原文 [Drone_Security_Cheat_Sheet.md](../../../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Drone_Security_Cheat_Sheet.md)（本次 2026-12-24 核对第 87、190 行），许可 CC-BY-SA-4.0（与库内该手册 `来源与许可.md` 第 7 行记录一致）。ArduPilot 安全页面 URL（`https://ardupilot.org/dev/docs/security-landing-page.html`）仅作为 OWASP 原文中的外链登记，本次未抓取正文。
- 标准与公开资料边界：IS-GPS-200（NAV 电文与奇偶规则，gnss-sdr 注释直接引用）、Galileo OS SIS ICD 与 OSNMA ICD、BDS-SIS-ICD-B1C-1.0（上游 `Beidou_B1C.h` 与 `Beidou_CNAV1.h` 直接引用版本 2017-12）与 BDS B1I 信号接口控制文件全文未下载归档；协议机制按开源代码常量和公开摘要核对。
- 自写正文与组织：MIT；适用条件：仅用于隔离仿真、屏蔽室传导测试与授权防御监测，不构成在开放电磁环境发射导航频段信号的依据。
- 证据状态：来源报告。
