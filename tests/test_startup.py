import http.client
import os
import signal
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class StartupTests(unittest.TestCase):
    def test_both_entry_points_serve_and_stop_on_sigint(self):
        for command in (["-m", "server.otp_relay"], ["server/otp_relay.py"]):
            with self.subTest(command=command):
                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", 0))
                    port = probe.getsockname()[1]
                process = subprocess.Popen(
                    [sys.executable, *command],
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
