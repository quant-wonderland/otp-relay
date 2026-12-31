import unittest

from otp_relay.config import load_config


class ConfigTests(unittest.TestCase):
    tokens = {
        "OTP_WRITE_TOKEN": "synthetic-write-token",
        "OTP_READ_TOKEN": "synthetic-read-token",
    }

    def test_defaults_and_token_repr(self):
        config = load_config(self.tokens)
        self.assertEqual(
            (config.host, config.port, config.ttl_seconds),
            ("127.0.0.1", 8787, 300),
        )
        for token in self.tokens.values():
            self.assertNotIn(token, repr(config))

    def test_invalid_config_rejected_before_startup(self):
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
                    load_config({**self.tokens, key: value})
