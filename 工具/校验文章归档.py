#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""只读验收知识库内的公开文章归档（Python 3.10+，仅标准库）。

例：python 工具/校验文章归档.py 知识库/检测响应 知识库/Web安全
不导入采集器，不访问网络、不执行材料、不写报告或索引。缺图声明单列提示，
不能把字节一致当作许可核实、内容安全或图文完整。验收期间请勿并发替换目录。
退出码：0 静态一致且 Git 忽略已核；1 有错误或未核项；2 命令参数错误。
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import hashlib
import html
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
from typing import Sequence


ROOT = Path(__file__).resolve().parents[1]
FILE_LIMIT = 5_000_000
CORE = {"原始响应.html", "正文.md", "来源说明.md"}
MARKERS = CORE | {"图片来源.md"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".avif"}
TABLE_HEADER = ["正文次序", "明确地址", "实际响应 URL", "响应取得时间 UTC",
                "SHA-256", "字节", "结果或未取原因"]
COUNTS = r"正文(?:明确)? img (\d+) 项，已取得 (\d+) 项，缺图 (\d+) 项"
SHA = re.compile(r"[0-9a-fA-F]{64}\Z")


@dataclass(frozen=True)
class Issue:
    level: str
    category: str
    path: str


@dataclass
class Report:
    scopes: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    articles: int = 0
    hashes: int = 0
    image_hashes: int = 0
    image_positions: int = 0
    acquired: int = 0
    missing: int = 0
    files: int = 0
    bytes: int = 0
    git_checked: int = 0

    @property
    def ok(self) -> bool:
        return self.articles > 0 and not any(i.level != "提示" for i in self.issues)


