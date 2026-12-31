{ self }:

{
  name = "otp-relay";

  nodes.machine = {
    imports = [ self.nixosModules.default ];
    wonder.otpRelay.enable = true;
  };

  testScript = ''
    machine.wait_for_unit("multi-user.target")

    with subtest("skipped until the token file exists"):
        machine.fail("systemctl is-active otp-relay")
        machine.fail("systemctl is-failed otp-relay")

    machine.succeed("otp-relay tokens | install -D -m 0600 /dev/stdin /etc/otp-relay/tokens.env")
    machine.succeed("systemctl start otp-relay")
    machine.wait_for_open_port(8787)

    def curl(token, args):
        return machine.succeed(
            f". /etc/otp-relay/tokens.env; curl -sS -H \"Authorization: Bearer ''${token}\" "
            f"-w ' %{{http_code}}' http://127.0.0.1:8787/v1/{args}"
        )

    with subtest("each token opens only its own endpoint"):
        message = """-d '{"message":"验证码：012345"}'"""
        assert curl("OTP_WRITE_TOKEN", f"code {message}") == '{"ok":true} 200'
        assert '"code":"012345"' in curl("OTP_READ_TOKEN", "latest-code")
        assert curl("OTP_READ_TOKEN", f"code {message}").endswith("403")
        assert curl("OTP_WRITE_TOKEN", "latest-code").endswith("403")

    with subtest("the installed package serves the shortcut"):
        machine.succeed("curl -sSf -o /tmp/shortcut http://127.0.0.1:8787/shortcut")
        machine.succeed("cmp /tmp/shortcut ${../otp_relay/ForwardOTP.shortcut}")

    with subtest("the journal has neither codes nor tokens"):
        journal = machine.succeed("journalctl -u otp-relay --no-pager")
        assert "code stored" in journal
        assert not any(text in journal for text in ("012345", "forward-", "view-"))

    with subtest("stops cleanly"):
        machine.succeed("systemctl stop otp-relay")
        assert "Result=success" in machine.succeed("systemctl show otp-relay -p Result")
  '';
}
