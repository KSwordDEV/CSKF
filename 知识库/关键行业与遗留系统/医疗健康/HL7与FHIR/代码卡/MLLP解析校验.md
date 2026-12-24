# MLLP 帧解析与 PHI 安全校验（R-DEEP-169）

语言/运行时：Python 3.11+（仅标准库）｜ 平台与架构：Linux/Windows x64 离线解析 ｜ 依赖与版本：无第三方依赖；口径对照 python-hl7 commit `ba1c5cb` `hl7/mllp/streams.py` 与 `hl7/parser.py` ｜ 前提与权限：仅处理已授权的本地 MLLP 字节流样本文件（回环/私网/实验台采集），只读输入、只写报告文件，不发起网络连接、不修改 HL7 报文 ｜ 动作：按 `0x0B ... 0x1C 0x0D` 切分 MLLP 帧，核对 MSH 分隔符与 ACK 控制 ID，并输出不含 PHI 值的审计摘要 ｜ 占位符：`<MLLP_CAPTURE>`、`<REPORT_FILE>` ｜ 证据状态：文档核对

### 文件名 mllp_frame_check.py 第 1/2 段：帧切分与 MSH 编码字符解析

下面一段把原始 TCP 字节流按 MLLP 边界切分为帧，并从 MSH-1/MSH-2 推导分隔符；保留 `python-hl7` 的 16 MiB 上限、杂散字节丢弃和超长块同步丢弃语义。

```python
#!/usr/bin/env python3
"""离线只读 MLLP 帧解析与摘要校验；输入为已授权的原始 TCP 载荷文件。"""

import argparse
import json
import re
import sys
from pathlib import Path

START_BLOCK = b"\x0b"          # VT：MLLP 起始定界符
END_BLOCK = b"\x1c"            # FS：MLLP 结束定界符首字节
CARRIAGE_RETURN = b"\x0d"      # CR：结束定界符第二字节
TERMINATOR = END_BLOCK + CARRIAGE_RETURN
DEFAULT_LIMIT = 16 * 1024 * 1024  # 与 python-hl7 DEFAULT_LIMIT 一致，防止异常块耗尽内存


class MllpFormatError(ValueError):
    """帧结构或 MSH 编码字符不合法时抛出，供调用方记录失败分支。"""


class Frame:
    """保存一帧的载荷、截帧前丢弃字节长度与解析告警。"""

    def __init__(self, payload: bytes, discarded: int, warnings: list[str]):
        self.payload = payload
        self.discarded = discarded
        self.warnings = warnings


def iter_frames(stream: bytes, limit: int = DEFAULT_LIMIT):
    """按 MLLP 边界逐帧产出 Frame；超长帧丢弃到下一终止符以保持流同步。"""
    offset = 0
    size = len(stream)
    while offset < size:
        # 在剩余字节中定位 0x1C 0x0D；找不到说明存在未闭合帧或尾随数据。
        end = stream.find(TERMINATOR, offset)
        if end == -1:
            raise MllpFormatError("unterminated MLLP block: 0x1C0x0D not found")
        # 在当前候选块内定位 0x0B；超长块可能含下一帧起始符，须先按 limit 判定。
        candidate = stream[offset:end]
        start = candidate.find(START_BLOCK)
        if start == -1:
            raise MllpFormatError("block does not contain Start Block 0x0B")
        if start > 0:
            # 与前导空白对应 python-hl7 的 DEBUG，非空白对应 WARNING。
            prefix = candidate[:start]
            level = "debug" if prefix.isspace() else "warning"
        else:
            prefix, level = b"", "debug"
        payload = candidate[start + 1:]
        if len(payload) > limit:
            # 超长帧后移 offset 到终止符之后，不解析载荷内容，避免缓冲区增长。
            yield Frame(b"", len(prefix), ["message_too_large: skipped to terminator"])
            offset = end + len(TERMINATOR)
            continue
        warnings = []
        if prefix:
            warnings.append(f"discarded_{level}_before_start_block: {len(prefix)} bytes")
        yield Frame(payload, len(prefix), warnings)
        # 消费本帧及其终止符，下一轮从剩余字节继续。
        offset = end + len(TERMINATOR)


def split_segments(payload: bytes):
    """按 CR 切分 HL7 段；忽略双 CR 产生的空段，与 python-hl7 parse() 对齐。"""
    text = payload.decode("utf-8", errors="replace")
    return [line for line in text.split("\r") if line.strip()]


def msh_delimiters(first_segment: str):
    """从 MSH/FHS/BHS 段提取字段、重复、组件、转义、子组件分隔符。"""
    if first_segment[:3] not in ("MSH", "FHS", "BHS"):
        raise MllpFormatError(f"first segment must be MSH/FHS/BHS, got {first_segment[:3]!r}")
    if len(first_segment) < 4:
        raise MllpFormatError("header segment has no field separator")
    field_sep = first_segment[3]
    # MSH-2 编码字符从索引 4 起，到下一个字段分隔符为止。
    end = first_segment.find(field_sep, 4)
    enc = first_segment[4:] if end == -1 else first_segment[4:end]
    # 按 HL7 v2 默认补齐：重复 ~、组件 ^、转义 \、子组件 &。
    return {
        "field": field_sep,
        "repeat": enc[0] if len(enc) > 0 else "~",
        "component": enc[1] if len(enc) > 1 else "^",
        "escape": enc[2] if len(enc) > 2 else "\\",
        "subcomponent": enc[3] if len(enc) > 3 else "&",
    }
```

