"""Run with: python -m unittest discover -s tests"""
import copy
import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import app as backend


class ChatLanguageTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(backend.app, base_url="http://localhost", client=("127.0.0.1", 50000))
        self.requests = []

        class Coach:
            def stream_chat(_, messages, handlers, deep=False):
                self.requests.append(copy.deepcopy(messages))
                yield "delta", "Gợi ý đội hình"
                yield "done", "Gợi ý đội hình"

        self.mock_llm = patch.object(backend, "llm", return_value=Coach())
        self.mock_llm.start()
        self.addCleanup(self.mock_llm.stop)
        self.persist = patch.object(backend, "PERSIST_SESSIONS", False)
        self.persist.start()
        self.addCleanup(self.persist.stop)
        self.addCleanup(backend.SESSIONS.clear)

    def chat(self, **payload):
        response = self.client.post("/api/chat", json=payload)
        self.assertEqual(response.status_code, 200)
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]

    def test_vietnamese_reaches_coach_and_streams_response(self):
        events = self.chat(language="vi", action="recommend")
        prompt = self.requests[-1][0]["content"]
        self.assertIn("Response language: Vietnamese (Tiếng Việt)", prompt)
        self.assertIn("names exactly as supplied", prompt)
        self.assertIn("Keep the JSON protocol keys unchanged", prompt)
        self.assertIn(backend.BOARD_PROTOCOL, prompt)
        self.assertEqual(events[1], {"type": "delta", "text": "Gợi ý đội hình"})
        self.assertEqual(events[-1]["type"], "done")

    def test_existing_session_changes_language_without_losing_history(self):
        events = self.chat(language="zh", message="First question")
        sid = events[0]["session_id"]
        for language, name in [("vi", "Vietnamese"), ("en", "English"), ("zh", "Simplified Chinese")]:
            self.chat(session_id=sid, language=language, message="Follow-up")
            messages = self.requests[-1]
            self.assertIn(f"Response language: {name}", messages[0]["content"])
            self.assertEqual(sum(m["role"] == "system" for m in messages), 1)
            self.assertEqual(messages[1]["content"], "First question")

    def test_api_clients_without_language_keep_chinese_default(self):
        self.chat(message="Advice")
        self.assertIn("Response language: Simplified Chinese", self.requests[-1][0]["content"])

    def test_unsupported_language_is_rejected_before_calling_coach(self):
        response = self.client.post("/api/chat", json={"language": "fr", "message": "Advice"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

    def test_canonical_game_names_and_board_protocol_stay_intact(self):
        name = backend.KN.champions[0]["name"]
        self.chat(language="vi", state={"bench": [{"unit": name, "star": 1, "items": []}]})
        self.assertIn(name, self.requests[-1][-1]["content"])

    def test_frontend_includes_versioned_language_script(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('/static/i18n.js?v=', response.text)
        self.assertIn('<option value="vi">Tiếng Việt</option>', response.text)


if __name__ == "__main__":
    unittest.main()
