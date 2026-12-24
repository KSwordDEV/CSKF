# MAVLink 签名配置与解析

语言/运行时：Python 3.10+（仅标准库 `argparse`/`hashlib`/`hmac`/`json`/`struct`/`dataclasses`） ｜ 平台与架构：Linux x86_64/aarch64、Windows 10/11 x64（离线 Python 运行） ｜ 依赖与版本：Python 标准库；可选对照 pymavlink `v2.4.50`、MAVLink 2 线协议（`0xFD`） ｜ 前提与权限：仅在本地离线读取十六进制帧文件做审计；不打开套接字、不连接飞控、不发射射频；运行 `--selftest` 只需普通用户权限 ｜ 动作：按 pymavlink 算法实现 MAVLink 2 帧切分、CRC-24 X.25 校验、13 字节签名生成与流时间戳防重放核对，并按系统 ID 白名单、未签名白名单与 SERIAL_CONTROL 边界输出 JSONL 审计事件 ｜ 占位符：`<KEY_FILE>`、`<FRAMES_FILE>` ｜ 证据状态：文档核对

## 用途与范围

本卡给出一份可拼接为单文件 `mavlink_sign_guard.py` 的纯离线 MAVLink 2 签名与边界审计脚本。签名输入、48 位时间戳与 13 字节尾块严格对照 pymavlink `generator/mavgen_python.py` 的 `sign_packet`（L293–302）与 `check_signature`（L919–959），未签名放行规则对照 ArduPilot `GCS_Signing.cpp` 的 `accept_unsigned_callback`（L109–127），CRC_EXTRA 值用同版本 `mavgen` 从 `common.xml` 生成核对。

与 pymavlink 上游实现的一点有意差异：上游 `mavgen_python.py` 第 945 行在比对哈希（第 952 行）之前先写入了 `stream_timestamps[stream_key]`；本卡在第 4 节自检的参考实现里**先核对签名再写入时间戳状态**，避免伪造高时间戳的坏签名包推进流状态。此差异属于静态阅读结论（`静态摘录` 对照），未在真实 SITL 网络中触发。

调用链关键约定与易错点：

- MAVLink 2 带签名帧总长 = 10 字节帧头 + `len` 字节负载 + 2 字节 CRC + 13 字节签名尾；`incompat_flags` 的 `0x01` 位（`MAVLINK_IFLAG_SIGNED`）置位时才存在签名尾。
- 签名哈希输入是 `32 字节 secret_key || 含 CRC 的原帧 || link_id(1B) || timestamp48(6B 小端)`，取 SHA-256 前 6 字节；追加的 7 字节头用 `struct.pack("<BQ", link_id, timestamp)[:7]` 生成。
- MAVLink 2 负载末尾的零字节会被裁剪（`SETUP_SIGNING` 等消息常见），解包前必须用 `\x00` 补齐到结构体长度，不能假设收到固定长度。
- 本卡不发起网络连接。SITL 联调时应由本地记录器把十六进制帧逐行写入文件，再由本卡离线消费；真实密钥从 `<KEY_FILE>` 读取，禁止把密钥硬编码进代码或写进日志。

校验：将下方 5 个 Python 代码块按顺序拼接为 `mavlink_sign_guard.py` 后执行 `python -m py_compile mavlink_sign_guard.py` 与 `python mavlink_sign_guard.py --selftest`；对离线十六进制帧文件执行 `python mavlink_sign_guard.py --frames <FRAMES_FILE> --key-file <KEY_FILE> --allow-sysids 1,2`。

## 配置、占位符与日志

- `<KEY_FILE>`：32 字节原始二进制密钥文件，或内容为 64 位十六进制字符串的文本文件。自检使用 `bytes(range(32))` 作为公开测试向量，该向量只用于 `--selftest`。
- `<FRAMES_FILE>`：每行一条完整十六进制帧的文本文件（可含空行与 `#` 注释行），由只读抓包或 SITL 日志导出。
- 日志输出：审计结果逐行输出 JSON Lines 到标准输出，字段固定为 `sysid`、`compid`、`seq`、`msgid`、`msg_name`、`signed_flag`、`sig_ok`、`decision`（`accept`/`drop`）、`reason`，命中特定消息时附带 `serial_control`、`command_long` 或 `setup_signing` 子对象（绝不记录 `secret_key` 原值）。

## 分段实现

下面按职责把脚本拆成 5 段，段边界均落在函数/类边界上，按顺序拼接即为完整单文件。

### 1. 帧头、CRC 与帧流切分（第 1/5 段）

本段定义 MAVLink 2 常量、CRC_EXTRA 表、X.25 逐字节累积校验以及带不完整尾帧保留的流式切分器。CRC_EXTRA 数值通过 `mavgen` 对 `common.xml`（提交 `7f40b8ce`）生成代码核对，未收录的 `msgid` 标记 `crc_ok=False` 交由上层记录。

