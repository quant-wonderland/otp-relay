import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from examples import poll_latest


class PollLatestTests(unittest.TestCase):
    def test_changes_are_shown_even_when_timestamp_does_not_increase(self):
        records = [
            ("012345", 1000, 2000),
            ("012345", 1000, 2000),
            ("123456", 1000, 2000),
            ("234567", 999, 1999),
        ]
        stdout = io.StringIO()
        with (
            patch.dict(
                os.environ, {"OTP_READ_TOKEN": "test-token", "OTP_POLL_SECONDS": "2"}
            ),
            patch.object(poll_latest, "fetch_latest", side_effect=records),
            patch.object(
                poll_latest.time,
                "sleep",
                side_effect=[None, None, None, KeyboardInterrupt],
            ),
            redirect_stdout(stdout),
            self.assertRaises(KeyboardInterrupt),
        ):
            poll_latest.main()
        self.assertEqual(
            [line.split()[0] for line in stdout.getvalue().splitlines()],
            ["code=012345", "code=123456", "code=234567"],
        )

    def test_fetch_uses_a_header_scoped_to_the_original_request(self):
        payload = io.BytesIO(b'{"code":"012345","receivedAt":1000,"expiresAt":2000}')
        with patch.object(
            poll_latest.urllib.request, "urlopen", return_value=payload
        ) as open_url:
            latest = poll_latest.fetch_latest(
                "https://otp.example.com/v1/latest-code", "test-token"
            )
        self.assertEqual(latest, ("012345", 1000, 2000))
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertNotIn("Authorization", request.headers)
