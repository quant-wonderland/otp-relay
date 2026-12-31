{ self }:

{ config, lib, pkgs, ... }:

let cfg = config.wonder.otpRelay;
in {
  options.wonder.otpRelay = {
    enable = lib.mkEnableOption "the SMS verification code relay";

    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      description = "The otp-relay package to run.";
    };

    listenAddress = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Listen address. The relay speaks plain HTTP, so keep it behind an HTTPS proxy.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 8787;
      description = "TCP port of the relay.";
    };

    ttlSeconds = lib.mkOption {
      type = lib.types.ints.positive;
      default = 300;
      description = "How long the latest code can be read.";
    };

    environmentFile = lib.mkOption {
      type = lib.types.str;
      default = "/etc/otp-relay/tokens.env";
      description = ''
        Root-only file on the host with OTP_WRITE_TOKEN and OTP_READ_TOKEN, as
        printed by `otp-relay tokens`. The service is skipped until it exists.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    # For `otp-relay tokens` on the host.
    environment.systemPackages = [ cfg.package ];

    systemd.services.otp-relay = {
      description = "SMS verification code relay";
      wantedBy = [ "multi-user.target" ];
      after = [ "network.target" ];
      unitConfig.ConditionPathExists = cfg.environmentFile;
      environment = {
        OTP_BIND = cfg.listenAddress;
        OTP_PORT = toString cfg.port;
        OTP_TTL_SECONDS = toString cfg.ttlSeconds;
      };
      serviceConfig = {
        ExecStart = lib.getExe cfg.package;
        EnvironmentFile = cfg.environmentFile;
        # The relay exits cleanly on SIGINT.
        KillSignal = "SIGINT";
        Restart = "on-failure";
        RestartSec = "3s";
        DynamicUser = true;
        CapabilityBoundingSet = "";
        NoNewPrivileges = true;
        PrivateDevices = true;
        ProtectHome = true;
        ProtectKernelTunables = true;
        ProtectControlGroups = true;
        RestrictAddressFamilies = [ "AF_INET" ];
        MemoryMax = "128M";
        TasksMax = 64;
      };
    };
  };
}
