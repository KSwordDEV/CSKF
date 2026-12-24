# 卫星接收流图与 CCSDS 配置拆解（R-DEEP-048）

语言/运行时：Python 3（GNU Radio 流图）与 GNU Radio GRC YAML 参数 ｜ 平台与架构：Linux x86_64（隔离实验主机，离线 IQ 文件或合规 SDR） ｜ 依赖与版本：GNU Radio 3.10/3.11（兼容性未实测；gr-ccsds 上游注释与示例面向 GNU Radio 3.8 时代）、gr-dvbs2rx 提交 `130c31576cfeebb1a5842b24ccaf4a561b6a9990`、gr-ccsds（K4KDR fork）提交 `502822e33cc5eb72200baba06b167bd0bab23ae0`、libfec/libldpc、Python 3 ｜ 前提与权限：仅接收自有或书面授权频段的信号；使用离线 IQ 或合规 SDR，普通用户运行 ｜ 动作：逐段注释 DVB-S2 与 CCSDS 接收流图、IQ 输入与解码参数 ｜ 占位符：`<IQ_FILE>`、`<IQ_FORMAT>`、`<SAMP_RATE>`、`<SYM_RATE>`、`<SPS>`、`<ROLLOFF>`、`<FRAME_SIZE>`、`<CONSTELLATION>`、`<CODE_RATE>`、`<GOLD_CODE>`、`<PLS_FILTER_LO>`、`<PLS_FILTER_HI>`、`<OUT_TS_FILE>`、`<CCSDS_IQ_FILE>`、`<CCSDS_INPUT_RATE>`、`<CCSDS_SYMBOL_RATE>`、`<ASM_HEX>`、`<LDPC_PAR_FILE>`、`<CCSDS_OUT_FILE>` ｜ 证据状态：静态摘录

## 用途与边界

本卡把 `gr-dvbs2rx`（DVB-S2 接收）与 `gr-ccsds`（CCSDS 帧同步/LDPC）的接收流图与 IQ 输入参数逐段注释，块内字段与默认值对照上游 `apps/dvbs2-rx`、`examples/dvbs2_rx.grc`、`examples/move2_postprocessing/move2_postprocessing.grc`、`grc/*.block.yml` 与 `include/ccsds/frame_sync_config.h`。仅用于自有或书面授权频段的**被动接收**与离线 IQ 分析；不涉及发射、干扰或未授权频段接收。IQ 采集入口见 `无线与射频安全/命令卡/无线命令卡/SDR接收.md`（R-RF-14），协议机制见 [卫星链路协议与终端栈](../机制长文/卫星链路协议与终端栈.md)。

**版本差异说明**：`gr-ccsds` 的 K4KDR fork 在 `frame_sync_config.h` 中保留 `TODO remove this once gr-ccsds is ported to GNURadio 3.8` 注释，示例说明属于 GNU Radio 3.8 时代；`gr-dvbs2rx` 面向较新的 GNU Radio。任务要求的 GNU Radio 3.10/3.11 兼容性**未在本次环境实测**，若 API 或 GRC 格式变化，以本机 `grcc` 生成结果与 `help(<block>)` 为准。

## 占位符与校验

| 占位符 | 示例值（仅文档/实验） | 使用位置 |
| --- | --- | --- |
| `<IQ_FILE>` / `<IQ_FORMAT>` | `/data/lab_iq.cfile` / `complex` 或 `u8` | dvbs2rx 输入源与归一化 |
| `<SAMP_RATE>` / `<SYM_RATE>` / `<SPS>` | `2000000` / `1000000` / `2` | 采样率、符号率与每符号采样数 |
| `<ROLLOFF>` / `<FRAME_SIZE>` | `0.2` / `normal` | RRC 与帧长（`normal`=64800、`short`=16200） |
| `<CONSTELLATION>` / `<CODE_RATE>` | `QPSK` / `1/4` | MODCOD 拆分后的调制与码率 |
| `<GOLD_CODE>` / `<PLS_FILTER_LO>` / `<PLS_FILTER_HI>` | `0` / `0xFFFFFFFFFFFFFFFF` / `0xFFFFFFFFFFFFFFFF` | PL 同步过滤参数 |
| `<CCSDS_IQ_FILE>` / `<CCSDS_INPUT_RATE>` / `<CCSDS_SYMBOL_RATE>` | `/data/ccsds_iq.cfile` / `25000` / `12500` | CCSDS 示例输入与速率 |
| `<ASM_HEX>` / `<LDPC_PAR_FILE>` | `1ACFFC1D` / `/opt/GnuRadio/AR4JA_r12_k1024n.a` | 帧同步标记与 LDPC 校验矩阵 |
| `<OUT_TS_FILE>` / `<CCSDS_OUT_FILE>` | `/data/out.ts` / `/data/ccsds_out.bin` | 输出文件 |

