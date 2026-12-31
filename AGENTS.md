# otp-relay

Relays the latest SMS verification code from an iPhone to a login script over HTTPS.

## Layout

- `otp_relay/` — Python package, standard library only:
  - `cli.py` — `otp-relay [serve|tokens]`
  - `config.py` — reads and validates the `OTP_*` environment variables
  - `parser.py` — finds the code in an SMS
  - `store.py` — keeps the latest code in memory until it expires
  - `server.py` — HTTP API
  - `ForwardOTP.shortcut` — signed shortcut, served at `/shortcut`
- `nix/` — `package.nix`, `nixos-module.nix` (`wonder.otpRelay`), `module-test.nix`
- `ios/build_shortcut.py` — builds the unsigned shortcut. Signing it needs a Mac
- `examples/poll_latest.py` — reads the API from Python
- `docs/images/` — README images

## Development

```bash
nix develop -c pytest
nix develop -c ruff check .
nix develop -c ruff format .
nix flake check -L
```

Comments and docstrings are in English. Time variables end in `_ms` or `_seconds`.

## Invariants

1. The parser returns no code when the wording is unclear. A wrong code can lock an account.
2. Logs never contain an SMS, a code, a token or a request path.
3. Codes stay in memory. Nothing is written to disk.
4. The write token cannot read, and the read token cannot write.
5. Keep the `/v1` API, the `wonder.otpRelay` options and the `otp-relay` unit name stable. `deployhub` uses them.

## Reading codes

Read the current record first, then trigger the SMS, then wait until the record changes. This never picks up an old code and does not depend on the clocks of two machines. A late SMS from an earlier attempt still looks new, so wait for the TTL before trying again.
