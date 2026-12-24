# GNU Radio 3.11 + SoapySDR FM/ASK/FSK 物理层流图代码卡（R-DEEP-052）

- 语言/运行时：Python 3（GNU Radio 3.11 Python API 脚本） ｜ 平台与架构：Linux x86-64（隔离授权 SDR 主机或离线回放工作站） ｜ 依赖与版本：GNU Radio 3.11（`gr-soapy`、`gr-analog`、`gr-digital`、`gr-filter`、`gr-blocks`，上游标签 `v3.11.0.0git`）、SoapySDR 设备模块（HackRF One 用 SoapyHackRF 模块 `driver=hackrf`；USRP B200 用 SoapyUHD 模块 `driver=uhd` 或确认已装 UHD host 驱动） ｜ 前提与权限：仅接收书面授权频段，本脚本只建 RX 流图不发射；SDR 主机具备对应 USB 驱动权限（udev 规则/普通用户访问）与解调参数（中心频率、采样率、频偏、符号率）；离线回放使用自有合法录制的 `fc32`（complex float32）IQ 文件；无 GNU Radio 运行环境时仅做 AST/`py_compile` 静态语法校验 ｜ 动作：通过 SoapySDR 源或离线 IQ 文件源构建 FM 广播/窄带调频、OOK/ASK 包络与 2FSK 鉴频位同步三条物理层解调链之一，设置采样率、抽取、增益与 ppm 校正并输出解调文件 ｜ 占位符：`<FLOWGRAPH_PY>`、`<CENTER_FREQ_HZ>`、`<SAMPLE_RATE>`、`<PPM_CORRECTION>`、`<GAIN_DB>`、`<DEVICE_ARGS>`、`<SYMBOL_RATE>`、`<DEVIATION_HZ>`、`<IQ_FILE>`、`<OUT_FILE>` ｜ 证据状态：文档核对

## 1. 设计依据与上游参数对照

本卡把 [SDR接收.md](../../无线与射频安全/命令卡/无线命令卡/SDR接收.md)（R-RF-14）的通用 IQ 采集入口展开为可独立运行的 GNU Radio Python 流图，供离线参数推导与授权频段物理层验证。扩展同方向 [R-DEEP-048 卫星接收流图与CCSDS配置拆解](../../卫星与定位/代码卡/卫星接收流图与CCSDS配置拆解.md) 时可复用本卡的 Soapy 源参数与 ppm 处理段；与物理层软解码相关的业务影响边界可参考 [R-DEEP-029 Pipedream与ICS映射](../../IoT与OT安全/OT恶意软件与案例/Pipedream与ICS映射.md)（本卡只取其「物理/链路异常须映射到业务影响」的边界方法，不涉及 ICS 协议解析）。

上游源码静态核对要点（归档说明与哈希见 [上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)）：

