"""Read-only probe of RitroHub live auth configuration and failures. Prints no secret values."""
import os, sys, json, urllib.request, urllib.error
sys.path.insert(0, "/app")

def head(t):
    print("\n== " + t + " ==")

try:
    from app.core.config import settings as s
except Exception as e:
    print("config import failed:", type(e).__name__, e)
    sys.exit(1)

head("cwd and env file")
print("cwd", os.getcwd())
for p in ("/app/.env", "/app/Ritro_backend/R.i.s.h/.env", "/.env"):
    print(p, "exists" if os.path.exists(p) else "missing")

head("env presence (names and length only)")
for k in ["GITHUB_LOGIN_ENABLED","GITHUB_CLIENT_ID","GITHUB_CLIENT_SECRET","STEAM_LOGIN_ENABLED","STEAM_API_KEY","PUBLIC_BASE_URL","COOKIE_SECURE","PASSWORD_LOGIN_ENABLED","OAUTH_FIRST_LOGIN_REQUIRED","EMAIL_VERIFICATION_REQUIRED","SMTP_HOST","GOOGLE_LOGIN_ENABLED","SECRET_KEY"]:
    v = os.environ.get(k)
    state = "unset" if v is None else ("empty" if v.strip() == "" else "set")
    print(k, state, "len=" + str(len(v.strip())) if state == "set" else "")

head("settings")
def rep(name, value):
    print(name, value)
rep("github_login_enabled", s.github_login_enabled)
cid = (s.github_client_id or "").strip()
rep("github_client_id_present", bool(cid))
rep("github_client_id_len", len(cid))
rep("github_client_id_placeholder", ("REPLACE" in cid.upper()) or ("YOUR" in cid.upper()))
rep("github_client_id_shape_ok_20hex", len(cid) == 20 and all(c in "0123456789abcdef" for c in cid.lower()))
sec = (s.github_client_secret or "").strip()
rep("github_client_secret_present", bool(sec))
rep("github_client_secret_len", len(sec))
rep("github_client_secret_placeholder", ("REPLACE" in sec.upper()) or ("YOUR" in sec.upper()))
rep("github_secret_shape_ok_40hex", len(sec) == 40 and all(c in "0123456789abcdef" for c in sec.lower()))
rep("steam_login_enabled", s.steam_login_enabled)
sk = (s.steam_api_key or "").strip()
rep("steam_api_key_present", bool(sk))
rep("steam_api_key_len", len(sk))
rep("steam_api_key_shape_ok_32hex", len(sk) == 32 and all(c in "0123456789abcdef" for c in sk.lower()))
rep("steam_api_key_placeholder", ("REPLACE" in sk.upper()) or ("YOUR" in sk.upper()))
rep("public_base_url", s.public_base_url)
rep("cookie_secure", s.cookie_secure)
rep("password_login_enabled", s.password_login_enabled)
rep("oauth_first_login_required", s.oauth_first_login_required)
rep("email_verification_required", s.email_verification_required)
rep("google_login_enabled", s.google_login_enabled)
rep("secret_key_len", len(s.secret_key or ""))
rep("secret_key_is_default", (s.secret_key or "").startswith("development-only"))

head("in-process auth options")
from fastapi.testclient import TestClient
try:
    from app.main import app
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/api/auth/options", follow_redirects=False)
    print("options", r.status_code, r.text[:300])
    for prov in ("github", "steam"):
        r = c.get(f"/api/auth/{prov}/login", follow_redirects=False)
        print(prov, "login status", r.status_code)
        print(prov, "location", (r.headers.get("location") or "")[:500])
        print(prov, "set-cookie names", [x.split("=")[0] for x in r.headers.get_list("set-cookie")] if hasattr(r.headers, "get_list") else r.headers.get("set-cookie", "")[:120])
        loc = r.headers.get("location") or ""
        if "github.com/login/oauth/authorize" in loc:
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(loc).query)
            print("github redirect_uri", q.get("redirect_uri"))
            print("github client_id prefix", (q.get("client_id") or [""])[0][:4] + "...")
            print("github scope", q.get("scope"))
        if "steamcommunity.com/openid/login" in loc:
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(loc).query)
            print("steam openid.return_to", q.get("openid.return_to"))
            print("steam openid.realm", q.get("openid.realm"))
except Exception as e:
    import traceback; traceback.print_exc()

head("live endpoints from container")
for url in ("http://127.0.0.1:8000/api/auth/options", "http://127.0.0.1:8010/api/auth/options", "https://ritrohub.ir/api/auth/options", "https://ritrohub.ir/api/health"):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = resp.read(300).decode("utf-8", "replace")
            print(url, resp.status, body)
    except urllib.error.HTTPError as e:
        print(url, "HTTP", e.code, e.read(200).decode("utf-8", "replace"))
    except Exception as e:
        print(url, "ERR", type(e).__name__, str(e)[:160])

head("recent auth audit rows")
try:
    from sqlalchemy import text
    from app.db.session import SessionLocal
    db = SessionLocal()
    cols = [r[0] for r in db.execute(text("select column_name from information_schema.columns where table_name='audit_log' order by ordinal_position")).all()] if db.bind.dialect.name == "postgresql" else []
    print("audit_log columns", cols)
    q = text("select * from audit_log where action like 'auth.%' or action like 'login.%' or action like 'signup.%' or action like 'security.%' order by id desc limit 60")
    try:
        rows = db.execute(q).mappings().all()
    except Exception:
        db.rollback()
        rows = db.execute(text("select id, user_id, action, detail, created_at from audit_log order by id desc limit 2000")).mappings().all()
        rows = [r for r in rows if str(r.get("action", "")).startswith(("auth.", "login.", "signup.", "security."))][:60]
    for r in rows:
        d = {k: (str(v)[:300] if v is not None else None) for k, v in dict(r).items() if k in ("id", "user_id", "actor_user_id", "action", "detail", "created_at", "ip", "path", "provider", "method", "status")}
        print(json.dumps(d, ensure_ascii=False, default=str))
    print("auth_flows recent", db.execute(text("select count(*) from auth_flows")).scalar())
    try:
        for r in db.execute(text("select provider, mode, ip, device_id, created_at, used_at from auth_flows order by id desc limit 12")).mappings().all():
            print("flow", json.dumps({k: str(v)[:80] for k, v in dict(r).items()}, default=str))
    except Exception as e:
        print("flows err", e)
    db.close()
except Exception as e:
    import traceback; traceback.print_exc()
