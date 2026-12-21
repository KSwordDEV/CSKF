"""版本元数据构建回归；独立临时仓库，不读取或执行知识库材料。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_pages import SPONSOR_LIMIT, SPONSOR_URL, build, changed, copy_sponsor, git, history, tree


class SponsorTest(unittest.TestCase):
    @patch("build_pages.urlopen")
    def test_download_and_fallback(self, urlopen):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            index = output / "index.html"
            original = '<a href="https://github.com/KSwordDEV/KSword#-sponsor" data-sponsor="">捐助</a>'
            index.write_text(original, encoding="utf-8")
            response = urlopen.return_value.__enter__.return_value
            for invalid in (b"<html>not found", b"\xff\xd8\xff" + bytes(SPONSOR_LIMIT)):
                response.read.return_value = invalid
                copy_sponsor(output)
                self.assertEqual(index.read_text(encoding="utf-8"), original)
            urlopen.side_effect = TimeoutError()
            copy_sponsor(output)
            self.assertEqual(index.read_text(encoding="utf-8"), original)
            self.assertEqual(list(output.iterdir()), [index])
            urlopen.side_effect = None
            image = b"\x89PNG\r\n\x1a\n" + bytes(80)
            response.read.return_value = image
            copy_sponsor(output)
            response.read.assert_called_with(SPONSOR_LIMIT + 1)
            self.assertEqual(urlopen.call_args.args[0].full_url, SPONSOR_URL)
            saved, = output.glob("ksword-sponsor-*.png")
            self.assertEqual(saved.read_bytes(), image)
            self.assertIn(f'data-sponsor="./{saved.name}"', index.read_text(encoding="utf-8"))


class PagesHistoryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.run_git("init", "-b", "main")
        self.run_git("config", "user.name", "Test")
        self.run_git("config", "user.email", "test@example.invalid")

    def tearDown(self):
        self.temp.cleanup()

    def run_git(self, *args):
        return git(*args, root=self.root)

    def commit(self, message):
        self.run_git("add", "-A")
        self.run_git("commit", "-m", message)

    def test_changes(self):
        (self.root / "中文.md").write_text("# 第一版\n", encoding="utf-8")
        (self.root / "move.md").write_text("unchanged\n")
        (self.root / "delete.md").write_text("deleted\n")
        (self.root / "image.bin").write_bytes(b"\x00\x01")
        self.commit("initial")
        (self.root / "中文.md").write_text("# 第二版\n", encoding="utf-8")
        (self.root / "move.md").rename(self.root / "renamed.md")
        (self.root / "delete.md").unlink()
        (self.root / "新增.md").write_text("new\n")
        (self.root / "image.bin").write_bytes(b"\x00\x02")
        self.commit("update")
        commits = history(self.root, "HEAD")
        self.assertEqual(len(commits), 2)
        self.assertEqual(commits[0]["parents"], [commits[1]["sha"]])
        self.assertEqual(commits[1]["parents"], [])
        entries = {f["path"]: f for f in changed(self.root, commits[0])}
        self.assertEqual(entries["中文.md"]["status"], "M")
        self.assertEqual(entries["中文.md"]["add"], 1)
        self.assertEqual(entries["中文.md"]["del"], 1)
        self.assertEqual(entries["renamed.md"]["old"], "move.md")
        self.assertEqual(entries["renamed.md"]["status"], "R")
        self.assertEqual(entries["delete.md"]["status"], "D")
        self.assertEqual(entries["新增.md"]["status"], "A")
        self.assertIsNone(entries["image.bin"]["add"])
        self.assertTrue(all(f["status"] == "A" for f in changed(self.root, commits[1])))
        self.assertIn("中文.md", [e["name"] for e in tree(self.root, commits[0]["tree"])])

    def test_public_navigation(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "index.html").write_text("<title>Navigation</title>")
        topic = self.root / "知识库" / "网络流量" / "HTTP"
        topic.mkdir(parents=True)
        (topic / "README.md").write_text("# HTTP\n\n<!-- kb-navigation:start -->\n- [A](A.md)\n<!-- kb-navigation:end -->")
        (topic / "placeholder.md").write_text("# Empty\n")
        (topic / "A.md").write_text("# 请求头\n\n正文标记")
        (topic / "B.md").write_text("无标题的文章")
        (topic / "C.md").symlink_to("A.md")
        (topic / "本地阅读").mkdir()
        (topic / "本地阅读" / "hidden.md").write_text("# 不公开\n\n正文")
        self.commit("original")
        (topic / "A.md").write_text("# 响应头\n\n修改文章")
        (self.root / "学习任务").mkdir()
        (self.root / "学习任务" / "任务.md").write_text("# 练习\n\n示例")
        self.commit("update")
        (self.root / "docs" / "index.html").write_text("<title>Updated</title>")
        self.commit("UI only")
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "out"
            build(self.root, out, "HEAD")
            data = out / "data"
            commits = json.loads((data / "commits.json").read_text())["commits"]
            keys = [c["guide"] for c in commits]
            self.assertEqual(keys[0], keys[1])
            self.assertNotEqual(keys[0], keys[2])
            guides = [(data / "guides" / (k + ".json")).read_text() for k in keys]
            current, _, original = map(json.loads, guides)
            self.assertEqual(current["知识库/网络流量/HTTP"], [["A.md", "响应头"], ["B.md", ""]])
            self.assertEqual(original["知识库/网络流量/HTTP"][0], ["A.md", "请求头"])
            self.assertIn("学习任务", current)
            self.assertNotIn("学习任务", original)
            self.assertNotIn("正文标记", "".join(guides))
            self.assertNotIn("本地阅读", "".join(guides))

    def test_merge_relative_to_first_parent(self):
        (self.root / "base.md").write_text("base")
        self.commit("base")
        self.run_git("checkout", "-b", "side")
        (self.root / "side.md").write_text("side")
        self.commit("side")
        self.run_git("checkout", "main")
        (self.root / "main.md").write_text("main")
        self.commit("main")
        self.run_git("merge", "--no-ff", "side", "-m", "merge")
        commits = history(self.root, "HEAD")
        self.assertEqual(len(commits), 4)
        self.assertEqual(len(commits[0]["parents"]), 2)
        self.assertEqual([f["path"] for f in changed(self.root, commits[0])], ["side.md"])


if __name__ == "__main__":
    unittest.main()
