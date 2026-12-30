#!/usr/bin/env python3
"""Poll GET /v1/latest-code and print changes to the latest record."""

import json
import math
import os
import sys
import time
import urllib.error
import urllib.request


def fetch_latest(endpoint: str, token: str) -> tuple[str, int, int]:
    request = urllib.request.Request(endpoint, method="GET")
    request.add_unredirected_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.loads(response.read())

    if not isinstance(payload, dict):
        raise ValueError("expected a JSON object")
    code = payload.get("code")
    received_at_ms = payload.get("receivedAt")
    expires_at_ms = payload.get("expiresAt")
    if (
        not isinstance(code, str)
        or not isinstance(received_at_ms, int)
        or not isinstance(expires_at_ms, int)
    ):
        raise ValueError("invalid latest-code response")
    return code, received_at_ms, expires_at_ms


def main() -> int:
    base_url = os.environ.get("OTP_BASE_URL", "https://otp.example.com").rstrip("/")
    token = os.environ.get("OTP_READ_TOKEN", "").strip()
    if not token:
        print("Set OTP_READ_TOKEN in the environment", file=sys.stderr)
        return 2
    try:
        poll_seconds = float(os.environ.get("OTP_POLL_SECONDS", "2"))
        if not math.isfinite(poll_seconds) or poll_seconds <= 0:
            raise ValueError
    except ValueError:
        print("OTP_POLL_SECONDS must be a positive number", file=sys.stderr)
        return 2

    endpoint = base_url + "/v1/latest-code"
    last_record = None
    while True:
        try:
            record = fetch_latest(endpoint, token)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            print("poll failed:", exc, file=sys.stderr)
        else:
            code, _, expires_at_ms = record
            if code and record != last_record:
                remaining_ms = max(0, expires_at_ms - time.time_ns() // 1_000_000)
                print(f"code={code} remaining_ms={remaining_ms}", flush=True)
            last_record = record
        time.sleep(poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