mavlink_sign_guard.py 第 1/5 段：常量表、X25 CRC 计算与字节流帧切分。
```python
# mavlink_sign_guard.py 第 1/5 段：常量表、X25 CRC 计算与字节流帧切分
import argparse
import hashlib
import hmac
import json
import struct
import sys
from dataclasses import dataclass, field

# MAVLink 2 帧魔数、签名标志位与签名块长度，见 common.xml 与 MAVLink 指南。
MAVLINK_MAGIC_V2 = 0xFD
MAVLINK_IFLAG_SIGNED = 0x01
SIGNATURE_BLOCK_LEN = 13
# 不含负载的固定部分：1B 魔数 + 9B 头体 + 2B CRC。
BASE_FRAME_LEN = 12

# 由 pymavlink v2.4.50 的 mavgen 对 common.xml 生成并核对的 crc_extra。
CRC_EXTRA = {0: 50, 76: 152, 77: 143, 109: 185, 126: 220, 256: 71}
# 本卡审计涉及的消息名称，未知 ID 原样显示为 MSG_<十进制>。
MSG_NAMES = {
    0: "HEARTBEAT", 76: "COMMAND_LONG", 77: "COMMAND_ACK",
    109: "RADIO_STATUS", 126: "SERIAL_CONTROL", 256: "SETUP_SIGNING",
}
# SERIAL_CONTROL_DEV 设备号，见 common.xml L2728-L2743 附近枚举。
SERIAL_DEVICES = {
    0: "TELEM1", 1: "TELEM2", 2: "GPS1", 3: "GPS2",
    4: "TELEM3", 5: "TELEM4", 10: "SHELL", 20: "ESC0",
}
# 串口数据数组固定 70 字节；command 枚举与标志位数值来自 common.xml。
SERIAL_DATA_LEN = 70
SERIAL_CONTROL_DEV_SHELL = 10
MAV_CMD_COMPONENT_ARM_DISARM = 400
SERIAL_CONTROL_FLAG_REPLY = 1


def x25_accumulate(byte: int, crc: int) -> int:
    """单字节更新 X.25 CRC：输入字节与初值，返回 16 位 CRC；不抛出异常。"""
    # 低 8 位异或当前字节并展开半字节多项式。
    tmp = byte ^ (crc & 0xFF)
    tmp = (tmp ^ (tmp << 4)) & 0xFF
    # 右移高字节后合并三项移位，保持 16 位宽度。
    return ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xFFFF


def frame_crc(header_body_and_payload: bytes, msgid: int) -> int:
    """计算帧 CRC：输入不含魔数的头体加负载与消息 ID，返回 16 位 CRC；未知 msgid 抛 KeyError。"""
    # 从 X.25 初值 0xFFFF 起逐字节累积。
    crc = 0xFFFF
    for b in header_body_and_payload:
        crc = x25_accumulate(b, crc)
    # 最后累积 1 字节 CRC_EXTRA，与 pymavlink mavcrc 行为一致。
    return x25_accumulate(CRC_EXTRA[msgid], crc)


def build_frame(msgid: int, payload: bytes, sysid: int = 1, compid: int = 1,
                seq: int = 0, incompat_flags: int = 0) -> bytes:
    """组装未签名 MAVLink 2 帧：返回完整字节串；msgid 不在 CRC_EXTRA 表时抛 ValueError。"""
    # msgid 按 24 位小端编码，头体依次为 len/incompat/compat/seq/sysid/compid。
    head_body = struct.pack("<BBBBBB", len(payload), incompat_flags, 0, seq, sysid, compid)
    body = head_body + msgid.to_bytes(3, "little") + payload
    if msgid not in CRC_EXTRA:
        raise ValueError(f"msgid {msgid} has no configured CRC_EXTRA")
    # CRC 覆盖 magic 之后的头体与负载。
    crc = 0xFFFF
    for b in body:
        crc = x25_accumulate(b, crc)
    crc = x25_accumulate(CRC_EXTRA[msgid], crc)
    return bytes([MAVLINK_MAGIC_V2]) + body + struct.pack("<H", crc)


@dataclass
class ParsedFrame:
    """切分后的单帧容器：保存原始字节、未签名前缀、头字段与签名尾解析结果。"""

    raw: bytes
    unsigned_raw: bytes  # 含魔数与 CRC、不含 13 字节签名尾的完整帧
    payload: bytes
    msgid: int
    sysid: int
    compid: int
    seq: int
    incompat_flags: int
    crc_ok: bool
    sig_link_id: int | None
    sig_timestamp: int | None
    sig_bytes: bytes | None


def parse_one(buf: bytes) -> tuple[ParsedFrame | None, int]:
    """从缓冲区首位置解析一帧：返回 (帧或 None, 消耗字节数)；数据不足时返回 (None, 0)。"""
    # 首字节非 0xFD 说明存在噪声字节，调用方应只跳过 1 字节后重扫。
    if not buf or buf[0] != MAVLINK_MAGIC_V2:
        return None, 1
    if len(buf) < BASE_FRAME_LEN:
        return None, 0
    plen, incompat = buf[1], buf[2]
    sig_len = SIGNATURE_BLOCK_LEN if (incompat & MAVLINK_IFLAG_SIGNED) else 0
    total = BASE_FRAME_LEN + plen + sig_len
    if len(buf) < total:
        return None, 0
    frame = buf[:total]
    unsigned_raw = frame[:BASE_FRAME_LEN + plen]
    msgid = int.from_bytes(frame[7:10], "little")
    # 校验 CRC；未知 CRC_EXTRA 的消息不判真，交由审计层按 CRC_FAIL 记录。
    try:
        calc_crc = frame_crc(frame[1:10 + plen], msgid)
        crc_ok = (calc_crc == struct.unpack_from("<H", frame, 10 + plen)[0])
    except KeyError:
        crc_ok = False
    # 解析 13 字节签名尾：link_id 1B、48 位小端时间戳 6B、签名 6B。
    if sig_len:
        link_id = frame[-13]
        ts = int.from_bytes(frame[-12:-6], "little")
        sig6 = frame[-6:]
    else:
        link_id, ts, sig6 = None, None, None
    parsed = ParsedFrame(frame, unsigned_raw, frame[10:10 + plen], msgid, frame[5], frame[6],
                         frame[4], incompat, crc_ok, link_id, ts, sig6)
    return parsed, total


def extract_frames(buf: bytes) -> tuple[list[ParsedFrame], bytes]:
    """扫描缓冲区的全部完整帧：返回 (帧列表, 未消费的不完整尾部)；噪声字节自动跳过。"""
    frames, pos, size = [], 0, len(buf)
    while pos < size:
        # 快速定位下一个 0xFD 魔数位置。
        idx = buf.find(bytes([MAVLINK_MAGIC_V2]), pos)
        if idx < 0:
            return frames, b""
        pos = idx
        one, used = parse_one(buf[pos:])
        if one is None:
            # used==0 表示半帧，留给下一次拼接；used==1 表示坏魔数位置。
            return (frames, buf[pos:]) if used == 0 else (frames, b"")
        frames.append(one)
        pos += used
    return frames, b""
```
条件：仅在本地离线解析从授权 SITL 或自有台架导出的字节流时使用；调用方需自行把串口/网络字节先落成本地十六进制文件。
检测/噪声：本段只产生解析结果，不写日志、不发包；上游链路噪声常表现为魔数搜索跳过字节与 `crc_ok=False`，对应检测映射中的「CRC 失败与畸形帧」信号。

