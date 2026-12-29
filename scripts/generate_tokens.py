#!/usr/bin/env python3
"""Generate separate write/read tokens for the OTP relay."""
from __future__ import annotations

import secrets


def token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


write_token = token("forward-")
read_token = token("view-")

print("Copy these two values into your .env file:")
print("OTP_WRITE_TOKEN=" + write_token)
print("OTP_READ_TOKEN=" + read_token)
print()
print("iPhone shortcut configuration (server host|write token):")
print("otp.example.com|" + write_token)
