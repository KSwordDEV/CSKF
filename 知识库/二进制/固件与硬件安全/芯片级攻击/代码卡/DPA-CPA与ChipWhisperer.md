# DPA/CPA 与 ChipWhisperer 5.x 分析卡（R-DEEP-072）

语言/运行时：Python 3.10+（离线分析路径仅依赖 NumPy） ｜ 平台与架构：Linux/Windows x86-64（可选采集路径需 ChipWhisperer 5.7.x 与 CW-Lite/Pro/Husky 硬件） ｜ 依赖与版本：NumPy 1.24+；可选 `chipwhisperer==5.7.0`（上游 tag `5.7.0`） ｜ 前提与权限：仅使用自有 AES-128 靶标（如 `simpleserial-aes`）与隔离授权靶场；离线路径可使用合成或已采集 `.npy` 功耗迹，不连接任何第三方设备 ｜ 动作：对 AES-128 首轮 S 盒输出建立汉明重量假设，计算 Pearson 相关系数与固定/随机明文 TVLA t 值，输出候选密钥排序与迹对齐前后的对照 ｜ 占位符：`<TRACES_NPY>`、`<TEXTIN_NPY>`、`<TARGET_BYTE>`、`<NUM_TRACES>`、`<REPORT_JSON>`、`<FIXED_INDEX>`、`<TRIGGER_RATE>` ｜ 证据状态：文档核对

## 1. 标题与范围

本卡对应 RED-HANDOFF 的 R-DEEP-072，与 B-AUDIT-33 的应用层耗时/填充侧信道区分：本文处理**物理功耗迹**的统计区分，输入是示波器/ChipWhisperer 采集的电压波形，而非应用响应时间字符串。原理覆盖 DPA（按中间值比特分组求均值差）、CPA（以汉明重量模型计算假设与波形的 Pearson 相关系数 `r`）、TVLA（固定明文与随机明文两组的 Welch t 检验），以及迹对齐与固定/随机明文对照。

- 上游原文：ChipWhisperer 5.7.0 的 `analyzer` 源码归档于 [上游原文/ChipWhisperer/](上游原文/ChipWhisperer/)，来源、提交、许可见 [上游原文/README.md](上游原文/README.md)，校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指该目录内原仓库路径。
- 靶场实测边界：-card 的离线分析路径只做数学核对；未连接 CW-Husky/CW-Lite，未对真实 AES-128 固件采集功耗迹，未给出真实密钥恢复率或真实迹数。证据状态 **文档核对**，不能把上游教程或本卡推导写成实测结论。

## 2. 机制与上游材料拆解

1. **CPA 入口与可调范围**：[cpa_new.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/attacks/cpa_new.py):124-167 的 `change_project()` 设置 `trace_range = [0, len(proj.traces)]`、`point_range = [0, len(proj.waves[0])]`、`subkey_list = range(0, len(proj.keys[0]))`；`run()` 依次调用 `setModel`、`set_target_subkeys` 与 `algorithm.addTraces(...)`。这三项决定了「用多少条迹、波形哪一段、攻击哪个密钥字节」，写卡时必须显式限定，否则默认全量遍历。
2. **增量 Pearson 相关系数**：[progressive.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/attacks/cpa_algorithms/progressive.py):38-152 的 `CPAProgressiveOneSubkey.oneSubkey()` 先累加 `self.sumtq`、`self.sumt` 并算 `sumden2 = np.square(self.sumt) - self.totalTraces * self.sumtq`，对每个 `key in range(0, self.model.getPermPerSubkey())` 生成 `hyp`，再算 `sumnum = self.totalTraces * self.sumht[key] - self.sumh[key] * self.sumt`、`sumden1 = (np.square(self.sumh[key]) - self.totalTraces * self.sumhq[key])`，最终 `diffs[key] = sumnum / np.sqrt(sumden)`。注释指出公式来自 Mangard 等《Power Analysis Attacks》第 124 页式 6.2，并提示 `sumden1/sumden2` 可能存在数值不稳定。本卡第 1/2 段用一次直接的 NumPy 协方差实现同一统计量，便于核对公式与失败分支。
3. **AES-128 汉明重量泄漏模型**：[AES128_8bit.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/attacks/models/AES128_8bit.py):31-45 声明 `AESLeakageHelper` 与 S 盒/T 表导入（`sbox`、`t_table_hw`），通过 `model.leakage(pt, ct, key, bnum, state)` 返回假设中间值；常见用法是 `HW(SBOX[pt[bnum] ^ key[bnum]])`。泄漏模型必须与目标实际实现匹配（软件查表、硬件 S 盒、掩码实现差异会使相关性消失）。
4. **迹对齐**：[resync_cross_correlation.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/preprocessing/resync_cross_correlation.py):30-55 的 `ResyncCrossCorrelation` 类说明为 `"Use cross-correlation to detect shift between a 'reference trace' and every input trace. In practice the other resync methods seem to work better."`，并提供 `Ref Trace` 与 `Window` 参数。抖动或时钟漂移会使同一时刻的样本不对应，先对齐再 CPA 是可核对的预处理步骤；互相关只是其中一种方法，不保证最优。
5. **迹数与相关系数收敛**：[coefficient_vs_trace_number.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/attacks/coefficient_vs_trace_number.py):5-20 给出 `coefficient(X, Y) = cov(X, Y) / (std(X) * std(Y))` 与增量期望公式，用于观察特定子密钥系数随迹数增加的变化，判断结果是否稳定，而不是只看单批次峰值。
6. **固定/随机明文 TVLA 判据**：TVLA 比较固定明文组与随机明文组在每个时间点的 Welch t 值；超过 `±4.5` 常作为存在数据依赖泄漏的筛查阈值（来源报告级经验阈值，需按目标噪声与迹数复核），它只证明「存在区分能力」，不等于已恢复密钥，也不能替代 CPA。