### 2. 签名生成与防重放核对（第 2/5 段）

本段实现与 `mavgen_python.py` `sign_packet` 完全一致的签名构造，以及带 `(link_id, sysid, compid)` 流时间戳表的核对器。新流允许落后本地时钟最多 `6_000_000` 个 10 微秒单位（即 60 秒），与上游 L939 的 `6000 * 1000` 一致。

mavlink_sign_guard.py 第 2/5 段：签名生成、时间戳单调检查与哈希核对。
```python
# mavlink_sign_guard.py 第 2/5 段：签名生成、时间戳单调检查与哈希核对
# 60 秒折算为 10 微秒单位的数值：60 * 1000 * 100 = 6000000。
NEW_STREAM_TOLERANCE_UNITS = 6000 * 1000
# SETUP_SIGNING 在 common.xml 中要求 32 字节二进制密钥。
SECRET_KEY_LEN = 32


def compute_signature(unsigned_raw: bytes, link_id: int, timestamp: int,
                      secret_key: bytes) -> bytes:
    """计算 13 字节签名尾：输入不含签名尾的完整帧、链路号与时间戳，返回 link+ts+6B 哈希。"""
    if len(secret_key) != SECRET_KEY_LEN:
        raise ValueError("MAVLink secret key must be exactly 32 bytes")
    # struct.pack("<BQ") 共 9 字节，截取前 7 字节得到 1B link_id + 6B 小端时间戳。
    link_ts = struct.pack("<BQ", link_id, timestamp)[:7]
    # 哈希顺序为 secret_key -> 含 CRC 的帧与 link/timestamp 尾，取前 6 字节。
    digest = hashlib.sha256(secret_key + unsigned_raw + link_ts).digest()
    return link_ts + digest[:6]


@dataclass
class SignerState:
    """出站签名状态：timestamp 每签一帧加 1，单位 10 微秒，单调递增。"""

    secret_key: bytes = field(repr=False)
    link_id: int = 1
    timestamp: int = 1_000_000

    def sign_frame(self, unsigned_raw: bytes) -> bytes:
        """给已带 SIGNED 标志位的帧追加签名尾：返回完整签名帧并推进时间戳。"""
        # 复用 compute_signature 保证尾部字节序与摘要截取完全一致。
        trailer = compute_signature(unsigned_raw, self.link_id, self.timestamp, self.secret_key)
        # 每次发送后加 1 是防重放的基础，与 pymavlink L302 一致。
        self.timestamp += 1
        return unsigned_raw + trailer


def make_signed_frame(signer: SignerState, msgid: int, payload: bytes,
                      sysid: int = 1, compid: int = 1, seq: int = 0) -> bytes:
    """构造并签名一帧：自动置位 incompat_flags 的 0x01 位，返回完整 MAVLink 2 签名帧。"""
    unsigned = build_frame(msgid, payload, sysid=sysid, compid=compid, seq=seq,
                           incompat_flags=MAVLINK_IFLAG_SIGNED)
    return signer.sign_frame(unsigned)


class SignatureVerifier:
    """按流维护已见最大时间戳的核对器；先验哈希、后写状态，避免坏包污染时间戳表。"""

    def __init__(self, secret_key: bytes,
                 max_behind_units: int = NEW_STREAM_TOLERANCE_UNITS) -> None:
        if len(secret_key) != SECRET_KEY_LEN:
            raise ValueError("verifier secret key must be 32 bytes")
        self.secret_key = secret_key
        self.max_behind_units = max_behind_units
        # 键为 (link_id, srcSystem, srcComponent)，与 pymavlink L930 的 stream_key 一致。
        self.stream_timestamps: dict[tuple[int, int, int], int] = {}
        self.local_timestamp = 0

    def check(self, frame: ParsedFrame) -> tuple[bool, str]:
        """核对一帧签名：返回 (是否通过, 原因短码)；失败分支均返回 False 与具体原因。"""
        # 未带签名尾或时间戳字段的帧直接按缺失签名处理。
        if frame.sig_link_id is None or frame.sig_timestamp is None or frame.sig_bytes is None:
            return False, "MISSING_SIGNATURE"
        stream_key = (frame.sig_link_id, frame.sysid, frame.compid)
        ts = frame.sig_timestamp
        prev = self.stream_timestamps.get(stream_key)
        # 已见流要求严格大于上一帧时间戳，拦截重放与序号回退。
        if prev is not None and ts <= prev:
            return False, "OLD_TIMESTAMP"
        # 新出现的流不允许比本地时间戳落后超过 60 秒窗口。
        if prev is None and ts + self.max_behind_units < self.local_timestamp:
            return False, "NEW_STREAM_TOO_OLD"
        # 用恒定时间比较核对 6 字节摘要，防止时序侧信道与伪造签名。
        expected_full = compute_signature(frame.unsigned_raw, frame.sig_link_id, ts, self.secret_key)
        if not hmac.compare_digest(expected_full[7:], frame.sig_bytes):
            return False, "SIG_MISMATCH"
        # 只有哈希通过后才推进流时间戳与本地时间戳（区别于上游 L945 先写状态的做法）。
        self.stream_timestamps[stream_key] = ts
        self.local_timestamp = max(self.local_timestamp, ts)
        return True, "SIGNATURE_OK"
```
条件：签名核对只在已加载同一 32 字节共享密钥的链路审计器上有效；ArduPilot 不同通道的 `link_id` 默认取通道号（`GCS_Signing.cpp` L140），地面站多链路汇聚时须按链路区分审计实例或核对 `sig_link_id`。
检测/噪声：`OLD_TIMESTAMP` 在正常高延迟重传或链路重启未重置计数器时也可能偶发出现；`SIG_MISMATCH` 在密钥轮换过渡期也可能成片出现，应结合后续「对应检测观测」的速率与来源基线研判。