校验：`python -m py_compile <FLOWGRAPH_PY>` 只做 Python 语法检查，不验证 GNU Radio 块是否存在或占位符是否替换；在已安装 GNU Radio 3.10/3.11 与两个 OOT 模块的环境，可用 `grcc -o /tmp/lab_ccsds <GRC_FILE>` 验证 GRC 能否生成流图，并检查 `gnuradio-config-info --version` 与 `python3 -c "from gnuradio import dvbs2rx, ccsds"` 的导入结果。上述命令均未在本次执行环境实测。

### 1. lab_dvbs2rx_flowgraph.py 第 1/2 段：IQ 输入、u8 归一化与流控

本段是 DVB-S2 接收流图的第一部分：定义与 `dvbs2_rx.grc` 对应的变量，并建立 IQ 源。离线文件按 `IQ_FORMAT` 选择 `complex` 或 `u8`；`u8` 分支按 `apps/dvbs2-rx` 的连接方式做 `deinterleave` → `uchar_to_float` → `add_const_ff(-127.5)` → `multiply_const_ff(1/128)` → `float_to_complex`。实时源才加 `blocks.throttle`。

```python
#!/usr/bin/env python3
# lab_dvbs2rx_flowgraph.py 第 1/2 段：IQ 输入、u8 归一化与流控
# 对照 gr-dvbs2rx apps/dvbs2-rx 与 examples/dvbs2_rx.grc；仅授权频段被动接收。
from gnuradio import gr, blocks, analog
from gnuradio import dvbs2rx

# ---- 输入与解调参数（对应 dvbs2_rx.grc 变量，启动前替换占位符）----
IQ_FILE = "<IQ_FILE>"
IQ_FORMAT = "<IQ_FORMAT>"          # complex 或 u8（u8 每字节一个分量，I/Q 交织）
SAMP_RATE = float("<SAMP_RATE>")    # 通常 = <SYM_RATE> * <SPS>
SYM_RATE = float("<SYM_RATE>")
SPS = float("<SPS>")                # OOT 符号同步要求偶数整数且 >= 2
ROLLOFF = float("<ROLLOFF>")        # 0.35/0.25/0.20（S2X 可更低）
FRAME_SIZE = "<FRAME_SIZE>"         # normal=64800 / short=16200
CONSTELLATION = "<CONSTELLATION>"   # QPSK/8PSK/16APSK/32APSK
CODE_RATE = "<CODE_RATE>"           # 1/4、1/2 等
GOLD_CODE = int("<GOLD_CODE>")
PLS_FILTER_LO = int("<PLS_FILTER_LO>", 0)
PLS_FILTER_HI = int("<PLS_FILTER_HI>", 0)
OUT_TS_FILE = "<OUT_TS_FILE>"
REAL_TIME = False                   # 离线文件为 False；实时源为 True 时加 throttle

class LabDvbs2Rx(gr.top_block):
    def __init__(self):
        gr.top_block.__init__(self, "lab_dvbs2rx_flowgraph")
        # ---- IQ 源：离线文件或 u8 采集文件 ----
        in_size = gr.sizeof_char if IQ_FORMAT == "u8" else gr.sizeof_gr_complex
        src = blocks.file_source(in_size, IQ_FILE, False)
        if IQ_FORMAT == "u8":
            # 对照 apps/dvbs2-rx：uchar -> float，减 127.5 再乘 1/128 归一化
            deint = blocks.deinterleave(gr.sizeof_char, 1)
            i_f = blocks.uchar_to_float()
            q_f = blocks.uchar_to_float()
            i_off = blocks.add_const_ff(-127.5)
            q_off = blocks.add_const_ff(-127.5)
            i_norm = blocks.multiply_const_ff(1 / 128)
            q_norm = blocks.multiply_const_ff(1 / 128)
            to_c = blocks.float_to_complex(1)
            self.connect((src, 0), (deint, 0))
            self.connect((deint, 0), (i_f, 0), (i_off, 0), (i_norm, 0), (to_c, 0))
            self.connect((deint, 1), (q_f, 0), (q_off, 0), (q_norm, 0), (to_c, 1))
            source = to_c
        else:
            source = src
        if REAL_TIME:
            # 实时源限速，避免无节流回放导致 CPU 拥塞
            thr = blocks.throttle(gr.sizeof_gr_complex, SAMP_RATE, True)
            self.connect((source, 0), (thr, 0))
            source = thr
        self.source = source
```

