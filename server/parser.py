"""Extract a numeric code that the message explicitly labels as a code.

A wrong number can lock an account, so unclear wording returns no code.
"""

import re

KEYWORD = (
    r"(?:验证码|校验码|动态码|确认码|安全码|认证码|随机码"
    r"|动态密码|动态口令|短信密码|短信口令|一次性密码"
    r"|(?<![a-z0-9_])(?<!zip )(?<!postal )(?<!error )"
    r"(?:otp|code|passcode|one[- ]time\s+password)(?![a-z0-9_]))"
)
# The lookarounds skip parts of longer numbers, dates and mixed codes like 1234AB.
CODE = (
    r"(?<![\da-z])(?<!\d[-/])([0-9]{4,10})" r"(?![\da-z]|年|-\d{4}|[-/.]\d{1,2}[-/.]\d)"
)
OPENING = r"\[【(（<《「\"'“”‘’"
CLOSING = r"\]】)）>》」\"'“”‘’"
CLAUSE_END = r"(?=[\s,，.。;；!！]|$)"
# Free text inside one phrase. Spaces are allowed only next to Latin words.
PHRASE = r"(?:[^\s\d,，.。;；:：!！?？()（）【】\[\]]|(?<=[a-z])[ ]|[ ](?=[a-z]))"
# Words that may qualify a bracketed label, as in "123456（VPN登录验证码）".
# A closed list, because "95588（请勿泄露验证码）" has the same shape.
QUALIFIER = (
    r"(?:您的?|本次|的|登录|登陆|短信|动态|手机|安全|身份"
    r"|(?:your|vpn|sms|login|security|verification)[ ]?)"
)
# A remark such as "(5分钟内有效)". It must not swallow a code in brackets.
REMARK = r"(?:[(（](?:(?!\d{4})[^()（）\n]){1,20}[)）])?"

# "123456 是您的登录验证码", "123456 is your login code", "123456（登录验证码）"
# The label must not introduce the next number: "10086 is your ID, code is 123456".
CODE_THEN_LABEL = re.compile(
    rf"{CODE}[\s{CLOSING}]{{0,4}}"
    rf"(?:(?:是|为)\s*{KEYWORD}"
    rf"|(?:是\s*(?:您|你|本次|此次)|为\s*(?:您的|你的|您?本次|您?此次)){PHRASE}{{0,16}}?{KEYWORD}"
    rf"|(?:is|as)\s+(?:your|the)\s{PHRASE}{{0,30}}?{KEYWORD}"
    rf"|[(（]{QUALIFIER}{{0,5}}{KEYWORD}\s*[)）,，])"
    rf"(?!\s*(?:is\b|是|为|[:：])\s*\d)",
    re.IGNORECASE,
)
# "验证码: 123456", "验证码(5分钟内有效)为“123456”"
# "请勿泄露验证码 95588" is a warning followed by a hotline, not a code.
LABEL_THEN_CODE = re.compile(
    rf"(?<!泄露)(?<!透露)(?<!告知){KEYWORD}{REMARK}"
    rf"(?:[\s:：=\-{OPENING}]|\bis\b|为|是|如下){{0,24}}{CODE}",
    re.IGNORECASE,
)
# "【登录验证码】123456"
HEADING_THEN_CODE = re.compile(
    rf"[\[【]{QUALIFIER}{{0,5}}{KEYWORD}[\]】]\s*{CODE}{CLAUSE_END}",
    re.IGNORECASE,
)
# "123456 验证码", "123456: your code"
CODE_NEXT_TO_LABEL = re.compile(
    rf"{CODE}[\s:：\-{CLOSING}]{{0,24}}(?:(?:您|你)的\s*|your\s+)?{KEYWORD}{CLAUSE_END}",
    re.IGNORECASE,
)
PATTERNS = (CODE_THEN_LABEL, LABEL_THEN_CODE, HEADING_THEN_CODE, CODE_NEXT_TO_LABEL)


def extract_code(message: str) -> str | None:
    for pattern in PATTERNS:
        match = pattern.search(message)
        if match:
            return match.group(1)
    return None
