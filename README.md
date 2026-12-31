# otp-relay

把 iPhone 收到的短信验证码转给自动登录脚本。短信原文和验证码都不写进文件或日志。

![短信验证码从 iPhone 经 otp-relay 到登录脚本](docs/images/overview.svg)

## 部署

在 NixOS 主机的 flake 里引入，前面用 nginx 提供 HTTPS：

```nix
inputs.otp-relay.url = "git+ssh://git@github.com/quant-wonderland/otp-relay?ref=main";

# 主机配置
imports = [ inputs.otp-relay.nixosModules.default ];
wonder.otpRelay.enable = true; # 监听 127.0.0.1:8787
```

部署后在主机上生成两个凭据，再启动：写入凭据给手机，读取凭据给脚本。

```bash
otp-relay tokens | sudo install -D -m 0600 /dev/stdin /etc/otp-relay/tokens.env
sudo systemctl start otp-relay
sudo cat /etc/otp-relay/tokens.env
```

## 配置 iPhone

用 iPhone 的 Safari 打开 `https://域名/shortcut`，直接下载快捷指令，点开下载的文件添加，再按图设置（示意图，以手机界面为准）：

![iPhone 设置三步](docs/images/iphone.svg)

没收到时看 `journalctl -u otp-relay`：`code stored` 是已收到，`no code was recognized` 是短信格式没认出来，什么都没有是请求没到。

## 接口

| 接口 | 凭据 | 返回 |
|---|---|---|
| `POST /v1/code`，正文 `{"message":"短信正文"}` | 写入 | `{"ok":true}`，没认出验证码时 `{"ok":false}` |
| `GET /v1/latest-code` | 读取 | `{"code":"012345","receivedAt":…,"expiresAt":…}`，时间是毫秒，没有验证码时 `code` 为空 |
| `GET /shortcut` | 不需要 | 下载快捷指令，文件里没有凭据 |
| `GET /health` | 不需要 | `{"ok":true}` |

凭据放在请求头 `Authorization: Bearer <凭据>`。Python 示例见 [poll_latest.py](examples/poll_latest.py)。

## 开发

```bash
nix develop -c pytest
nix flake check -L
```

代码结构和约定见 [AGENTS.md](AGENTS.md)。源自 WinToolbox PhoneBridge，[MIT 许可证](LICENSE)。
