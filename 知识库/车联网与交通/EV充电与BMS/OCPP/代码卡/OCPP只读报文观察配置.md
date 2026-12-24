# OCPP 只读报文观察配置：离线 JSONL 行为标记与证书轮换失败识别

语言/运行时：Python 3.9+（标准库 `json`/`argparse`/`hashlib`/`pathlib`，无第三方包）｜ 平台与架构：任意可运行 Python 3 的离线分析主机（Linux/Windows x64，隔离靶场）｜ 依赖与版本：Python ≥3.9；输入为自备隔离靶场导出的 JSONL 文本帧 | 前提与权限：仅离线读取自有靶场导出的 `<CAPTURE_JSONL>`；不连接 CSMS/CP、不发送或重放报文、不修改配置与证书 | 动作：只读解析 OCPP-J 文本帧，标记远程启停、认证拒绝后启动、证书安装失败、异常 `uniqueId` 与调用错误 | 占位符：`<CAPTURE_JSONL>`、`<LAB_CSMS_IP>`、`<LAB_CP_IP>` | 证据状态：文档核对

本卡提供单文件脚本 `ocpp_readonly_observer.py`，三段按顺序拼合即为完整程序。输入是隔离靶场通过抓包/代理/日志导出的 JSONL，每行一个记录，至少包含 `opcode`（`"text"`）与 `text`（OCPP-J 数组字符串），可选 `ts`、`src`、`dst`、`cp_id`；脚本不读取网络、不解密 TLS，只在已导出的明文帧上做只读标记。字段含义与检测边界见 [../机制与源码拆解.md](../机制与源码拆解.md) 与 [../检测映射.md](../检测映射.md)，上游源码见 [../上游原文/README.md](../上游原文/README.md)。

### 1. ocpp_readonly_observer.py 第 1/3 段：输入读取、标识脱敏与 JSON-RPC 解析

本段负责读取 JSONL、跳过注释/空行、限制单帧长度、对 `idTag` 做不可逆脱敏，并把 OCPP-J 的 `CALL`/`CALL_RESULT`/`CALL_ERROR` 数组规范化为四元组。解析失败或超长帧不会崩溃，而是返回 `None` 由后段标记；`opcode != "text"` 的 WebSocket 控制/二进制帧直接忽略。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OCPP 1.6J/2.0.1 只读报文观察器（离线 JSONL 输入，不联网）。"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

MAX_TEXT_BYTES = 65536          # 单帧文本上限；异常大帧不解析，避免内存膨胀
STALE_FRAMES = 300              # 未完成请求的保留窗口（按帧数，避免依赖时钟精度）


def read_records(path: Path) -> Iterable[Dict[str, Any]]:
    """逐行读取 JSONL；空行与 # 注释跳过，坏行转成 ValueError 交给入口处理。"""
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {lineno}: invalid JSON: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"line {lineno}: record must be a JSON object")
            yield record


def mask_tag(value: Any) -> str:
    """idTag 脱敏：保留前两位加哈希前缀，避免把真实标识写入观察结果。"""
    if not isinstance(value, str) or not value:
        return "<EMPTY>"
    if len(value) <= 2:
        return "**"
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:6]
    return f"{value[:2]}**{digest}"


def parse_rpc(text: Any) -> Optional[Tuple[int, str, str, Any]]:
    """解析 OCPP-J 数组；结果形如 (messageTypeId, uniqueId, action, payload)。"""
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_TEXT_BYTES:
        return None
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, list) or len(obj) < 3:
        return None
    message_type = obj[0]
    if message_type == 2 and len(obj) == 4:
        unique_id, action, payload = obj[1], obj[2], obj[3]
    elif message_type == 3 and len(obj) == 3:
        unique_id, action, payload = obj[1], "<RESULT>", obj[2]
    elif message_type == 4 and len(obj) >= 5:
        unique_id = obj[1]
        action = f"<ERROR:{obj[2]}>"
        payload = {"errorCode": obj[2], "errorDescription": obj[3], "errorDetails": obj[4]}
    else:
        return None
    if not isinstance(unique_id, str) or len(unique_id) > 36:
        return None
    if not isinstance(action, str) or len(action) > 36:
        return None
    if not isinstance(payload, (dict, list, str)):
        return None
    return int(message_type), unique_id, action, payload
