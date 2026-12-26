"""Shared local filters for sensitive content."""

import re

SECRET = re.compile(
    r"密码|密钥|令牌|cookie|token\s*[:=]|password|api.?key|secret|sk-[\w-]{10}|gh[pousr]_|私钥|不要记|临时会话",
    re.I,
)

PRIVATE = re.compile(
    r"身份证|手机号|银行卡|验证码|口令|凭证|私密|保密|authorization|bearer\s|https?://|[\w.-]+@[\w.-]+|(?<!\d)1[3-9]\d{9}(?!\d)|[a-zA-Z0-9_-]{32,}",
    re.I,
)
