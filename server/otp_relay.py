#!/usr/bin/env python3
"""Serve the newest numeric OTP through the v1 HTTP API."""

import hmac
import json
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if __package__:
    from .parser import extract_code
    from .store import DEFAULT_TTL_SECONDS, CodeStore
else:
    from parser import extract_code
    from store import DEFAULT_TTL_SECONDS, CodeStore

MAX_BODY_BYTES = 4096


class OtpRequestHandler(BaseHTTPRequestHandler):
    server_version = "otp-relay/1.0"
    server: "OtpServer"

    def log_message(self, fmt: str, *args: object) -> None:
        if self.server.verbose:
            super().log_message(fmt, *args)

    def _send_json(self, status: int, payload: dict[str, bool | str | int]) -> None:
        body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode(
            "ascii"
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_api_error(self, status: int, error: str) -> None:
        self._send_json(status, {"ok": False, "error": error})

    def _has_bearer_token(self, token: str) -> bool:
        header = self.headers.get("Authorization", "")
        expected = "Bearer " + token
        return hmac.compare_digest(header.encode("utf-8"), expected.encode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"ok": True})
            return
        if self.path != "/v1/latest-code":
            self._send_api_error(404, "not_found")
            return
        if not self._has_bearer_token(self.server.read_token):
            self._send_api_error(403, "forbidden")
            return
        if self.headers.get("Transfer-Encoding") or self.headers.get(
            "Content-Length", "0"
        ) not in ("", "0"):
            self._send_api_error(400, "unexpected_body")
            return

        record = self.server.store.get()
        if record is None:
            self._send_json(200, {"code": "", "receivedAt": 0, "expiresAt": 0})
            return
        self._send_json(
            200,
            {
                "code": record.code,
                "receivedAt": record.received_at_ms,
                "expiresAt": record.expires_at_ms,
            },
        )

    def do_POST(self) -> None:
        if self.path != "/v1/code":
            self._send_api_error(404, "not_found")
            return
        if not self._has_bearer_token(self.server.write_token):
            self._send_api_error(403, "forbidden")
            return

        message = self._read_message()
        if message is None:
            return
        code = extract_code(message)
        if code is None:
            self._send_json(200, {"ok": False})
            return
        if not self.server.store.put(code):
            self._send_api_error(503, "server_shutting_down")
            return
        self._send_json(200, {"ok": True})

    def _read_message(self) -> str | None:
        length_header = self.headers.get("Content-Length")
        if (
            self.headers.get("Transfer-Encoding")
            or length_header is None
            or not re.fullmatch(r"[0-9]{1,5}", length_header)
        ):
            self._send_api_error(400, "invalid_content_length")
            return None
        body_size_bytes = int(length_header)
        if body_size_bytes == 0:
            self._send_api_error(400, "empty_body")
            return None
        if body_size_bytes > MAX_BODY_BYTES:
            self._send_api_error(413, "body_too_large")
            return None

        body = self.rfile.read(body_size_bytes)
        if len(body) != body_size_bytes:
            self._send_api_error(400, "incomplete_body")
            return None
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, RecursionError):
            self._send_api_error(400, "invalid_json")
            return None
        if (
            not isinstance(payload, dict)
            or set(payload) != {"message"}
            or not isinstance(payload.get("message"), str)
        ):
            self._send_api_error(400, "body_must_be_message")
            return None
        return payload["message"]


class OtpServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        write_token: str,
        read_token: str,
        store: CodeStore | None = None,
        verbose: bool = False,
    ) -> None:
        self.write_token = write_token
        self.read_token = read_token
        self.store = CodeStore() if store is None else store
        self.verbose = verbose
        super().__init__(address, OtpRequestHandler)

    def server_close(self) -> None:
        self.store.close()
        super().server_close()


@dataclass(frozen=True)
class Settings:
    write_token: str = field(repr=False)
    read_token: str = field(repr=False)
    ttl_seconds: int
    host: str
    port: int


def _validate_token(name: str, value: str) -> str:
    value = value.strip()
    if len(value) < 16:
        raise SystemExit(f"{name} must be at least 16 characters")
    if any(ch.isspace() for ch in value):
        raise SystemExit(f"{name} must not contain whitespace")
    if "|" in value:
        raise SystemExit(f"{name} must not contain '|'")
    if not value.isascii() or not value.isprintable():
        raise SystemExit(f"{name} must contain only printable ASCII characters")
    return value


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    write_token = _validate_token("OTP_WRITE_TOKEN", env.get("OTP_WRITE_TOKEN", ""))
    read_token = _validate_token("OTP_READ_TOKEN", env.get("OTP_READ_TOKEN", ""))
    if write_token == read_token:
        raise SystemExit("OTP_WRITE_TOKEN and OTP_READ_TOKEN must be different")
    try:
        ttl_seconds = int(env.get("OTP_TTL_SECONDS", str(DEFAULT_TTL_SECONDS)))
        port = int(env.get("OTP_PORT", "8787"))
    except ValueError as exc:
        raise SystemExit("OTP_TTL_SECONDS and OTP_PORT must be integers") from exc
    if ttl_seconds < 1:
        raise SystemExit("OTP_TTL_SECONDS must be positive")
    if not 1 <= port <= 65535:
        raise SystemExit("OTP_PORT is out of range")
    return Settings(
        write_token=write_token,
        read_token=read_token,
        ttl_seconds=ttl_seconds,
        host=env.get("OTP_BIND", "127.0.0.1").strip() or "127.0.0.1",
        port=port,
    )


def main() -> int:
    settings = load_settings()
    with OtpServer(
        (settings.host, settings.port),
        settings.write_token,
        settings.read_token,
        store=CodeStore(settings.ttl_seconds),
    ) as server:
        print(
            f"otp-relay listening on http://{settings.host}:{settings.port} "
            f"(TTL={settings.ttl_seconds}s)",
            flush=True,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