```

条件：仅在隔离分析主机对自备靶场导出的 `<CAPTURE_JSONL>` 运行；输入不得包含真实用户凭据、真实桩编号或生产 CSMS 数据。
检测/噪声：本段只做解析与脱敏，不产生告警；超大/非文本帧会被跳过，若需排查解析失败由第 2 段 `malformed_frame` 标记。

### 2. ocpp_readonly_observer.py 第 2/3 段：请求/响应关联与行为标记

本段维护待完成请求表、`idTag` 最近授权状态与已用 `uniqueId` 集合，按 `CALL → CALL_RESULT/CALL_ERROR` 关联 `Authorize`、`StartTransaction`、`RemoteStartTransaction`、`InstallCertificate` 与 `SecurityEventNotification`。命中项写入 `findings`，其中 `remote_start_requested` 等为信息级，错误级由第 3 段决定退出码；已完成的 `uniqueId` 再被 `CALL` 复用视为重复调用线索。

```python
class Observer:
    """按 uniqueId 关联请求与响应，输出可复核的行为标记。"""

    ERROR_CODES = {
        "cert_install_failed", "start_after_rejected_auth",
        "duplicate_unique_id", "orphan_response", "call_error", "malformed_frame",
    }

    def __init__(self, stale_frames: int = STALE_FRAMES) -> None:
        self.stale_frames = stale_frames
        self.seq = 0
        self.pending: Dict[str, Tuple[int, str, Any, str, str]] = {}
        self.completed: Dict[str, int] = {}
        self.auth_status: Dict[str, str] = {}
        self.findings: List[Dict[str, Any]] = []
        self.counts: Dict[str, int] = defaultdict(int)

    def _emit(self, code: str, record: Dict[str, Any], unique_id: str, detail: Dict[str, Any]) -> None:
        self.counts[code] += 1
        self.findings.append({
            "code": code,
            "ts": record.get("ts", ""),
            "src": record.get("src", ""),
            "dst": record.get("dst", ""),
            "cp_id": record.get("cp_id", ""),
            "unique_id": unique_id,
            "detail": detail,
        })

    def _expire_pending(self) -> None:
        # 仅保留最近窗口内的未完成请求；旧请求按 orphan 处理，避免表无限增长。
        if len(self.pending) <= self.stale_frames:
            return
        cutoff = self.seq - self.stale_frames
        for uid in [k for k, v in self.pending.items() if v[0] < cutoff]:
            self.pending.pop(uid, None)

    def ingest(self, record: Dict[str, Any]) -> None:
        self.seq += 1
        if record.get("opcode", "text") != "text":
            return
        parsed = parse_rpc(record.get("text"))
        if parsed is None:
            self._emit("malformed_frame", record, "", {"opcode": record.get("opcode", "")})
            return
        mtype, unique_id, action, payload = parsed
        if mtype == 2:
            if unique_id in self.pending or unique_id in self.completed:
                self._emit("duplicate_unique_id", record, unique_id, {"action": action})
            self.pending[unique_id] = (self.seq, action, payload, record.get("src", ""), record.get("dst", ""))
            self._expire_pending()
            body = payload if isinstance(payload, dict) else {}
            if action == "Authorize":
                tag = mask_tag(body.get("idTag"))
                self.pending[unique_id] = (self.seq, action, body, record.get("src", ""), record.get("dst", ""))
            elif action == "StartTransaction":
                tag = mask_tag(body.get("idTag"))
                if self.auth_status.get(tag) in {"Rejected", "Expired", "Invalid", "Blocked"}:
                    self._emit("start_after_rejected_auth", record, unique_id,
                               {"idTag": tag, "status": self.auth_status[tag]})
            elif action == "RemoteStartTransaction":
                self._emit("remote_start_requested", record, unique_id,
                           {"idTag": mask_tag(body.get("idTag")),
                            "connectorId": body.get("connectorId"),
                            "hasChargingProfile": body.get("chargingProfile") is not None})
            elif action == "InstallCertificate":
                cert = body.get("certificate", "")
                self._emit("cert_install_requested", record, unique_id,
                           {"certificateType": body.get("certificateType"),
                            "certificateLength": len(cert) if isinstance(cert, str) else -1})
            elif action == "SecurityEventNotification":
                self._emit("security_event", record, unique_id,
                           {"type": body.get("type"), "techInfo": body.get("techInfo", "")[:80]})
            return
        if mtype in (3, 4) and unique_id not in self.pending:
            self._emit("orphan_response", record, unique_id, {"messageTypeId": mtype})
            return
        if mtype in (3, 4):
            _, req_action, req_payload, req_src, _ = self.pending.pop(unique_id)
            self.completed[unique_id] = self.seq
            payload_dict = payload if isinstance(payload, dict) else {}
            if mtype == 4:
                self._emit("call_error", record, unique_id, {"action": req_action, **payload_dict})
                return
            if req_action == "Authorize":
                tag = mask_tag((req_payload or {}).get("idTag"))
                status = (payload_dict.get("idTagInfo") or {}).get("status", "Unknown")
                self.auth_status[tag] = status
                self._emit("authorize_result", record, unique_id, {"idTag": tag, "status": status})
            elif req_action == "RemoteStartTransaction":
                self._emit("remote_start_result", record, unique_id,
                           {"status": payload_dict.get("status", "Unknown"), "from": req_src})
            elif req_action == "StartTransaction":
                self._emit("start_transaction_result", record, unique_id,
                           {"transactionId": payload_dict.get("transactionId"),
                            "status": (payload_dict.get("idTagInfo") or {}).get("status")})
            elif req_action == "InstallCertificate":
                status = payload_dict.get("status", "Unknown")
                detail = {"status": status, "statusInfo": payload_dict.get("statusInfo")}
                if status in {"Rejected", "Failed"}:
                    self._emit("cert_install_failed", record, unique_id, detail)
                else:
                    self._emit("cert_install_result", record, unique_id, detail)