条件：见卡头前提；仅对自有/授权频段的 IQ 文件或合规 SDR 运行；`<SPS>` 需为偶数整数且 ≥2，否则上游会回退到 in-tree 符号同步器。
检测/噪声：离线文件读取无射频辐射；实时源若误设频率或增益可能引入邻星/邻转发器信号，应结合频谱确认目标载波。

### 2. lab_dvbs2rx_flowgraph.py 第 2/2 段：AGC、旋转、符号同步、PL 同步与 FEC 解码

本段接续第 1/2 段：按 `apps/dvbs2-rx` 的顺序连接 AGC → 旋转 → 符号同步 → PL 同步 → XFECFRAME 解映射 → LDPC → BCH → BB 解扰/去头 → MPEG-TS 输出。PL 同步通过消息端口 `rotator_phase_inc` 回送频偏修正到旋转器；LDPC 通过 `llr_pdu` 把解码 LLR 回送给解映射器估计 SNR。上游说明接收流水线尚不支持 ACM/VCM 全自动切换，MODCOD 与帧长需先验给定。

```python
# lab_dvbs2rx_flowgraph.py 第 2/2 段：AGC/旋转/符号同步/PL 同步与 FEC 解码
        # 参数翻译：('DVB-S2', frame_size, code_rate, constellation)
        standard, frame_size, code_rate, constellation = dvbs2rx.params.translate(
            "DVB-S2", FRAME_SIZE, CODE_RATE, CONSTELLATION)

        # ---- 低层：AGC -> 旋转 -> 符号同步 -> PL 同步 ----
        agc = analog.agc_cc(float("<AGC_RATE>"), float("<AGC_REF>"),
                            float("<AGC_GAIN>"))
        agc.set_max_gain(65536)
        rotator = dvbs2rx.rotator_cc(0, True)
        self.connect((self.source, 0), (agc, 0), (rotator, 0))

        # OOT 符号同步：sps, loop_bw, damping, rolloff, rrc_delay, n_subfilt, interp
        sym_sync = dvbs2rx.symbol_sync_cc(
            SPS, float("<LOOP_BW>"), float("<DAMPING>"), ROLLOFF,
            int("<RRC_DELAY>"), int("<RRC_NFILTS>"), 0)
        self.connect((rotator, 0), (sym_sync, 0))

        # PL 同步：gold_code, freq_est_period, sps, debug_level, acm_vcm,
        # multistream, pls_filter_lo, pls_filter_hi
        plsync = dvbs2rx.plsync_cc(
            GOLD_CODE, int("<FREQ_EST_PERIOD>"), SPS, int("<DEBUG_LEVEL>"),
            bool(int("<ACM_VCM>")), bool(int("<MULTISTREAM>")),
            PLS_FILTER_LO, PLS_FILTER_HI)
        self.msg_connect((plsync, "rotator_phase_inc"), (rotator, "cmd"))
        self.connect((sym_sync, 0), (plsync, 0))

        # ---- 上层：XFECFRAME 解映射 -> LDPC -> BCH -> BB 解扰/去头 ----
        demapper = dvbs2rx.xfecframe_demapper_cb(
            frame_size, code_rate, constellation)
        ldpc = dvbs2rx.ldpc_decoder_bb(
            standard, frame_size, code_rate, constellation,
            dvbs2rx.OM_MESSAGE, dvbs2rx.INFO_OFF,
            int("<LDPC_ITERATIONS>"), int("<DEBUG_LEVEL>"))
        bch = dvbs2rx.bch_decoder_bb(
            standard, frame_size, code_rate,
            dvbs2rx.OM_MESSAGE, int("<DEBUG_LEVEL>"))
        bbdescrambler = dvbs2rx.bbdescrambler_bb(standard, frame_size, code_rate)
        bbdeheader = dvbs2rx.bbdeheader_bb(standard, frame_size, code_rate,
                                           int("<DEBUG_LEVEL>"))
        self.msg_connect((ldpc, "llr_pdu"), (demapper, "llr_pdu"))
        self.connect((plsync, 0), (demapper, 0), (ldpc, 0),
                     (bch, 0), (bbdescrambler, 0), (bbdeheader, 0))

        # 输出 MPEG-TS（若只要 BBFRAME，可直接接 bbdescrambler）
        sink = blocks.file_sink(gr.sizeof_char, OUT_TS_FILE)
        self.connect((bbdeheader, 0), (sink, 0))

if __name__ == "__main__":
    tb = LabDvbs2Rx()
    tb.run()
```

