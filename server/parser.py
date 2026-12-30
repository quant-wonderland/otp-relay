"""Extract a numeric code that the message explicitly labels as a code."""

import re

KEYWORD = (
    r"(?:验证码|校验码|动态码|确认码|安全码|认证码|随机码"
    r"|动态密码|动态口令|短信密码|短信口令|一次性密码"
    r"|(?<![a-z0-9_])(?:otp|code|passcode|one[- ]time\s+password)(?![a-z0-9_]))"
)
# The lookarounds keep long numbers whole and skip dates such as 2026-12-30.
CODE = r"(?<!\d)(?<!\d[-/])([0-9]{4,10})(?!\d|[-/]\d|年)"
OPENING = r"\[【(（<《「\"'“”‘’"
CLOSING = r"\]】)）>》」\"'“”‘’"
# Plain words between a code and its label. Punctuation or digits end the phrase.
WORDS = r"[^\d,，.。;；:：!！?？()（）【】\[\]\n]"
# A remark such as "(5分钟内有效)". It must not swallow a code in brackets.
REMARK = r"(?:[(（](?:(?!\d{4})[^()（）\n]){1,20}[)）])?"

# "123456 是您的登录验证码", "123456 is your login code", "123456（登录验证码）"
CODE_THEN_LABEL = re.compile(
    rf"{CODE}[\s{CLOSING}]{{0,4}}"
    rf"(?:[是为]\s*(?:(?:您|你|本次|此次){WORDS}{{0,16}}?)?"
    rf"|is\s+(?:your|the)\s{WORDS}{{0,30}}?"
    rf"|[(（]{WORDS}{{0,16}}?)"
    rf"{KEYWORD}",
    re.IGNORECASE,
)
# "验证码: 123456", "验证码(5分钟内有效)为“123456”", "【登录验证码】123456"
LABEL_THEN_CODE = re.compile(
    rf"{KEYWORD}{REMARK}(?:[\s:：=\-{OPENING}{CLOSING}]|\bis\b|为|是|如下){{0,24}}{CODE}",
    re.IGNORECASE,
)
# "123456 验证码", "123456: your code"
CODE_NEXT_TO_LABEL = re.compile(
    rf"{CODE}[\s:：\-{CLOSING}]{{0,24}}(?:(?:您|你)的\s*|your\s+)?{KEYWORD}",
    re.IGNORECASE,
)
# The most explicit wording wins when a message contains several numbers.
PATTERNS = (CODE_THEN_LABEL, LABEL_THEN_CODE, CODE_NEXT_TO_LABEL)


def extract_code(message: str) -> str | None:
    for pattern in PATTERNS:
        match = pattern.search(message)
        if match:
            return match.group(1)
    return None