1. Soapy 源构造签名：上游 [soapy_source.block.yml](上游原文/gnuradio/gr-soapy/grc/soapy_source.block.yml) 第 479 行模板为 `soapy.source(dev, "${type}", ${nchan}, dev_args, stream_args, tune_args, settings)`，`dev` 在通用块第 441 行模板取 `'driver=${devname}'`（可选 `devname` 含 `'hackrf'` 和 `'uhd'`，见第 18–21 行），`type` 取 `"fc32"`（输出 `complex float32`）。本卡对应写为 `soapy.source("driver=" + driver, "fc32", 1, device_args, "", [""], [""])`。
2. 调用顺序：上游模板先 `set_sample_rate`（第 482 行），再 `set_frequency`（第 520 行）、`set_frequency_correction`（第 532 行）、`set_antenna`（第 537 行）、`set_bandwidth`（第 542 行）与 `set_gain`（第 554 行 `uhd` 分支 `set_gain(0, "PGA", ...)`）。`uhd` 下 `driver=uhd` 走 SoapyUHD 插件（不在 GNU Radio 主仓库内，需单独安装核对）。
3. HackRF 增益分级：[soapy_hackrf_source.block.yml](上游原文/gnuradio/gr-soapy/grc/soapy_hackrf_source.block.yml) 第 73–85 行给出 `dev = 'driver=hackrf'` 及三档增益设置：`set_gain(0, 'AMP', ...)`、`set_gain(0, 'LNA', min(max(..., 0.0), 40.0))`、`set_gain(0, 'VGA', min(max(..., 0.0), 62.0))`。这里的 `'LNA'` 标签在 HackRF 块中对应 IF Gain（0–40 dB，见第 46 行 label），`'VGA'` 对应基带 VGA Gain（0–62 dB，第 53 行 label）；另有 AMP 约 +14 dB 开关（第 38 行 label）。本卡用 LNA/VGA 两档数值增益并把 AMP 固定为关闭（防止默认链路饱和）。
4. ppm 单位与失败分支：SoapySDR [Device.hpp](上游原文/SoapySDR/include/SoapySDR/Device.hpp) 第 665–671 行对 `setFrequencyCorrection` 的注释为 `\param value the correction in PPM`。GNU Radio `gr-soapy` 的 [block_impl.cc](上游原文/gnuradio/gr-soapy/lib/block_impl.cc) 第 670–681 行实现：先查 `has_frequency_correction(channel)`（第 667 行 `d_device->hasFrequencyCorrection(...)`），设备支持时调用 `setFrequencyCorrection`；不支持且 `freq_correction` 非零时在第 678–681 行抛异常。因此 ppm 默认设 `0.0`，标定后才传非零 `<PPM_CORRECTION>`。ppm 换算关系：`Δf_actual = -f * ppm / 1e6`（正 ppm 补偿本振偏低还是偏高取决于驱动约定，先用已知参考台或离线信标测量残差再定符号，不要盲填）。
5. 解调公式与判决门限：
   - FM/FSK 都用 `analog.quadrature_demod_cf(gain)`：[quadrature_demod_cf_impl.cc](上游原文/gnuradio/gr-analog/lib/quadrature_demod_cf_impl.cc) 第 50–52 行用 `volk_32fc_x2_multiply_conjugate_32fc` 计算相邻样本共轭乘积后输出 `d_gain * gr::fast_atan2f(imag(tmp[i]), real(tmp[i]))`，即相位增量（弧度）乘增益。取 `gain = quad_rate / (2π * deviation_hz)` 可把 `±deviation_hz` 频偏映射到约 `±1.0`（与 [wfm_rcv.py](上游原文/gnuradio/gr-analog/python/analog/wfm_rcv.py) 第 41–49 行 `max_dev = 75e3`、`fm_demod_gain = quad_rate / (2 * math.pi * max_dev)` 一致）。
   - FM 去加重用 `fm_deemph(audio_rate, tau)`，低通滤波器采用 `wfm_rcv.py` 第 55–63 行 `width_of_transition_band = audio_rate / 32` 与 `filter.fir_filter_fff(audio_decimation, audio_coeffs)` 结构（注意 `fm_deemph` 位于子模块 `gnuradio.analog.fm_emph`，本卡显式 `from gnuradio.analog.fm_emph import fm_deemph` 导入，避免顶层 `analog` 命名空间导出版本差异）。
   - 符号同步用 [clock_recovery_mm_ff.h](上游原文/gnuradio/gr-digital/include/gnuradio/digital/clock_recovery_mm_ff.h) 的 M&M 算法（`make` 参数第 67–77 行：`omega` 每符号采样数初值、`gain_omega`、`mu` 初始相位、`gain_mu`、`omega_relative_limit`），其头文件第 30–40 行要求输入幅度正负对称且脉冲峰值明显；2FSK 鉴频按 `±deviation` 归一后天然对称，ASK/OOK 包络先用 `filter.dc_blocker_ff(D, True)`（参数含义见 GNU Radio `gr-filter` 头文件：D 为延迟线长度、`long_form=True`，长型群延迟 `2D-2` 采样点）去除直流基线形成正负对称输入。
   - 最后接 `digital.binary_slicer_fb()`：判决规则为输入 `< 0` 输出 `0`、`>= 0` 输出 `1`（上游头文件第 25–26 行），每个输出字节保存一个比特值（`0x00` 或 `0x01`），需要按帧头/自定义打包格式再做组帧（不在本卡默认加入特定私有帧协议）。
6. Soapy 底层带宽参数：SoapySDR `Device.hpp` 第 917–921 行注释 `setBandwidth` 为 `\param bw the baseband filter width in Hz`，`0` 表示由驱动选择自动默认带宽。

## 2. 代码主体（按 1→2→3 顺序拼接为 `gnuradio_phy_rx.py`）

### 2.1 gnuradio_phy_rx.py 第 1/3 段：参数校验与信号源构造