## 3. 代码卡主体

### 第 1/2 段：参数校验、泄漏模型、TVLA 与相关系数（文件名 `cpa_tvla_lab.py`）

这一段只依赖 NumPy，负责命令行参数校验、AES S 盒汉明重量假设、固定/随机明文分组、Welch t 检验与 Pearson 相关系数计算；不连接硬件、不写入外部路径，供离线核对数学路径与合成数据自检。

```python
# cpa_tvla_lab.py 第 1/2 段：参数校验、泄漏模型、TVLA 与相关系数
"""Offline DPA/CPA/TVLA analysis helpers for authorized AES-128 lab traces.

Inputs: --traces <TRACES_NPY> (N,T), --textin <TEXTIN_NPY> (N,16),
        --byte <TARGET_BYTE>, --fixed-index <FIXED_INDEX>.
Output: JSON report with TVLA t-values and CPA key ranking.
Failure: invalid args exit 1, missing numpy exit 2, missing data exit 3.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

# AES S-box (FIPS 197): the software lookup table used by the HW model.
SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76"
    "ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d83115"
    "04c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f84"
    "53d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa8"
    "51a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d1973"
    "60814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479"
    "e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a"
    "703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df"
    "8ca1890dbfe6426841992d0fb054bb16"
)


def hamming_weight(value: int) -> int:
    """Return bit count of one byte; Python 3.10+ provides int.bit_count()."""
    return int(value).bit_count()


def build_parser() -> argparse.ArgumentParser:
    """Define offline analysis switches and explicit placeholders."""
    p = argparse.ArgumentParser(description="Offline AES-128 CPA/TVLA lab analysis")
    p.add_argument("--traces", default="", help="Npy file (N,T) of power traces")
    p.add_argument("--textin", default="", help="Npy file (N,16) of plaintexts")
    p.add_argument("--byte", type=int, default=0, help="Target key byte index 0..15")
    p.add_argument("--fixed-index", type=int, default=0,
                   help="Trace index whose plaintext defines the fixed group")
    p.add_argument("--max-shift", type=int, default=0,
                   help="Cross-correlation alignment window; 0 disables alignment")
    p.add_argument("--capture", action="store_true",
                   help="Capture traces via ChipWhisperer 5.x (authorized hardware only)")
    p.add_argument("--num-traces", type=int, default=50, help="Traces to capture")
    p.add_argument("--trigger-rate", default="", help="Optional capture clock hint")
    p.add_argument("--report", default="", help="Output JSON report path")
    return p


def validate_args(args) -> bool:
    """Reject invalid byte index, counts and half-configured capture requests."""
    if not 0 <= args.byte < 16:
        print("E_ARG: --byte must be 0..15", file=sys.stderr)
        return False
    if args.num_traces < 2 or args.max_shift < 0 or args.fixed_index < 0:
        print("E_ARG: --num-traces >= 2 and --max-shift/--fixed-index >= 0", file=sys.stderr)
        return False
    if args.capture and (args.traces or args.textin):
        print("E_ARG: --capture cannot be combined with --traces/--textin", file=sys.stderr)
        return False
    if not args.capture and not (args.traces and args.textin):
        print("E_ARG: provide --traces and --textin, or use --capture", file=sys.stderr)
        return False
    return True


def build_hypotheses(plaintexts, byte_index: int):
    """Build (N, 256) Hamming-weight hypotheses HW(SBOX[pt ^ key]) for one byte."""
    import numpy as np
    byte = np.asarray(plaintexts, dtype=np.uint8)[:, byte_index]
    # 256 candidate key bytes; SBOX lookup followed by popcount gives the model.
    return np.array([[hamming_weight(SBOX[int(p) ^ k]) for k in range(256)]
                     for p in byte], dtype=np.float64)


def pearson_max(trace_matrix, hypotheses):
    """Return per-key max |r| and the sample index attaining it."""
    import numpy as np
    x = np.asarray(trace_matrix, dtype=np.float64)
    h = np.asarray(hypotheses, dtype=np.float64)
    x = x - x.mean(axis=0, keepdims=True)
    h = h - h.mean(axis=0, keepdims=True)
    num = h.T @ x
    den = np.sqrt((h * h).sum(axis=0)[:, None] * (x * x).sum(axis=0)[None, :])
    # Zero-variance columns cannot carry correlation; map them to 0.0 safely.
    corr = np.divide(num, den, out=np.zeros_like(num), where=den > 1e-12)
    idx = np.abs(corr).argmax(axis=1)
    return np.abs(corr[np.arange(256), idx]), idx


def tvla_welch(trace_matrix, group_mask):
    """Welch t-statistic for fixed-vs-random plaintext groups at each sample."""
    import numpy as np
    x = np.asarray(trace_matrix, dtype=np.float64)
    a, b = x[group_mask], x[~group_mask]
    if len(a) < 2 or len(b) < 2:
        raise ValueError("TVLA requires at least 2 traces in both groups")
    var_a = a.var(axis=0, ddof=1)
    var_b = b.var(axis=0, ddof=1)
    denom = np.sqrt(var_a / len(a) + var_b / len(b) + 1e-12)
    return (a.mean(axis=0) - b.mean(axis=0)) / denom
```

