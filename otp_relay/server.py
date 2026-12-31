"""Expose the code store through the v1 HTTP API."""

import hmac
import json
import logging
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from otp_relay.parser import extract_code
from otp_relay.store import CodeStore

MAX_BODY_BYTES = 4096
REQUEST_TIMEOUT_SECONDS = 10
LOG = logging.getLogger("otp-relay")
SHORTCUT = Path(__file__).with_name("ForwardOTP.shortcut").read_bytes()


class OtpRequestHandler(BaseHTTPRequestHandler):
    server_version = "otp-relay/1.0"
    server: "OtpServer"
    # Socket timeout. Without it a stalled client would hold its thread forever.
    timeout = REQUEST_TIMEOUT_SECONDS

    def log_message(self, fmt: str, *args: object) -> None:
        # Per-request lines are noise for a polled API. Outcomes are logged below.
        LOG.debug(fmt, *args)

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
        # Log fixed text only, never a path, header or body from the client.
        # Unknown paths are left out because internet scanners request them.
        if status != 404:
            LOG.warning("%s rejected: %s %s", self.command, status, error)
        self._send_json(status, {"ok": False, "error": error})

    def _has_bearer_token(self, token: str) -> bool:
        header = self.headers.get("Authorization", "")
        expected = "Bearer " + token
        return hmac.compare_digest(header.encode("utf-8"), expected.encode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"ok": True})
            return
        if self.path == "/shortcut":
            self._send_shortcut()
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

    def _send_shortcut(self) -> None:
        # Public: the file has no token. The phone asks for it when importing.
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(SHORTCUT)))
        self.send_header(
            "Content-Disposition", 'attachment; filename="ForwardOTP.shortcut"'
        )
        self.end_headers()
        self.wfile.write(SHORTCUT)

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
            LOG.warning("message received, but no code was recognized")
            self._send_json(200, {"ok": False})
            return
        if not self.server.store.put(code):
            self._send_api_error(503, "server_shutting_down")
            return
        LOG.info("message received, code stored")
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

        try:
            body = self.rfile.read(body_size_bytes)
        except TimeoutError:
            self._send_api_error(408, "request_timeout")
            return None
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
    ) -> None:
        self.write_token = write_token
        self.read_token = read_token
        self.store = CodeStore() if store is None else store
        super().__init__(address, OtpRequestHandler)

    def handle_error(self, request: object, client_address: object) -> None:
        if isinstance(sys.exc_info()[1], ConnectionError):
            LOG.warning("client disconnected before the request finished")
        else:
            super().handle_error(request, client_address)

    def server_close(self) -> None:
        self.store.close()
        super().server_close()
