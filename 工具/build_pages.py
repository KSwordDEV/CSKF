#!/usr/bin/env python3
"""生成 GitHub Pages 版本元数据；不复制正文、附件或历史工作树。"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


def build(root: Path, output: Path, ref: str) -> None:
    if output == root or output in root.parents:
        raise ValueError("输出目录不能覆盖仓库")
    if output.exists():
        raise ValueError("输出目录必须不存在，以免覆盖现有文件")
    shutil.copytree(root / "docs", output, ignore=shutil.ignore_patterns("data", "__pycache__"))
    (output / ".nojekyll").touch()
    commits = history(root, ref)
    data = output / "data"
    write_json(data / "commits.json", {"commits": commits})
    seen = set()
    stack = [commit["tree"] for commit in commits]
    while stack:
        oid = stack.pop()
        if oid in seen:
            continue
        seen.add(oid)
        entries = tree(root, oid)
        write_json(data / "trees" / (oid + ".json"), entries)
        stack.extend(e["sha"] for e in entries if e["type"] == "tree")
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


if __name__ == "__main__":
    main()