```

条件：输入帧顺序与实际会话一致；跨连接/多桩场景应在导出时补充 `cp_id` 并在同环境内分析；`idTag` 脱敏后不可还原，仅供关联同一假名。
检测/噪声：`remote_start_requested` 属于信息级，合法 CPO 协助/App 启停也会命中；`start_after_rejected_auth` 依赖先看到在线 `Authorize` 响应，离线/本地授权场景会漏报；`cert_install_failed` 可能来自合法轮换失败。

### 3. ocpp_readonly_observer.py 第 3/3 段：命令行入口、摘要与退出码

本段解析参数、校验输入路径、驱动观察器并输出 JSON 行与 stderr 摘要；出现错误级标记时退出码为 2，输入错误为 1，无错误为 0。`--only-errors` 可过滤掉信息级事件，便于在批量导出上只看需要调查的项。

```python
def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("window must be >= 1")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="OCPP 只读报文观察器（离线 JSONL，不联网）")
    parser.add_argument("capture", help="自备隔离靶场导出的 JSONL 抓包/日志")
    parser.add_argument("--window", type=positive_int, default=STALE_FRAMES,
                        help="未完成请求保留帧数窗口（默认 %(default)s）")
    parser.add_argument("--only-errors", action="store_true", help="只输出错误级标记")
    return parser


def emit_findings(findings: List[Dict[str, Any]], only_errors: bool) -> None:
    selected = findings
    if only_errors:
        selected = [f for f in findings if f["code"] in Observer.ERROR_CODES]
    for finding in selected:
        print(json.dumps(finding, ensure_ascii=False, sort_keys=True))


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.capture)
    if not path.is_file():
        print(f"ERROR: capture file not found: {path}", file=sys.stderr)
        return 1
    observer = Observer(stale_frames=args.window)
    try:
        for record in read_records(path):
            observer.ingest(record)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    emit_findings(observer.findings, args.only_errors)
    summary = {code: observer.counts.get(code, 0) for code in sorted(observer.counts)}
    print(f"summary: {json.dumps(summary, ensure_ascii=False, sort_keys=True)}", file=sys.stderr)
    has_error = any(f["code"] in Observer.ERROR_CODES for f in observer.findings)
    return 2 if has_error else 0


if __name__ == "__main__":
    sys.exit(main())
