"""Regression tests for the reader. Each case owns a new SQLite journal."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from book import BEATS, WHY, CHANCE
from branches import options
from dialogue import OFF
import server


class ReaderCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "reader.sqlite"
        self.addCleanup(server.repo.READY.discard, path)
        self.db = server.repo.connect(path)
        self.addCleanup(self.db.close)
        # Only explicit per-test stubs may produce dialogue.
        for target in ("agent.generate", "server.generate"):
            stub = patch(target, side_effect=AssertionError("unexpected generation"))
            stub.start()
            self.addCleanup(stub.stop)

    def call(self, op, *, db=None, **data):
        """Mirror the /lab client while preserving explicitly stale inputs."""
        db = self.db if db is None else db
        if op in ("pick", "chat", "reset", "edit"):
            data.setdefault("requestId", uuid4().hex)
        if op in ("pick", "chat", "reset"):
            scope = {key: data[key] for key in ("reader", "alt", "c") if key in data}
            state = server.process(db, dict(op="state", **scope))
            data.setdefault("version", state["version"])
            if op != "reset":
                data.setdefault("i", state["episode"])
                data.setdefault("path", state["path"])
        if op in ("studio", "preview", "edit"):
            data.setdefault("i", 0)
        if op in ("preview", "edit"):
            position = {key: data[key] for key in ("i", "c", "k") if key in data}
            studio = server.process(db, dict(op="studio", **position))
            data.setdefault("baseRev", studio["baseRev"])
            data.setdefault("pack", studio["pack"])
        if op == "edit":
            if "previewId" not in data:
                preview = server.process(db, dict(op="preview", **data))
                data["previewId"] = preview["previewId"]
            data.setdefault("confirmed", True)
        return server.process(db, dict(op=op, **data))

    def ask(self, q, **data):
        return self.call("chat", q=q, **data)


class ContinuityTests(ReaderCase):
    def test_repeated_pick_returns_receipt_without_replaying_the_scene(self):
        state = self.call("state")
        request = dict(op="pick", requestId=uuid4().hex, i=state["episode"],
                       version=state["version"], path=state["path"], k=0)
        first = server.process(self.db, request)
        self.assertEqual(server.process(self.db, request), first)
        with self.assertRaises(server.repo.Conflict):
            server.process(self.db, dict(request, k=1))
        with self.assertRaises(server.repo.Conflict):
            server.process(self.db, dict(request, requestId=uuid4().hex))
        current = self.call("state")
        self.assertEqual(current["path"], [[1, 0]])
        self.assertEqual(current["version"], state["version"] + 1)

    def test_reader_and_open_scene_are_isolated_from_later_edits(self):
        self.call("state", reader="first", c=2)
        revised = "네, 두 번째 곡이 더 좋았어요."
        self.call("edit", c=2, i=0, k=0, status="승인", note="여운", body=revised)
        old = self.call("pick", reader="first", c=2, k=0)["last"]
        new = self.call("pick", reader="second", c=2, k=0)["last"]
        self.assertEqual(old["reply"], options(0, 2)[0].reply)
        self.assertEqual(old["rev"], 0)
        self.assertEqual(new["reply"], revised)
        self.assertGreater(new["rev"], old["rev"])
        self.assertFalse(self.call("state")["path"])

    def test_why_with_time_adverb(self):
        self.ask(CHANCE)
        self.assertIn("춤을 거절", self.ask("아까 왜 그렇게 말했어?")["text"])

    def test_recall_does_not_quote_itself(self):
        self.ask(WHY)
        first = self.ask("방금 한 말 기억해?")["text"]
        self.assertEqual(self.ask("방금 한 말 기억해?")["text"], first)

    def test_reader_and_speaker_are_distinct(self):
        self.ask(WHY)
        self.assertIn(WHY, self.ask("내가 뭐라고 했지?")["text"])
        self.assertIn("품평", self.ask("네가 뭐라고 했지?")["text"])

    def test_selection_after_conversation(self):
        self.ask(CHANCE)
        self.call("pick", path=[], k=0)
        self.assertIn("품평", self.ask("아까 한 말 기억해?")["text"])
        self.assertIn(WHY, self.ask("내가 뭐라고 했지?")["text"])
        self.assertNotIn("품평", self.ask("아까 한 말 기억해?", c=2)["text"])
        self.assertNotIn("품평", self.ask("아까 한 말 기억해?", alt=True)["text"])

    def test_revisions_are_not_retroactive(self):
        original = self.call("pick", c=2, path=[], k=0)["last"]["reply"]
        revised = "네, 두 번째 곡이 더 좋았어요."
        self.call("edit", c=2, i=0, k=0, status="승인", note="여운", body=revised)
        self.assertEqual(self.call("state", c=2)["last"]["reply"], original)
        self.assertIn(original, self.ask("전에 네가 한 말 기억해?", c=2)["text"])
        self.call("reset")
        self.assertEqual(self.call("pick", c=2, path=[], k=0)["last"]["reply"], revised)

    def test_misdirected_apology(self):
        for q in ["우연히 친구에게 들었어", "오늘 먹은 사과 맛있었어?", "음악이 들리니?"]:
            with self.subTest(q=q):
                self.assertEqual(self.ask(q)["text"], OFF[1])

    def test_a_future_proposal_is_not_a_current_fact(self):
        self.assertNotIn("품평", self.ask("청혼을 왜 거절했어?")["text"])
        self.assertNotIn("품평", self.ask("나중에 왜 저렇게 말했어?")["text"])

    def test_different_reactions_per_mode(self):
        for i in range(5):
            for c in range(4):
                self.assertFalse({x.reply for x in options(i,c)} &
                                 {x.reply for x in options(i,c,True)})
        s = self.call("state", alt=True)
        self.assertNotEqual(s["seen"], BEATS[0].seen[1])
        self.assertNotEqual(self.ask("그다음엔?", alt=True)["text"], s["line"])

    def test_exact_choice_as_chat_does_not_advance(self):
        for c in range(4):
            for edge in options(0,c):
                self.assertEqual(self.ask(edge.question, c=c)["text"], edge.reply)
        self.assertEqual(self.call("state")["path"], [])

    def test_invalid_second_page_from_alternate_mode(self):
        with self.assertRaises(ValueError):
            self.call("pick", path=[], k=3, alt=True)
        self.assertFalse(self.call("state", alt=True)["path"])
