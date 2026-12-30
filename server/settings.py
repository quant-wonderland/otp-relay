"""Load and validate the environment configuration."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from server.store import DEFAULT_TTL_SECONDS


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
