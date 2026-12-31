import http.client
import os
import signal
import socket
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from otp_relay.cli import main
from otp_relay.config import load_config

ROOT = Path(__file__).resolve().parent.parent


class CliTests(unittest.TestCase):
    def test_tokens_prints_a_usable_environment_file(self):
        stdout = StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(main(["tokens"]), 0)
        env = dict(line.split("=", 1) for line in stdout.getvalue().splitlines())
        config = load_config(env)
        self.assertTrue(config.write_token.startswith("forward-"))
        self.assertTrue(config.read_token.startswith("view-"))

    def test_serves_and_stops_on_sigint(self):
        for command in ([], ["serve"]):
            with self.subTest(command=command):
                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", 0))
                    port = probe.getsockname()[1]
                process = subprocess.Popen(
                    [sys.executable, "-m", "otp_relay", *command],
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "OTP_WRITE_TOKEN": "synthetic-write-token",
                        "OTP_READ_TOKEN": "synthetic-read-token",
                        "OTP_PORT": str(port),
                    },
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                try:
                    self.assertEqual(self.wait_for_health(port), 200)
                    process.send_signal(signal.SIGINT)
                    output, _ = process.communicate(timeout=5)
                finally:
                    process.kill()
                    process.wait()
                self.assertEqual(process.returncode, 0, output)
                self.assertIn("INFO listening on http://127.0.0.1", output)
                self.assertNotIn("synthetic-", output)

    def wait_for_health(self, port):
        deadline = time.monotonic() + 10
        while True:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                conn.request("GET", "/health")
                return conn.getresponse().status
            except ConnectionRefusedError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.05)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