下方代码块定义参数校验函数和 SoapySDR/离线 IQ 源构造函数，负责采样率、增益、ppm 和天线/带宽参数的安全边界检查。
`gnuradio_phy_rx.py` 第 1/3 段：
```python
# -*- coding: utf-8 -*-
"""GNU Radio 3.11 + SoapySDR FM/ASK/FSK 物理层接收流图（仅授权被动接收）。

三段代码按 1 -> 2 -> 3 顺序拼接为单个 gnuradio_phy_rx.py。
仅使用 RX 源与解调/落盘块，不包含任何发射或网络发包块。
"""
import argparse
import math

from gnuradio import analog, blocks, digital, filter, gr, soapy
from gnuradio.analog.fm_emph import fm_deemph


def validate_args(args):
    # 公共采样率：必须与 SDR 实际下发给 Soapy 源的采样率一致。
    if args.sample_rate <= 0:
        raise ValueError("sample_rate 必须为正数")
    if args.decim < 1:
        raise ValueError("decim 抽取倍数必须 >= 1")
    # cr_rate 为抽取后的复数基带速率，也是 ASK/FSK 同步器的输入速率。
    cr_rate = args.sample_rate / args.decim
    if args.mode in ("ask", "fsk"):
        if args.symbol_rate <= 0:
            raise ValueError("ASK/FSK 模式必须给出正数 symbol_rate")
        # M&M 时钟恢复依赖过采样波形，工程上每符号至少保留 4 个采样点起步。
        if cr_rate / args.symbol_rate < 4.0:
            raise ValueError("抽取后每符号采样数不足 4，请减小 --decim")
    if args.mode in ("fm", "fsk") and args.deviation <= 0:
        # FM 最大频偏（如 WBFM 75 kHz）或 2FSK 单频偏量（Hz），用于解调增益归一。
        raise ValueError("FM/FSK 频偏 deviation 必须为正数")
    # omega_relative_limit 限制环路每符号周期估计相对 omega 的最大相对偏差。
    if not (0.0 < args.omega_rel <= 1.0):
        raise ValueError("omega_rel 必须在 (0, 1] 区间")


def make_source(args):
    """构造 SoapySDR fc32 源或离线复数 IQ 文件源；全部只调用 RX 接口。"""
    if args.iq_file:
        # 离线 IQ 文件必须为 complex float32（8 字节一个复数点），repeat=False。
        src = blocks.file_source(gr.sizeof_gr_complex, args.iq_file, False)
        return src
    # 与上游 soapy_source.block.yml 第 479 行 soapy.source 调用参数顺序一致。
    dev = "driver=" + args.driver
    src = soapy.source(dev, "fc32", 1, args.device_args, "", [""], [""])
    # 先设采样率再设频率，避免部分驱动在旧采样率下重调导致滤波器状态异常。
    src.set_sample_rate(0, args.sample_rate)
    src.set_frequency(0, args.center_freq)
    # ppm 单位为百万分之一频率偏移；非 0 且设备不支持时 gr-soapy 抛 RuntimeError。
    src.set_frequency_correction(0, args.ppm)
    if args.antenna:
        # USRP B200 可选 RX2 等端口名（占位 <ANTENNA>）；HackRF 通常留空用默认端口。
        src.set_antenna(0, args.antenna)
    # 0 表示由驱动自动选择前端基带滤波带宽（Device.hpp setBandwidth 参数为 Hz）。
    src.set_bandwidth(0, args.bandwidth)
    if args.driver == "hackrf":
        # HackRF 关闭硬件 AGC，手动设置 LNA(IF) 0-40 dB 与 VGA 0-62 dB，AMP 默认不启用。
        src.set_gain_mode(0, False)
        src.set_gain(0, "LNA", min(max(args.lna_gain, 0.0), 40.0))
        src.set_gain(0, "VGA", min(max(args.vga_gain, 0.0), 62.0))
    else:
        # USRP B200（driver=uhd）的 PGA 增益级对应上游 GRC 模板 uhd Specific 分支。
        src.set_gain(0, "PGA", args.gain_db)
    return src
```
条件：拼接后文件名与运行环境须具备 Python 3 和 GNU Radio 3.11 `soapy`/`analog`/`digital`/`filter`/`blocks` 模块；`driver=uhd` 要求已安装 SoapyUHD 插件（不是仅装 UHD 驱动就会自动被 `soapy.source` 枚举到）；`--iq-file` 回放时忽略 `driver`/增益/天线，但仍按真实录制采样率传 `--sample-rate`。
检测/噪声：本段不发出射频信号；在线模式下 `make_source` 调用会触发 USB SDR 打开、调谐与带宽/增益控制（主机侧产生 USB 设备通信和驱动日志），噪声水平只与后续接收的频段环境有关，对目标发射机无可观测影响。

### 2.2 gnuradio_phy_rx.py 第 2/3 段：FM、ASK 与 FSK 三条解调支路

