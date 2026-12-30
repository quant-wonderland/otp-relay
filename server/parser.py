"""Extract a numeric code next to a recognizable keyword."""

import re

KEYWORD = (
    r"(?:验证码|校验码|动态码|确认码|安全码"
    r"|(?<![a-z0-9_])(?:otp|code)(?![a-z0-9_]))"
)
CODE_DIGITS = r"(?<!\d)([0-9]{4,10})(?!\d)"
CODE_AFTER_KEYWORD = re.compile(
    rf"{KEYWORD}(?:[\s:：=【\[(（-]|\bis\b|为|是|如下){{0,24}}{CODE_DIGITS}",
    re.IGNORECASE,
)
CODE_BEFORE_KEYWORD = re.compile(
    rf"{CODE_DIGITS}[\s\]】)）:：-]{{0,24}}"
    rf"(?:(?:是|为)?\s*(?:您|你)的\s*|(?:is\s+)?your\s+|[是为]\s*|is\s+)?"
    rf"{KEYWORD}",
    re.IGNORECASE,
)


def extract_code(message: str) -> str | None:
    for pattern in (CODE_AFTER_KEYWORD, CODE_BEFORE_KEYWORD):
        match = pattern.search(message)
        if match:
            return match.group(1)
    return None