条件：见卡头前提；`<CONSTELLATION>`/`<CODE_RATE>`/`<FRAME_SIZE>` 必须与目标载波实际 MODCOD 一致；`<PLS_FILTER_LO>`/`<PLS_FILTER_HI>` 在 CCM 模式下按目标 PLS 设置，ACM/VCM 可用全 1 掩码并开调试日志观察 PLSC。
检测/噪声：接收端只做被动解调；PL 同步失锁、LDPC/BCH 误码与 ACM 切换都会表现为帧计数/FER 变化，需与真实信号劣化或配置错误区分。

### 3. dvbs2_rx.grc 第 1/1 段：GRC 变量与默认值注记

本段把 `examples/dvbs2_rx.grc` 的变量与默认值列成注释清单，便于与第 1–2 段 Python 流图对照。`code_rate` 与 `constellation` 由 `modcod` 派生（`code_rate = modcod.upper().replace("8PSK","").replace("QPSK","")`，`constellation = modcod.replace(code_rate,"")`）；`plframe_len=33282`、`plheader_len=90`、`pilot_len=int((360-1)/16)*36` 为示例派生常量。输入输出使用 `blocks_fd_source`（complex）与 `blocks_fd_sink`（byte）。

```yaml
# dvbs2_rx.grc 参数注记（gr-dvbs2rx examples/dvbs2_rx.grc）
# 仅用于授权频段被动接收；与 lab_dvbs2rx_flowgraph.py 参数一一对应。
variables:
  modcod: "QPSK1/4"            # 拆成 constellation=QPSK、code_rate=1/4
  frame_size: "normal"         # normal=64800 / short=16200
  sps: 2                       # 每符号采样数；OOT 同步要求偶数整数 >= 2
  sym_rate: 1000000            # 符号率（Sa/s），按实际信号修改
  samp_rate: "sym_rate * sps"  # 采样率由符号率与 sps 派生
  rolloff: 0.2                 # 滚降：0.35/0.25/0.20（S2X 可更低）
  rrc_delay: 25                # RRC 延迟（符号）
  rrc_nfilts: 128              # 多相 RRC 子滤波器数
  agc_gain: 1                  # AGC 初始增益
  agc_rate: 1e-5               # AGC 速率
  agc_ref: 1                   # AGC 参考幅度
  gold_code: 0                 # PL 同步 Gold 码
  pl_freq_est_period: 20       # PL 频偏估计周期
  sym_sync_damping: 1.0        # 符号同步阻尼
  sym_sync_loop_bw: 0.0045     # 符号同步环路带宽
  plheader_len: 90             # PLHEADER 符号数（S2 固定 90）
  plframe_len: 33282           # 示例 PLFRAME 长度（按 MODCOD/帧长核对）
  pilot_len: "int((360-1)/16)*36"  # 导频符号数（每 16 slot 插 36 符号）
  debug: 0                     # 调试级别；0 关闭
  in_fd: 0                     # 文件描述符输入（0=stdin）
  out_fd: 1                    # 文件描述符输出（1=stdout）
flowgraph_io:
  blocks_fd_source: complex    # IQ 输入类型；u8 采集需在源后归一化
  blocks_fd_sink: byte         # MPEG-TS 输出类型
notes:
  # 1) 先确认中心频率/符号率/滚降，再填 modcod 与 frame_size
  # 2) 不确定 MODCOD 时用 CLI 的 ACM/VCM 与调试日志观察 PLSC
  # 3) u8 格式常见于 RTL-SDR 原始采集，需按第 1/2 段归一化
  # 4) 实时 SDR 源需限速；离线回放可关闭 throttle
  # 5) 输出 TS 可用 ffprobe/tsanalyze 离线核对，不连接外部网络
  # 6) gold_code 与 pls_filter 仅在 CCM 模式下按目标 PLS 精确过滤
  # 7) 接收参数变化后先小段回放确认锁定，再处理整段 IQ 文件
  # 8) 所有频率与站址信息仅使用授权实验值，不写入真实地面站参数
  # 9) 保留 IQ 原始文件与采集参数，便于复算与误差排查
  # 10) 调试 GUI 会额外占用 CPU，离线批处理时可关闭
  # 11) modcod 解析依赖字符串格式，8PSK/16APSK/32APSK 需按示例核对
  # 12) 若 PL 同步锁定但 FEC 失败，优先核对帧长与码率是否填反
```

