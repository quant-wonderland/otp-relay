"""Run the relay, or print a new pair of tokens."""

import argparse
import logging
import secrets
import sys
from collections.abc import Sequence

from otp_relay.config import load_config
from otp_relay.server import LOG, OtpServer
from otp_relay.store import CodeStore


def serve() -> None:
    config = load_config()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )
    with OtpServer(
        (config.host, config.port),
        config.write_token,
        config.read_token,
        store=CodeStore(config.ttl_seconds),
    ) as server:
        LOG.info(
            "listening on http://%s:%s (TTL=%ss)",
            config.host,
            config.port,
            config.ttl_seconds,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            LOG.info("stopped")


def print_tokens() -> None:
    """Print an environment file, so the output can be saved as it is."""
    print("OTP_WRITE_TOKEN=forward-" + secrets.token_urlsafe(32))
    print("OTP_READ_TOKEN=view-" + secrets.token_urlsafe(32))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="otp-relay", description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("serve", help="run the relay (default)")
    commands.add_parser("tokens", help="print a new write token and read token")
    if parser.parse_args(argv).command == "tokens":
        print_tokens()
    else:
        serve()
    return 0