```

条件：仅在离线分析主机运行；脚本只读 `<CAPTURE_JSONL>`，不写文件、不访问网络；不要把生产抓包或含真实凭据的日志作为输入。
检测/噪声：退出码 2 表示存在需复核标记，不等于确认攻击；`summary` 在 stderr，stdout 为逐行 JSON，便于管道到本地筛选/报表。

校验：`python -m py_compile ocpp_readonly_observer.py`；在离线环境可用 `python ocpp_readonly_observer.py <CAPTURE_JSONL> --only-errors` 检查输出与退出码（本卡未运行，证据状态为文档核对）。

## 预期输出与失败分支

- 正常无异常输入：stdout 无行或只有 `remote_start_requested` 等信息级 JSON，stderr 输出 `summary: {` 各计数均为 0 或信息级计数，退出码 `0`。
- 发现错误级标记：stdout 逐行 JSON 含 `code`（如 `cert_install_failed`、`start_after_rejected_auth`、`duplicate_unique_id`、`orphan_response`、`call_error`、`malformed_frame`）、`ts`、`src`、`dst`、`unique_id`、`detail`；stderr 为计数摘要；退出码 `2`。
- 失败分支：`<CAPTURE_JSONL>` 不存在或路径不是文件 → stderr `ERROR: capture file not found`，退出码 `1`；JSONL 某行非法 JSON 或不是对象 → stderr `ERROR: line <n>: ...`，退出码 `1`；JSON-RPC 文本非法、超长、字段超限 → 不中断，记为 `malformed_frame`；`opcode` 非 `"text"` → 忽略；输入为空文件 → stdout 空、摘要为空计数、退出码 `0`。

## 对应检测观测

本卡对应 [../检测映射.md](../检测映射.md) 的行为链与字段表：`remote_start_requested`/`remote_start_result` 对应 O1 未授权远程启动；`start_after_rejected_auth` 与 `authorize_result` 对应 O2 授权绕过；`cert_install_requested`/`cert_install_failed` 对应 O3 证书轮换失败；`malformed_frame`、`duplicate_unique_id`、`orphan_response`、`call_error` 对应 O5；`security_event` 对应 O6。检测观测字段应在 CSMS/CP 日志与抓包导出侧对齐 `cp_id`、`ts`、来源 IP；ATT&CK ID 写卡时核对。噪声边界：合法远程协助/App 启停会命中 `remote_start_*`；离线授权可能不出现 `authorize_result`；证书轮换失败可能是正常维护；`unique_id` 复用可能来自重连重发。

## 清理与回滚

本卡不修改系统、网络、CSMS/CP 配置或证书；清理只需删除本地分析输出（如重定向生成的 JSONL 文件）与临时 `__pycache__`（`py_compile` 默认生成，可在离线分析目录删除）；不删除原始 `<CAPTURE_JSONL>` 与上游原文。若脚本被复制到临时目录，删除副本即可；本卡不产生持久化状态。

## 来源与许可

- 上游参考：[lorenzodonini/ocpp-go](https://github.com/lorenzodonini/ocpp-go) 标签 `v0.19.0`（提交 `a1eec917af884db0585752f909a61893aa667480`，MIT），固定原文与许可见 [../上游原文/README.md](../上游原文/README.md) 与 [../上游原文/ocpp-go-v0.19.0/LICENSE](../上游原文/ocpp-go-v0.19.0/LICENSE)；字段依据见 [../上游原文/ocpp-go-v0.19.0/ocppj/ocppj.go](../上游原文/ocpp-go-v0.19.0/ocppj/ocppj.go)、[../上游原文/ocpp-go-v0.19.0/ocpp1.6/core/authorize.go](../上游原文/ocpp-go-v0.19.0/ocpp1.6/core/authorize.go)、[../上游原文/ocpp-go-v0.19.0/ocpp1.6/core/start_transaction.go](../上游原文/ocpp-go-v0.19.0/ocpp1.6/core/start_transaction.go)、[../上游原文/ocpp-go-v0.19.0/ocpp1.6/core/remote_start_transaction.go](../上游原文/ocpp-go-v0.19.0/ocpp1.6/core/remote_start_transaction.go)、[../上游原文/ocpp-go-v0.19.0/ocpp2.0.1/iso15118/install_certificate.go](../上游原文/ocpp-go-v0.19.0/ocpp2.0.1/iso15118/install_certificate.go)。
- 本卡脚本与说明为项目补写，许可 MIT；取得/编写日期 2026-12-24；证据状态：文档核对。仅在自有/书面授权的隔离靶场与离线数据上使用；不用于生产 CSMS/CP 或第三方设备的主动探测。
