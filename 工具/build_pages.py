#!/usr/bin/env python3
"""生成 GitHub Pages 版本元数据；不复制正文、附件或历史工作树。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


# Source: KSwordDEV/KSword README.md, Sponsor section.
SPONSOR_URL = "https://github.com/user-attachments/assets/659eff17-5fd7-46e6-a66b-77ff0099875b"
SPONSOR_LIMIT = 4 * 1024 * 1024


def copy_sponsor(output: Path) -> None:
    """Keep the upstream link usable even when the optional image is unavailable."""
    index = output / "index.html"
    page = index.read_text(encoding="utf-8")
    if 'data-sponsor=""' not in page:
        return
    try:
        request = Request(SPONSOR_URL, headers={"User-Agent": "CSKF-Pages"})
        with urlopen(request, timeout=12) as response:
            data = response.read(SPONSOR_LIMIT + 1)
        if len(data) > SPONSOR_LIMIT:
            raise ValueError("捐助图超过 4 MiB")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = "png"
        elif data.startswith(b"\xff\xd8\xff"):
            ext = "jpg"
        elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            ext = "webp"
        else:
            raise ValueError("捐助附件不是支持的图片")
    except (OSError, HTTPException, ValueError) as exc:
        print(f"无法下载捐助图，保留 KSword 原链接 ({type(exc).__name__})")
        return
    digest = hashlib.sha256(data).hexdigest()
    filename = f"ksword-sponsor-{digest[:12]}.{ext}"
    (output / filename).write_bytes(data)
    page = page.replace('data-sponsor=""', f'data-sponsor="./{filename}"', 1)
    index.write_text(page, encoding="utf-8")
    print(f"已下载 KSword 捐助图 {filename} ({len(data)} bytes, sha256={digest})")


def git(*args: str, root: Path) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args])


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=True, separators=(",", ":")), encoding="utf-8")


def history(root: Path, ref: str):
    data = git("log", "--topo-order", "-z", "--format=%H%x00%P%x00%T%x00%aI%x00%an%x00%B", ref, root=root)
    tokens = data.decode("utf-8", errors="replace").split("\0")
    if tokens[-1] == "":
        tokens.pop()
    if len(tokens) % 6:
        raise ValueError("Git 提交记录格式异常")
    return [
        dict(sha=tokens[i], parents=tokens[i+1].split(), tree=tokens[i+2],
             date=tokens[i+3], author=tokens[i+4], message=tokens[i+5].strip())
        for i in range(0, len(tokens), 6)
    ]


def changed(root: Path, commit: dict) -> list[dict]:
    sha = commit["sha"]
    parents = commit["parents"]
    # 只识别内容完全一致的重命名，避免大型归档引起高成本模糊匹配。
    base = ["diff-tree", "-r", "--root", "--no-commit-id", "-M100%", "-z"]
    pair = [parents[0], sha] if parents else [sha]
    statuses = git(*base, "--name-status", *pair, root=root).decode("utf-8", errors="replace").split("\0")
    lines = git(*base, "--numstat", *pair, root=root).decode("utf-8", errors="replace").split("\0")
    numbers = {}
    i = 0
    while i < len(lines) and lines[i]:
        add, delete, path = lines[i].split("\t", 2)
        i += 1
        if not path:
            # -z rename format: add TAB del TAB NUL old NUL new NUL
            _, path = lines[i:i+2]
            i += 2
        numbers[path] = (int(add) if add.isdigit() else None, int(delete) if delete.isdigit() else None)
    result = []
    i = 0
    while i < len(statuses) and statuses[i]:
        status, path = statuses[i][0], statuses[i+1]
        i += 2
        old = None
        if status in ("R", "C"):
            old, path = path, statuses[i]
            i += 1
        if status not in ("A", "M", "D", "R"):
            status = "A" if status == "C" else "M"
        add, delete = numbers.get(path, (None, None))
        result.append(dict(path=path, old=old, status=status, add=add, del_=delete))
    for item in result:
        item["del"] = item.pop("del_")
    return result


def tree(root: Path, sha: str):
    rows = git("ls-tree", "-z", sha, root=root).decode("utf-8", errors="replace").split("\0")
    result = []
    for row in rows:
        if not row:
            continue
        meta, name = row.split("\t", 1)
        mode, type_, oid = meta.split()
        # 不将符号链接、子模块作为本库可预览文件。
        if type_ == "tree" or (type_ == "blob" and mode != "120000"):
            result.append(dict(name=name, type=type_, sha=oid))
    return result


GUIDE_ROOTS = ("知识库", "学习任务", "项目文档")
PRIVATE = {"本地阅读", "本地缓存", "work", "inbox", ".git", "indexes"}
MARKDOWN = (".md", ".markdown")


def page_title(prefix: bytes):
    """Only a title enters the guide. Pure navigation placeholders stay in the file tree."""
    body = prefix.decode("utf-8-sig", errors="replace").strip()
    heading = re.match(r"^#\s+([^\r\n]+)", body)
    label = heading.group(1).strip() if heading else ""
    rest = body[heading.end():] if heading else body
    rest = re.sub(r"<!--\s*kb-navigation:start\s*-->.*?(?:<!--\s*kb-navigation:end\s*-->|\Z)", "", rest, flags=re.S)
    if not rest.strip():
        return None
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", label).replace("`", "")[:150]


SEARCH_SKIP = PRIVATE | {"上游原文", "引用原文", "原文", "原件"}
SEARCH_BLOB_LIMIT = 800_000
SEARCH_BODY_LIMIT = 9_000
CARD_EVIDENCE = re.compile(r"证据状态\s*[：:]")
CARD_VERSION = re.compile(r"(?:适用系统与版本|适用版本|平台与架构|依赖与版本)\s*[：:]")
CARD_FIELD = re.compile(r"(?:证据状态|适用系统与版本|适用版本|平台与架构|依赖与版本|语言/运行时|服务|端口|动作|工具)\s*[：:]")
ALIAS_DIRECTORY = "知识库/参考资料/术语与别名/"
ALIAS_HEADERS = {"主名", "术语", "工具", "别名"}


def search_title(text: str) -> str:
    match = re.search(r"(?m)^#\s+(.+?)\s*#*\s*$", text)
    label = match.group(1).strip() if match else ""
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", label).replace("`", "")[:150]


def card_summary(text: str) -> str:
    """卡头字段供静态检索直接展示证据状态和适用版本，不写回正文。"""
    lines = text.splitlines()[:20]
    if not any(CARD_EVIDENCE.search(line) for line in lines):
        return ""
    if not any(CARD_VERSION.search(line) for line in lines):
        return ""
    for line in lines:
        stripped = line.strip().lstrip("- ").strip()
        if "｜" in stripped and CARD_EVIDENCE.search(stripped):
            return stripped[:600]
    fields = []
    for line in lines:
        stripped = line.strip().lstrip("- ").strip()
        if CARD_FIELD.search(stripped):
            fields.append(stripped)
    return " ｜ ".join(dict.fromkeys(fields))[:600]


def parse_aliases(text: str) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or set(stripped) <= set("|-: "):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 2 or cells[0] in ALIAS_HEADERS:
            continue
        main = cells[0].strip("`").casefold()
        if not main or main.startswith("#"):
            continue
        names = {main}
        for piece in re.split(r"[、,，/;；()（）]", cells[1]):
            value = piece.strip().strip("`").strip().casefold()
            if len(value) >= 2 and value not in {"—", "-"}:
                names.add(value)
        if len(names) > 1:
            merged = dict.fromkeys([*mapping.get(main, []), *sorted(names)])
            mapping[main] = [name for name in merged if name != main]
    return mapping


def read_blobs(root: Path, ref: str, paths):
    """按顺序读取指定版本的 Markdown，跳过过大文件，不复制进仓库。"""
    contents = {}
    if not paths:
        return contents
    proc = subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for path in paths:
            proc.stdin.write((ref + ":" + path + "\n").encode("utf-8"))
            proc.stdin.flush()
            header = proc.stdout.readline()
            if not header:
                break
            parts = header.decode("utf-8", errors="replace").rstrip("\n").rsplit(" ", 2)
            if len(parts) != 3 or not parts[2].isdigit():
                continue
            size = int(parts[2])
            remaining = size
            if size <= SEARCH_BLOB_LIMIT:
                data = proc.stdout.read(size)
                remaining = size - len(data)
                contents[path] = data.decode("utf-8-sig", errors="replace")
            else:
                data = b""
            while remaining > 0:
                chunk = proc.stdout.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
            proc.stdout.read(1)
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        proc.stdout.close()
        proc.wait()
    return contents


def card_keywords(text: str) -> str:
    """只保留服务、动作、工具字段用于排序，避免“适用版本：Windows”这类卡头把所有卡都拉平。"""
    lines = text.splitlines()[:20]
    values = []
    for line in lines:
        stripped = line.strip().lstrip("- ").strip()
        if "｜" in stripped and CARD_EVIDENCE.search(stripped):
            for part in stripped.split("｜"):
                if re.match(r"\s*(?:服务|动作|工具|语言/运行时)\s*[：:]", part):
                    values.append(part.strip())
        elif re.match(r"^(?:服务|动作|工具|语言/运行时)\s*[：:]", stripped):
            values.append(stripped)
    return " ".join(dict.fromkeys(values))[:400]


def search_index(root: Path, ref: str, output: Path) -> None:
    """为静态站点生成命令/场景卡全文检索数据；只发布精简文本，不复制原文附件。"""
    listing = git("ls-tree", "-r", "-z", "--name-only", ref, "--", "知识库", root=root)
    paths = []
    for path in listing.decode("utf-8").split("\0"):
        if not path or not path.lower().endswith((".md", ".markdown")):
            continue
        if set(path.split("/")) & SEARCH_SKIP:
            continue
        paths.append(path)
    blobs = read_blobs(root, ref, paths)
    docs, aliases = [], {}
    for path in sorted(blobs):
        text = blobs[path]
        if path.startswith(ALIAS_DIRECTORY):
            for main, names in parse_aliases(text).items():
                merged = dict.fromkeys([*aliases.get(main, []), *names])
                aliases[main] = [name for name in merged if name != main]
            continue
        summary = card_summary(text)
        has_condition = bool(re.search(r"(?m)^(?:条件|作用)[：:]", text))
        inline_command = bool(re.search(r"(?m)^`[^`\n]+`\s*$", text))
        fenced = "```" in text or "~~~" in text
        if not (summary or (inline_command and has_condition) or (fenced and (has_condition or "命令卡" in path))):
            continue
        docs.append({"p": path, "t": search_title(text), "c": summary,
                     "k": card_keywords(text), "b": text.replace("\r\n", "\n")[:SEARCH_BODY_LIMIT]})
    payload = {"ref": git("rev-parse", ref, root=root).decode().strip(),
               "aliases": aliases, "docs": docs}
    target = output / "data" / "search.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"生成命令与正文检索数据 {len(docs)} 份文档、{len(aliases)} 组术语别名。")


def read_titles(root: Path, oids):
    titles = {}
    if not oids:
        return titles
    # Reuse one Git process and bound memory even for large archived Markdown files.
    with subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for oid in sorted(oids):
            proc.stdin.write((oid + "\n").encode("ascii"))
            proc.stdin.flush()
            _, kind, size = proc.stdout.readline().split()
            if kind != b"blob":
                raise ValueError("正文不是 Git blob")
            size = int(size)
            prefix = proc.stdout.read(min(size, 16384))
            remaining = size - len(prefix)
            while remaining:
                chunk = proc.stdout.read(min(remaining, 65536))
                if not chunk:
                    raise EOFError("正文读取中断")
                remaining -= len(chunk)
            if proc.stdout.read(1) != b"\n":
                raise ValueError("正文长度异常")
            titles[oid] = page_title(prefix)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("无法读取导航标题")
    return titles


def guides(root: Path, data: Path, commits, trees):
    """One compact, version-specific catalog per distinct set of public content trees."""
    sources = {}
    needed = set()
    visited = set()

    def scan(oid):
        if oid in visited:
            return
        visited.add(oid)
        for e in trees[oid]:
            if e["name"] in PRIVATE:
                continue
            if e["type"] == "tree":
                scan(e["sha"])
            elif e["name"].lower().endswith(MARKDOWN):
                needed.add(e["sha"])

    for c in commits:
        roots = [(e["name"], e["sha"]) for e in trees[c["tree"]]
                 if e["type"] == "tree" and e["name"] in GUIDE_ROOTS]
        for _, oid in roots:
            scan(oid)
        key = hashlib.sha256(json.dumps(roots).encode()).hexdigest()[:32]
        sources[key] = roots
        c["guide"] = key

    titles = read_titles(root, needed)
    for key, roots in sources.items():
        pages = {}

        def walk(path, oid):
            items = []
            for e in trees[oid]:
                name = e["name"]
                if name in PRIVATE:
                    continue
                if e["type"] == "tree":
                    walk(path + "/" + name, e["sha"])
                elif name.lower().endswith(MARKDOWN):
                    label = titles[e["sha"]]
                    if label is not None:
                        items.append([name, "" if Path(name).stem == label else label])
            if items:
                pages[path] = items

        for name, oid in roots:
            walk(name, oid)
        path = data / "guides" / (key + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(pages, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"生成 {len(sources)} 份去重导航，读取 {len(titles)} 个不同的 Markdown 文件。")


def build(root: Path, output: Path, ref: str) -> None:
    if output == root or output in root.parents:
        raise ValueError("输出目录不能覆盖仓库")
    if output.exists():
        raise ValueError("输出目录必须不存在，以免覆盖现有文件")
    shutil.copytree(root / "docs", output, ignore=shutil.ignore_patterns("data", "__pycache__"))
    (output / ".nojekyll").touch()
    commits = history(root, ref)
    data = output / "data"
    seen = {}
    stack = [commit["tree"] for commit in commits]
    while stack:
        oid = stack.pop()
        if oid in seen:
            continue
        entries = tree(root, oid)
        seen[oid] = entries
        write_json(data / "trees" / (oid + ".json"), entries)
        stack.extend(e["sha"] for e in entries if e["type"] == "tree")
    guides(root, data, commits, seen)
    search_index(root, ref, output)
    write_json(data / "commits.json", {"commits": commits, "repository": os.getenv("GITHUB_REPOSITORY")})
    for commit in commits:
        write_json(data / "changes" / (commit["sha"] + ".json"), {"files": changed(root, commit), "partial": False})
    print(f"生成 {len(commits)} 个提交、{len(seen)} 个去重目录树；仅元数据，不复制历史正文。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    build(args.root.resolve(), args.output.resolve(), args.ref)
    if os.getenv("GITHUB_ACTIONS") == "true":
        copy_sponsor(args.output.resolve())


if __name__ == "__main__":
    main()
