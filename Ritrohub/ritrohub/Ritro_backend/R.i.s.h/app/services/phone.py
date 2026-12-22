"""Phone-number normalisation, OTP helpers and SMS providers. Standard library only."""
import hashlib
import hmac
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_phone(raw: str, allowed_prefixes: tuple = ("+98",)) -> str:
    """Return E.164 (+989123456789) or raise ValueError. Persian/Arabic digits and 09…/9…/0098… forms are accepted."""
    s = re.sub(r"[\s\-().]", "", str(raw or "").translate(_DIGIT_MAP))
    if s.startswith("0098"):
        s = "+98" + s[4:]
    elif s.startswith("98") and len(s) == 12:
        s = "+" + s
    elif re.fullmatch(r"09\d{9}", s):
        s = "+98" + s[1:]
    elif re.fullmatch(r"9\d{9}", s):
        s = "+98" + s
    if not re.fullmatch(r"\+[1-9]\d{7,14}", s):
        raise ValueError("invalid phone number")
    if s.startswith("+98") and not re.fullmatch(r"\+989\d{9}", s):
        raise ValueError("invalid Iranian mobile number")
    if allowed_prefixes and not any(s.startswith(p) for p in allowed_prefixes):
        raise ValueError("this country code is not supported")
    return s


def mask_phone(phone: str) -> str:
    return phone[:-7] + "***" + phone[-4:] if phone and len(phone) > 9 else ""


def generate_code(length: int = 6) -> str:
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def hash_code(secret: str, phone: str, purpose: str, code: str) -> str:
    return hmac.new(secret.encode(), f"{phone}|{purpose}|{code}".encode(), hashlib.sha256).hexdigest()


def codes_match(expected_hash: str, secret: str, phone: str, purpose: str, code: str) -> bool:
    return hmac.compare_digest(expected_hash, hash_code(secret, phone, purpose, code.strip()))


class SmsError(Exception):
    pass


def _request(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read(65536).decode("utf-8", "replace") or "{}")
    except (urllib.error.URLError, OSError, ValueError):
        raise SmsError("provider request failed")   # never include the URL: Kavenegar puts the API key in it


def send_code(provider: str, phone: str, code: str, cfg: dict, logger=None) -> None:
    """cfg keys: kavenegar_api_key, kavenegar_template, smsir_api_key, smsir_template_id, smsir_param_name."""
    local = "0" + phone[3:] if phone.startswith("+98") else phone.lstrip("+")
    if provider == "console":            # development only: prints the code, never use in production
        if logger: logger.warning("DEV SMS to %s: code %s", mask_phone(phone), code)
        return
    if provider == "kavenegar":
        if not cfg.get("kavenegar_api_key") or not cfg.get("kavenegar_template"):
            raise SmsError("kavenegar is not configured")
        url = f"https://api.kavenegar.com/v1/{urllib.parse.quote(cfg['kavenegar_api_key'], safe='')}/verify/lookup.json?" + \
              urllib.parse.urlencode({"receptor": local, "token": code, "template": cfg["kavenegar_template"]})
        data = _request(urllib.request.Request(url, headers={"Accept": "application/json"}))
        if (data.get("return") or {}).get("status") != 200:
            raise SmsError("kavenegar rejected the request")
        return
    if provider == "smsir":
        if not cfg.get("smsir_api_key") or not cfg.get("smsir_template_id"):
            raise SmsError("sms.ir is not configured")
        body = json.dumps({"mobile": local[1:] if local.startswith("0") else local, "templateId": int(cfg["smsir_template_id"]),
                           "parameters": [{"name": cfg.get("smsir_param_name") or "CODE", "value": code}]}).encode()
        req = urllib.request.Request("https://api.sms.ir/v1/send/verify", data=body, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json", "X-API-KEY": cfg["smsir_api_key"]})
        if _request(req).get("status") != 1:
            raise SmsError("sms.ir rejected the request")
        return
    raise SmsError("unknown SMS provider")