### 3. 系统 ID、未签名白名单与命令边界（第 3/5 段）

本段把密码学核对结果转成可观测的策略判定。未签名放行默认只含 `RADIO_STATUS`（msgid 109），对应 ArduPilot `GCS_Signing.cpp` L109–112 的 `accept_list`；ArduPilot 对 `MAVLINK_COMM_0`（USB）的例外在 `accept_unsigned_callback` L116–120，本卡把通道 0 例外做成显式开关且默认关闭。`SERIAL_CONTROL` 的 `count` 上限 70 对应 `common.xml` L6383 的 `uint8_t[70] data` 与 CVE-2026-38971 的补丁语义。

mavlink_sign_guard.py 第 3/5 段：策略配置、负载解码与综合判定逻辑。
```python
# mavlink_sign_guard.py 第 3/5 段：策略配置、负载解码与综合判定逻辑
# common.xml L2737 的 SERIAL_CONTROL_DEV_SHELL 与消息 126 的 70 字节数据上限。


@dataclass
class GuardPolicy:
    """边界审计策略：空 allowed_sysids 表示不启用系统 ID 白名单（仅建议在自检外谨慎使用）。"""

    allowed_sysids: set[int] = field(default_factory=set)
    require_signed: bool = True
    unsigned_allow_msgids: set[int] = field(default_factory=lambda: {109})
    unsigned_allow_channel0: bool = False
    blocked_serial_devices: set[int] = field(default_factory=lambda: {SERIAL_CONTROL_DEV_SHELL})


def decode_command_long(payload: bytes) -> dict:
    """解码 COMMAND_LONG：输入线协议负载，返回参数字典；末尾零字节截断用 0 补齐后解包。"""
    # 线序为 7 个 float 参数 + uint16 command + 3 个 uint8，共 33 字节。
    need = struct.calcsize("<7fHBBB")
    v = struct.unpack("<7fHBBB", payload.ljust(need, b"\x00")[:need])
    return {"command": v[7], "target_system": v[8], "target_component": v[9],
            "confirmation": v[10], "param1": round(v[0], 4), "param2": round(v[1], 4)}


def decode_serial_control(payload: bytes) -> dict:
    """解码 SERIAL_CONTROL：返回设备、标志、count 与截断预览；count 超过 70 单独打标。"""
    # 线序为 baudrate(I), timeout(H), device/flags/count(BBB), data(70B), target_system/component(BB)。
    need = struct.calcsize("<IHBBB70sBB")
    baud, timeout, dev, flags, count, data, tsy, tcp = struct.unpack(
        "<IHBBB70sBB", payload.ljust(need, b"\x00")[:need])
    return {
        "device": dev, "device_name": SERIAL_DEVICES.get(dev, f"DEV_{dev}"),
        "flags": flags, "timeout_ms": timeout, "baudrate": baud, "count": count,
        # 最多回显 16 字节十六进制预览，避免长串口数据刷屏。
        "preview_hex": data[:min(count, 16)].hex(),
        "count_exceeds_data": count > SERIAL_DATA_LEN,
        "target_system": tsy, "target_component": tcp,
    }


def decode_setup_signing(payload: bytes) -> dict:
    """解码 SETUP_SIGNING：只输出目标与全零密钥标记，绝不把 secret_key 写入日志或返回值。"""
    need = struct.calcsize("<QBB32s")
    ts, tsy, tcp, key = struct.unpack("<QBB32s", payload.ljust(need, b"\x00")[:need])
    # common.xml L6953 说明全零密钥加全零 initial_timestamp 会关闭签名。
    all_zero = (not any(key)) and ts == 0
    return {"initial_timestamp": ts, "target_system": tsy, "target_component": tcp,
            "disables_signing": all_zero}


class GuardInspector:
    """把单帧的 CRC、签名、白名单与负载边界检查汇总为一条可序列化的 JSON 事件字典。"""

    def __init__(self, policy: GuardPolicy, verifier: SignatureVerifier | None) -> None:
        self.policy = policy
        self.verifier = verifier

    def inspect(self, frame: ParsedFrame, channel_id: int = 1) -> dict:
        """审计一帧：返回事件字典，decision 为 accept 或 drop，reason 为稳定短码。"""
        event = {
            "sysid": frame.sysid, "compid": frame.compid, "seq": frame.seq,
            "msgid": frame.msgid, "msg_name": MSG_NAMES.get(frame.msgid, f"MSG_{frame.msgid}"),
            "signed_flag": bool(frame.incompat_flags & MAVLINK_IFLAG_SIGNED),
            "sig_ok": None, "decision": "accept", "reason": "OK",
        }
        # 先做链路与密码学校验，任一失败立即返回 drop，不再做后续语义判定。
        if not frame.crc_ok:
            event.update(decision="drop", reason="CRC_FAIL")
            return event
        if self.policy.allowed_sysids and frame.sysid not in self.policy.allowed_sysids:
            event.update(decision="drop", reason="SYSID_NOT_ALLOWED")
            return event
        if event["signed_flag"]:
            if self.verifier is None:
                event.update(decision="drop", reason="VERIFIER_NOT_CONFIGURED")
                return event
            ok, reason = self.verifier.check(frame)
            event["sig_ok"] = ok
            if not ok:
                event.update(decision="drop", reason=reason)
                return event
        elif self.policy.require_signed:
            # 未签名帧只有在白名单消息或显式开启的通道 0 例外下放行。
            if frame.msgid in self.policy.unsigned_allow_msgids:
                event["reason"] = "UNSIGNED_WHITELISTED"
            elif self.policy.unsigned_allow_channel0 and channel_id == 0:
                event["reason"] = "UNSIGNED_CHANNEL0_EXCEPTION"
            else:
                event.update(decision="drop", reason="UNSIGNED_DENIED")
                return event
        # 已放行的帧继续提取高风险负载字段供取证与告警使用。
        if frame.msgid == 126:
            sc = decode_serial_control(frame.payload)
            event["serial_control"] = sc
            if sc["count_exceeds_data"]:
                event.update(decision="drop", reason="SERIAL_COUNT_OVERRUN")
            elif sc["device"] in self.policy.blocked_serial_devices:
                event.update(decision="drop", reason="SERIAL_DEVICE_BLOCKED")
        elif frame.msgid == 76:
            cmd = decode_command_long(frame.payload)
            cmd["is_arm_disarm"] = (cmd["command"] == MAV_CMD_COMPONENT_ARM_DISARM)
            # MAV_CMD_COMPONENT_ARM_DISARM 的 param2=21196 表示强制解锁绕过检查（common.xml L1799）。
            cmd["force_arm"] = bool(cmd["is_arm_disarm"] and cmd["param1"] == 1.0 and cmd["param2"] == 21196)
            event["command_long"] = cmd
        elif frame.msgid == 256:
            ss = decode_setup_signing(frame.payload)
            event["setup_signing"] = ss
            if ss["disables_signing"]:
                event.update(decision="drop", reason="SETUP_SIGNING_DISABLE")
        return event
```
条件：`allowed_sysids` 在实际部署时必须按 SITL 中的地面站与飞控系统 ID 显式设置（如 `1,2`）；`SERIAL_DEVICE_BLOCKED` 属于本卡定义的边界策略，不代表 ArduPilot/PX4 默认固件行为——ArduPilot 固件在 TELEM/GPS 上允许串口透传（`GCS_serial_control.cpp` L48–91），SHELL 由 PX4 `mavlink_receiver.cpp` L1787–1790 处理。
检测/噪声：`SERIAL_COUNT_OVERRUN` 对应畸形包探测，正常 pymavlink 发送的 `count` 不应大于 70；`force_arm=True` 在维修台架正常解锁测试中也会出现，须结合是否处于 SITL/台架维护窗口判断。

