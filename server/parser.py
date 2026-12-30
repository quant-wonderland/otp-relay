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
FILLER = rf"[\s:：=\-{OPENING}]|\bis\b|为|是|如下"
CLAUSE_END = r"(?=[\s,，.。;；!！]|$)"
# After a label that follows its code. "验证码接收手机" is a different noun.
LABEL_END = r"(?=\W|\d|请|切|勿|有效|$)"
# Free text inside one phrase. Spaces are allowed only next to Latin words.
PHRASE = r"(?:[^\s\d,，.。;；:：!！?？()（）【】\[\]勿]|(?<=[a-z])[ ]|[ ](?=[a-z]))"
# Words that may qualify a bracketed label, as in "123456（VPN登录验证码）".
# A closed list, because "95588（请勿泄露验证码）" has the same shape.
QUALIFIER = (
    r"(?:您的?|本次|的|登录|登陆|短信|动态|手机|安全|身份"
    r"|(?:your|vpn|sms|login|security|verification)[ ]?)"
)
# A remark such as "(5分钟内有效)". It must not swallow a code in brackets.
REMARK = r"(?:[(（](?:(?!\d{4})[^()（）\n]){1,20}[)）])?"

# "请勿泄露您的验证码 95588" ends with a hotline. Such text is dropped first.
WARNING_WITH_HOTLINE = re.compile(
    rf"(?:勿|不要|保管)[^\d,，.。;；:：!！\n]{{0,20}}{KEYWORD}\s+"
    r"(?:95\d{3}|1[0-2]\d{3}|[48]00\d{7})(?!\d)",
    re.IGNORECASE,
)
# "验证码: 123456", "验证码(5分钟内有效)为“123456”", "code is 123456"
LABEL_IS_CODE = re.compile(
    rf"{KEYWORD}{REMARK}[\s{CLOSING}]{{0,3}}(?:[:：=为是]|\bis\b|如下)"
    rf"(?:{FILLER}){{0,24}}{CODE}",
    re.IGNORECASE,
)
# "123456 是您的登录验证码", "123456 is your login code"
# A label right before another number belongs to that number instead.
CODE_IS_LABEL = re.compile(
    rf"{CODE}[\s{CLOSING}]{{0,4}}"
    rf"(?:(?:是|为|\bis\b)\s*"
    rf"|(?:是\s*(?:您|你|本次|此次)|为\s*(?:您的|你的|您?本次|您?此次)){PHRASE}{{0,16}}?\s*"
    rf"|\b(?:is|as)\s+(?:your|the)\s{PHRASE}{{0,30}}?)"
    rf"{KEYWORD}{LABEL_END}(?!\s*(?:(?:is\b|[是为:：\-])\s*)?{CODE})",
    re.IGNORECASE,
)
# "验证码 123456", "验证码“123456”"
LABEL_THEN_CODE = re.compile(
    rf"{KEYWORD}{REMARK}(?:{FILLER}){{0,24}}{CODE}", re.IGNORECASE
)
# "123456（登录验证码）"
CODE_WITH_REMARK = re.compile(
    rf"{CODE}\s*[(（]{QUALIFIER}{{0,5}}{KEYWORD}\s*[)）,，]", re.IGNORECASE
)
# "【登录验证码】123456"
HEADING_THEN_CODE = re.compile(
    rf"[\[【]{QUALIFIER}{{0,5}}{KEYWORD}[\]】]\s*{CODE}{CLAUSE_END}",
    re.IGNORECASE,
)
# "123456 验证码", "123456: your code"
CODE_NEXT_TO_LABEL = re.compile(
    rf"{CODE}[\s:：\-{CLOSING}]{{0,24}}(?:(?:您|你)的\s*|your\s+)?"
    rf"{KEYWORD}(?=\W|$)",
    re.IGNORECASE,
)
# The clearest wording comes first. Later patterns only fill in when it is absent.
PATTERNS = (
    LABEL_IS_CODE,
    CODE_IS_LABEL,
    LABEL_THEN_CODE,
    CODE_WITH_REMARK,
    HEADING_THEN_CODE,
    CODE_NEXT_TO_LABEL,
)


def extract_code(message: str) -> str | None:
    message = WARNING_WITH_HOTLINE.sub(" ", message)
    labelled = {
        match.group(1)
        for pattern in (LABEL_IS_CODE, LABEL_THEN_CODE)
        for match in pattern.finditer(message)
    }
    if len(labelled) > 1:
        # Two labels name different numbers, so any choice would be a guess.
        return None
    for pattern in PATTERNS:
        match = pattern.search(message)
        if match:
            return match.group(1)
    return None
