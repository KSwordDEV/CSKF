"""项目内的容量限制、原子写入和有上限的网络读取。"""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import time
import urllib.request


HARD_LIMIT = 150_000_000_000  # 用户指定的十进制 150 GB，包含暂存和索引。
WRITE_LIMIT = 145_000_000_000  # 正常写入留 5 GB 给事务和处理峰值。
MAX_DOWNLOAD = 32_000_000    # 默认只取得文档，单文件 32 MB；大件单独选用。
FORMAL_FILE_LIMIT = 5_000_000  # GitHub 正式材料上限；缓存、模型和 work 不受此单件限制。


def disk_bytes(root: Path) -> int:
    """计算目录内实际文件长度；跳过链接，避免沿链接离开项目或重复遍历。"""
    total = 0
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(base) / name).is_symlink()]
        for name in files:
            path = Path(base) / name
            try:
                if not path.is_symlink():
                    total += path.stat().st_size
            except FileNotFoundError:
                pass  # 其他小型任务刚清理的临时文件无需再计数。
    return total


class Storage:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.used = disk_bytes(self.root)

    def path(self, relative: str | Path) -> Path:
        """只允许写库根以内；调用方不能用 ../ 或绝对路径越过空间统计。"""
        result = (self.root / relative).resolve()
        result.relative_to(self.root)
        return result

    def refresh(self) -> int:
        self.used = disk_bytes(self.root)
        return self.used

    def check(self, growth: int, *, rescan: bool = False) -> None:
        if rescan:
            self.refresh()
        if growth < 0:
            raise ValueError('容量预留必须为非负数')
        # 同时限制项目体积和磁盘剩余空间；不把不足的空间转移到其他盘规避。
        if self.used + growth > WRITE_LIMIT:
            raise OSError(f'项目空间不足：{self.used:,} + {growth:,} > {WRITE_LIMIT:,} 字节')
        if shutil.disk_usage(self.root).free < growth + 64_000_000:
            raise OSError('磁盘可用空间不足，需先清理本项目可再生临时文件')

    def write(self, relative: str | Path, data: bytes) -> Path:
        target = self.path(relative)
        if target.relative_to(self.root).parts[0] in {'知识库', '资料附件', '资料历史', '来源', '学习任务'} and len(data) > FORMAL_FILE_LIMIT:
            raise ValueError('正式文件超过 5 MB；请按独立文档或必要图件拆分')
        old = target.stat().st_size if target.exists() else 0
        # 原文件仍存在时先写 .part，检查的是这个短暂的双份峰值。
        self.check(len(data) + 8192)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + '.part')
        try:
            with temporary.open('wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        self.used += len(data) - old
        return target

@contextmanager
def writer_lock(root: Path):
    """协调本地工具写入；检索直接读取普通文件。"""
    lock = root / '.kb.lock'
    lock.touch(exist_ok=True)
    with lock.open('r+b') as stream:
        if lock.stat().st_size == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError('已有入库任务在写，请在该批完成后重试') from exc
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def fetch_bytes(url: str, *, maximum: int = MAX_DOWNLOAD, retries: int = 2) -> tuple[bytes, str]:
    """流式、限长读 HTTP；文件留内存，避免先保存整站压缩包再挑文件。"""
    if not url.startswith(('https://', 'http://')):
        raise ValueError('只支持 HTTP/HTTPS 来源')
    headers = {'User-Agent': 'OfflineSecurityKB/1.0', 'Accept': '*/*'}
    failure = None
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=35) as response:
                advertised = response.headers.get('Content-Length')
                if advertised and int(advertised) > maximum:
                    raise ValueError(f'来源文件超过单文件上限 {maximum:,} 字节')
                result = bytearray()
                while chunk := response.read(min(65536, maximum + 1 - len(result))):
                    result.extend(chunk)
                    if len(result) > maximum:
                        raise ValueError(f'下载流超过单文件上限 {maximum:,} 字节')
                return bytes(result), response.headers.get('Content-Type', '')
        except (OSError, TimeoutError) as exc:
            failure = exc
            if attempt < retries:
                time.sleep(min(2 ** attempt, 4))
    raise OSError(f'取得来源失败：{url}: {failure}')
