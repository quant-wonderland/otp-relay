#!/usr/bin/env python3
"""Small self-hosted OTP relay.

The phone-side client posts the full SMS text to POST /v1/code. The server extracts
only the numeric OTP, keeps it in memory for a short TTL, and exposes the newest
code through GET /v1/latest-code. Raw SMS text is never persisted or logged.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional

DEFAULT_TTL_SECONDS = 300
MAX_BODY_BYTES = 4096

CODE_PATTERNS = (
    re.compile(r"(?:验证码|校验码|动态码|确认码|安全码|otp|code)[^0-9]{0,24}([0-9]{4,10})", re.I),
    re.compile(r"(?<![0-9])([0-9]{4,10})(?![0-9])[^0-9]{0,24}(?:验证码|校验码|动态码|确认码)", re.I),
)
CODE_KEYWORD = re.compile(r"验证码|校验码|动态码|确认码|安全码|otp|code", re.I)
CODE_FALLBACK = re.compile(r"(?<![0-9])([0-9]{6})(?![0-9])")


def extract_code(text: str) -> Optional[str]:
    """Extract the most likely numeric OTP from an SMS body."""
    if not text:
        return None
    for pattern in CODE_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(1)
    if not CODE_KEYWORD.search(text):
        return None
    match = CODE_FALLBACK.search(text)
    return match.group(1) if match else None


class CodeStore:
    """Newest OTP only, held in memory with a fixed TTL."""

    def __init__(
        self,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        clock_ms: Optional[Callable[[], int]] = None,
    ) -> None:
        self.ttl_ms = max(1, int(ttl_seconds)) * 1000
        self._clock_ms = clock_ms or (lambda: int(time.time() * 1000))
        self._lock = threading.Lock()
        self._code = ""
        self._received_at = 0
        self._expires_at = 0

    def put(self, code: str) -> None:
        now = self._clock_ms()
        with self._lock:
            self._code = code
            self._received_at = now
            self._expires_at = now + self.ttl_ms

    def get(self) -> Dict[str, Any]:
        now = self._clock_ms()
        with self._lock:
            if not self._code or now >= self._expires_at:
                self._code = ""
                self._received_at = 0
                self._expires_at = 0
            return {
                "code": self._code,
                "receivedAt": self._received_at,
                "expiresAt": self._expires_at,
            }


class OtpRequestHandler(BaseHTTPRequestHandler):
    server_version = "otp-relay/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    def _json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self, token: str) -> bool:
        header = self.headers.get("Authorization", "")
        expected = "Bearer " + token
        return hmac.compare_digest(header.encode("utf-8"), expected.encode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/health":
            self._json(200, {"ok": True})
            return
        if self.path != "/v1/latest-code":
            self._json(404, {"ok": False, "error": "not_found"})
            return
        if not self._authorized(self.server.read_token):
            self._json(403, {"ok": False, "error": "forbidden"})
            return
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length", "0") not in ("", "0"):
            self._json(400, {"ok": False, "error": "unexpected_body"})
            return
        self._json(200, self.server.store.get())

    def do_POST(self) -> None:
        if self.path != "/v1/code":
            self._json(404, {"ok": False, "error": "not_found"})
            return
        if not self._authorized(self.server.write_token):
            self._json(403, {"ok": False, "error": "forbidden"})
            return

        raw_length = self.headers.get("Content-Length")
        if (
            self.headers.get("Transfer-Encoding")
            or raw_length is None
            or not re.fullmatch(r"[0-9]{1,5}", raw_length)
        ):
            self._json(400, {"ok": False, "error": "invalid_content_length"})
            return
        length = int(raw_length)
        if length == 0:
            self._json(400, {"ok": False, "error": "empty_body"})
            return
        if length > MAX_BODY_BYTES:
            self._json(413, {"ok": False, "error": "body_too_large"})
            return

        body = self.rfile.read(length)
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._json(400, {"ok": False, "error": "invalid_json"})
            return
        if (
            not isinstance(data, dict)
            or set(data) != {"message"}
            or not isinstance(data.get("message"), str)
        ):
            self._json(400, {"ok": False, "error": "body_must_be_message"})
            return

        code = extract_code(data["message"])
        if code is None:
            self._json(200, {"ok": False})
            return
        self.server.store.put(code)
        self._json(200, {"ok": True})


class OtpServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple,
        write_token: str,
        read_token: str,
        store: Optional[CodeStore] = None,
        verbose: bool = False,
    ) -> None:
        self.write_token = write_token
        self.read_token = read_token
        self.store = store or CodeStore()
        self.verbose = verbose
        super().__init__(address, OtpRequestHandler)

    def server_close(self) -> None:
        try:
            super().server_close()
        finally:
            self.store.get()


def _validate_token(name: str, value: str) -> str:
    value = value.strip()
    if len(value) < 16:
        raise SystemExit(f"{name} must be at least 16 characters")
    if any(ch.isspace() for ch in value):
        raise SystemExit(f"{name} must not contain whitespace")
    if "|" in value:
        raise SystemExit(f"{name} must not contain '|'")
    return value


def load_settings() -> Dict[str, Any]:
    write_token = _validate_token("OTP_WRITE_TOKEN", os.environ.get("OTP_WRITE_TOKEN", ""))
    read_token = _validate_token("OTP_READ_TOKEN", os.environ.get("OTP_READ_TOKEN", ""))
    if write_token == read_token:
        raise SystemExit("OTP_WRITE_TOKEN and OTP_READ_TOKEN must be different")
    try:
        ttl = int(os.environ.get("OTP_TTL_SECONDS", str(DEFAULT_TTL_SECONDS)))
        port = int(os.environ.get("OTP_PORT", "8787"))
    except ValueError as exc:
        raise SystemExit("OTP_TTL_SECONDS and OTP_PORT must be integers") from exc
    if ttl < 1:
        raise SystemExit("OTP_TTL_SECONDS must be positive")
    if not 1 <= port <= 65535:
        raise SystemExit("OTP_PORT is out of range")
    host = os.environ.get("OTP_BIND", "127.0.0.1").strip() or "127.0.0.1"
    return {
        "write_token": write_token,
        "read_token": read_token,
        "ttl_seconds": ttl,
        "host": host,
        "port": port,
    }


def main() -> int:
    settings = load_settings()
    store = CodeStore(settings["ttl_seconds"])
    server = OtpServer(
        (settings["host"], settings["port"]),
        settings["write_token"],
        settings["read_token"],
        store=store,
    )
    print(
        "otp-relay listening on http://%s:%d (TTL=%ss)"
        % (settings["host"], settings["port"], settings["ttl_seconds"]),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
