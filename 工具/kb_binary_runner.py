"""在有资源限额的独立 Python 进程中调用 kb_extract_binary.extract_binary。

公共接口 run_binary(data, filename, max_pages=100) 成功时原样返回提取结果，
失败抛 BinaryRunnerError。父进程不导入 PDF/OCR 库；worker 建立资源限制后才
导入提取器。输入最多 32 MiB，UTF-8 JSON 结果最多 16 MiB，墙钟超时 180 秒。

Windows 使用标准库 ctypes 建立 Job Object，约束每进程提交内存 768 MiB、
job 总提交内存 1 GiB，关闭最后一个 job handle 时终止 worker 和其 OCR 子进程。
Unix 使用 resource 限制地址空间和 CPU；父进程另建进程组以清理 OCR 后代。
资源限额不能建立时直接失败；本模块不声称提供文件系统或网络访问沙箱。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time


MAX_INPUT_BYTES = 32 * 1024 * 1024
MAX_RESULT_BYTES = 16 * 1024 * 1024
MAX_STDERR_BYTES = 64 * 1024
MAX_HEADER_BYTES = 16 * 1024
MAX_FILENAME_BYTES = 4096
TIMEOUT_SECONDS = 180
PROCESS_MEMORY_BYTES = 768 * 1024 * 1024
JOB_MEMORY_BYTES = 1024 * 1024 * 1024
CPU_SECONDS = 180
_TEMP_ROOT = Path(__file__).resolve().parent.parent / "本地缓存" / "二进制提取暂存"

# 无析构器、无 with/finally 关闭这个已关联本进程的 handle：KILL_ON_JOB_CLOSE
# 会同时终止当前 worker。它必须一直活到解释器把 JSON 刷入管道并退出，由
# Windows 的进程 handle 表销毁关闭。匿名 job 无其他持有者，handle 不可继承。
_WINDOWS_JOB_HANDLE = None
_WINDOWS_KERNEL32 = None


class BinaryRunnerError(RuntimeError):
    """隔离、解析、协议或超时失败；调用方不能把异常登记成提取成功。"""


def _windows_limits() -> dict:
    """将当前 worker 放进受限 job，返回实际查询到的限额供小型测试使用。

    只在 worker 调用；绝不把父会话放进 job。Windows 8+ 支持嵌套 job，但
    外层策略或宿主限制仍可能让 AssignProcessToJobObject 失败，此时报告
    GetLastError，不尝试 breakaway 或无约束重试。
    """
    import ctypes
    from ctypes import wintypes

    global _WINDOWS_JOB_HANDLE, _WINDOWS_KERNEL32

    # Windows C ABI 中 LARGE_INTEGER 为有符号 64 位；SIZE_T/ULONG_PTR 随
    # Python 位数变化。不得用 c_ulong 替代指针宽度字段，否则 x64 结构错位。
    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class IOCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", IOCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    # ctypes 默认把返回值当 int，会截掉 x64 handle；所有 API 都显式声明 ABI。
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                               ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                 ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.POINTER(wintypes.DWORD)]
    kernel.QueryInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL

    def failure(api: str) -> BinaryRunnerError:
        code = ctypes.get_last_error()
        return BinaryRunnerError(
            f"Windows 资源隔离失败：{api}，WinError {code}: {ctypes.FormatError(code).strip()}。"
            "若宿主不允许嵌套 job，请由主会话选择可嵌套的独立进程宿主或受限容器；未降级到无约束运行。"
        )

    # SECURITY_ATTRIBUTES=NULL 创建不可继承 handle；匿名 job 不暴露全局名字。
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        raise failure("CreateJobObjectW")
    assigned = False
    try:
        limits = ExtendedLimits()
        # PROCESS_MEMORY=0x100；JOB_MEMORY=0x200；KILL_ON_JOB_CLOSE=0x2000。
        # 不设置 BREAKAWAY_OK/SILENT_BREAKAWAY_OK，OCR 子进程默认继承成员资格。
        flags = 0x100 | 0x200 | 0x2000
        limits.BasicLimitInformation.LimitFlags = flags
        limits.ProcessMemoryLimit = PROCESS_MEMORY_BYTES
        limits.JobMemoryLimit = JOB_MEMORY_BYTES
        information_class = 9  # JobObjectExtendedLimitInformation。
        size = ctypes.sizeof(limits)
        if not kernel.SetInformationJobObject(handle, information_class, ctypes.byref(limits), size):
            raise failure("SetInformationJobObject")
        if not kernel.AssignProcessToJobObject(handle, kernel.GetCurrentProcess()):
            raise failure("AssignProcessToJobObject")
        assigned = True
        _WINDOWS_JOB_HANDLE, _WINDOWS_KERNEL32 = handle, kernel
        actual = ExtendedLimits()
        if not kernel.QueryInformationJobObject(handle, information_class, ctypes.byref(actual), size, None):
            raise failure("QueryInformationJobObject")
        if (actual.BasicLimitInformation.LimitFlags & flags != flags
                or actual.ProcessMemoryLimit != PROCESS_MEMORY_BYTES
                or actual.JobMemoryLimit != JOB_MEMORY_BYTES):
            raise BinaryRunnerError("Windows job 查询限额与请求不符，拒绝导入解析器。")
        return {"backend": "windows-job", "limit_flags": actual.BasicLimitInformation.LimitFlags,
                "process_memory_bytes": actual.ProcessMemoryLimit,
                "job_memory_bytes": actual.JobMemoryLimit,
                "kill_on_job_close": True, "extended_structure_bytes": size}
    finally:
        # 只有尚未关联当前进程的失败 job 才在这里关闭；关联后的生命周期见模块注释。
        if not assigned:
            kernel.CloseHandle(handle)


def _unix_limits() -> dict:
    """限制当前进程地址空间和 CPU；这些限额由 OCR 子进程继承。

    Unix RLIMIT_AS 是单进程地址空间上限，不等同 Windows 的 job 总提交内存。
    标准库 resource 没有可移植的全进程组总内存限额，不把它描述为 1 GiB 总限额。
    """
    try:
        import resource
        for kind, requested in ((resource.RLIMIT_AS, PROCESS_MEMORY_BYTES),
                                (resource.RLIMIT_CPU, CPU_SECONDS)):
            _, old_hard = resource.getrlimit(kind)
            effective = requested if old_hard == resource.RLIM_INFINITY else min(requested, old_hard)
            resource.setrlimit(kind, (effective, effective))
            soft, hard = resource.getrlimit(kind)
            if soft > requested or hard > requested or soft < 1:
                raise BinaryRunnerError("Unix 查询到的资源限额与请求不符。")
        return {"backend": "unix-resource", "address_space_bytes": resource.getrlimit(resource.RLIMIT_AS)[0],
                "cpu_seconds": resource.getrlimit(resource.RLIMIT_CPU)[0]}
    except (ImportError, AttributeError, OSError, ValueError) as exc:
        raise BinaryRunnerError(f"Unix 资源隔离无法建立：{type(exc).__name__}: {exc}；未无约束重试。") from exc


def _install_resource_limits() -> dict:
    if os.name == "nt":
        return _windows_limits()
    if os.name == "posix":
        return _unix_limits()
    raise BinaryRunnerError(f"当前平台 {os.name} 没有已实现的资源隔离，拒绝解析。")


def _validate(data: bytes, filename: str, max_pages: int) -> None:
    if not isinstance(data, bytes):
        raise TypeError("data 必须是 bytes。")
    if not data or len(data) > MAX_INPUT_BYTES:
        raise BinaryRunnerError("二进制 runner 输入不能为空且不能超过 32 MiB。")
    if not isinstance(filename, str) or not filename.strip() or "\x00" in filename:
        raise ValueError("filename 必须是非空且不含 NUL 的字符串。")
    if len(filename.encode("utf-8")) > MAX_FILENAME_BYTES:
        raise ValueError("filename 超过 4096 UTF-8 字节上限。")
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 1000:
        raise ValueError("max_pages 必须是 1..1000 的整数。")


def _worker_command(scratch: Path) -> list[str]:
    # -I 忽略 PYTHONPATH/用户 site 和当前工作目录，-B 禁止落地 pycache。
    # 提取器路径在 worker 建限额后显式加入；不继承来源目录作为模块搜索路径。
    return [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--worker", str(scratch)]


def _kill_tree(process: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        elif process.poll() is None:
            # worker 的 handle 表销毁会关闭 job，KILL_ON_JOB_CLOSE 同时清理 OCR。
            process.kill()
    except ProcessLookupError:
        pass


def _check_result(result) -> dict:
    if (not isinstance(result, dict) or set(result) != {"text", "format", "warnings", "units"}
            or not isinstance(result["text"], str) or not result["text"].strip()
            or not isinstance(result["format"], str)
            or not isinstance(result["warnings"], list)
            or not all(isinstance(item, str) for item in result["warnings"])
            or not isinstance(result["units"], list)
            or not all(isinstance(item, dict) for item in result["units"])):
        raise BinaryRunnerError("worker 未返回 text/format/warnings/units 的有效非空提取结果。")
    return result


def run_binary(data: bytes, filename: str, max_pages: int = 100) -> dict:
    """以最多 180 秒的受限 worker 提取单个文件；不导入大依赖或修改其他模块。

    父进程临时保存一次输入，避免 JSON base64 的额外载荷与 stdin 大管道死锁。
    worker 的 OCR 暂存重定向至本次私有目录；即使 worker 超时/崩溃，父进程
    也在确认其退出后清理本次目录，不扫描或删除其他任务的 OCR 暂存。
    """
    _validate(data, filename, max_pages)
    _TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="worker-", dir=_TEMP_ROOT) as temporary:
        scratch = Path(temporary)
        request_path = scratch / "request.bin"
        header = json.dumps({"filename": filename, "max_pages": max_pages,
                             "size": len(data)}, ensure_ascii=True).encode("ascii") + b"\n"
        if len(header) > MAX_HEADER_BYTES:
            raise BinaryRunnerError("worker 请求头超过 16 KiB。")
        with request_path.open("xb") as output:
            output.write(header)
            output.write(data)
        result_bytes, error_bytes = bytearray(), bytearray()
        overflow = threading.Event()
        reader_errors: list[str] = []
        with request_path.open("rb") as input_file:
            try:
                process = subprocess.Popen(
                    _worker_command(scratch), stdin=input_file, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, close_fds=True, start_new_session=(os.name == "posix"),
                )
            except OSError as exc:
                raise BinaryRunnerError(f"无法启动二进制 worker：{exc}") from exc
            deadline = time.monotonic() + TIMEOUT_SECONDS

            def drain(pipe, destination: bytearray, cap: int, enforce: bool) -> None:
                try:
                    while chunk := pipe.read1(64 * 1024):
                        available = max(0, cap - len(destination))
                        destination.extend(chunk[:available])
                        if enforce and len(chunk) > available:
                            overflow.set()
                            _kill_tree(process)
                            break
                        # stderr 超过 64 KiB 后继续排空但不保存，避免警告灌满内存。
                except (OSError, ValueError) as exc:
                    reader_errors.append(str(exc))
                finally:
                    pipe.close()

            readers = [threading.Thread(target=drain, args=(process.stdout, result_bytes, MAX_RESULT_BYTES, True), daemon=True),
                       threading.Thread(target=drain, args=(process.stderr, error_bytes, MAX_STDERR_BYTES, False), daemon=True)]
            for thread in readers:
                thread.start()
            timed_out = False
            try:
                process.wait(timeout=max(0.01, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                # Unix 成功退出后也清理仍保有管道的后代；Windows 正常退出由 job 清理。
                if timed_out or process.poll() is None or os.name == "posix":
                    _kill_tree(process)
                process.wait(timeout=10)
                for thread in readers:
                    thread.join(timeout=5)
            if timed_out:
                raise BinaryRunnerError(f"二进制 worker 超过 {TIMEOUT_SECONDS} 秒，已终止进程树并清理本次暂存。")
            if overflow.is_set():
                raise BinaryRunnerError("二进制 worker 结果超过 16 MiB，已终止并丢弃结果。")
            if any(thread.is_alive() for thread in readers) or reader_errors:
                raise BinaryRunnerError(f"worker 输出管道未正常结束：{reader_errors}")
        diagnostic = bytes(error_bytes).decode("utf-8", "replace")[:2000]
        try:
            message = json.loads(result_bytes)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise BinaryRunnerError(
                f"worker 退出码 {process.returncode}，未给出有效 JSON；可能触发资源限额。{diagnostic}"
            ) from exc
        if isinstance(message, dict) and "error" in message:
            error = message["error"]
            if not isinstance(error, dict):
                raise BinaryRunnerError("worker 错误响应不是有效 JSON 对象。")
            raise BinaryRunnerError(f"worker {error.get('phase', 'unknown')} 失败：{error.get('type')}: {error.get('message')}")
        if process.returncode:
            raise BinaryRunnerError(f"worker 异常退出 {process.returncode}；结果丢弃。{diagnostic}")
        return _check_result(message)


def _encode_result(result: dict) -> bytes:
    # 分块编码并计数，避免先创建一个任意大的 JSON 字节串再检查限制。
    # 单个 text 仍受提取器自身字符上限和 worker 内存限额约束。
    encoded = bytearray()
    for chunk in json.JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(",", ":")).iterencode(result):
        piece = chunk.encode("utf-8")
        if len(encoded) + len(piece) > MAX_RESULT_BYTES:
            raise BinaryRunnerError("worker JSON 结果超过 16 MiB，未返回截断正文。")
        encoded.extend(piece)
    return bytes(encoded)


def _worker_main(scratch: Path) -> int:
    # 先复制协议 stdout 的文件描述符，再将 fd1 和 Python stdout 都指向 stderr。
    # 第三方 Python print、warnings 和原生库向 fd1 的输出都不会污染 JSON 管道。
    # duplicate 不可继承，OCR 后代只能继承重定向后的诊断流。
    protocol = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    os.set_inheritable(protocol.fileno(), False)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr
    phase = "protocol-stream"
    try:
        if os.name == "nt":
            # CRT 的 fd1 与 Win32 标准 HANDLE 不是同一个登记点。另行更新
            # STD_OUTPUT_HANDLE，覆盖直接调用 GetStdHandle/WriteFile 的原生库。
            # 协议使用上面独立复制且不可继承的 descriptor，不受此重定向影响。
            import ctypes
            import msvcrt
            from ctypes import wintypes

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
            kernel.SetStdHandle.restype = wintypes.BOOL
            if not kernel.SetStdHandle(wintypes.DWORD(-11), msvcrt.get_osfhandle(sys.stderr.fileno())):
                raise BinaryRunnerError(f"无法隔离 Win32 stdout：{ctypes.WinError(ctypes.get_last_error())}")
        phase = "resource-limit"
        _install_resource_limits()
        phase = "request"
        line = sys.stdin.buffer.readline(MAX_HEADER_BYTES + 1)
        if len(line) > MAX_HEADER_BYTES or not line.endswith(b"\n"):
            raise BinaryRunnerError("worker 请求头缺失或超限。")
        header = json.loads(line)
        size = header["size"]
        if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_INPUT_BYTES:
            raise BinaryRunnerError("worker 输入声明大小超限。")
        data = sys.stdin.buffer.read(size + 1)
        if len(data) != size:
            raise BinaryRunnerError("worker 输入字节数与声明不符。")
        _validate(data, header["filename"], header["max_pages"])
        phase = "extract"
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import kb_extract_binary

        # 只调整当前 worker 的模块变量；不修改提取器源码或父进程模块状态。
        kb_extract_binary._OCR_WORK = scratch / "ocr-temp"
        result = kb_extract_binary.extract_binary(data, header["filename"], max_pages=header["max_pages"])
        phase = "result"
        payload = _encode_result(_check_result(result))
        protocol.write(payload)
        return 0
    except Exception as exc:
        error = {"error": {"phase": phase, "type": type(exc).__name__, "message": str(exc)[:3000]}}
        protocol.write(json.dumps(error, ensure_ascii=True).encode("ascii"))
        return 1
    finally:
        # 只关闭输出通道；job handle 必须继续活到进程退出，不能在这里 CloseHandle。
        protocol.close()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        raise SystemExit(_worker_main(Path(sys.argv[2]).resolve()))
    # 入口误用也只向 stdout 输出 JSON，方便上层识别失败。
    print(json.dumps({"error": {"phase": "arguments", "type": "BinaryRunnerError",
                               "message": "仅支持由 run_binary 启动 --worker <本次临时目录>。"}}))
    raise SystemExit(2)
