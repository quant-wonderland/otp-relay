#!/usr/bin/env python3
"""Start the OTP relay."""

import logging
import sys
from pathlib import Path

if not __package__:
    # Running this file directly puts server/ on the path instead of its parent.
    sys.path[0] = str(Path(__file__).resolve().parent.parent)

from server.api import LOG, OtpServer
from server.settings import load_settings
from server.store import CodeStore


def main() -> int:
    settings = load_settings()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )
    with OtpServer(
        (settings.host, settings.port),
        settings.write_token,
        settings.read_token,
        store=CodeStore(settings.ttl_seconds),
    ) as server:
        LOG.info(
            "listening on http://%s:%s (TTL=%ss)",
            settings.host,
            settings.port,
            settings.ttl_seconds,
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            LOG.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