下方代码块实现 `phy_rx(gr.top_block)` 类及三个解调方法，把第 1 段的信号源依次接入通道低通抽取、解调与判决/音频落盘。
`gnuradio_phy_rx.py` 第 2/3 段：
```python

class phy_rx(gr.top_block):
    """单通道被动接收流图：FM、ASK(OOK 包络) 或 2FSK 解调并写本地文件。"""

    def __init__(self, args):
        super().__init__("gnuradio_phy_rx")
        validate_args(args)
        self.args = args
        self.src = make_source(args)
        # cr_rate 为通道抽取后速率；所有滤波截止频率都必须低于 cr_rate/2。
        cr_rate = args.sample_rate / args.decim
        if args.mode == "fm":
            # FM 通道低通覆盖最大频偏附近带宽，过渡带取频偏的 0.5 倍。
            cutoff = args.deviation
            transition = args.deviation * 0.5
        else:
            # ASK/FSK 通道低通按符号速率设定，保留码元主瓣并抑制邻道。
            cutoff = args.symbol_rate * 1.25
            transition = args.symbol_rate * 0.6
        if cutoff + transition >= cr_rate / 2.0:
            raise ValueError("通道滤波器超出抽取后奈奎斯特频率，请减小 --decim")
        # firdes.low_pass(gain, fs, cutoff, transition) 与 wfm_rcv.py 第 56 行参数顺序一致。
        taps_c = filter.firdes.low_pass(1.0, args.sample_rate, cutoff, transition)
        self.chan_filter = filter.fir_filter_ccf(args.decim, taps_c)
        self.connect(self.src, self.chan_filter)

        if args.mode == "fm":
            self._setup_fm(cr_rate)
        elif args.mode == "ask":
            self._setup_ask(cr_rate)
        else:
            self._setup_fsk(cr_rate)

    def _setup_fm(self, cr_rate):
        # wfm_rcv.py 第 42 行：gain = quad_rate / (2*pi*max_dev)，把相位增量映射为幅度。
        fm_gain = cr_rate / (2.0 * math.pi * self.args.deviation)
        self.fm_demod = analog.quadrature_demod_cf(fm_gain)
        audio_rate = cr_rate / self.args.audio_decim
        # 过渡带宽度取 audio_rate/32，截止频率为 audio_rate/2 - transition（wfm_rcv.py 第 55-60 行）。
        trans = audio_rate / 32.0
        audio_taps = filter.firdes.low_pass(1.0, cr_rate, audio_rate / 2.0 - trans, trans)
        self.audio_filt = filter.fir_filter_fff(self.args.audio_decim, audio_taps)
        # fm_emph.py 中 fm_deemph(fs, tau=75e-6)：默认 tau 75us 为北美 WBFM 时间常数，窄带 FM 按规范改。
        self.deemph = fm_deemph(audio_rate, self.args.tau)
        # 浮点样本落盘（每样本 4 字节 float32），可用 SoX 以 -t f32 指定采样率转 WAV。
        self.sink = blocks.file_sink(gr.sizeof_float, self.args.out, False)
        self.connect(self.chan_filter, self.fm_demod, self.audio_filt, self.deemph, self.sink)
        self.nominal_out_rate = audio_rate

    def _setup_ask(self, cr_rate):
        # OOK/ASK 用复信号包络幅度检波，再进行低通平滑。
        self.mag = blocks.complex_to_mag()
        sm_taps = filter.firdes.low_pass(1.0, cr_rate, self.args.symbol_rate * 0.5,
                                        self.args.symbol_rate * 0.5)
        self.env_lp = filter.fir_filter_fff(1, sm_taps)
        # 去直流使包络围绕 0 对称：D 越大直流陷波越窄但长型群延迟 2D-2 也越大。
        self.dc_blk = filter.dc_blocker_ff(self.args.dc_length, True)
        # omega 是每符号采样数初值（cr_rate/symbol_rate），不是符号率本身。
        omega = cr_rate / self.args.symbol_rate
        self.cr = digital.clock_recovery_mm_ff(omega, self.args.gain_omega, self.args.mu,
                                               self.args.gain_mu, self.args.omega_rel)
        # binary_slicer_fb：>=0 -> 1、<0 -> 0；DC 去除后高包络偏正、低包络偏负。
        self.slicer = digital.binary_slicer_fb()
        # 输出文件每字节存一个 0 或 1（gr.sizeof_char），并非打包压缩后的字节流。
        self.sink = blocks.file_sink(gr.sizeof_char, self.args.out, False)
        self.connect(self.chan_filter, self.mag, self.env_lp, self.dc_blk, self.cr,
                     self.slicer, self.sink)
        self.nominal_out_rate = self.args.symbol_rate

    def _setup_fsk(self, cr_rate):
        # 2FSK 鉴频增益：+deviation Hz 映射为约 +1.0、-deviation Hz 映射为约 -1.0。
        fsk_gain = cr_rate / (2.0 * math.pi * self.args.deviation)
        self.quad = analog.quadrature_demod_cf(fsk_gain)
        # 鉴频后低通抑制高频相位抖动，截止取 0.75 倍符号率。
        fsk_taps = filter.firdes.low_pass(1.0, cr_rate, self.args.symbol_rate * 0.75,
                                         self.args.symbol_rate * 0.5)
        self.post_lp = filter.fir_filter_fff(1, fsk_taps)
        omega = cr_rate / self.args.symbol_rate
        self.cr = digital.clock_recovery_mm_ff(omega, self.args.gain_omega, self.args.mu,
                                               self.args.gain_mu, self.args.omega_rel)
        self.slicer = digital.binary_slicer_fb()
        self.sink = blocks.file_sink(gr.sizeof_char, self.args.out, False)
        self.connect(self.chan_filter, self.quad, self.post_lp, self.cr,
                     self.slicer, self.sink)
        self.nominal_out_rate = self.args.symbol_rate
```
条件：必须在第 1 段之后拼接本段（依赖其中 `argparse/math/gnuradio` 导入、`validate_args` 与 `make_source`）；ASK/FSK 的 `--deviation` 对 2FSK 指单向频偏（例如频点间隔为 `2*deviation`），FM 指最大频偏；ASK 直流抑制在占空比接近 50% 的 OOK 信号上最稳定，长连 0 或长连 1 很多的非归零脉冲会出现基线漂移误码，需外部长度合适的训练序列或匹配码元滤波器改进。
检测/噪声：本段纯本地 DSP 计算，不发射射频；离线回放时噪声/输出比特完全由输入 IQ 文件决定；在线接收时通道带宽、低噪放增益过高削波或 ppm 未补偿引起的频偏会表现为解调噪声增大、输出比特失衡或文件熵异常，不对目标网络产生协议层告警（对应 `## 对应检测观测` 中「授权侧观测」）。