### 4. 离线自检用例（第 4/5 段）

本段实现 `--selftest` 的内存断言（覆盖正确签名、重放、错密钥、新流过旧、CRC 破坏、半帧重组、未签名白名单、系统 ID 白名单、`SERIAL_CONTROL` 设备与 `count` 边界），自检失败抛 `AssertionError`。

mavlink_sign_guard.py 第 4/5 段：内存自检用例与断言集合。
```python
# mavlink_sign_guard.py 第 4/5 段：内存自检用例与断言集合


def run_selftest() -> list[str]:
    """运行纯内存自检：返回通过的用例名列表；任一断言不成立时抛 AssertionError。"""
    passed: list[str] = []
    key = bytes(range(32))
    signer = SignerState(key, link_id=1, timestamp=10_000_000)
    verifier = SignatureVerifier(key)
    policy = GuardPolicy(allowed_sysids={1, 2})
    guard = GuardInspector(policy, verifier)

    # 用例 1：连续两帧一次解析成功且无残留尾字节。
    f1 = make_signed_frame(signer, 0, bytes(9), sysid=1, seq=1)
    f2 = make_signed_frame(signer, 0, bytes(9), sysid=1, seq=2)
    frames, rest = extract_frames(f1 + f2)
    assert len(frames) == 2 and rest == b"", "two-frame split failed"
    passed.append("split_two_frames")

    # 用例 2：合法签名首帧放行，同一帧重放被 OLD_TIMESTAMP 拒绝。
    e1 = guard.inspect(frames[0])
    assert e1["decision"] == "accept" and e1["sig_ok"] is True, e1
    replay = guard.inspect(frames[0])
    assert replay["decision"] == "drop" and replay["reason"] == "OLD_TIMESTAMP", replay
    passed.append("sign_ok_and_replay_block")

    # 用例 3：用错误密钥签名的帧哈希不匹配，且不会污染流时间戳。
    wrong_signer = SignerState(bytes(range(32, 64)), link_id=1, timestamp=20_000_000)
    bad = make_signed_frame(wrong_signer, 0, bytes(9), sysid=1, seq=3)
    bf, _ = extract_frames(bad)
    eb = guard.inspect(bf[0])
    assert eb["decision"] == "drop" and eb["reason"] == "SIG_MISMATCH", eb
    passed.append("bad_signature_block")

    # 用例 4：同一 link_id 新组件流若时间戳落后本地超过 60 秒则拒绝。
    stale_signer = SignerState(key, link_id=2, timestamp=1)
    stale = make_signed_frame(stale_signer, 0, bytes(9), sysid=2, seq=4)
    sf, _ = extract_frames(stale)
    es = guard.inspect(sf[0])
    assert es["decision"] == "drop" and es["reason"] == "NEW_STREAM_TOO_OLD", es
    passed.append("new_stream_tolerance")

    # 用例 5：未签名 RADIO_STATUS(109) 走白名单放行，未签名 COMMAND_LONG(76) 拒绝。
    u_radio, _ = extract_frames(build_frame(109, bytes(9), sysid=1))
    u_cmd, _ = extract_frames(build_frame(76, bytes(33), sysid=1))
    assert guard.inspect(u_radio[0])["reason"] == "UNSIGNED_WHITELISTED"
    assert guard.inspect(u_cmd[0])["reason"] == "UNSIGNED_DENIED"
    passed.append("unsigned_whitelist")

    # 用例 6：带合法签名的 SERIAL_CONTROL 帧仍受 SHELL 设备与 count>70 边界约束。
    sc_shell = struct.pack("<IHBBB70sBB", 115200, 100, 10, 0, 3, b"ls\n" + bytes(67), 1, 1)
    sc_over = struct.pack("<IHBBB70sBB", 115200, 100, 1, 0, 200, bytes(70), 1, 1)
    sc_signer = SignerState(key, link_id=4, timestamp=30_000_000)
    s_shell, _ = extract_frames(make_signed_frame(sc_signer, 126, sc_shell, sysid=1, seq=6))
    s_over, _ = extract_frames(make_signed_frame(sc_signer, 126, sc_over, sysid=1, seq=7))
    assert guard.inspect(s_shell[0])["reason"] == "SERIAL_DEVICE_BLOCKED", "shell dev"
    assert guard.inspect(s_over[0])["reason"] == "SERIAL_COUNT_OVERRUN", "count over"
    passed.append("serial_control_bounds")

    # 用例 7：破坏 CRC 的帧报 CRC_FAIL；系统 ID 白名单拒绝非名单 sysid。
    bad_crc = bytearray(build_frame(0, bytes(9), sysid=1))
    bad_crc[11] ^= 0xFF
    bc, _ = extract_frames(bytes(bad_crc))
    assert guard.inspect(bc[0])["reason"] == "CRC_FAIL"
    other_id, _ = extract_frames(build_frame(109, bytes(9), sysid=99))
    assert guard.inspect(other_id[0])["reason"] == "SYSID_NOT_ALLOWED"
    passed.append("crc_and_sysid_filter")

    # 用例 8：半帧缓存拼接恢复；SETUP_SIGNING 全零密钥识别且不泄露密钥字段。
    part = f2[:7]
    a_frames, a_rest = extract_frames(part)
    assert a_frames == [] and a_rest == part
    b_frames, b_rest = extract_frames(a_rest + f2[7:])
    assert len(b_frames) == 1 and b_rest == b""
    zero_ss = struct.pack("<QBB32s", 0, 1, 1, bytes(32))
    zf, _ = extract_frames(make_signed_frame(SignerState(key, link_id=3, timestamp=40_000_000),
                                             256, zero_ss, sysid=1, seq=5))
    ez = guard.inspect(zf[0])
    assert ez["reason"] == "SETUP_SIGNING_DISABLE" and "secret_key" not in json.dumps(ez)
    passed.append("partial_frame_and_setup_signing")
    return passed
```
条件：自检只用公开测试向量 `bytes(range(32))`，不读取外部密钥文件、不创建网络连接。
检测/噪声：自检过程仅向标准输出写一行 PASS JSON；若返回码为 5 说明拼接或环境解释器行为偏离本卡假设，应在投入离线审计前先修复。

