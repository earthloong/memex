import sqlite3
import tempfile
import unittest
from pathlib import Path

from memex import db, install, store


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / ".memex"

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_and_record(self):
        store.ensure_skeleton(self.root)
        dest = store.record(self.root, type="decision", title="使用 uv 管理 Python",
                            content="为了隔离系统 Python 3.8", tags=["python", "tooling"])
        self.assertTrue(dest.exists())
        idx = (self.root / "_index.md").read_text(encoding="utf-8")
        self.assertIn("使用 uv 管理 Python", idx)
        with self.assertRaises(FileExistsError):
            store.record(self.root, type="decision", title="使用 uv 管理 Python", content="重复")

    def test_update_overwrites(self):
        store.record(self.root, type="task", title="进行中", content="v1", status="todo")
        store.record(self.root, type="task", title="进行中", content="v2", status="done", update=True)
        t = store.find_by_title(self.root, "进行中", "task")
        self.assertEqual(t[1].get("status"), "done")
        self.assertIn("v2", t[2])
        self.assertEqual(len(store.list_entries(self.root)), 1)

    def test_update_preserves_old_fields(self):
        store.record(self.root, type="note", title="计数", content="v1", anchor="func_x")
        store.touch(self.root, "计数")
        store.record(self.root, type="note", title="计数", content="v2", update=True)
        f, m, b = store.find_by_title(self.root, "计数")
        self.assertEqual(int(m.get("access_count")), 1)
        self.assertEqual(m.get("code_anchor"), "func_x")
        self.assertIn("v2", b)

    def test_search_and_supersede(self):
        store.record(self.root, type="decision", title="旧方案", content="旧的实现方式")
        store.record(self.root, type="decision", title="新方案", content="新的实现方式",
                     supersedes="旧方案")
        old = store.find_by_title(self.root, "旧方案")
        self.assertEqual(old[1].get("status"), "superseded")
        res = store.search(self.root, ["新的"])
        self.assertEqual(res[0][1].get("title"), "新方案")

    def test_sensitive_detection(self):
        self.assertTrue(store.detect_sensitive("password=secret123"))
        self.assertTrue(store.detect_sensitive("api_key=abc"))

    def test_archive(self):
        store.record(self.root, type="note", title="临时", content="x", status="obsolete")
        self.assertEqual(store.archive(self.root), 1)

    def test_task_default_status(self):
        store.record(self.root, type="task", title="待办", content="做某事")
        t = store.find_by_title(self.root, "待办", "task")
        self.assertEqual(t[1].get("status"), "todo")

    def test_anchor(self):
        store.record(self.root, type="incident", title="崩溃", content="x",
                     anchor="find_active_graphical_user")
        f, meta, body = store.find_by_title(self.root, "崩溃")
        self.assertEqual(meta.get("code_anchor"), "find_active_graphical_user")

    def test_decay_score_and_touch(self):
        from datetime import date
        self.assertEqual(store.decay_score({"status": "obsolete"}, date.today()), 100.0)
        self.assertEqual(store.decay_score({"status": "superseded"}, date.today()), 90.0)
        meta = {"type": "note", "date": "2020-01-01", "status": "active", "access_count": 0}
        s = store.decay_score(meta, date.today(), older_than_days=30)
        self.assertTrue(s > 0)
        meta2 = {"type": "note", "date": "2020-01-01", "status": "active", "access_count": 10}
        self.assertTrue(store.decay_score(meta2, date.today(), older_than_days=30) < s)
        store.record(self.root, type="note", title="访问测试", content="x")
        self.assertTrue(store.touch(self.root, "访问测试"))
        f, m, b = store.find_by_title(self.root, "访问测试")
        self.assertEqual(int(m.get("access_count")), 1)

    def test_prune(self):
        store.record(self.root, type="note", title="临时", content="x", status="obsolete")
        cands, moved = store.prune(self.root)
        self.assertEqual(len(cands), 1)
        self.assertEqual(moved, 0)  # 未 apply
        _, moved2 = store.prune(self.root, apply=True)
        self.assertEqual(moved2, 1)

    def test_consolidate(self):
        d = self.root / "notes"
        d.mkdir(parents=True, exist_ok=True)
        (d / "a.md").write_text("---\ntype: note\ntitle: 去重 测试\n---\n", encoding="utf-8")
        (d / "b.md").write_text("---\ntype: note\ntitle: 去重测试\n---\n", encoding="utf-8")
        dups = store.consolidate(self.root)
        self.assertEqual(len(dups), 1)


class TestDb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / ".memex"

    def tearDown(self):
        self.tmp.cleanup()

    def test_fts_migration_rebuilds_old_tokenizer(self):
        conn = db._connect(self.root)
        db.init_db(conn)
        # 模拟旧版 unicode61 表
        conn.execute("DROP TABLE entries_fts")
        conn.execute("CREATE VIRTUAL TABLE entries_fts USING fts5(title, summary, content, path UNINDEXED)")
        conn.commit()
        rebuilt = db._ensure_fts(conn)
        self.assertTrue(rebuilt)
        row = conn.execute("SELECT sql FROM sqlite_master WHERE name='entries_fts'").fetchone()
        self.assertIn("trigram", row["sql"])
        conn.close()

    def test_sync_detects_meta_change(self):
        store.record(self.root, type="decision", title="旧", content="x")
        db.sync(self.root)
        store.record(self.root, type="decision", title="新", content="y", supersedes="旧")
        db.sync(self.root)
        conn = db._connect(self.root)
        row = conn.execute("SELECT status FROM entries WHERE title='旧'").fetchone()
        conn.close()
        self.assertEqual(row["status"], "superseded")


class TestInstall(unittest.TestCase):
    def test_rule_merge_and_already(self):
        proj = Path(tempfile.mkdtemp())
        (proj / "AGENTS.md").write_text("# 已有规则\n", encoding="utf-8")
        dst, state = install._install_rule("trae-cn", proj)
        self.assertEqual(state, "merged")
        self.assertIn("Memex 记忆工作流", (proj / "AGENTS.md").read_text(encoding="utf-8"))
        dst2, state2 = install._install_rule("trae-cn", proj)
        self.assertEqual(state2, "already")


if __name__ == "__main__":
    unittest.main()
