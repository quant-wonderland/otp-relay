import http.client
import io
import json
import socket
import struct
import threading
import time
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from otp_relay.server import LOG, SHORTCUT, OtpRequestHandler, OtpServer
from otp_relay.store import CodeStore

WRITE_TOKEN = "forward-" + "w" * 32
READ_TOKEN = "view-" + "r" * 32


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.now = [1_000_000]
        self.store = CodeStore(
            ttl_seconds=300,
            clock_ms=lambda: self.now[0],
            monotonic_ms=lambda: self.now[0],
        )
        self.server = OtpServer(
            ("127.0.0.1", 0),
            WRITE_TOKEN,
            READ_TOKEN,
            store=self.store,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, method, path, token=None, body=None):
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        if body is not None:
            headers["Content-Type"] = "application/json"
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            data = response.read()
            return response.status, json.loads(data.decode("utf-8"))
        finally:
            conn.close()

    def test_shortcut_downloads_without_auth(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request("GET", "/shortcut")
            response = conn.getresponse()
            body = response.read()
        finally:
            conn.close()
        self.assertEqual(response.status, 200)
        self.assertIn("ForwardOTP.shortcut", response.getheader("Content-Disposition"))
        self.assertEqual(response.getheader("Content-Type"), "application/octet-stream")
        self.assertEqual(body, SHORTCUT)
        self.assertEqual(body[:4], b"AEA1")

    def test_health_requires_no_auth(self):
        status, payload = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})

    def test_auth_required(self):
        for token in (None, WRITE_TOKEN):
            with self.subTest(has_token=token is not None):
                status, _ = self.request("GET", "/v1/latest-code", token=token)
                self.assertEqual(status, 403)
        status, _ = self.request("POST", "/v1/code", body={"message": "验证码 123456"})
        self.assertEqual(status, 403)
        status, _ = self.request(
            "POST",
            "/v1/code",
            token=READ_TOKEN,
            body={"message": "验证码 123456"},
        )
        self.assertEqual(status, 403)

    def test_post_then_read_code(self):
        status, payload = self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "【测试】您的验证码是 123456，请勿泄露。"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})

        status, payload = self.request("GET", "/v1/latest-code", token=READ_TOKEN)
        self.assertEqual(status, 200)
        self.assertEqual(payload["code"], "123456")
        self.assertEqual(payload["receivedAt"], 1_000_000)
        self.assertEqual(payload["expiresAt"], 1_300_000)

    def test_message_without_code_keeps_previous_code(self):
        self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "验证码 123456"},
        )
        self.now[0] += 1000
        status, payload = self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "这是一条没有数字验证码的通知"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": False})
        _, latest = self.request("GET", "/v1/latest-code", token=READ_TOKEN)
        self.assertEqual(
            latest, {"code": "123456", "receivedAt": 1_000_000, "expiresAt": 1_300_000}
        )

    def test_expiry_returns_empty(self):
        self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "验证码 765432"},
        )
        self.now[0] += 300_000
        _, payload = self.request("GET", "/v1/latest-code", token=READ_TOKEN)
        self.assertEqual(payload["code"], "")
        self.assertEqual(payload["receivedAt"], 0)
        self.assertEqual(payload["expiresAt"], 0)

    def test_body_validation(self):
        status, _ = self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "验证码 123456", "extra": True},
        )
        self.assertEqual(status, 400)
        status, _ = self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": 123456},
        )
        self.assertEqual(status, 400)

    def test_body_size_limit_is_in_bytes(self):
        base = '{"message":"验证码: 012345 '
        padding = "x" * (4096 - len((base + '"}').encode("utf-8")))
        body = (base + padding + '"}').encode("utf-8")
        status, payload = self.request("POST", "/v1/code", token=WRITE_TOKEN, body=body)
        self.assertEqual((status, payload), (200, {"ok": True}))

        status, payload = self.request(
            "POST", "/v1/code", token=WRITE_TOKEN, body=body + b" "
        )
        self.assertEqual(
            (status, payload), (413, {"ok": False, "error": "body_too_large"})
        )

    def test_rejected_message_keeps_previous_code(self):
        self.request(
            "POST", "/v1/code", token=WRITE_TOKEN, body={"message": "OTP: 012345"}
        )
        status, payload = self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "Delivery postcode 12345"},
        )
        self.assertEqual((status, payload), (200, {"ok": False}))
        _, latest = self.request("GET", "/v1/latest-code", token=READ_TOKEN)
        self.assertEqual(latest["code"], "012345")

    def test_unknown_route(self):
        status, _ = self.request("GET", "/v1/unknown")
        self.assertEqual(status, 404)

    def test_stalled_upload_is_dropped(self):
        self.assertEqual(OtpRequestHandler.timeout, 10)
        head = (
            "POST /v1/code HTTP/1.1\r\n"
            f"Authorization: Bearer {WRITE_TOKEN}\r\n"
            "Content-Length: 100\r\n\r\n{"
        )
        with (
            patch.object(OtpRequestHandler, "timeout", 0.2),
            self.assertLogs(LOG, "WARNING"),
            socket.create_connection(("127.0.0.1", self.port), timeout=3) as client,
        ):
            client.sendall(head.encode("ascii"))
            reply = b"".join(iter(lambda: client.recv(4096), b""))
        self.assertIn(b" 408 ", reply.split(b"\r\n")[0])
        self.assertIn(b"request_timeout", reply)

    def test_disconnect_during_upload_is_logged_without_a_traceback(self):
        head = (
            "POST /v1/code HTTP/1.1\r\n"
            f"Authorization: Bearer {WRITE_TOKEN}\r\n"
            "Content-Length: 100\r\n\r\n{"
        )
        stderr = io.StringIO()
        with self.assertLogs(LOG, "WARNING") as logs, redirect_stderr(stderr):
            client = socket.create_connection(("127.0.0.1", self.port), timeout=3)
            client.sendall(head.encode("ascii"))
            time.sleep(0.1)
            # A zero linger time makes close() send a reset, like a lost connection.
            client.setsockopt(
                socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
            )
            client.close()
            deadline = time.monotonic() + 3
            while not logs.records and time.monotonic() < deadline:
                time.sleep(0.02)
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            ["client disconnected before the request finished"],
        )
        self.assertEqual(stderr.getvalue(), "")

    def test_logs_show_outcomes_without_message_code_or_token(self):
        with self.assertLogs(LOG, "INFO") as logs:
            for token, message in (
                (WRITE_TOKEN, "示例短信 验证码 123456"),
                (WRITE_TOKEN, "示例短信 订单 123456 已发货"),
                ("wrong-token-value", "示例短信 验证码 123456"),
            ):
                self.request("POST", "/v1/code", token=token, body={"message": message})
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            [
                "message received, code stored",
                "message received, but no code was recognized",
                "POST rejected: 403 forbidden",
            ],
        )


if __name__ == "__main__":
    unittest.main()