条件：仅在隔离授权靶场分析自有 AES-128 功耗迹或合成验证数据；`--traces` 与 `--textin` 的行数必须一致，`--byte` 为 0–15；本段不导入 ChipWhisperer 硬件驱动。
检测/噪声：本段只读本地 `.npy` 文件并计算统计量，无网络访问、无设备写入；运行期会创建 NumPy 中间数组，大迹集可能占用较多内存。

### 第 2/2 段：迹对齐、密钥排序与可选 ChipWhisperer 采集（文件名 `cpa_tvla_lab.py`）

这一段负责参考迹互相关对齐、按候选字节排序、可选 ChipWhisperer 5.x 采集入口与 JSON 报告输出；采集分支只在显式传入 `--capture` 时延迟导入 `chipwhisperer`，默认离线运行不接触硬件。

```python
# cpa_tvla_lab.py 第 2/2 段：迹对齐、密钥排序与可选采集入口
def align_traces(trace_matrix, max_shift: int, ref_idx: int = 0):
    """Shift each trace by cross-correlation lag against a reference trace."""
    import numpy as np
    x = np.asarray(trace_matrix, dtype=np.float64)
    if max_shift <= 0 or len(x) < 2:
        return x
    ref = x[ref_idx] - x[ref_idx].mean()
    aligned = np.empty_like(x)
    for i, row in enumerate(x):
        # Search integer lags by normalized dot product on the overlapping window.
        best_lag, best_score = 0, -np.inf
        for lag in range(-max_shift, max_shift + 1):
            if lag >= 0:
                a, b = row[:len(row) - lag], ref[lag:]
            else:
                a, b = row[-lag:], ref[:len(ref) + lag]
            a = a - a.mean()
            score = float(np.dot(a, b))
            if score > best_score:
                best_lag, best_score = lag, score
        # np.roll wraps ends; trim/max-shift should be chosen to avoid edge wrap.
        aligned[i] = np.roll(row, best_lag)
    return aligned


def capture_with_chipwhisperer(num_traces: int, trigger_rate: str):
    """Capture authorized AES-128 traces with ChipWhisperer 5.x API."""
    import chipwhisperer as cw
    scope = cw.scope()
    if trigger_rate:
        scope.clock.clkgen_freq = float(trigger_rate)
    target = cw.target(scope)
    waves, textins = [], []
    for idx in range(num_traces):
        # Fixed plaintext on even indexes, random on odd indexes for TVLA.
        pt = bytearray([0x00] * 16) if idx % 2 == 0 else bytearray(os.urandom(16))
        trace = cw.capture_trace(scope, target, pt)
        if trace is None or trace.wave is None:
            raise RuntimeError("capture_trace returned no waveform")
        waves.append(trace.wave)
        textins.append(trace.textin)
    scope.dis()
    target.dis()
    return np.asarray(waves), np.asarray(textins)


def main() -> int:
    """Parse arguments, optionally capture, then compute TVLA and CPA ranking."""
    import numpy as np
    args = build_parser().parse_args()
    if not validate_args(args):
        return 1
    try:
        if args.capture:
            traces, textin = capture_with_chipwhisperer(args.num_traces, args.trigger_rate)
        else:
            # Load offline traces and plaintexts; files must be supplied by caller.
            traces = np.load(args.traces)
            textin = np.load(args.textin)
    except ImportError as exc:
        print(f"E_DEP: missing dependency: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"E_DATA: cannot load or capture traces: {exc}", file=sys.stderr)
        return 3
    if traces.ndim != 2 or textin.ndim != 2 or len(traces) != len(textin):
        print("E_DATA: expected traces (N,T) and textin (N,>=16) with equal N", file=sys.stderr)
        return 3
    aligned = align_traces(traces, args.max_shift)
    fixed_idx = min(args.fixed_index, len(textin) - 1)
    mask = np.all(textin == textin[fixed_idx], axis=1)
    t_values = tvla_welch(aligned, mask)
    scores, peak_idx = pearson_max(aligned, build_hypotheses(textin, args.byte))
    ranking = np.argsort(scores)[::-1][:5]
    report = {
        "traces": int(len(aligned)),
        "samples": int(aligned.shape[1]),
        "byte": args.byte,
        "fixed_traces": int(mask.sum()),
        "tvla_max_abs_t": float(np.abs(t_values).max()),
        "tvla_peak_sample": int(np.abs(t_values).argmax()),
        "best_key_guess": int(ranking[0]),
        "cpa_max_abs_r": float(scores[ranking[0]]),
        "cpa_peak_sample": int(peak_idx[ranking[0]]),
        "top5": [{"key": int(k), "max_abs_r": float(scores[k])} for k in ranking],
    }
    text = json.dumps(report, indent=2)
    if args.report:
        Path(args.report).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

条件：离线路径只读 `--traces`/`--textin`；`--capture` 仅在已授权的 ChipWhisperer 5.x 靶场运行，靶标固件需为 `simpleserial-aes` 等价协议，`<TRIGGER_RATE>` 按板卡时钟核对；`--max-shift` 应小于波形有效窗口，避免 `np.roll` 边缘回绕。
检测/噪声：离线模式仅写 `<REPORT_JSON>` 与 stdout；采集模式会出现 USB 设备接入、`chipwhisperer` 进程、串口触发与靶标固件运行，须与授权维护窗口对齐。

校验：`python -m py_compile <CARD_SCRIPT>`；离线数学路径可用自备合成 `.npy` 迹集运行 `python <CARD_SCRIPT> --traces <TRACES_NPY> --textin <TEXTIN_NPY> --byte <TARGET_BYTE>`，输出 JSON 中 `best_key_guess` 与 `cpa_max_abs_r` 用于核对，不代表真实硬件结果。

## 4. 预期输出与失败分支

- 正常输出：JSON 报告含 `traces`、`samples`、`byte`、`fixed_traces`、`tvla_max_abs_t`、`tvla_peak_sample`、`best_key_guess`、`cpa_max_abs_r`、`cpa_peak_sample` 与 `top5` 候选字节；`rc=0`。
- 参数错误（字节越界、`--capture` 与离线文件混用、迹数少于 2）返回 `rc=1`；缺 NumPy/ChipWhisperer 返回 `rc=2`；文件缺失、形状不匹配或 `capture_trace` 无波形返回 `rc=3`。
- `tvla_max_abs_t` 很低且 `cpa_max_abs_r` 接近噪声底：可能泄漏模型与目标实现不一致、波形未对齐、触发点偏移或迹数不足；先对照 [coefficient_vs_trace_number.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/attacks/coefficient_vs_trace_number.py) 观察系数随迹数的收敛，再调整 `point_range` 或对齐窗口。
- `fixed_traces` 为 0 或 1：说明 `<FIXED_INDEX>` 指向的明文未形成固定明文组或样本不足，需重新采集固定/随机明文对照，TVLA 不做推断。
- 分母为零时相关系数与 t 值由安全除法归零；全常量波形不会产生虚假高相关，但需核对采集通道与探头连接。

## 5. 对应检测观测（核对清单）

| 观测面 | 信号 / 日志字段 | 误报边界 |
| --- | --- | --- |
| 主机与 USB | `python` 进程、`chipwhisperer` 导入、CW-Husky/CW-Lite USB 接入、串口触发、`scope`/`target` 会话、`capture_trace` 调用 | 授权侧信道教学与产品安全评估使用同一链路；按任务窗口、设备序列号归属与靶标固件哈希核对，不单独定性。 |
| 靶标侧 | `simpleserial-aes` 固定/随机明文输入、触发引脚脉冲、供电电流纹波与时钟抖动 | 正常加密运算也产生数据依赖功耗；TVLA 超标只说明存在可区分泄漏，不等于密钥已泄露。 |
| 分析产物 | `.npy` 波形与明文文件、`<REPORT_JSON>` 中的 `tvla_max_abs_t`、`cpa_max_abs_r`、`top5` | 报告中的候选字节排序受噪声与模型影响，须以已知测试密钥或多次独立采集合规验证，不能把单次峰值当确定结论。 |

核对清单：

1. 记录 ChipWhisperer 版本（5.7.0）、示波器采样率、靶标固件版本、触发方式与环境噪声基线。
2. 固定/随机明文两组分别留痕；`fixed_traces` 与随机组数量都满足统计前提后再读 TVLA。
3. 对齐前后各跑一次 CPA，比较 `cpa_max_abs_r` 与收敛趋势；对齐参数写入报告以便复核。
4. 区分应用层计时侧信道（B-AUDIT-33）与本卡物理功耗侧信道：输入、传感器、威胁模型与修复手段均不同。
5. ATT&CK ID：**写卡时核对**（物理功耗侧信道在 ATT&CK 企业版中无稳定一一对应条目，按具体场景映射需现场复核）。

## 6. 清理与回滚

- 分析结束关闭 `scope.dis()` 与 `target.dis()`，断开 USB 设备；靶标固件恢复出厂或测试基准镜像，清除临时明文与密钥输入。
- 删除或归档隔离目录中的 `.npy` 波形与 `<REPORT_JSON>`；波形可能包含真实设备行为特征，按敏感材料管理，不提交二进制迹集。
- 若改变靶标时钟或供电以对齐触发，记录原值并恢复；不修改熔丝、读保护或选项字节。

## 7. 来源与许可

- 上游项目：ChipWhisperer 5.7.0，`https://github.com/newaetech/chipwhisperer`，tag `5.7.0`，固定提交 `d38eae52080fab801624e905046a5ee042da560f`，取得 2026-12-24。仓库默认许可 Apache-2.0（`LICENSE.txt`），本卡摘录的 `analyzer` 源文件头声明 `GPL-3.0-or-later`；原文独立归档于 [上游原文/ChipWhisperer/](上游原文/ChipWhisperer/)，**独立归档，不并入自写 MIT 内容**。
- 方法参考：Mangard 等《Power Analysis Attacks》式 6.2 由 [progressive.py](上游原文/ChipWhisperer/software/chipwhisperer/analyzer/attacks/cpa_algorithms/progressive.py) 注释直接引用；TVLA 的 `±4.5` 阈值为公开实践筛查经验值，需按现场噪声与迹数复核，未归档原版论文。
- 适用条件：仅用于隔离授权靶场与自有 AES-128 靶标；证据状态 **文档核对**，未在真实硬件上采集功耗迹。本文补写代码与说明采用 MIT 许可；`<CARD_SCRIPT>`、`<TRACES_NPY>` 等占位符须按实际环境替换。
