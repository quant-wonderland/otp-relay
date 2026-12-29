# otp-relay

一个自托管的短信验证码转发 API：iPhone 快捷指令把收到的短信发到服务端，服务端只提取数字验证码并短期保存在内存中，其他程序通过 HTTP API 读取最新验证码。

不包含 Windows 接收端，也不包含任何具体业务（例如抢券）的逻辑。

```text
iPhone 收到短信
  └─ 快捷指令自动化
       └─ POST /v1/code  (Bearer 写凭据)
            └─ otp-relay 仅提取 4-10 位数字验证码，内存保存 300 秒
                 └─ GET /v1/latest-code  (Bearer 读凭据)
                      └─ 任意程序读取最新验证码
```

## 特性

- 服务端只依赖 Python 标准库
- 写入端与读取端使用独立 Bearer 凭据
- 原始短信正文不落盘、不写日志，只保存提取出的验证码和两个时间戳
- 验证码自动过期，默认 300 秒
- 自带部署方案：Docker Compose + Caddy 自动 HTTPS
- 包含可直接导入的 iPhone 快捷指令，以及可重新生成未签名模板的脚本
- 16 个单元测试，无第三方 Python 依赖

## 快速开始

### 1. 准备

- 一台有公网 IP 的服务器
- 一个已经解析到该服务器的域名，例如 `otp.example.com`
- 服务器开放 80/443 端口
- 安装 Docker 和 Docker Compose

### 2. 配置

```bash
git clone https://github.com/tt619252615/otp-relay.git
cd otp-relay
cp .env.example .env
python3 scripts/generate_tokens.py
```

把生成的两条 token 填进 `.env`，并修改域名：

```dotenv
OTP_DOMAIN=otp.example.com
OTP_WRITE_TOKEN=forward-...
OTP_READ_TOKEN=view-...
OTP_TTL_SECONDS=300
```

写入 token 给 iPhone 快捷指令使用，读取 token 给你的程序使用；两者保持独立，不要提交 `.env`。

### 3. 启动

```bash
docker compose up -d --build
```

Caddy 会自动申请 HTTPS 证书；`otp-relay` 只暴露在 Docker 内部网络。

### 4. 验证 API

```bash
# 健康检查（不需要鉴权）
curl -fsS https://otp.example.com/health
# {"ok":true}

# 模拟手机侧写入一条短信
curl -fsS -X POST https://otp.example.com/v1/code \
  -H "Authorization: Bearer <OTP_WRITE_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"message":"【测试】您的验证码是 123456，5分钟内有效"}'
# {"ok":true}

# 读取最新验证码
curl -fsS https://otp.example.com/v1/latest-code \
  -H "Authorization: Bearer <OTP_READ_TOKEN>"
# {"code":"123456","receivedAt":...,"expiresAt":...}
```

验证码过期后，读取结果会变为：

```json
{"code":"","receivedAt":0,"expiresAt":0}
```

## iPhone 配置

### 安装快捷指令

把仓库中的 `ios/ForwardOTP.shortcut` 传到 iPhone 并导入“快捷指令”。

首次运行会要求输入配置串，格式为：

```text
服务器地址|写入凭据
```

例如：

```text
otp.example.com|forward-xxxxxxxx
```

地址部分不带 `https://`；如果使用非标准端口，写成 `otp.example.com:8443`。快捷指令会请求：

```text
POST https://<服务器地址>/v1/code
Authorization: Bearer <写入凭据>
Content-Type: application/json

{"message":"<收到的短信正文>"}
```

### 创建“收到信息”自动化

`.shortcut` 文件不能携带个人自动化触发器，这是 iOS 的限制，需要在手机上手动创建一次自动化：

1. 打开“快捷指令” → “自动化”
2. 新建“收到信息”自动化
3. 条件建议设为“信息包含 `验证码`”，并把发件人设成实际发码号码或“任何发件人”
4. 选择“立即运行”
5. 添加“运行快捷指令”动作，选择 `转发验证码`
6. **必须把动作输入设为“快捷指令输入”或短信正文**；输入留空时快捷指令会拿到空文本，服务端返回 `{"ok":false}`
7. 保存并确认自动化开关已经打开

如果当前 iOS 版本的“收到信息”自动化不能选择已有快捷指令，可以直接在自动化里依次添加：

- 获取短信正文
- 获取 URL 内容：`POST https://<服务器地址>/v1/code`
- 请求头：`Authorization: Bearer <写入凭据>`
- JSON 请求体：`{"message": <短信正文>}`

## API

所有业务接口使用 JSON 和 Bearer 鉴权。请求头中的 `Authorization` 不要放进 URL 查询参数。

### `POST /v1/code`

请求头：

```http
Authorization: Bearer <OTP_WRITE_TOKEN>
Content-Type: application/json
```

请求体必须严格是：

```json
{"message":"原始短信正文"}
```

响应：

```json
{"ok":true}
```

如果正文中没有识别到验证码：

```json
{"ok":false}
```

识别失败不会清除之前已经收到的有效验证码。服务端不会保存或记录原始短信正文。

### `GET /v1/latest-code`

请求头：

```http
Authorization: Bearer <OTP_READ_TOKEN>
```

响应：

```json
{
  "code": "123456",
  "receivedAt": 1790000000000,
  "expiresAt": 1790000300000
}
```

时间为 Unix 毫秒。没有有效验证码时返回：

```json
{"code":"","receivedAt":0,"expiresAt":0}
```

### `GET /health`

不需要鉴权，返回：

```json
{"ok":true}
```

## 不使用 Docker

```bash
cd otp-relay
OTP_BIND=127.0.0.1 \
OTP_PORT=8787 \
OTP_WRITE_TOKEN='forward-...' \
OTP_READ_TOKEN='view-...' \
python3 server/otp_relay.py
```

生产环境需要在前面放一个 HTTPS 反向代理（Nginx、Caddy 等）。iPhone 快捷指令固定使用 `https://`。

示例执行需要 Python 3.10 或更高版本。

## 测试

```bash
python3 -m unittest discover -s tests -t . -v
```

## 快捷指令重新签名（可选）

仓库里的 `ios/ForwardOTP.shortcut` 是可直接导入的签名版本。`ios/build_shortcut.py` 可以生成未签名模板：

```bash
python3 ios/build_shortcut.py
```

生成的 `ForwardOTP.unsigned.shortcut` 需要经过 AEA1 签名后才能导入较新的 iOS。本仓库不包含 Apple 签名私钥。

## 安全与隐私

- 公网部署必须使用 HTTPS；Caddy 配置会自动申请和续签证书
- 写凭据和读凭据分开，并妥善保存；泄露后立即更换并重启服务
- 服务端只把验证码保存在内存中，TTL 到期自动清空；服务重启也会清空
- 原始短信正文仅在处理单个请求时存在于内存中，不写数据库、不写日志
- 服务使用单进程内存状态，不要用多个 worker 实例分别接收和读取请求
- 建议在反向代理层或防火墙限制来源 IP，必要时增加请求限流
- 验证码通常有业务侧有效期，本服务的 300 秒 TTL 只控制读取窗口

## 仓库结构

```text
.
├── Caddyfile
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── scripts/generate_tokens.py
├── server/otp_relay.py
├── examples/poll_latest.py
├── ios/ForwardOTP.shortcut
├── ios/build_shortcut.py
└── tests/test_otp_relay.py
```

## 来源

服务端逻辑与 iOS 快捷指令来自 WinToolbox PhoneBridge 远程验证码频道的独立提取版；已移除 Windows 接收端、固定提醒和具体业务逻辑。