class Verifier:
    def __init__(self, root: Path):
        # root 由脚本位置决定；测试可显式注入模拟项目，不提供 CLI 绕过选项。
        self.root = Path(os.path.abspath(root))
        self.kb = self.root / "知识库"
        self.report = Report()
        self.files: dict[Path, int] = {}
        self.directories: dict[Path, set[str]] = {}
        self.visited: set[Path] = set()
        self.payloads: set[Path] = set()

    def display(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return "（项目外路径，未读取）"

    def issue(self, category: str, path: Path, level: str = "错误") -> None:
        item = Issue(level, category, self.display(path))
        if item not in self.report.issues:
            self.report.issues.append(item)

    def safe(self, path: Path) -> bool:
        """先核词法边界，再逐级 lstat；resolve 会先跟随链接，不能用来代替此检查。"""
        try:
            parts = path.relative_to(self.kb).parts
        except ValueError:
            self.issue("范围越界", path)
            return False
        current = self.root
        try:
            for part in ("知识库",) + parts:
                current = current / part
                value = current.lstat()
                # Windows junction / mount-point 等 reparse point 与 symlink 一律拒绝。
                if stat.S_ISLNK(value.st_mode) or getattr(value, "st_file_attributes", 0) & 0x400:
                    self.issue("链接或重解析点", current)
                    return False
        except OSError:
            self.issue("路径不存在或不可读", current)
            return False
        return True

    def walk(self, path: Path) -> None:
        if path in self.visited or not self.safe(path):
            return
        self.visited.add(path)
        try:
            mode = path.lstat().st_mode
            if not stat.S_ISDIR(mode):
                self.issue("参数不是目录", path)
                return
            with os.scandir(path) as stream:
                children = sorted(stream, key=lambda item: item.name)
            self.directories[path] = {item.name for item in children}
            if not children:
                self.issue("空目录", path)
            for item in children:
                child = path / item.name
                if not self.safe(child):
                    continue
                value = child.lstat()
                if stat.S_ISDIR(value.st_mode):
                    self.walk(child)
                elif stat.S_ISREG(value.st_mode):
                    self.files[child] = value.st_size
                    if value.st_size > FILE_LIMIT:
                        self.issue("单文件超过5MB", child)
                else:
                    self.issue("非常规文件", child)
        except OSError:
            self.issue("目录不可读", path)

    def text(self, path: Path) -> str | None:
        if path not in self.files or self.files[path] > FILE_LIMIT or not self.safe(path):
            return None
        try:
            # 有界读取，原始 HTML 不作 UTF-8 假设；只校验自写 Markdown 的编码。
            with path.open("rb") as stream:
                data = stream.read(FILE_LIMIT + 1)
            if len(data) > FILE_LIMIT:
                self.issue("单文件超过5MB", path)
                return None
            return data.decode("utf-8-sig")
        except UnicodeError:
            self.issue("Markdown不是有效UTF-8", path)
        except OSError:
            self.issue("文件不可读", path)
        return None

    def digest(self, path: Path, expected: str, image: bool = False) -> None:
        if path not in self.files or self.files[path] > FILE_LIMIT or not self.safe(path):
            return
        try:
            value, total = hashlib.sha256(), 0
            with path.open("rb") as stream:
                while block := stream.read(64 * 1024):
                    total += len(block)
                    if total > FILE_LIMIT:
                        self.issue("单文件超过5MB", path)
                        return
                    value.update(block)
            if image:
                self.report.image_hashes += 1
            else:
                self.report.hashes += 1
            if value.hexdigest() != expected.lower():
                self.issue("图片SHA-256不符" if image else "SHA-256不符", path)
        except OSError:
            self.issue("文件不可读", path)

    def counts(self, text: str, path: Path, source: bool = False) -> tuple[int, int, int] | None:
        pattern = r"^- 图件：" + COUNTS if source else COUNTS
        found = re.findall(pattern, text, re.M)
        if len(found) != 1:
            self.issue("图件统计缺失或重复", path)
            return None
        if any(not n.isascii() or len(n) > 9 for n in found[0]):
            self.issue("图件统计数值无效", path)
            return None
        result = tuple(map(int, found[0]))
        if result[0] != result[1] + result[2]:
            self.issue("图数不一致", path)
        return result

    def local_image(self, directory: Path, name: str) -> Path | None:
        name = html.unescape(name)
        # 表格成功项是本地相对路径，不接受 URL、盘符、反斜线、点段或其他文章的文件。
        if (not name or "\\" in name or ":" in name or name.startswith("/")
                or PureWindowsPath(name).drive or any(p in {"", ".", ".."} for p in name.split("/"))):
            self.issue("图片路径越界或格式无效", directory / "图片来源.md")
            return None
        path = directory / name
        if path not in self.files:
            self.issue("已取得图片丢失", path)
            return None
        return path if self.safe(path) else None

    def images(self, directory: Path, summary: tuple[int, int, int] | None) -> None:
        path = directory / "图片来源.md"
        if path not in self.files:
            self.issue("图片来源表缺失", path)
            return
        text = self.text(path)
        if text is None:
            return
        counts = self.counts(text, path)
        if summary is not None and counts is not None and counts != summary:
            self.issue("图数不一致", path)
        rows, header_seen = [], False
        for line in text.splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells == TABLE_HEADER:
                if header_seen:
                    self.issue("图片表头重复", path)
                header_seen = True
                continue
            if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                continue
            if not header_seen or len(cells) != 7:
                self.issue("图片表格式无效", path)
                continue
            rows.append(cells)
        if not header_seen:
            self.issue("图片表头缺失", path)
        acquired, listed, hashed, numbers = 0, set(), set(), []
        for row in rows:
            number, unused_url, unused_actual, unused_time, digest, size, state = row
            if number.isascii() and number.isdigit() and len(number) <= 9:
                numbers.append(int(number))
            else:
                self.issue("图片序号无效", path)
            if state.startswith("已取得；"):
                acquired += 1
                image = self.local_image(directory, state.removeprefix("已取得；"))
                if not SHA.fullmatch(digest):
                    self.issue("图片SHA-256缺失或无效", path)
                if image is None:
                    continue
                listed.add(image)
                if (not size.isascii() or not size.isdigit() or len(size) > 9
                        or int(size) != self.files[image]):
                    self.issue("图片字节数不符", image)
                # 同一图可出现在多个 img 位置；逐行校验声明，只对相同摘要去重读取。
                if SHA.fullmatch(digest) and (image, digest.lower()) not in hashed:
                    self.digest(image, digest, image=True)
                    hashed.add((image, digest.lower()))
            elif (digest != "未取得" or size != "未取得" or not state.strip()
                  or state.startswith("已取得")):
                self.issue("图片失败状态不明确", path)
        if numbers != list(range(1, len(rows) + 1)):
            self.issue("图片序号不连续或重复", path)
        actual = (len(rows), acquired, len(rows) - acquired)
        if counts is not None and actual != counts:
            self.issue("图数不一致", path)
        if summary is not None and actual != summary:
            self.issue("图数不一致", path)
        for image in self.files:
            if (image.is_relative_to(directory) and image.suffix.lower() in IMAGE_SUFFIXES
                    and image not in listed):
                self.issue("实际图片未列入成功表项", image)

    def article(self, directory: Path) -> None:
        self.report.articles += 1
        for name in sorted(CORE):
            if directory / name not in self.files:
                self.issue("文章必需文件缺失", directory / name)
        self.payloads.update(p for p in self.files if p.is_relative_to(directory))
        self.text(directory / "正文.md")
        source = directory / "来源说明.md"
        text = self.text(source)
        summary = None
        if text is not None:
            for label, name in (("原文", "原始响应.html"), ("转换稿", "正文.md")):
                # 精确匹配标签，绝不能把输入 URL 的 SHA-256 当作文件摘要。
                values = re.findall(rf"^- {label} SHA-256[：:]\s*`([0-9a-fA-F]{{64}})`\s*$", text, re.M)
                if len(values) != 1:
                    self.issue(label + "SHA-256标签缺失或重复", source)
                else:
                    self.digest(directory / name, values[0])
            summary = self.counts(text, source, source=True)
            if summary is not None:
                self.report.image_positions += summary[0]
                self.report.acquired += summary[1]
                self.report.missing += summary[2]
                if summary[2]:
                    self.issue("来源已声明缺图（不表示图文完整）", directory, "提示")
        self.images(directory, summary)

    def git_ignore(self) -> None:
        if not self.payloads:
            return
        paths = sorted(p.relative_to(self.root).as_posix() for p in self.payloads)
        try:
            environment = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
            repo = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=self.root,
                                  capture_output=True, timeout=30, env=environment)
            if repo.returncode != 0:
                self.issue("Git忽略未核：不是仓库或Git不可用", self.kb, "未核")
                return
            top = Path(os.fsdecode(repo.stdout).strip())
            if not top.is_absolute() or not os.path.samefile(top, self.root):
                self.issue("Git忽略未核：项目不是仓库根目录", self.kb, "未核")
                return
            # 只用 NUL 输入输出；默认不含 --no-index，已追踪载荷也不能假装被忽略。
            result = subprocess.run(["git", "check-ignore", "-z", "--stdin"], cwd=self.root,
                                    input=("\0".join(paths) + "\0").encode("utf-8"),
                                    capture_output=True, timeout=30, env=environment)
            if result.returncode not in (0, 1) or (result.stdout and not result.stdout.endswith(b"\0")):
                self.issue("Git忽略未核：检查失败", self.kb, "未核")
                return
            ignored = {p.decode("utf-8") for p in result.stdout.split(b"\0") if p}
            if not ignored.issubset(set(paths)):
                self.issue("Git忽略未核：响应路径异常", self.kb, "未核")
                return
            self.report.git_checked = len(paths)
            for path in sorted(self.payloads):
                if path.relative_to(self.root).as_posix() not in ignored:
                    self.issue("全文载荷未被Git忽略", path)
        except (OSError, UnicodeError, subprocess.SubprocessError):
            # 不回显 stderr、异常文本、环境或来源正文，避免报告带出秘密。
            self.issue("Git忽略未核：Git不可用或执行失败", self.kb, "未核")

    def verify(self, folders: Sequence[str | Path]) -> Report:
        selected = set()
        for folder in folders:
            path = Path(os.path.abspath(self.root / folder))
            self.report.scopes.append(self.display(path))
            selected.add(path)
            self.walk(path)
        for directory, names in sorted(self.directories.items()):
            candidate = bool(names & (MARKERS - {"来源说明.md"}))
            parts = directory.relative_to(self.kb).parts
            archive_child = "站点文章" in parts[:-1]
            # 中断后只剩图件或其他单文件，也不能在递归主题验收中被跳过。
            if (archive_child or re.search(r"-[a-fA-F0-9]{12}$", directory.name)) and any(
                    p.parent == directory for p in self.files):
                candidate = True
            if not candidate and "来源说明.md" in names:
                # 兼容旧目录布局，但不把整库的普通来源说明误认成全文归档。
                text = self.text(directory / "来源说明.md")
                candidate = directory in selected or bool(text and re.search(
                    r"^# 来源与归档状态|^- (?:原文|转换稿|输入 URL) SHA-256", text, re.M))
            if candidate:
                self.article(directory)
        self.report.files = len(self.files)
        self.report.bytes = sum(self.files.values())
        if not self.report.articles:
            for path in sorted(selected):
                self.issue("未发现文章归档", path)
        self.git_ignore()
        return self.report