### 2.3 gnuradio_phy_rx.py 第 3/3 段：CLI 参数与运行入口

下方代码块补齐命令行参数解析与 `main()` 入口，支持在线 SoapySDR 与离线 `--iq-file` 两种互斥输入方式并处理 Ctrl+C 正常收尾。
`gnuradio_phy_rx.py` 第 3/3 段：
```python


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="GNU Radio 3.11 SoapySDR FM/ASK/FSK RX 流图")
    # 输入源选择：driver 对应 Soapy 模块名（hackrf / uhd），device_args 可填 serial=<SERIAL> 等。
    p.add_argument("--driver", choices=["hackrf", "uhd"], default="hackrf",
                   help="SoapySDR 驱动名：hackrf 对应 HackRF One，uhd 对应 USRP B200（需 SoapyUHD）")
    p.add_argument("--device-args", default="", help="Soapy dev_args 字符串，如 serial=<SERIAL>")
    p.add_argument("--iq-file", default="",
                   help="可选：离线 fc32 复数 IQ 文件路径；非空时不打开 SDR，忽略频率/增益设置")
    p.add_argument("--center-freq", type=float, default=0.0,
                   help="在线接收中心频率 Hz（Soapy 在线模式必填，如 <CENTER_FREQ_HZ>）")
    p.add_argument("--sample-rate", type=float, required=True,
                   help="采样率 samples/s（Soapy 下发值或离线 IQ 录制时的真实采样率）")
    p.add_argument("--antenna", default="", help="天线端口名（可选，如 USRP 的 RX2；默认留空）")
    p.add_argument("--bandwidth", type=float, default=0.0, help="前端模拟带宽 Hz，0 为驱动自动")
    p.add_argument("--ppm", type=float, default=0.0,
                   help="ppm 频率校正（set_frequency_correction 单位 PPM；未标定时保持 0）")
    p.add_argument("--gain-db", type=float, default=20.0, help="uhd 驱动的 PGA 增益 dB")
    p.add_argument("--lna-gain", type=float, default=16.0, help="HackRF LNA/IF 增益 dB（自动限幅 0-40）")
    p.add_argument("--vga-gain", type=float, default=16.0, help="HackRF VGA 增益 dB（自动限幅 0-62）")
    # 解调模式与公共抽取参数。
    p.add_argument("--mode", choices=["fm", "ask", "fsk"], required=True, help="解调支路类型")
    p.add_argument("--decim", type=int, default=5, help="复数通道低通抽取倍数（须满足滤波奈奎斯特约束）")
    p.add_argument("--audio-decim", type=int, default=5, help="仅 FM：鉴频后音频低通抽取倍数")
    p.add_argument("--deviation", type=float, default=75000.0,
                   help="FM 最大频偏或 2FSK 单向频偏 Hz（默认 75e3 与 wfm_rcv.py 的 WBFM max_dev 一致）")
    p.add_argument("--tau", type=float, default=75e-6, help="FM 去加重时间常数秒（默认 75us）")
    # 符号同步参数：omega 初值在类内由 cr_rate/symbol_rate 计算。
    p.add_argument("--symbol-rate", type=float, default=10000.0, help="ASK/FSK 符号/码元速率 baud")
    p.add_argument("--mu", type=float, default=0.5, help="M&M 初始采样相位 mu（0-1 符号周期）")
    p.add_argument("--gain-mu", type=float, default=0.1, help="M&M 相位更新环路增益 gain_mu")
    p.add_argument("--gain-omega", type=float, default=0.01, help="M&M 周期更新环路增益 gain_omega")
    p.add_argument("--omega-rel", type=float, default=0.05, help="M&M omega_relative_limit 相对偏移上限")
    p.add_argument("--dc-length", type=int, default=64, help="ASK 包络 dc_blocker_ff 延迟线长度 D")
    p.add_argument("--out", required=True, help="输出文件路径（FM 为 float32 流，ASK/FSK 为逐比特字节流）")
    args = p.parse_args(argv)
    # Soapy 在线模式必须显式给非零中心频率；离线回放则完全不使用 center_freq。
    if not args.iq_file and args.center_freq <= 0.0:
        p.error("SoapySDR 在线模式必须通过 --center-freq 指定正数中心频率（占位 <CENTER_FREQ_HZ>）")
    if args.dc_length < 4 or args.audio_decim < 1:
        p.error("dc_length 须 >= 4，audio_decim 须 >= 1")
    return args


def main():
    args = parse_args()
    # 实例化顶层流图：在 GNU Radio 中构造块只建立图结构，start/run 后才打开源并推流。
    tb = phy_rx(args)
    print("mode={} rate={} out={} nominal_out={:.2f}".format(
        args.mode, args.sample_rate, args.out, tb.nominal_out_rate))
    try:
        # tb.run() 内部完成 start() 并等待结束；离线文件 EOF 自动退出，在线模式持续运行。
        tb.run()
    except KeyboardInterrupt:
        # Ctrl+C 时停止 SDR 流并等待所有块线程退出，避免 USB 句柄占用影响下一次启动。
        tb.stop()
        tb.wait()


if __name__ == "__main__":
    main()
```
条件：前 3 段按顺序保存为 `<FLOWGRAPH_PY>` 后即可做语法校验；在线运行需在已完成授权登记、天线与衰减器配置正确的隔离测试环境执行，`<CENTER_FREQ_HZ>`、`<SAMPLE_RATE>`、`<DEVIATION_HZ>`、`<SYMBOL_RATE>` 按目标信号规范填入；`tb.run()` 在线模式不会自动超时退出，授权窗口结束应手动 `Ctrl+C` 停止（不要用强制 `kill -9` 让 USB 设备停留在固件占用态）。
检测/噪声：在线模式 `print` 一行流图参数摘要并持续写 `--out` 文件（FM 输出速率为 `sample_rate/decim/audio_decim` 的 float32 样本；ASK/FSK 标称输出字节速率约等于符号率，未打包），磁盘写入量较大时提前估算授权窗口内的容量并监控磁盘满错误。