条件：仅在隔离实验台或自有离线采集样本上运行；输入文件为原始 TCP 字节流而非已解析文本，且不含真实患者数据。
检测/噪声：杂散字节、未闭合帧与超长帧均为协议异常候选，但接口引擎重连和 `\r\n` 补白也会触发；对应检测观测见 [接口机制.md](../接口机制.md) 第 5 节。

### 文件名 mllp_frame_check.py 第 2/2 段：PHI 安全摘要与命令行入口

下面一段只提取结构性字段（消息类型、控制 ID、版本、ACK 码与错误码），对整个 PID/OBX 值做脱敏计数，避免报告回显患者信息。

```python
def field_at(segment: str, index: int, field_sep: str) -> str:
    """按 1-based 字段序号取段内字段；MSH-1/2 即分隔符本身，不参与转义。"""
    parts = segment.split(field_sep)
    is_header = segment.startswith(("MSH", "FHS", "BHS"))
    # MSH-1 是字段分隔符自身，不出现在 split 结果中：MSH-2 对应 parts[1]，
    # MSH-9 对应 parts[8]，MSH-12 对应 parts[11]；其他段 PID-1 对应 parts[1]。
    if index >= len(parts) + (1 if is_header else 0):
        return ""
    if is_header:
        return parts[index - 1] if index >= 2 else field_sep
    return parts[index]


def summarize_frame(frame: Frame):
    """生成单帧脱敏摘要；不输出 PID/OBX 的原始值，只记录段计数与长度。"""
    segments = split_segments(frame.payload)
    if not segments:
        raise MllpFormatError("empty HL7 payload")
    delims = msh_delimiters(segments[0])
    fsep = delims["field"]
    summary = {
        "frame_bytes": len(frame.payload),
        "discarded_before_start": frame.discarded,
        "warnings": list(frame.warnings),
        "delimiters": delims,
        "segment_counts": {},
        "msh": {},
        "msa": {},
        "err_codes": [],
    }
    # 统计段类型分布，用于观察 OBX 携带嵌入文档时的异常体积。
    for seg in segments:
        sid = seg[:3]
        summary["segment_counts"][sid] = summary["segment_counts"].get(sid, 0) + 1
    msh = segments[0]
    # 仅采集非患者身份的结构性头字段：MSH-9 消息类型、MSH-10 控制 ID、MSH-12 版本。
    summary["msh"] = {
        "message_type": field_at(msh, 9, fsep),
        "control_id": field_at(msh, 10, fsep),
        "version_id": field_at(msh, 12, fsep),
    }
    for seg in segments:
        if seg.startswith("MSA|") or seg.startswith("MSA" + fsep):
            # MSA-1 为 ACK 码，MSA-2 为被确认消息的控制 ID；MSA-3 文本可能含错误明细。
            summary["msa"] = {
                "ack_code": field_at(seg, 1, fsep),
                "ack_control_id": field_at(seg, 2, fsep),
            }
        elif seg.startswith("ERR") and re.match(r"^ERR[" + re.escape(fsep) + r"]", seg):
            # v2.5+ 的 ERR-3 为 HL7 Table 0357 错误码；只取首组件避免回显用户消息。
            err3 = field_at(seg, 3, fsep)
            if err3:
                summary["err_codes"].append(err3.split(delims["component"])[0])
    # PID/OBX 不做字段值输出，避免日志或报告二次泄露 PHI。
    return summary


def main(argv=None):
    """解析命令行参数并写出 JSON 摘要；任何格式错误返回非零退出码。"""
    parser = argparse.ArgumentParser(description="Read-only MLLP frame audit")
    parser.add_argument("--input", required=True, help="raw TCP payload capture file")
    parser.add_argument("--report", required=True, help="output JSON report path")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="max block bytes")
    args = parser.parse_args(argv)
    raw = Path(args.input).read_bytes()
    frames, errors = [], []
    try:
        for idx, frame in enumerate(iter_frames(raw, args.limit), start=1):
            try:
                item = summarize_frame(frame)
                item["frame_index"] = idx
                frames.append(item)
            except MllpFormatError as exc:
                errors.append({"frame_index": idx, "error": str(exc)})
    except MllpFormatError as exc:
        errors.append({"frame_index": len(frames) + 1, "error": str(exc)})
    report = {"frames": frames, "errors": errors}
    Path(args.report).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    # 有解析错误时返回 2，便于批处理脚本识别告警；正常输出返回 0。
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
```

