"""One-time codes for two-step sign-in (TOTP, RFC 6238): the 6-digit codes that authenticator
apps such as Google Authenticator, Microsoft Authenticator, 1Password and Authy show."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

STEP = 30  # seconds each code lasts


def new_secret():
    """A random 160-bit key as 32 base32 letters, the form authenticator apps accept."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code(secret, step):
    """The 6-digit code for one 30-second step (step = unix time // 30)."""
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    start = mac[-1] & 15
    return "%06d" % ((struct.unpack(">I", mac[start:start + 4])[0] & 0x7FFFFFFF) % 1000000)


def match(secret, text, at=None, window=1):
    """The step a typed code belongs to, or None. Accepts the current code and `window` steps
    either side, so a slow typist or a phone clock that is slightly off still gets in."""
    text = "".join(str(text or "").split())
    if len(text) != 6 or not text.isdigit():
        return None
    now = int(time.time() if at is None else at) // STEP
    for step in range(now - window, now + window + 1):
        if hmac.compare_digest(code(secret, step), text):
            return step
    return None


def uri(secret, account, issuer):
    """The otpauth:// link an authenticator app reads from the QR code."""
    q = urllib.parse.quote
    return (f"otpauth://totp/{q(issuer, safe='')}:{q(account, safe='')}"
            f"?secret={secret}&issuer={q(issuer, safe='')}&algorithm=SHA1&digits=6&period={STEP}")