## 3. 校验命令与授权设备检查

`python -m py_compile <FLOWGRAPH_PY>` 与 AST 解析只做语法编译，不导入 `gnuradio`、不访问 USB 硬件，适合无 SDR 环境先验证三段拼接无误。`SoapySDRUtil` 的 `--find`/`--probe`/`--info` 参数来自上游 [SoapySDRUtil.cpp](上游原文/SoapySDR/apps/SoapySDRUtil.cpp) 第 54–69 行帮助文本（第 56 行 `--find[="driver=foo,type=bar"]`）。

校验：`python -m py_compile <FLOWGRAPH_PY>`；`python -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read()); print('AST_OK')" <FLOWGRAPH_PY>`；设备在位核对另执行 `SoapySDRUtil --find="driver=hackrf"` 或 `SoapySDRUtil --find="driver=uhd"`

条件：第 1、2 条在任何装有 Python 3 的机器即可执行，无需 GNU Radio；第 3 条要求已安装 SoapySDR 工具与 SoapyHackRF 模块，第 4 条要求 SoapyUHD 模块；USRP 原生工具 `uhd_find_devices` 可另作硬件链路核对（属于 UHD host 包而非 SoapySDR），HackRF 原生工具 `hackrf_info` 同理只用于授权本机设备核对。运行上述命令本身不会打开长时间接收流。
作用（补充说明）：`SoapySDRUtil --find="driver=hackrf"` 在模块正常但无插入设备时，按上游 `SoapySDRUtil.cpp:174` 逻辑输出 `No devices found!` 加参数串到标准错误；找到设备时打印 Soapy `Kwargs` 键值（含 `driver`、`serial`、`label` 等硬件字段，复制报告时只保留末四位序列号或脱敏）。`python -m py_compile` 成功时静默返回 `rc=0`，语法错误时输出 `SyntaxError` 行号并返回非零。

## 预期输出与失败分支

- 预期输出文件形态：
  - FM：`<OUT_FILE>` 为单声道 float32（4 字节小端）去加重后音频样本，采样率 `audio_rate = <SAMPLE_RATE> / <decim> / <audio-decim>`；用 SoX 转 WAV 可用 `sox -t f32 -r <AUDIO_RATE> -c 1 <OUT_FILE> <AUDIO_WAV>`（`<AUDIO_RATE>` 按命令行三个数值算出；示例 `48000` Hz 仅在采样率整除得到该值时使用）。
  - ASK/FSK：`<OUT_FILE>` 为连续单比特字节（`0x00` 或 `0x01`），文件字节数约等于恢复的比特数；可用 Python 按已知同步字做相关性滑动搜索核对比特顺序（如 MSB/LSB 约定），本卡不假定具体私有帧格式。
  - 离线回放 EOF：文件源读到末尾且 `repeat=False` 时 GNU Radio 流图自然结束，`tb.run()` 返回；若输出文件远小于预期，先核对离线 IQ 文件的 `itemsize` 是否为 `complex64`（8 字节）以及录制时的真实采样率。
