# SPDX-License-Identifier: MIT
"""离线回归：python -B 工具/test_校验文章归档.py -v

所有临时模拟库均在 work/20261220-forums/archive-verifier/ 下；
Git 检查用二进制 NUL 协议桩，不运行采集器或对真实 Git 做修改。
"""
import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work" / "20261220-forums" / "archive-verifier"
SPEC = importlib.util.spec_from_file_location("archive_verifier", ROOT / "工具" / "校验文章归档.py")
verifier = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = verifier
SPEC.loader.exec_module(verifier)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        WORK.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="模拟库-", dir=WORK)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.kb = self.root / "知识库"
        self.kb.mkdir()
        self.calls = []

    def git(self, args, **kwargs):
        self.calls.append((args, kwargs))
        self.assertEqual(kwargs["cwd"], self.root)
        self.assertTrue(kwargs["capture_output"])
        if args == ["git", "rev-parse", "--show-toplevel"]:
            return SimpleNamespace(returncode=0, stdout=os.fsencode(str(self.root)) + b"\n", stderr=b"")
        self.assertEqual(args, ["git", "check-ignore", "-z", "--stdin"])
        self.assertIsInstance(kwargs["input"], bytes)
        self.assertTrue(kwargs["input"].endswith(b"\0"))
        self.assertNotIn(b"\r\n", kwargs["input"])
        return SimpleNamespace(returncode=0, stdout=kwargs["input"], stderr=b"")

    def article(self, relative="主题/文章", images=0, missing=0):
        directory = self.kb / relative
        directory.mkdir(parents=True)
        raw, reading = b"<article>offline body</article>", "正文，仅静态验收。\n".encode()
        (directory / "原始响应.html").write_bytes(raw)
        (directory / "正文.md").write_bytes(reading)
        counts = f"正文 img {images + missing} 项，已取得 {images} 项，缺图 {missing} 项"
        metadata = ("# 来源与归档状态\n\n"
                    f"- 原文 SHA-256：`{sha(raw)}`\n"
                    f"- 输入 URL SHA-256：`{'1' * 64}`（目录取前 12 位）。\n"
                    f"- 转换稿 SHA-256：`{sha(reading)}`\n"
                    f"- 图件：{counts}；详见图片来源.md。\n"
                    "- 许可核实前不公开分发；本目录由 .gitignore 忽略。\n")
        (directory / "来源说明.md").write_text(metadata, encoding="utf-8")
        table = ("# 正文图片来源清单\n\n图片模式：离线测试。" + counts.replace("正文 img", "正文明确 img")
                 + "。\n\n| " + " | ".join(verifier.TABLE_HEADER) + " |\n"
                 "| --- | --- | --- | --- | --- | --- | --- |\n")
        for index in range(1, images + missing + 1):
            if index <= images:
                data = b"offline image bytes " + str(index).encode()
                name = f"图{index:03d}-{sha(data)[:12]}.png"
                (directory / name).write_bytes(data)
                table += (f"| {index} | https://example.invalid/{index}.png | https://example.invalid/{index}.png"
                          f" | 2026-12-20T00:00:00+00:00 | {sha(data)} | {len(data)} | 已取得；{name} |\n")
            else:
                table += (f"| {index} | https://example.invalid/{index}.png | 未取得 | 未取得 | 未取得"
                          " | 未取得 | images_disabled：未启用 --images |\n")
        (directory / "图片来源.md").write_text(table, encoding="utf-8")
        return directory

    def run_verify(self, *folders, git=None):
        with patch.object(verifier.subprocess, "run", side_effect=git or self.git):
            return verifier.verify(folders or ["知识库"], root=self.root)

    def categories(self, result):
        return {issue.category for issue in result.issues}

    def replace(self, path, old, new):
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def test_valid_no_images(self):
        self.article()
        result = self.run_verify()
        self.assertTrue(result.ok, result.issues)
        self.assertEqual((result.articles, result.hashes, result.git_checked), (1, 2, 4))

    def test_valid_saved_images(self):
        self.article(images=2)
        result = self.run_verify()
        self.assertTrue(result.ok, result.issues)
        self.assertEqual((result.image_hashes, result.acquired), (2, 2))

    def test_raw_wrong_hash(self):
        directory = self.article()
        (directory / "原始响应.html").write_bytes(b"changed")
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("SHA-256不符", self.categories(result))

    def test_conversion_wrong_hash(self):
        directory = self.article()
        (directory / "正文.md").write_text("changed", encoding="utf-8")
        self.assertIn("SHA-256不符", self.categories(self.run_verify()))

    def test_url_hash_is_not_raw_hash(self):
        directory = self.article()
        path = directory / "来源说明.md"
        self.replace(path, "- 原文 SHA-256", "- 不是原文 SHA-256")
        digest = sha((directory / "原始响应.html").read_bytes())
        self.replace(path, "1" * 64, digest)
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("原文SHA-256标签缺失或重复", self.categories(result))
        self.assertEqual(result.hashes, 1)

    def test_conversion_label_missing(self):
        directory = self.article()
        self.replace(directory / "来源说明.md", "- 转换稿 SHA-256", "- 其他摘要")
        self.assertIn("转换稿SHA-256标签缺失或重复", self.categories(self.run_verify()))

    def test_duplicate_hash_label(self):
        directory = self.article()
        path = directory / "来源说明.md"
        path.write_text(path.read_text(encoding="utf-8") + "- 原文 SHA-256：`" + "f" * 64 + "`\n", encoding="utf-8")
        self.assertIn("原文SHA-256标签缺失或重复", self.categories(self.run_verify()))

    def test_acquired_image_lost(self):
        directory = self.article(images=1)
        next(directory.glob("*.png")).unlink()
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("已取得图片丢失", self.categories(result))

    def test_image_wrong_hash(self):
        directory = self.article(images=1)
        image = next(directory.glob("*.png"))
        data = image.read_bytes()
        image.write_bytes(b"X" + data[1:])
        self.assertIn("图片SHA-256不符", self.categories(self.run_verify()))

    def test_image_hash_missing(self):
        directory = self.article(images=1)
        digest = sha(next(directory.glob("*.png")).read_bytes())
        self.replace(directory / "图片来源.md", digest, "未取得")
        self.assertIn("图片SHA-256缺失或无效", self.categories(self.run_verify()))

    def test_image_size_wrong(self):
        directory = self.article(images=1)
        size = next(directory.glob("*.png")).stat().st_size
        self.replace(directory / "图片来源.md", f" | {size} | 已取得", " | 999 | 已取得")
        self.assertIn("图片字节数不符", self.categories(self.run_verify()))

    def test_malformed_success_state_not_accepted_as_missing(self):
        directory = self.article(missing=1)
        self.replace(directory / "图片来源.md", "images_disabled：未启用 --images", "已取得")
        self.assertIn("图片失败状态不明确", self.categories(self.run_verify()))

    def test_declared_missing_is_visible(self):
        self.article(missing=2)
        result = self.run_verify()
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(result.missing, 2)
        self.assertIn("来源已声明缺图（不表示图文完整）", self.categories(result))
        self.assertIn("缺图 2 项", verifier.render(result))

    def test_image_count_mismatch(self):
        directory = self.article(images=1)
        self.replace(directory / "来源说明.md", "正文 img 1 项", "正文 img 2 项")
        self.assertIn("图数不一致", self.categories(self.run_verify()))

    def test_image_row_missing(self):
        directory = self.article(missing=1)
        path = directory / "图片来源.md"
        path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[:-1]), encoding="utf-8")
        self.assertIn("图数不一致", self.categories(self.run_verify()))

    def test_image_row_duplicate_number(self):
        directory = self.article(missing=2)
        self.replace(directory / "图片来源.md", "| 2 |", "| 1 |")
        self.assertIn("图片序号不连续或重复", self.categories(self.run_verify()))

    def test_malformed_large_count_reported_without_exception(self):
        directory = self.article()
        self.replace(directory / "来源说明.md", "正文 img 0 项", "正文 img " + "9" * 5000 + " 项")
        self.assertIn("图件统计数值无效", self.categories(self.run_verify()))

    def test_unlisted_actual_image(self):
        directory = self.article()
        (directory / "额外.png").write_bytes(b"unlisted")
        self.assertIn("实际图片未列入成功表项", self.categories(self.run_verify()))

    def test_utf8_metadata_and_body_and_table(self):
        for name in ("来源说明.md", "正文.md", "图片来源.md"):
            with self.subTest(name=name):
                directory = self.article(relative="主题/编码-" + name)
                (directory / name).write_bytes(b"\xff")
                result = self.run_verify(directory)
                self.assertFalse(result.ok)
                self.assertIn("Markdown不是有效UTF-8", self.categories(result))

    def test_raw_response_can_be_non_utf8(self):
        directory = self.article()
        data = b"<html>\xff legacy encoding</html>"
        old = sha((directory / "原始响应.html").read_bytes())
        (directory / "原始响应.html").write_bytes(data)
        self.replace(directory / "来源说明.md", old, sha(data))
        self.assertTrue(self.run_verify().ok)

    def test_partial_article_each_single_marker(self):
        for name in sorted(verifier.MARKERS):
            with self.subTest(name=name):
                directory = self.article(relative="主题/残缺-" + name)
                for item in directory.iterdir():
                    if item.name != name:
                        item.unlink()
                result = self.run_verify(directory)
                self.assertFalse(result.ok)
                self.assertEqual(result.articles, 1)
                self.assertIn("文章必需文件缺失", self.categories(result))

    def test_empty_scope_and_empty_descendant(self):
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("空目录", self.categories(result))
        self.article()
        (self.kb / "主题/中断残留").mkdir()
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("空目录", self.categories(result))

    def test_directory_named_like_required_file_is_not_file(self):
        directory = self.article()
        (directory / "原始响应.html").unlink()
        (directory / "原始响应.html").mkdir()
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("文章必需文件缺失", self.categories(result))

    def test_only_unknown_file_not_success(self):
        (self.kb / "未知.txt").write_text("anything", encoding="utf-8")
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("未发现文章归档", self.categories(result))

    def test_image_only_partial_article_among_valid_articles(self):
        self.article()
        directory = self.kb / "主题/本地阅读/站点文章/残缺文章"
        directory.mkdir(parents=True)
        (directory / "图001.png").write_bytes(b"orphan")
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.articles, 2)
        self.assertIn("文章必需文件缺失", self.categories(result))

    def test_size_limit_all_scanned_files(self):
        self.article()
        big = self.kb / "大文件.bin"
        with big.open("wb") as stream:
            stream.truncate(verifier.FILE_LIMIT + 1)
        self.assertIn("单文件超过5MB", self.categories(self.run_verify()))

    def test_path_escape(self):
        outside = self.root / "其他"
        outside.mkdir()
        (outside / "secret").write_text("SECRET_NEVER_IN_REPORT", encoding="utf-8")
        result = self.run_verify("知识库/../其他")
        self.assertFalse(result.ok)
        self.assertEqual(result.files, 0)
        self.assertIn("范围越界", self.categories(result))
        self.assertNotIn("SECRET_NEVER_IN_REPORT", verifier.render(result))

    def test_file_argument_rejected(self):
        directory = self.article()
        self.assertIn("参数不是目录", self.categories(self.run_verify(directory / "正文.md")))

    def test_symlink_not_followed(self):
        outside = self.root / "其他"
        outside.mkdir()
        (outside / "来源说明.md").write_text("DO_NOT_READ", encoding="utf-8")
        link = self.kb / "链接"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest("系统不允许创建符号链接：" + type(error).__name__)
        self.addCleanup(link.unlink)
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertEqual(result.files, 0)
        self.assertIn("链接或重解析点", self.categories(result))
        self.assertNotIn("DO_NOT_READ", verifier.render(result))

    @unittest.skipUnless(os.name == "nt", "Windows junction 测试")
    def test_junction_not_followed(self):
        outside, link = self.root / "其他", self.kb / "junction"
        outside.mkdir()
        creation = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True)
        if creation.returncode:
            self.skipTest("系统不允许创建 junction")
        self.addCleanup(os.rmdir, link)
        result = self.run_verify()
        self.assertFalse(result.ok)
        self.assertIn("链接或重解析点", self.categories(result))

    def test_image_path_escape_no_content_read(self):
        directory = self.article(images=1)
        image = next(directory.glob("*.png"))
        self.replace(directory / "图片来源.md", "已取得；" + image.name, "已取得；../../其他/secret.png")
        self.assertIn("图片路径越界或格式无效", self.categories(self.run_verify()))

    def test_image_table_missing(self):
        directory = self.article()
        (directory / "图片来源.md").unlink()
        self.assertIn("图片来源表缺失", self.categories(self.run_verify()))

    def test_image_table_header_missing(self):
        directory = self.article()
        self.replace(directory / "图片来源.md", "| 正文次序 |", "| 未知列 |")
        self.assertIn("图片表头缺失", self.categories(self.run_verify()))

    def test_image_summary_missing(self):
        directory = self.article()
        self.replace(directory / "来源说明.md", "- 图件：", "- 其他：")
        self.assertIn("图件统计缺失或重复", self.categories(self.run_verify()))

    def test_git_unignored_payload(self):
        self.article()

        def git(args, **kwargs):
            result = self.git(args, **kwargs)
            if args[1] == "check-ignore":
                result.returncode, result.stdout = 1, b""
            return result

        result = self.run_verify(git=git)
        self.assertFalse(result.ok)
        self.assertEqual(sum(i.category == "全文载荷未被Git忽略" for i in result.issues), 4)

    def test_not_git_repo_report_unverified(self):
        self.article()
        result = self.run_verify(git=lambda *a, **k: SimpleNamespace(returncode=128, stdout=b"", stderr=b"SECRET"))
        self.assertFalse(result.ok)
        self.assertEqual(result.git_checked, 0)
        self.assertIn("Git忽略未核：不是仓库或Git不可用", self.categories(result))
        self.assertNotIn("SECRET", verifier.render(result))

    def test_git_executable_missing(self):
        self.article()
        result = self.run_verify(git=lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("SECRET")))
        self.assertFalse(result.ok)
        self.assertIn("Git忽略未核：Git不可用或执行失败", self.categories(result))
        self.assertNotIn("SECRET", verifier.render(result))

    def test_git_protocol_failure(self):
        self.article()

        def git(args, **kwargs):
            result = self.git(args, **kwargs)
            if args[1] == "check-ignore":
                result.returncode, result.stderr = 128, b"SECRET"
            return result

        result = self.run_verify(git=git)
        self.assertFalse(result.ok)
        self.assertEqual(result.git_checked, 0)
        self.assertNotIn("SECRET", verifier.render(result))

    def test_git_response_without_nul_rejected(self):
        self.article()

        def git(args, **kwargs):
            result = self.git(args, **kwargs)
            if args[1] == "check-ignore":
                result.stdout = result.stdout[:-1]
            return result

        result = self.run_verify(git=git)
        self.assertFalse(result.ok)
        self.assertIn("Git忽略未核：检查失败", self.categories(result))

    def test_git_null_unicode_path_protocol(self):
        self.article(relative="主题/中文 空格文章")
        result = self.run_verify()
        self.assertTrue(result.ok)
        args, kwargs = self.calls[-1]
        self.assertEqual(args, ["git", "check-ignore", "-z", "--stdin"])
        self.assertIn("中文 空格文章".encode(), kwargs["input"])
        self.assertEqual(len(kwargs["input"].split(b"\0")) - 1, 4)

    def test_old_layout_without_fixed_parent_name(self):
        directory = self.article(relative="Web安全/旧专题/本地阅读/站点文章/旧文章-abcdef012345")
        result = self.run_verify("知识库/Web安全")
        self.assertTrue(result.ok, result.issues)
        self.assertTrue(directory.is_dir())

    def test_multiple_topics_overlap_deduplicated(self):
        self.article(relative="检测响应/第一篇")
        self.article(relative="Web安全/第二篇")
        result = self.run_verify("知识库/检测响应", "知识库/Web安全", "知识库")
        self.assertTrue(result.ok, result.issues)
        self.assertEqual((result.articles, result.hashes), (2, 4))

    def test_no_persistence_and_previous_results_untouched(self):
        self.article()
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        first = self.run_verify()
        second = self.run_verify()
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertEqual(first, second)
        self.assertIsNot(first, second)

    def test_regular_source_notes_not_articles(self):
        self.article()
        other = self.kb / "参考资料/说明"
        other.mkdir(parents=True)
        (other / "来源说明.md").write_text("# 普通来源说明\n原许可，非文章。", encoding="utf-8")
        result = self.run_verify()
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(result.articles, 1)

    def test_report_has_no_document_or_url_content(self):
        directory = self.article()
        path = directory / "来源说明.md"
        path.write_text(path.read_text(encoding="utf-8") + "SECRET_DO_NOT_PRINT\nhttps://private.invalid/token\n", encoding="utf-8")
        result = self.run_verify()
        output = verifier.render(result)
        self.assertNotIn("SECRET_DO_NOT_PRINT", output)
        self.assertNotIn("private.invalid", output)

    def test_cli_exit_status_stdout_only(self):
        good = verifier.Report(articles=1)
        bad = verifier.Report()
        with patch.object(verifier, "verify", return_value=good), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(verifier.main(["知识库/主题"]), 0)
        self.assertIn("静态一致性通过", output.getvalue())
        with patch.object(verifier, "verify", return_value=bad), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verifier.main(["知识库/主题"]), 1)


if __name__ == "__main__":
    unittest.main()
