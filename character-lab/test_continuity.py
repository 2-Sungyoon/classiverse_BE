"""Regression tests for the reader. Each test uses an empty in-memory book."""
import sqlite3
import unittest
from unittest.mock import patch

from book import BEATS, WHY, CHANCE
from branches import OPENING, options
from dialogue import OFF
import server


class ReaderCase(unittest.TestCase):
    def setUp(self):
        with patch("server.sqlite3.connect", return_value=sqlite3.connect(":memory:")):
            self.db = server.connect()
        self.addCleanup(self.db.close)

    def call(self, op, **data):
        return server.process(self.db, dict(op=op, **data))

    def ask(self, q, **data):
        path = self.call("state", alt=data.get("alt", False))["path"]
        return self.call("chat", path=path, q=q, **data)


class ContinuityTests(ReaderCase):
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