- 失败分支与定位：
  - `ImportError: cannot import name 'soapy' from 'gnuradio'`：未安装 `gr-soapy` 或 GNU Radio 版本过旧/环境路径不对（本卡面向 GNU Radio 3.11）；离线 `--iq-file` 模式虽不用 `soapy.source`，但脚本顶部 `from gnuradio import ... soapy` 仍会导入该模块，若环境确无 `gr-soapy` 需先安装模块或拆改导入行并记录改动。
  - `ModuleNotFoundError: No module named 'gnuradio.analog.fm_emph'`：非标准打包的 GNU Radio Python 布局；核对发行版的 `python3-gnuradio` 模块安装路径与 `python3` 解释器版本是否一致（虚拟环境 python 常找不到系统 dist-packages）。
  - `ValueError: 抽取后每符号采样数不足 4` 或 `通道滤波器超出抽取后奈奎斯特频率`：这是卡内主动保护性异常，不是 GNU Radio 报错；调大 `<SAMPLE_RATE>`（在硬件允许范围内）、减小 `--decim`，或按符号率重新计算滤波过渡带。
  - `RuntimeError: ... does not support frequency correction setting`（上游 `block_impl.cc:678-681`）：驱动不支持 PPM 校正且传了非零 `--ppm`；确认该驱动参数名（有的模块通过 Soapy settings 提供 `ppm` 字符串设置而非前端 API），改为 `--ppm 0` 或按驱动支持方式设置。
  - HackRF/USRP 打开失败、`No devices found` 或 `busy`：设备未连接、udev 权限不足、其他进程占用 USB，或 HackRF 原生固件/驱动模式异常；先用 `SoapySDRUtil --probe`（同上 `--find` 参数风格）和 `lsusb` 核对，不在未授权情况下对他人 SDR 插拔复位。
  - HackRF 输出只有宽噪声或失真严重：检查是否把 `'LNA'`（0–40 dB）和 `'VGA'`（0–62 dB）误当成同一种增益重复拉满；先用低增益（如 LNA 8–16、VGA 8–16 dB）观察是否 ADC 削波（宽带底噪抬高或中心 DC 尖刺异常）。USRP B200 若 2 MS/s 以下固件滤波器不支持特定值，按 `SoapySDRUtil --probe="driver=uhd"` 的 `sample rates` 列表调整采样率。
  - FM 声音音调偏高/低或 FSK 比特镜像：中心频率频偏（晶振 ppm）使信号偏离低通中心，或 `--deviation` 设错导致 `quadrature_demod_cf` 增益不匹配；先减小 `--deviation` 误差到实测频偏，再小步调整 `--ppm`（注意驱动 ppm 正负号方向）或加 `--decim` 留出滤波余量。
  - ASK/FSK 输出几乎全 0 或全 1：M&M 环路 `gain_mu`/`gain_omega` 对信道脉冲形状不合适，或 `mu` 初值落入零交叉点、`dc_length` 过大导致基线未收敛；优先用离线 IQ 文件固定输入迭代 `--gain-mu`、`--gain-omega`（小信号常用 `gain_omega` 约为 `gain_mu` 的平方量级再按环路阻尼微调，初值只作起点）。
  - 发现意外接收了非授权频段信号：立即停止流图（`Ctrl+C`），删除或隔离相关 `<OUT_FILE>` 与 IQ 副本，按授权单记录偏差原因。

## 对应检测观测

- 接收主机侧观测（授权蓝队/靶场监控视角）：
  - 进程与命令行：Sysmon Event ID 1（Windows 下仅作对照；本卡主平台为 Linux）或 Linux auditd `execve`/`SYSCALL` 记录（`python3` 解释器命令行含 `<FLOWGRAPH_PY>`、`--center-freq`、`--mode`、`--out`）以及 GNU Radio Python 模块加载文件访问审计。
  - 设备访问：Linux udev/USB 设备打开（HackRF One USB VID/PID `1d50:6089`、USRP B200 USB 接口属公开硬件标识，写卡时按硬件规范核对 VID/PID）；SDR 设备独占导致其他授权监测业务报 USB busy 的日志也是「设备被占用」信号。
  - 文件与网络：`<OUT_FILE>` 创建与持续增长（auditd `open`/`write` 或文件完整性监控）；本卡脚本自身**不建立任何 socket 网络连接**——若运行同名流图时出现对外网络连接，说明被其他 wrapper 或第三方脚本改动，属于异常审计点。
- 频谱/电磁侧观测：被动 RX 不发射射频，在目标发射端不产生上行接入或握手日志，也不会触发基于接收帧协议的 IDS 告警；授权场地的频谱监测台只能看到合法信号源本身活动，**不能因为目标侧无告警就推断无人在做被动解调**。
- ATT&CK ID 回填：本卡为物理层 SDR 被动接收与解调，无已确证的 ATT&CK Enterprise 一对一专用 technique ID（不套用 T1669 Wi-Fi 或 T1071 网络应用协议）。ATT&CK technique ID：写卡时核对（对照官方矩阵确认后回填）；若用于解释「捕获射频信号」的防御审计场景，把「采集主机命令行 + USB 设备接入 + 文件输出」作为可核对证据三要素回填。
- 与相邻机制的关联：FM/FSK 解调链可用于理解窄带数据信令的物理层还原（参见 [TETRA_DMR_P25专网安全.md](../机制长文/TETRA_DMR_P25专网安全.md) 中关于 4FSK/π/4-DQPSK 和比特流转换边界的讨论）；`tetra-rx` 需要的「每字节 1 bit」比特流与本卡 `binary_slicer_fb` 的单字节 0/1 输出概念相近，但采样/帧同步前仍需专用 TETRA 物理层解调（π/4-DQPSK 差分解调而非普通 2FSK 鉴频），不能直接互接，写专用 TETRA 流图时勿混用。

