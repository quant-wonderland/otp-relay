import http.client
import json
import threading
import unittest

from server.otp_relay import OtpServer
from server.store import CodeStore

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


if __name__ == "__main__":
    unittest.main()
