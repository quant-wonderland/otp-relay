#!/usr/bin/env python3
"""Generate separate write/read tokens for the OTP relay."""

import secrets


def generate_token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def main() -> None:
    write_token = generate_token("forward-")
    read_token = generate_token("view-")

    print("Copy these two values into your .env file:")
    print("OTP_WRITE_TOKEN=" + write_token)
    print("OTP_READ_TOKEN=" + read_token)
    print()
    print("iPhone shortcut configuration (server host|write token):")
    print("otp.example.com|" + write_token)


if __name__ == "__main__":
    main()
