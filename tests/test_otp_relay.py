import http.client
import json
import threading
import unittest

from server.otp_relay import CodeStore, OtpServer, extract_code

WRITE_TOKEN = "forward-" + "w" * 32
READ_TOKEN = "view-" + "r" * 32


class ExtractCodeTests(unittest.TestCase):
    def test_common_keyword_before_code(self):
        self.assertEqual(extract_code("【某银行】验证码 123456，5分钟内有效"), "123456")

    def test_cjk_dynamic_code(self):
        self.assertEqual(extract_code("您的动态码为：987654。"), "987654")

    def test_code_before_keyword(self):
        self.assertEqual(extract_code("654321 是您的动态码"), "654321")

    def test_english_code(self):
        self.assertEqual(extract_code("Your code is 1234"), "1234")

    def test_no_keyword_returns_none(self):
        self.assertIsNone(extract_code("订单 123456 已发货"))

    def test_empty_text(self):
        self.assertIsNone(extract_code(""))


class CodeStoreTests(unittest.TestCase):
    def test_ttl_and_newest_code(self):
        now = [1_000_000]
        store = CodeStore(ttl_seconds=300, clock_ms=lambda: now[0])
        store.put("111111")
        self.assertEqual(store.get()["code"], "111111")
        store.put("222222")
        self.assertEqual(store.get()["code"], "222222")

        now[0] += 299_999
        self.assertEqual(store.get()["code"], "222222")
        now[0] += 1
        self.assertEqual(store.get()["code"], "")
        self.assertEqual(store.get()["expiresAt"], 0)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.now = [1_000_000]
        self.store = CodeStore(ttl_seconds=300, clock_ms=lambda: self.now[0])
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
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            return response.status, json.loads(data.decode("utf-8"))
        finally:
            conn.close()

    def test_health_requires_no_auth(self):
        status, payload = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})

    def test_auth_required(self):
        status, _ = self.request("GET", "/v1/latest-code")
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
        status, payload = self.request(
            "POST",
            "/v1/code",
            token=WRITE_TOKEN,
            body={"message": "这是一条没有数字验证码的通知"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": False})
        _, latest = self.request("GET", "/v1/latest-code", token=READ_TOKEN)
        self.assertEqual(latest["code"], "123456")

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

    def test_unknown_route(self):
        status, _ = self.request("GET", "/v1/unknown")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