条件：见卡头前提；变量名与默认值来自归档 `examples/dvbs2_rx.grc`，不同 GNU Radio 版本打开时 GRC 可能提示迁移或字段变化。
检测/噪声：GRC 仅描述参数，不产生射频行为；若 `modcod`/`frame_size` 填错，PL 同步可能锁定但 LDPC/BCH 持续失败，表现为 FER 高而非射频异常。

### 4. lab_ccsds_flowgraph.py 第 1/2 段：IQ 输入、AGC、RRC 与载波/符号同步

本段是 CCSDS 接收流图的第一部分，对照 `examples/move2_postprocessing/move2_postprocessing.grc`：输入为带 `.hdr` 元数据的 complex 文件（`blocks.file_meta_source`，`detached=True`），经 AGC、RRC 匹配滤波、时钟恢复与 Costas 环得到同步符号。示例参数为符号率 12.5e3、输入采样率 25e3（`osf = input_rate / symbol_rate = 2`）、RRC `alpha=0.5`、`ntaps=50*osf+1`。

```python
#!/usr/bin/env python3
# lab_ccsds_flowgraph.py 第 1/2 段：IQ 输入、AGC、RRC 与载波/符号同步
# 对照 gr-ccsds examples/move2_postprocessing/move2_postprocessing.grc。
from gnuradio import gr, blocks, analog, digital, filter
from gnuradio import ccsds

CCSDS_IQ_FILE = "<CCSDS_IQ_FILE>"   # 上游示例用 file_meta_source（含 .hdr）
INPUT_RATE = float("<CCSDS_INPUT_RATE>")
SYMBOL_RATE = float("<CCSDS_SYMBOL_RATE>")
OSF = int(INPUT_RATE / SYMBOL_RATE)
ASM_HEX = "<ASM_HEX>"               # 例如 1ACFFC1D，须与帧内 ASM 一致
OUT_FILE = "<CCSDS_OUT_FILE>"
# 说明：示例 input_rate=25e3、symbol_rate=12.5e3 时 osf=2；
# 若 osf 不为整数，需先重采样或调整输入速率。
# 说明：file_meta_source 的 .hdr 文件保存采样率/类型/时间戳标签。
# 说明：离线分析可去掉 Costas/时钟恢复，直接对同步符号做帧同步。

class LabCcsdsRx(gr.top_block):
    def __init__(self):
        gr.top_block.__init__(self, "lab_ccsds_flowgraph")
        # ---- IQ 源：file_meta_source(filename, repeat, detached_header, hdr) ----
        src = blocks.file_meta_source(
            CCSDS_IQ_FILE, False, True, CCSDS_IQ_FILE + ".hdr")

        # ---- AGC：rate=1e-4, reference=1.0, gain=1.0, max_gain=65536 ----
        agc = analog.agc_cc(1e-4, 1.0, 1.0, 65536)

        # ---- RRC 匹配滤波：alpha=0.5，ntaps=50*osf+1 ----
        taps = filter.firdes.root_raised_cosine(
            1.0, INPUT_RATE, SYMBOL_RATE, 0.5, 50 * OSF + 1)
        rrc = filter.fir_filter_ccf(1, taps)

        # ---- 时钟恢复：omega=osf, gain_omega=0.1, mu=0.25, gain_mu=0.05 ----
        clock = digital.clock_recovery_mm_cc(
            float(OSF), 0.1, 0.25, 0.05, 0.01)

        # ---- Costas 环：w=pi/100，2 阶，use_snr=True ----
        costas = digital.costas_loop_cc(3.141592653589793 / 100.0, 2, True)
        self.connect((src, 0), (agc, 0), (rrc, 0), (clock, 0), (costas, 0))
        self.sym = costas
```

条件：见卡头前提；`<CCSDS_IQ_FILE>` 与同名 `.hdr` 必须存在且元数据中的采样率/类型与实际一致；`<CCSDS_INPUT_RATE>`/`<CCSDS_SYMBOL_RATE>` 决定 `osf`，须为整数倍关系。
检测/噪声：离线回放无射频发射；若 IQ 元数据与实际格式不符，`file_meta_source` 会报头信息错误或输出异常幅度。

### 5. lab_ccsds_flowgraph.py 第 2/2 段：MPSK 检测、帧同步、LDPC 与输出