### 5. 密钥读取、文件输入与主入口（第 5/5 段）

本段实现密钥文件读取、十六进制行文件审计与命令行入口，定义明确的退出码 0/2/3/4/5，全程不打开套接字。

mavlink_sign_guard.py 第 5/5 段：密钥读取、十六进制文件审计与命令行主函数。
```python
# mavlink_sign_guard.py 第 5/5 段：密钥读取、十六进制文件审计与命令行主函数
def load_key(path: str) -> bytes:
    """从文件读取 32 字节密钥：支持原始二进制或 64 字符十六进制文本；格式错抛 ValueError。"""
    with open(path, "rb") as fh:
        raw = fh.read().strip()
    # 优先按 ASCII 十六进制文本解析；失败则按原始字节处理。
    try:
        text = raw.decode("ascii")
        if len(text) == 64 and all(ch in "0123456789abcdefABCDEF" for ch in text):
            raw = bytes.fromhex(text)
    except UnicodeDecodeError:
        pass
    if len(raw) != SECRET_KEY_LEN:
        raise ValueError("key file must contain 32 raw bytes or 64 hex characters")
    return raw


def audit_lines(lines, guard: GuardInspector, channel_id: int = 1) -> tuple[int, int]:
    """逐行读取十六进制帧并输出 JSONL 审计事件：返回 (解析帧数, 丢弃帧数)。"""
    count, dropped = 0, 0
    for line_no, line in enumerate(lines, 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        # 去掉非十六进制分隔符（空格、逗号），容忍常见抓包导出格式。
        cleaned = s.replace(" ", "").replace(",", "").removeprefix("0x")
        try:
            data = bytes.fromhex(cleaned)
        except ValueError:
            print(json.dumps({"line": line_no, "decision": "drop", "reason": "BAD_HEX_LINE"}))
            continue
        frames, _ = extract_frames(data)
        for fr in frames:
            ev = guard.inspect(fr, channel_id=channel_id)
            print(json.dumps(ev, ensure_ascii=False, sort_keys=True))
            count += 1
            if ev["decision"] == "drop":
                dropped += 1
    return count, dropped


def main(argv: list[str] | None = None) -> int:
    """命令行入口：退出码 0 正常、2 参数不足、3 密钥错误、4 文件或帧解析失败、5 自检失败。"""
    parser = argparse.ArgumentParser(description="Offline MAVLink2 signature and boundary audit")
    parser.add_argument("--selftest", action="store_true", help="run in-memory self tests and exit")
    parser.add_argument("--key-file", help="path to 32-byte binary or 64-hex key file")
    parser.add_argument("--frames", help="path to text file with one hex frame per line")
    parser.add_argument("--unsigned-only", action="store_true", help="audit unsigned frames (still checks crc/sysid)")
    parser.add_argument("--allow-sysids", default="", help="comma separated system IDs, e.g. 1,2")
    parser.add_argument("--channel-id", type=int, default=1, help="local receiving channel id (default 1)")
    args = parser.parse_args(argv)
    if args.selftest:
        try:
            names = run_selftest()
        except AssertionError as exc:
            print(f"SELFTEST_FAIL: {exc}", file=sys.stderr)
            return 5
        print(json.dumps({"selftest": "PASS", "cases": names}, ensure_ascii=False))
        return 0
    if not args.frames:
        print("provide --selftest or --frames <file>", file=sys.stderr)
        return 2
    sysids = {int(x) for x in args.allow_sysids.split(",") if x.strip()}
    policy = GuardPolicy(allowed_sysids=sysids, require_signed=not args.unsigned_only)
    verifier = None
    if args.key_file:
        try:
            verifier = SignatureVerifier(load_key(args.key_file))
        except (OSError, ValueError) as exc:
            print(f"KEY_ERROR: {exc}", file=sys.stderr)
            return 3
    guard = GuardInspector(policy, verifier)
    try:
        with open(args.frames, "r", encoding="utf-8") as fh:
            total, dropped = audit_lines(fh, guard, channel_id=args.channel_id)
    except OSError as exc:
        print(f"FRAMES_READ_ERROR: {exc}", file=sys.stderr)
        return 4
    print(json.dumps({"summary": "audit_done", "frames": total, "dropped": dropped}), file=sys.stderr)
    return 0 if total > 0 else 4


if __name__ == "__main__":
    # 直接运行时仅处理本地文件，不创建套接字、不与外部进程通信。
    raise SystemExit(main())
```
条件：运行 `--selftest` 无需任何外部文件与权限；离线审计 `<FRAMES_FILE>` 时用文件只读权限即可，`<KEY_FILE>` 仅在本机读取，不要在多用户共享目录下放可写密钥。
检测/噪声：退出码 0 只代表本地脚本执行成功，真正的安全判定看标准输出 JSONL 的 `decision` 与 `reason`；帧文件解析为 0 帧时进程返回退出码 4，常见于十六进制文件混入了带地址前缀的 S-Record/Intel HEX 行。

