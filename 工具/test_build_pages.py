"""版本元数据构建回归；独立临时仓库，不读取或执行知识库材料。"""
import tempfile
import unittest
from pathlib import Path

from build_pages import changed, git, history, tree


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