本段接续第 1/2 段：`frame_sync` 直接接收 complex 符号流，输出消息经 `randomiser_softbits`、`ldpc_decoder`、`soft_to_hard_message` 后由 `blob_msg_source_b` 转为字节流输出。`mpsk_detector_soft_cf`（示例 M=2，BPSK）与 `mpsk_ambiguity_resolver_f`（示例 M=8、ASM `49E0DCC7`、阈值 1、相关阈值 0.8、`frame_len=2*128`）在上游示例中作为旁路诊断（其输出为 message），不接入 `frame_sync` 的流输入。`frame_sync_config` 与 `frame_generation_config` 的构造签名来自归档头文件。

```python
# lab_ccsds_flowgraph.py 第 2/2 段：帧同步、LDPC 与输出（MPSK 检测为旁路诊断）
        # ---- 可选诊断支路：MPSK 软检测与相位模糊解析 ----
        det = ccsds.mpsk_detector_soft_cf(int("<MPSK_M>"))
        amb = ccsds.mpsk_ambiguity_resolver_f(
            int("<AMB_M>"), ASM_HEX, 32, 1, 0.8, 2 * 128, 0)
        self.connect((self.sym, 0), (det, 0), (amb, 0))
        # 说明：amb 的 out 是 message 端口，仅作相位模糊/ASM 诊断，
        # 不接入 frame_sync 的 complex 流输入（与上游示例 selector 一致）。

        # ---- 帧同步配置：constellation, asm_hex, asm_len_bits,
        #      payload_len_bits, head_len_bits, tail_len_bits ----
        constellation = ccsds.constellation_ccsds_bpsk()
        sync_cfg = ccsds.frame_sync_config.make(
            constellation, ASM_HEX, 32, int("<PAYLOAD_LEN_BITS>"), 0, 0)
        # 帧生成配置：num_frames_before, num_frames_after,
        # min_correlation_pct_primary, min_correlation_pct_secondary
        gen_cfg = ccsds.frame_generation_config.make(
            int("<FRAMES_BEFORE>"), int("<FRAMES_AFTER>"), 0.0, 0.0)
        frame_sync = ccsds.frame_sync(
            sync_cfg, gen_cfg, ccsds.asm_position_list())
        self.connect((self.sym, 0), (frame_sync, 0))

        # ---- 软比特解扰（ECSS 8-bit LFSR，poly=0x95，seed=0xFF）----
        randomiser = ccsds.randomiser_softbits(0x95, 0xFF)
        self.msg_connect((frame_sync, "out"), (randomiser, "in"))

        # ---- LDPC 解码：par_file, systype, puncttype, num_punct,
        #      punct_pos, drop_invalid, verbosity ----
        ldpc = ccsds.ldpc_decoder(
            "<LDPC_PAR_FILE>", ccsds.LDPC_SYS_FRONT, ccsds.LDPC_PUNCT_BACK,
            int("<NUM_PUNCT>"), tuple(), False,
            ccsds.DECODER_VERBOSITY_QUIET)
        self.msg_connect((randomiser, "out"), (ldpc, "in"))

        # ---- 软比特转硬判决 -> blob -> 字节文件输出 ----
        soft_to_hard = ccsds.soft_to_hard_message()
        blob_src = ccsds.blob_msg_source_b(
            int("<BLOB_LEN>"), "<LENGTH_TAG_NAME>")
        self.msg_connect((ldpc, "out"), (soft_to_hard, "in"))
        self.msg_connect((soft_to_hard, "out"), (blob_src, "in"))
        # blob_msg_source_b 输出 byte 流（端口 0），接 file_sink 流端口
        sink = blocks.file_sink(gr.sizeof_char, OUT_FILE)
        self.connect((blob_src, 0), (sink, 0))

if __name__ == "__main__":
    tb = LabCcsdsRx()
    tb.run()
```

条件：见卡头前提；`<ASM_HEX>` 需与第 1/2 段及 `frame_sync_config` 一致（示例用 `49E0DCC7` 测试序列；CCSDS 标准 ASM 见机制长文第 4 节），`<LDPC_PAR_FILE>` 为 AR4JA 等校验矩阵文件路径。
检测/噪声：仅离线/被动接收；帧同步误锁定与 LDPC 失败通常由 ASM/帧长/码率配置不匹配或 SNR 不足导致，需与真实异常信号区分。

### 6. move2_postprocessing.grc 第 1/1 段：CCSDS 示例参数注记

本段把 `examples/move2_postprocessing/move2_postprocessing.grc` 的关键参数与默认值列成注释清单，便于与第 4–5 段 Python 流图对照。示例为 MOVE-II 下行 BPSK：`symbol_rate=12.5e3`、`input_rate=25e3`、`osf=2`；帧同步 `sync_marker='49E0DCC7'`、`sync_num_bits=32`、`payload_len_bits=1024*2`、头尾各 0 位；LDPC 使用 `AR4JA_r12_k1024n.a`、`sys_front`、`punct_back`、`num_punct=512`。

