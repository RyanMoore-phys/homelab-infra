from pathlib import Path
import stat
import tempfile
import unittest

from homelab_ai import Agent


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.agent = Agent(None, "test", str(self.root), "off", False, False, "test")
        self.addCleanup(self.agent.ws.close)
        self.agent.note = lambda message: None

    def call(self, tool, **args):
        return self.agent.run_tool(tool, args)

    def test_regular_file_workflow(self):
        previews = []

        def approve(_tool, _summary, detail):
            previews.append(detail)
            return True, ""

        self.agent.approve = approve
        path = self.root / "notes" / "report.txt"
        self.assertEqual(self.call("write_file", path=str(path), content="draft\n"), "notes/report.txt written")
        path.chmod(0o640)
        self.assertEqual(self.call("edit_file", path=str(path), old_text="draft", new_text="final"),
                         "notes/report.txt written")
        self.assertIn("-draft\n+final\n", previews[-1])
        self.assertEqual(path.read_text(), "final\n")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
        self.assertIn("final", self.call("read_file", path="notes/report.txt"))
        self.assertIn("notes/report.txt:1: final", self.call("search", pattern="final"))
        self.assertEqual(self.call("list_files", path="notes"), "notes/report.txt")

    def test_protected_files_require_approval_and_cannot_be_changed(self):
        path = self.root / ".env"
        path.write_text("example value\n")
        self.assertIn("not at the keyboard", self.call("read_file", path=".env"))
        self.assertNotIn("example value", self.call("search", pattern="example value"))
        self.assertTrue(self.call("write_file", path=".env", content="").startswith("refused:"))
        self.assertTrue(self.call("edit_file", path=".env", old_text="example", new_text="other").startswith("refused:"))
        self.agent.approve = lambda *_: (True, "")
        self.assertIn("example value", self.call("read_file", path=".env"))

    def test_symlinks_are_refused_at_each_path_component(self):
        folder = self.root / "notes"
        folder.mkdir()
        (folder / "report.txt").write_text("draft\n")
        (self.root / "file-link").symlink_to("notes/report.txt")
        (self.root / "dir-link").symlink_to("notes", target_is_directory=True)
        self.agent.approve = lambda *_: self.fail("symlinks must be refused before approval")
        for path in ("file-link", "dir-link/report.txt"):
            with self.subTest(path=path):
                self.assertTrue(self.call("read_file", path=path).startswith("refused:"))
                self.assertTrue(self.call("write_file", path=path, content="other").startswith("refused:"))
                self.assertTrue(self.call("search", path=path, pattern="draft").startswith("refused:"))
        self.assertEqual(self.call("list_files"), "notes/report.txt")
        self.assertEqual((folder / "report.txt").read_text(), "draft\n")

    def test_edit_refuses_a_stale_preview(self):
        path = self.root / "report.txt"
        path.write_text("draft\n")

        def approve(*_):
            path.write_text("updated while reviewing\n")
            return True, ""

        self.agent.approve = approve
        self.assertIn("changed; ask again", self.call("edit_file", path=path.name, old_text="draft", new_text="final"))
        self.assertEqual(path.read_text(), "updated while reviewing\n")

    def test_write_refuses_a_replaced_parent(self):
        folder = self.root / "notes"
        folder.mkdir()
        (folder / "report.txt").write_text("original\n")

        def approve(*_):
            folder.rename(self.root / "saved")
            folder.mkdir()
            (folder / "report.txt").write_text("replacement\n")
            return True, ""

        self.agent.approve = approve
        self.assertIn("changed; ask again", self.call("write_file", path="notes/report.txt", content="new"))
        self.assertEqual((folder / "report.txt").read_text(), "replacement\n")
        self.assertEqual((self.root / "saved" / "report.txt").read_text(), "original\n")

    def test_create_refuses_a_name_claimed_during_approval(self):
        path = self.root / "report.txt"

        def approve(*_):
            path.write_text("created while reviewing\n")
            return True, ""

        self.agent.approve = approve
        self.assertIn("changed; ask again", self.call("write_file", path=path.name, content="new"))
        self.assertEqual(path.read_text(), "created while reviewing\n")

    def test_approval_declined_leaves_missing_parents_absent(self):
        self.assertIn("not at the keyboard", self.call("write_file", path="notes/report.txt", content="draft"))
        self.assertFalse((self.root / "notes").exists())


if __name__ == "__main__":
    unittest.main()