条件：报告文件写入本地授权目录；输入样本须事先去除真实患者信息或仅含合成数据。
检测/噪声：`err_codes` 与 `msa.ack_code` 可提示 `AR/AE` 与 Table 0357 拒绝原因，但业务拒绝与版本不兼容同样会出现；ATT&CK ID 写卡时核对。

校验：`python -m py_compile mllp_frame_check.py && python mllp_frame_check.py --input <MLLP_CAPTURE> --report <REPORT_FILE>`

## 预期输出与失败分支

- 解析成功：`rc=0`，`<REPORT_FILE>` 中每帧含 `frame_bytes`、`delimiters`、`segment_counts`、`msh`、`msa`、`err_codes`，不含 `PID`/`OBX` 原始值。
- 存在坏帧：`rc=2`，`errors` 列表给出 `unterminated MLLP block`、`block does not contain Start Block 0x0B` 或 `first segment must be MSH/FHS/BHS`；已成功解析的帧仍保留。
- 超长帧：`warnings` 出现 `message_too_large: skipped to terminator`，后续帧继续解析；输入为空时 `frames` 与 `errors` 均为空。
- 文件缺失或权限不足：Python 抛出 `FileNotFoundError`/`PermissionError`，无报告写出。

## 对应检测观测

- `discarded_warning_before_start_block`、`message_too_large`、`MSA-AR/AE` 与 `ERR-3` 码可汇入 [接口机制.md](../接口机制.md) 第 5 节核对清单；与上游 [命令卡/HL7接口只读核查.md](../命令卡/HL7接口只读核查.md) 配合确认监听面与 TLS 状态。
- 报告不含 PHI 值，可作为 SOC 侧留存的低敏元数据；`MSH-10` 与 `MSA-2` 匹配失败时按 `ACK` 重放/错配线索进一步核对，ATT&CK ID 写卡时核对。

## 清理与回滚

- 本卡只写 `<REPORT_FILE>`，不修改输入样本；核对结束后删除报告与临时合成样本即可回滚。
- 若运行时生成 `__pycache__`，单独清理该目录；不提交任何含真实 PHI 的采集文件。

## 来源与许可

- 项目自行补写，MIT 许可；帧常量、上限、丢弃与 MSH 分隔符口径静态摘录自 [上游原文/python-hl7/hl7/mllp/streams.py](../上游原文/python-hl7/hl7/mllp/streams.py) 与 [上游原文/python-hl7/hl7/parser.py](../上游原文/python-hl7/hl7/parser.py)（BSD-3-Clause，独立归档，不并入自写 MIT 内容）；ACK 字段口径见 [上游原文/python-hl7/hl7/ack.py](../上游原文/python-hl7/hl7/ack.py)。
- 机制与检测边界见 [接口机制.md](../接口机制.md)；取得时间 2026-12-24；证据状态 `文档核对`（仅静态核对源码口径，未在真实医疗接口上执行）。