```yaml
# move2_postprocessing.grc 参数注记（gr-ccsds examples/move2_postprocessing）
# 仅用于授权频段被动接收；示例为 MOVE-II 下行 BPSK 离线后处理。
variables:
  symbol_rate: 12.5e3          # 符号率（Sa/s）
  input_rate: 25e3             # IQ 采样率；osf = input_rate/symbol_rate
  osf: "int(input_rate/symbol_rate)"  # 过采样因子（>= 2）
  constellation_ccsds: bpsk    # 调制：示例 BPSK
  frame_sync_config:
    sync_marker: "49E0DCC7"    # 示例 ASM（十六进制，32 位）
    sync_num_bits: 32          # ASM 有效位数
    payload_len_bits: "int(1024*2)"  # 载荷位数（按帧长修改）
    num_head_bits: 0           # 输出帧前附加位数（0=不附加 ASM）
    num_tail_bits: 0           # 输出帧后附加位数
  frame_gen_config:
    numbefore: 5               # 找到 ASM 后向前预测的次级帧数
    numafter: 0                # 找到 ASM 后向后预测的次级帧数
    thresholdprimary: 0.0      # 主帧最小相关百分比
    thresholdsecondary: 0.0    # 次级帧最小相关百分比
blocks:
  blocks_file_meta_source: "complex; hdr_file=input_file+'.hdr'; detached=True"
  analog_agc_xx: "gain=1.0, rate=1e-4, reference=1.0, max_gain=65536"
  root_raised_cosine_filter: "alpha=0.5, ntaps=50*osf+1"
  digital_clock_recovery_mm_xx: "omega=osf, mu=0.25, gain_mu=0.05, gain_omega=0.1"
  digital_costas_loop_cc: "order=2, w=pi/100.0, use_snr=True"
  ccsds_mpsk_detector_soft_cf: "M=2"
  ccsds_mpsk_ambiguity_resolver_f: "M=8, ASM=49E0DCC7, ASM_len=32, threshold=1, corr_threshold=0.8, frame_len=2*128, num_tail_sym=0"
  ccsds_randomiser_softbits: "poly=0x95, seed=0xFF"
  ccsds_frame_sync: "sync_config=frame_sync_config, gen_config=frame_gen_config"
  ccsds_ldpc_decoder: "par_file=<LDPC_PAR_FILE>, systype=sys_front, puncttype=punct_back, num_punct=512, drop_invalid=False, verbosity=QUIET"
  ccsds_soft_to_hard_message: "message in/out"
  ccsds_blob_msg_source_b: "blob_len=128"
  blocks_file_meta_sink: "type=byte, detached=True, max_seg_size=1000000, rel_rate=input_rate/symbol_rate"
notes:
  # 1) 示例 README 写 GNU Radio 3.8 时代；3.10/3.11 兼容性未实测
  # 2) ASM 49E0DCC7 为示例测试标记，不是 CCSDS 标准 ASM
  # 3) LDPC 校验矩阵文件需按实际码率与信息位长度准备
  # 4) 帧长/载荷位/ASM 位数三者必须匹配，否则 frame_sync 无法稳定锁定
  # 5) 输出文件含 .hdr 元数据，离线分析时保留头文件
  # 6) numbefore/numafter 影响次级帧预测，弱信号时可先置 0 减少误帧
  # 7) randomiser_softbits 的 poly/seed 需与发送端伪随机化配置一致
```

条件：见卡头前提；示例参数仅用于 MOVE-II 类离线数据或自建测试向量，实际任务需替换 `symbol_rate`、`input_rate`、`ASM`、`payload_len_bits` 与 `par_file`。
检测/噪声：GRC 参数注记不产生射频行为；参数不匹配表现为帧同步无输出或 LDPC 失败，属配置问题。

## 预期输出与失败分支