## 清理与回滚

- 结束流图：优先 `Ctrl+C` 触发 `KeyboardInterrupt` 走 `tb.stop(); tb.wait()`，确认进程退出后再插拔 USB SDR；若异常崩溃，检查 `ps` 确认无残留 `python3` 流图进程仍占用设备。
- 文件清理：删除测试生成的 `<OUT_FILE>`、`__pycache__/`（`py_compile` 或 import 生成的 `.pyc`）以及临时拼接副本；`py_compile` 语法校验留下的缓存目录不属于运行产物。
- 配置回滚：本脚本只设置接收端内存中的瞬时频率/带宽/增益/ppm，关闭进程并断开 USB 电源后 SDR 硬件回到未配置状态，不会写入设备非易失固件，也不需要回滚路由器或专网设备参数。

## 来源与许可

- 来源项目 1：`gnuradio/gnuradio`，仓库 <https://github.com/gnuradio/gnuradio>，固定标签 `v3.11.0.0git`（`git clone --depth 1 --branch v3.11.0.0git`），提交 `3d4d9a4245b9e126d7119a7c81905c0d5423233b`；取得时间 2026-12-24；许可 GPL-3.0-or-later（[上游原文/gnuradio/COPYING](上游原文/gnuradio/COPYING)）。**独立归档，不并入自写 MIT 内容**；归档原文见 [soapy_source.block.yml](上游原文/gnuradio/gr-soapy/grc/soapy_source.block.yml)、[soapy_hackrf_source.block.yml](上游原文/gnuradio/gr-soapy/grc/soapy_hackrf_source.block.yml)、[block_impl.cc](上游原文/gnuradio/gr-soapy/lib/block_impl.cc)、[wfm_rcv.py](上游原文/gnuradio/gr-analog/python/analog/wfm_rcv.py)、[quadrature_demod_cf_impl.cc](上游原文/gnuradio/gr-analog/lib/quadrature_demod_cf_impl.cc)、[clock_recovery_mm_ff.h](上游原文/gnuradio/gr-digital/include/gnuradio/digital/clock_recovery_mm_ff.h)。
  - 补充说明：正文与注释中还核对了上游 `gr-analog/python/analog/fm_emph.py`（`fm_deemph` 类第 95 行默认 `tau=75e-6`）、`gr-filter/include/gnuradio/filter/dc_blocker_ff.h`（`make(int D, bool long_form = true)` 与长型群延迟 `2D-2`）、`gr-digital/include/gnuradio/digital/binary_slicer_fb.h`（第 25–26 行判决门限）、`gr-blocks`（`complex_to_mag.h`、`file_sink.h`、`file_source.h`）及 `gr-filter/examples/decimate.py`（第 72 行 `filter.fir_filter_ccf` 用法）；上述文件未复制到本地归档目录，按同一提交 `3d4d9a4` 在线核对，行号与签名以该提交为准。
- 来源项目 2：`pothosware/SoapySDR`，仓库 <https://github.com/pothosware/SoapySDR>，默认分支浅克隆，固定提交 `756886fdae059444f26b9ac03a166af402a61df0`；取得时间 2026-12-24；许可 Boost Software License 1.0（[上游原文/SoapySDR/LICENSE_1_0.txt](上游原文/SoapySDR/LICENSE_1_0.txt)）。非 MIT 上游独立归档，不并入自写 MIT 内容。归档原文见 [Device.hpp](上游原文/SoapySDR/include/SoapySDR/Device.hpp)、[SoapySDRUtil.cpp](上游原文/SoapySDR/apps/SoapySDRUtil.cpp)。
- 未归档/未核对项：SoapyHackRF、SoapyUHD、UHD host 本体和 HackRF 原生固件源码未在本批克隆归档；USRP B200 通过 `driver=uhd` 调用 SoapySDR 依赖 SoapyUHD 插件（不在 GNU Radio 主树内），安装与固件版本兼容性在写卡时核对。
- 自写代码与文档：项目补写，MIT；本代码与参数注释未在本机 GNU Radio 环境运行（本机未安装 GNU Radio 3.11，也未接 HackRF One/USRP B200），仅做 Python AST/语法级静态核对与上游源码逐行对照；允许在授权靶场二次修改与测试，但修改 GNU Radio GPL 上游文件再分发时需遵守其原许可。
- 证据状态：文档核对。