def verify(folders: Sequence[str | Path], root: Path = ROOT) -> Report:
    """每次调用独立派生内存结果；多批调用不覆盖任何过去报告。"""
    return Verifier(root).verify(folders)


def render(report: Report) -> str:
    def safe_path(value: str) -> str:
        return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("`", "'")

    lines = ["# 文章归档静态验收", "",
             "范围：" + "、".join(f"`{safe_path(p)}`" for p in report.scopes),
             f"文章 {report.articles}；原文/转换稿摘要 {report.hashes}；图片摘要 {report.image_hashes}。",
             f"声明 img {report.image_positions} 项；已取得 {report.acquired} 项；缺图 {report.missing} 项。",
             f"扫描 {report.files} 文件 / {report.bytes} 字节；Git 忽略已核 {report.git_checked} 文件。", ""]
    for issue in report.issues:
        lines.append(f"- {issue.level} / {issue.category}：`{safe_path(issue.path)}`")
    lines += ["", "结论：" + ("静态一致性通过。" if report.ok else "未通过（含错误、未核或无文章）。"),
              "只核本地字节、结构和 Git 忽略；不表示许可已核、内容安全或图文完整。"]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folders", nargs="+", help="项目内知识库目录，可同时指定不同主题或旧归档目录")
    args = parser.parse_args(argv)
    report = verify(args.folders)
    print(render(report))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