## 预期行为与失败分支

证据状态为 `文档核对`：本卡代码在本机做过拼接、`py_compile` 与 `--selftest` 离线断言验证，但未接入 PX4/ArduPilot SITL 实时链路，也未在真机或射频链路上运行，因此不标 `靶场实测`。

- `--selftest`：标准输出打印一行 `{"selftest": "PASS", "cases": [...8 项用例...]}`，退出码 0。
- `--selftest` 断言失败：标准错误打印 `SELFTEST_FAIL: <断言说明>`，退出码 5；应先核对是否完整拼接 4 段代码、是否漏掉段间空行。
- `--frames <FRAMES_FILE> --key-file <KEY_FILE>`：标准输出逐行输出 JSON 事件（`sort_keys=True` 便于 diff），标准错误最后输出 `summary` 统计行。正常放行事件形如 `{"decision": "accept", "msg_name": "HEARTBEAT", "reason": "OK", "sig_ok": true, ...}`。
- 退出码 2：未传 `--selftest` 且未传 `--frames`，标准错误提示 `provide --selftest or --frames <file>`。
- 退出码 3：`--key-file` 文件不存在、不可读或内容既不是 32 原始字节也不是 64 位十六进制，标准错误带 `KEY_ERROR:`。
- 退出码 4：`<FRAMES_FILE>` 不存在/不可读（`FRAMES_READ_ERROR:`）或解析出的完整帧数为 0（`summary` 中 `"frames": 0`）。常见原因是输入为原始 pcap 二进制而非十六进制文本，或负载含未知 `CRC_EXTRA` 的消息导致全部被 `CRC_FAIL` 丢弃（注意 `CRC_FAIL` 的帧仍计入 `total`，只有完全切不出帧才触发 `total == 0`）。
- `verifier` 为 `None`（未给 `--key-file`）且收到带签名标志的帧：判 `VERIFIER_NOT_CONFIGURED` 丢弃；未给 `--unsigned-only` 时所有无 `0x01` 标志的非白名单帧判 `UNSIGNED_DENIED` 丢弃。