- `python -m py_compile <FLOWGRAPH_PY>` 仅验证语法；在具备 GNU Radio 3.10/3.11 与 OOT 模块的环境，`python3 -c "from gnuradio import dvbs2rx, ccsds"` 成功导入说明模块已安装，`grcc` 可把 `.grc` 转成 Python。若导入失败或 `grcc` 报字段不识别，多为 GNU Radio 版本/API 差异（尤其 gr-ccsds 的 3.8 时代代码）。
- DVB-S2 流图正常时：PL 同步锁定后输出 MPEG-TS，FER/误帧计数趋于稳定；失败分支包括 `<SPS>` 非偶数导致回退 in-tree 同步、MODCOD/帧长填错导致 PL 锁定但 LDPC/BCH 持续失败、IQ 格式误设为 `u8`/`complex` 导致幅度与星座异常、`<PLS_FILTER_LO/HI>` 过滤掉目标 PLS。
- CCSDS 流图正常时：帧同步持续输出消息，LDPC 解码后 blob 源输出字节；失败分支包括 ASM/帧长/载荷位不匹配导致无同步、`<LDPC_PAR_FILE>` 路径错误或码率不匹配、`<CCSDS_INPUT_RATE>`/`<CCSDS_SYMBOL_RATE>` 非整数倍导致 `osf` 错误、伪随机化开关假设与实际不符导致 LDPC 失败。
- 以上均为文档核对与静态摘录，未在本次执行环境运行 GNU Radio 或接收真实信号。

## 对应检测观测

- 接收端：PL 同步锁定/失锁、MODCOD 与 TYPE 解析、FER/误帧率、LDPC 迭代次数、BCH 纠错计数、CCSDS 帧同步相关峰与 LDPC 校验状态；日志关注参数变更（中心频率、符号率、滚降、ASM、码率）与解调器异常重启。
- 信号面：目标频段占用、载波带宽、导频周期性、邻星/邻转发器干扰、SNR 与锁定时间；被动接收不应对链路产生可观测影响。
- 文件与主机面：IQ 采集文件的采样率/中心频率元数据、`.hdr` 头文件完整性、输出 TS/字节流的校验和与帧计数连续性；运维面关注 OOT 模块来源与版本（提交哈希）及异常插件加载。
- 机制与字段见 [卫星链路协议与终端栈](../机制长文/卫星链路协议与终端栈.md) 第 2–5、8 节；ATT&CK 映射：本卡为接收流图与参数拆解，不凭猜测填 Technique ID，写检测规则时按具体行为核对编号。

## 清理与回滚

1. 停止实验流图进程，删除临时生成的 `lab_dvbs2rx_flowgraph.py`、`lab_ccsds_flowgraph.py`、GRC 转换产物与 `/tmp` 下临时目录。
2. 删除本次测试产生的 IQ 文件、`.hdr` 元数据、TS/字节输出与日志；若使用 SDR，断开天线或关闭接收，确认未对授权频段之外进行采集。
3. 卸载或回退本次安装的 OOT 模块（`gr-dvbs2rx`、`gr-ccsds`）与依赖（libfec/libldpc），恢复 GNU Radio 原始模块列表；保留提交哈希与校验和记录以便复核。
4. 在实验台账中记录接收频段授权、采集时间、参数与清理时间；不保留未授权频段的 IQ 数据。

## 来源与许可

- 上游原文：`gr-dvbs2rx`（canonical `igorauad/gr-dvbs2rx`，提交 `130c31576cfeebb1a5842b24ccaf4a561b6a9990`，GPL-3.0，[COPYING](上游原文/gr-dvbs2rx-130c315/COPYING)），归档 `apps/dvbs2-rx`、`examples/dvbs2_rx.grc`、`grc/dvbs2rx_plsync_cc.block.yml`、`python/dvbs2rx/params.py`、`README.md`；`gr-ccsds`（`K4KDR/gr-ccsds` fork，提交 `502822e33cc5eb72200baba06b167bd0bab23ae0`，源码头与 CMake 声明 GPL-3.0-or-later，fork 无独立 LICENSE 文件，按源码头许可记录），归档 `CMakeLists.txt`、`README.md`、`examples/move2_postprocessing/move2_postprocessing.grc`、`grc/ccsds_frame_sync.block.yml`、`grc/ccsds_ldpc_decoder.block.yml`、`include/ccsds/frame_sync_config.h`。均于 2026-12-24 取得并原样保存，见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；**独立归档，不并入自写 MIT 内容**。
- 机制出处：[卫星链路协议与终端栈](../机制长文/卫星链路协议与终端栈.md)（ETSI EN 302 307-1/-2、CCSDS 131.0-B-5/132.0-B-3）；IQ 采集入口：`无线与射频安全/命令卡/无线命令卡/SDR接收.md`。
- 自写部分：本库原创，MIT 许可；证据状态为**静态摘录**（流图结构与参数来自归档上游源码/GRC/头文件，GNU Radio 3.10/3.11 兼容性与实际解调未实测）。适用条件：仅用于自有或书面授权频段的被动接收与离线分析；不得用于发射、干扰或未授权接收。
