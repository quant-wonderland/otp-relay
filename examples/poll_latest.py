#!/usr/bin/env python3
"""Poll GET /v1/latest-code and print newly received OTPs."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request


def main() -> int:
    base_url = os.environ.get("OTP_BASE_URL", "https://otp.example.com").rstrip("/")
    token = os.environ.get("OTP_READ_TOKEN", "").strip()
    interval = float(os.environ.get("OTP_POLL_SECONDS", "2"))
    if not token:
        print("Set OTP_READ_TOKEN in the environment", file=sys.stderr)
        return 2

    endpoint = base_url + "/v1/latest-code"
    last_received = 0
    while True:
        request = urllib.request.Request(
            endpoint,
            headers={"Authorization": "Bearer " + token},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            print("poll failed:", exc, file=sys.stderr)
            time.sleep(interval)
            continue

        code = str(payload.get("code") or "")
        received = int(payload.get("receivedAt") or 0)
        if code and received > last_received:
            last_received = received
            left = max(0, int(payload.get("expiresAt") or 0) - int(time.time() * 1000))
            print(f"code={code} remaining_ms={left}", flush=True)
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main())
