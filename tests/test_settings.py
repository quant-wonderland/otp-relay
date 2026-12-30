import unittest

from server.otp_relay import load_settings


class SettingsTests(unittest.TestCase):
    tokens = {
        "OTP_WRITE_TOKEN": "synthetic-write-token",
        "OTP_READ_TOKEN": "synthetic-read-token",
    }

    def test_defaults_and_token_repr(self):
        settings = load_settings(self.tokens)
        self.assertEqual(
            (settings.host, settings.port, settings.ttl_seconds),
            ("127.0.0.1", 8787, 300),
        )
        for token in self.tokens.values():
            self.assertNotIn(token, repr(settings))

    def test_invalid_settings_rejected_before_startup(self):
        for key, value, error in (
            ("OTP_WRITE_TOKEN", "", "must be at least"),
            ("OTP_READ_TOKEN", self.tokens["OTP_WRITE_TOKEN"], "must be different"),
            ("OTP_READ_TOKEN", "合成凭据" * 5, "printable ASCII"),
            ("OTP_TTL_SECONDS", "0", "must be positive"),
            ("OTP_PORT", "65536", "out of range"),
            ("OTP_PORT", "example", "must be integers"),
        ):
            with self.subTest(key=key, error=error):
                with self.assertRaisesRegex(SystemExit, error):
                    load_settings({**self.tokens, key: value})