## 对应检测观测

本卡输出的事件字段与 [检测映射.md](../检测映射.md) 的「未签名命令、系统 ID 白名单、序号/时间戳回退」三类信号一一对应：

- `decision=drop` 且 `reason=UNSIGNED_DENIED`：未签名遥测/命令帧在强制签名链路上出现，是 MAVLink 链路未启用签名或降级尝试的直接信号；白名单内 `RADIO_STATUS` 的 `UNSIGNED_WHITELISTED` 属于 ArduPilot 设计允许的无线电状态回传，不应直接告警，只统计速率突变。
- `OLD_TIMESTAMP`、`NEW_STREAM_TOO_OLD`、`SIG_MISMATCH`：时间戳回退/重放与密钥不一致信号。正常链路重启后 60 秒新流窗口内允许重新对齐时间戳；超过窗口仍大量旧时间戳或跨 `(link_id, sysid, compid)` 的洪峰需排查伪造源。
- `SYSID_NOT_ALLOWED`：链路出现白名单外 `sysid` 的帧，结合 `seq` 与源端口/串口通道定位是否接入非预期 GCS 或模拟器。
- `serial_control.count_exceeds_data` / `SERIAL_COUNT_OVERRUN`：对应 CVE-2026-38971 中 `packet.count > sizeof(packet.data)` 的越界模式（`common.xml` 定义 `data` 为 `uint8_t[70]`，L6382–6383）。`SERIAL_DEVICE_BLOCKED` 对 `SHELL`（设备 10）拦截对应 PX4 shell 通道风险面。
- `command_long.is_arm_disarm` / `force_arm` 与 `setup_signing.disables_signing`：高危控制面事件，关联 `COMMAND_LONG`（msgid 76，`common.xml` L5836）与 `SETUP_SIGNING`（msgid 256，L6952–6958）。ATT&CK 映射在无人机固件协议上暂无完全贴合的专用编号，具体编号写卡时核对，可参考仿真与协议操纵类通用条目核对（T0855 类工控欺骗不直接套用）。

## 清理与回滚

- 本卡只读 `<KEY_FILE>` 与 `<FRAMES_FILE>`，仅在标准输出/标准错误打印结果，不修改飞控参数、不写入 `SETUP_SIGNING`、不删除文件，因此对被审计系统无残留状态。
- 本机临时文件清理：删除拼接产生的 `mavlink_sign_guard.py` 与测试生成的帧文本文件即可；`__pycache__/` 中的 `.pyc` 可一并删除（用 `python -B` 运行可避免生成字节码缓存）。
- 若要把 SITL 环境恢复为未签名基线，应在 SITL 地面站侧调用 pymavlink `mavutil.mavfile.disable_signing()`（`mavutil.py` L863–867）或在隔离环境重新生成 SITL 参数；不要对飞行中的真机发送 `SETUP_SIGNING` 改密钥。

## 来源与许可

- 帧签名算法与流时间戳逻辑：pymavlink `v2.4.50`（commit `e0d2baee863cf6c78149e91634e5354ddfe4a672`），`generator/mavgen_python.py` L293–302 `sign_packet`、L745–756 `MAVLinkSigning`、L919–959 `check_signature`、L961–990 `decode`；`mavutil.py` L843–867 `setup_signing` / `disable_signing`。本地归档见 [mavgen_python.py](../上游原文/pymavlink/generator/mavgen_python.py) 与 [mavutil.py](../上游原文/pymavlink/mavutil.py)。许可：生成器代码 LGPL-3.0-or-later 附生成代码 MIT 例外（见归档 [COPYING](../上游原文/pymavlink/COPYING)）；本卡为按算法自写的独立 Python 实现，项目补写部分按仓库约定采用 MIT。
- 消息 ID、`COMMAND_LONG`/`SERIAL_CONTROL`/`SETUP_SIGNING` 字段布局与枚举：MAVLink `common.xml`（commit `7f40b8ce41941cd35f0b58075f7d5121e637dfb0`）L1796–1800（`MAV_CMD_COMPONENT_ARM_DISARM`）、L5836–5845（`COMMAND_LONG`）、L6376–6384（`SERIAL_CONTROL`）、L6952–6958（`SETUP_SIGNING`）；归档见 [common.xml](../上游原文/mavlink/message_definitions/v1.0/common.xml)，许可同上（生成代码 MIT 例外）。
- 未签名白名单与通道 0 例外参考：ArduPilot `Plane-4.6.3`（commit `3fc7011a7d3dc047cbb17d8bd98ee94577d144c6`）`libraries/GCS_MAVLink/GCS_Signing.cpp` L109–127 `accept_unsigned_callback`、L133–164 `load_signing_key`；归档见 [GCS_Signing.cpp](../上游原文/ardupilot-Plane-4.6.3/libraries/GCS_MAVLink/GCS_Signing.cpp)。GPL-3.0，独立归档，不并入自写 MIT 内容。
- 官方规范说明：MAVLink Guide `Message Signing (Authentication)`（<https://mavlink.io/en/guide/message_signing.html>，取得时间 2026-12-24，归档见 [mavlink-message-signing.html](../上游原文/mavlink-guide/mavlink-message-signing.html)）。取得时间统一为 **2026-12-24**。适用条件：MAVLink 2（非 MAVLink 1）签名链路、SITL 或离线日志审计；不适用于未实现签名的飞控分支（如本文核对的 PX4 v1.15.4 `src/modules/mavlink/` 未提供签名配置项）。
