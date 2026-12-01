import json
import os
import queue
import time
import unittest
from collections import deque
from contextlib import contextmanager
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend import app as backend
from backend import codex_client as codex
from backend.llm import make_client


def notification(method, **params):
    return {"method": method, "params": params}


def finished(status="completed", **extra):
    return notification("turn/completed", turn={"status": status, **extra})


class FakeConnection:
    def __init__(self, events, account="chatgpt"):
        self.pending = deque(events)
        self.account = account
        self.requests = []
        self.sent = []
        self.closed = False

    def request(self, method, params):
        self.requests.append((method, params))
        if method == "account/read":
            return {"account": {"type": self.account}}
        if method == "thread/start":
            return {"thread": {"id": "coach-thread"}}
        if method == "config/read":
            return {"config": {"mcp_servers": {"external.with.dot": {"enabled": True}}}}
        if method == "mcpServerStatus/list":
            return {"data": [{"name": "external.with.dot", "runtimeStatus": "disabled"}]}
        return {}

    def send(self, message):
        self.sent.append(message)

    def receive(self):
        raise AssertionError("Unexpected read after test events")


class CodexClientTests(unittest.TestCase):
    def run_coach(self, events, handlers=None, account="chatgpt", **kwargs):
        self.connection = FakeConnection(events, account)

        @contextmanager
        def connect(binary, timeout):
            try:
                yield self.connection, "temporary-workspace"
            finally:
                self.connection.closed = True

        with patch.object(codex, "codex_binary", return_value="codex.exe"), patch.object(codex, "_connect", connect):
            return list(codex.CodexClient({}).stream_chat([
                {"role": "system", "content": "Reply in Vietnamese; retain canonical names."},
                {"role": "user", "content": "Giữ vàng hay đổi tướng?"},
            ], handlers or {}, **kwargs))

    def test_native_tools_and_streaming_preserve_canonical_values(self):
        lookup = Mock(return_value="Canonical data")
        output = self.run_coach([
            {"id": 77, "method": "item/tool/call", "params": {"tool": "lookup_details", "arguments": {"names": ["卡尔玛"]}}},
            notification("item/agentMessage/delta", itemId="answer", delta="Giữ "),
            notification("item/agentMessage/delta", itemId="answer", delta="vàng."),
            notification("item/completed", item={"type": "agentMessage", "id": "answer", "text": "Giữ vàng."}),
            finished(),
        ], {"lookup_details": lookup})
        lookup.assert_called_once_with({"names": ["卡尔玛"]})
        self.assertEqual(output[-1], ("done", "Giữ vàng."))
        self.assertEqual("".join(v for k, v in output if k == "delta"), "Giữ vàng.")
        response = next(m for m in self.connection.sent if m.get("id") == 77)
        self.assertTrue(response["result"]["success"])
        self.assertTrue(self.connection.closed)
        thread = dict(self.connection.requests)["thread/start"]
        self.assertTrue(thread["ephemeral"])
        self.assertEqual(thread["sandbox"], "read-only")
        self.assertEqual(thread["config"]["mcp_servers"], {"external.with.dot": {"enabled": False}})
        self.assertEqual({t["name"] for t in thread["dynamicTools"]}, {"lookup_meta", "lookup_details", "verify_comp"})
        self.assertNotIn("model", thread)  # Follow the user's configured Codex model.

    def test_completed_message_without_deltas_and_multiple_items(self):
        output = self.run_coach([
            notification("item/completed", item={"type": "agentMessage", "id": "a", "text": "Đã kiểm tra."}),
            notification("item/agentMessage/delta", itemId="b", delta="Giữ vàng."),
            finished(),
        ], deep=True)
        self.assertEqual(output[-1], ("done", "Đã kiểm tra.\n\nGiữ vàng."))
        self.assertEqual(dict(self.connection.requests)["turn/start"]["effort"], "high")

    def test_invalid_tool_arguments_do_not_reach_handler(self):
        lookup = Mock()
        output = self.run_coach([
            {"id": 88, "method": "item/tool/call", "params": {"tool": "lookup_details", "arguments": {"names": "not-an-array"}}},
            notification("item/agentMessage/delta", itemId="a", delta="Thử lại."), finished(),
        ], {"lookup_details": lookup})
        lookup.assert_not_called()
        self.assertFalse(next(m for m in self.connection.sent if m.get("id") == 88)["result"]["success"])
        self.assertNotIn("tool", [k for k, _ in output])

    def test_external_approval_is_not_granted(self):
        self.run_coach([
            {"id": 98, "method": "item/commandExecution/requestApproval", "params": {}},
            notification("item/agentMessage/delta", itemId="a", delta="Không cần lệnh hệ thống."), finished(),
        ])
        self.assertIn("error", next(m for m in self.connection.sent if m.get("id") == 98))

    def test_failure_closes_connection_and_releases_capacity(self):
        with self.assertRaisesRegex(RuntimeError, "usage limit"):
            self.run_coach([finished("failed", error={"message": "usage limit"})])
        self.assertTrue(self.connection.closed)
        self.assertTrue(codex._ACTIVE.acquire(blocking=False))
        codex._ACTIVE.release()

    def test_api_key_login_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "codex login"):
            self.run_coach([], account="apiKey")
        self.assertNotIn("thread/start", dict(self.connection.requests))

    def test_empty_answer_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "empty answer"):
            self.run_coach([finished()])

    def test_missing_cli_has_actionable_error(self):
        with patch.object(codex, "codex_binary", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "TFT_CODEX_BIN"):
                list(codex.CodexClient({}).stream_chat([], {}))

    def test_factory_uses_codex_without_resolving_an_api_key(self):
        cfg = {"llm": {"provider": "codex", "providers": {"codex": {"kind": "codex", "model": "default"}}}}
        with patch("backend.llm._resolve_key", side_effect=AssertionError("API key requested")):
            self.assertIsInstance(make_client(cfg), codex.CodexClient)

    def test_codex_environment_model_override_survives_frontend_default_choice(self):
        cfg = {"llm": {"provider": "codex", "providers": {"codex": {"kind": "codex", "model": "default", "models": ["default"]}}}}
        with patch.dict(os.environ, {"CODEX_MODEL": "configured-model"}):
            for choice in [None, "default", "configured-model"]:
                self.assertEqual(make_client(cfg, model=choice).model, "configured-model")

    def test_child_environment_reuses_saved_login_without_api_keys_or_parent_session(self):
        with patch.dict(os.environ, {"CODEX_HOME": "my-codex-home", "OPENAI_API_KEY": "fake-key",
                                     "CODEX_API_KEY": "fake-key", "CODEX_SESSION_ID": "parent"}):
            env = codex._environment()
        self.assertEqual(env["CODEX_HOME"], "my-codex-home")
        for key in ["OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_SESSION_ID"]:
            self.assertNotIn(key, env)

    @unittest.skipUnless(os.name == "nt", "Windows desktop app discovery")
    def test_desktop_cli_discovery_without_path_entry(self):
        with patch.dict(os.environ, {"TFT_CODEX_BIN": ""}), patch.object(codex.shutil, "which", return_value=None), \
                patch.object(codex.subprocess, "run", return_value=Mock(stdout="C:\\CodexPackage\n")), \
                patch.object(codex.Path, "is_file", return_value=True):
            self.assertTrue(codex.codex_binary().endswith("codex.exe"))

    def test_connection_preserves_notifications_before_rpc_response(self):
        rpc = object.__new__(codex._Connection)
        rpc.serial, rpc.deadline = 0, time.monotonic() + 1
        rpc.pending, rpc.queue, rpc.send = deque(), queue.Queue(), Mock()
        event = notification("item/agentMessage/delta", itemId="a", delta="Xin chào")
        rpc.queue.put(event)
        rpc.queue.put({"id": 1, "result": {"accepted": True}})
        self.assertTrue(rpc.request("turn/start", {})["accepted"])
        self.assertEqual(rpc.pending.popleft(), event)

    def test_transport_deadline_does_not_hang(self):
        rpc = object.__new__(codex._Connection)
        rpc.deadline, rpc.queue = time.monotonic() + 0.01, queue.Queue()
        with self.assertRaises(TimeoutError):
            rpc.receive()

    def test_status_never_exposes_cli_output_or_credentials(self):
        result = Mock(returncode=0, stdout="Logged in using ChatGPT secret@example.com", stderr="sensitive")
        with patch.object(codex, "codex_binary", return_value="codex.exe"), patch.object(codex.subprocess, "run", return_value=result):
            status = codex.codex_status(refresh=True)
        self.assertEqual(status, {"installed": True, "authenticated": True, "state": "ready"})
        self.assertNotIn("secret", json.dumps(status))


class CodexEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(backend.app, base_url="http://localhost", client=("127.0.0.1", 50000))
        self.auth = patch.object(backend, "codex_status", return_value={"installed": True, "authenticated": True, "state": "ready"})
        self.auth.start()
        self.addCleanup(self.auth.stop)

    def test_local_status_and_provider_metadata_need_no_api_key(self):
        self.assertEqual(self.client.get("/api/codex/status").json()["state"], "ready")
        provider = self.client.get("/api/data").json()["config"]["providers"]["codex"]
        self.assertFalse(provider["requires_api_key"])
        self.assertTrue(provider["authentication"]["authenticated"])

    def test_external_origins_and_hosts_cannot_use_local_codex_login(self):
        for headers in [{"Origin": "https://evil.example"}, {"Origin": "null"}, {"Host": "evil.example"}, {"Origin": "http://[bad"}]:
            with self.subTest(headers=headers):
                self.assertEqual(self.client.get("/api/codex/status", headers=headers).status_code, 403)
                self.assertEqual(self.client.post("/api/chat", headers=headers, json={"provider": "codex", "message": "Hi"}).status_code, 403)

    def test_lan_peer_cannot_use_local_codex_login(self):
        client = TestClient(backend.app, base_url="http://localhost", client=("192.168.1.10", 50000))
        self.assertEqual(client.get("/api/codex/status").status_code, 403)
        self.assertEqual(client.post("/api/chat", json={"provider": "codex"}).status_code, 403)
        self.assertEqual(client.get("/api/data").json()["config"]["providers"]["codex"]["authentication"]["state"], "local_only")


if __name__ == "__main__":
    unittest.main()
