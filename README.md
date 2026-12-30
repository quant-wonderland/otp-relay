# otp-relay

自托管的短信验证码中转服务. iPhone 快捷指令转发短信, 服务提取数字验证码, 授权客户端读取最新一条. 验证码默认在内存中保留 300 秒, 原始短信不落盘.

## 快速启动

准备一个已解析到服务器的域名, 开放 80 和 443 端口, 并安装 Docker Compose 和 Python 3.10+.

```bash
git clone https://github.com/tt619252615/otp-relay.git
cd otp-relay
cp .env.example .env
python3 scripts/generate_tokens.py
```

把域名和生成的凭据填入 `.env`. `OTP_WRITE_TOKEN` 给手机, `OTP_READ_TOKEN` 给读取端. 如需调整有效期, 设置 `OTP_TTL_SECONDS`. 妥善保管 `.env`.

```bash
docker compose up -d --build
curl -fsS https://otp.example.com/health
```

把示例域名换成自己的. Caddy 自动配置 HTTPS, Python 服务只在容器网络内提供接口.

## 配置 iPhone

1. 导入 [ForwardOTP.shortcut](ios/ForwardOTP.shortcut), 在 `转发配置` 填入 `域名|写入凭据`. 域名部分不带 `https://`.
2. 在快捷指令中新建 `收到信息` 自动化, 选择实际发码号码, 设置为立即运行.
3. 添加 `运行快捷指令`, 选择 `转发验证码`, 把短信正文传入. 输入留空时服务端提取不到验证码.

只转发需要自动读取的发码号码. 服务只保留最新一条, 其他平台的验证码会覆盖它.

收不到验证码时查看 `docker compose logs relay`. 日志记录每条短信的处理结果, 不含短信正文、验证码和凭据. `no code was recognized` 说明短信格式未识别. 完全没有短信记录时, 请求多半没有到达接口, 先检查域名和手机上的自动化. 访问未知路径不会记录.

## API

| 接口 | Bearer 凭据 | 用途 |
| --- | --- | --- |
| `GET /health` | 无 | 返回 `{"ok":true}`. |
| `POST /v1/code` | `OTP_WRITE_TOKEN` | 发送 `{"message":"验证码: 012345"}`. 识别成功返回 `{"ok":true}`, 未识别返回 `{"ok":false}` 并保留上一条记录. |
| `GET /v1/latest-code` | `OTP_READ_TOKEN` | 返回 `code`、`receivedAt` 和 `expiresAt`. 时间为 Unix 毫秒. |

请求头用 `Authorization: Bearer <token>`. POST 使用 JSON, 请求体上限 4 KiB. 无有效验证码时返回 `{"code":"","receivedAt":0,"expiresAt":0}`.

每次成功写入覆盖旧值, 读取不消费记录. 自动登录时, 先读一次当前记录, 再触发短信, 然后等到记录变化. 这样不会误用登录前已有的验证码, 也不受两台机器时钟偏差影响. 上一次触发的短信如果延迟到达, 仍会被当成新的, 所以失败后等几分钟再重试.

单实例运行, 重启清空内存. Python 轮询示例见 [poll_latest.py](examples/poll_latest.py), 通过 `OTP_BASE_URL` 和 `OTP_READ_TOKEN` 配置.

## 本地开发

服务端只依赖 Python 3.10+ 标准库. 给进程设置读写凭据后, 运行 `python3 -m server.otp_relay` 即可在 `127.0.0.1:8787` 启动. 也可以直接运行 `python3 server/otp_relay.py`.

- [parser.py](server/parser.py) 提取验证码, [store.py](server/store.py) 管理内存状态和过期, [api.py](server/api.py) 处理 HTTP, [settings.py](server/settings.py) 读取并校验配置, [otp_relay.py](server/otp_relay.py) 只负责启动.
- Python 函数和变量用 `snake_case`, 业务函数写清参数和返回类型. 时间变量带 `_ms` 或 `_seconds`, API 字段在 HTTP 层转换.
- 源码注释和文档字符串统一用英文, 用来解释协议、并发和时钟约束.

在开发虚拟环境中安装格式工具, 提交前格式化并通过检查和测试.

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m black .
python3 -m black --check .
python3 -m unittest discover -s tests -t . -v
```

快捷指令模板可用 `python3 ios/build_shortcut.py` 生成, 生成的未签名文件需签名后才能导入.

项目源自 WinToolbox PhoneBridge, 使用 [MIT 许可证](LICENSE).
