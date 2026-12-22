#!/usr/bin/env python3
"""Pally's RitroHub admin ops CLI (inside the API container or a venv).

Two ways to reach the database:

* direct (default): opens the app's own SQLAlchemy session and calls
  ``app.services.pally_ops.dispatch`` in-process;
* token: with ``--via-token`` (or ``MANAGE_OPS_TRANSPORT=token`` and the
  ``PALLY_API_TOKEN`` environment/``--api-token`` value) it POSTs
  ``{"task": ..., "params": ...}`` to ``POST /api/pally/ops`` with
  ``Authorization: Bearer <token>``.

Examples::

    python scripts/manage_ops.py init-pally
    python scripts/manage_ops.py feedback list --status open --json
    python scripts/manage_ops.py feedback.reply '{"id": 12, "text": "رسیدگی شد", "status": "resolved"}'
    python scripts/manage_ops.py --task listings.edit-field --arg '{"id": 5, "field": "title", "value": "جدید"}'
    python scripts/manage_ops.py --via-token stats.overview --json
    python scripts/manage_ops.py files.scan-orphans --min-age-hours 24 --delete

GitHub Actions dispatches this through ``.github/workflows/manage.yml``; see
``docs/MANAGE_OPS_FA.md`` for the exact task list and examples.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import pally_ops  # noqa: E402


def _decode_b64(value: str) -> str:
    try:
        return base64.b64decode(str(value or "").encode("ascii")).decode("utf-8")
    except Exception:
        return str(value or "")


def parse_cli(argv: list[str]) -> dict:
    opts: dict = {
        "json": False, "via_token": False, "force_direct": False,
        "help": False, "list_commands": False, "from_env": False,
        "api_url": "", "api_token": "", "task": None, "arg": None,
        "as": "", "transport": "",
    }
    rest: list[str] = []
    index = 0
    takes_value = {
        "--api-url": "api_url", "--api-token": "api_token", "--task": "task",
        "--arg": "arg", "--as": "as", "--transport": "transport",
    }
    while index < len(argv):
        token = argv[index]
        if token in ("-h", "--help"):
            opts["help"] = True
        elif token == "--json":
            opts["json"] = True
        elif token in ("--via-token", "--token-mode"):
            opts["via_token"] = True
        elif token == "--direct":
            opts["force_direct"] = True
            opts["via_token"] = False
        elif token == "--list-commands":
            opts["list_commands"] = True
        elif token == "--from-env":
            opts["from_env"] = True
        elif token in takes_value:
            if index + 1 >= len(argv):
                raise pally_ops.OpsError(f"مقدار برای {token} داده نشده.")
            opts[takes_value[token]] = argv[index + 1]
            index += 1
        elif token.startswith("--") and "=" in token:
            key, _, value = token.partition("=")
            if key in takes_value:
                opts[takes_value[key]] = value
            else:
                rest.append(token)
        else:
            rest.append(token)
        index += 1
    return {"opts": opts, "rest": rest}


def _env_flag(name: str) -> bool:
    return str(os.getenv(name) or "").strip().lower() in ("1", "true", "yes", "on")


def resolve_invocation(argv: list[str]) -> dict:
    parsed = parse_cli(argv)
    opts, rest = parsed["opts"], parsed["rest"]

    if opts["from_env"]:
        raw_task = os.getenv("MANAGE_OPS_TASK_B64") and _decode_b64(os.getenv("MANAGE_OPS_TASK_B64")) \
            or os.getenv("MANAGE_OPS_TASK") or ""
        raw_arg = os.getenv("MANAGE_OPS_ARG_B64") and _decode_b64(os.getenv("MANAGE_OPS_ARG_B64")) \
            or os.getenv("MANAGE_OPS_ARG")
        if raw_task:
            opts["task"] = raw_task
        if raw_arg not in (None, ""):
            opts["arg"] = raw_arg
        if _env_flag("MANAGE_OPS_JSON"):
            opts["json"] = True
        if not opts["task"] and rest:
            opts["task"] = rest[0]
            rest = rest[1:]
        if str(os.getenv("MANAGE_OPS_TRANSPORT") or "").strip().lower() == "token":
            opts["via_token"] = True
        if os.getenv("MANAGE_OPS_AS"):
            opts["as"] = os.getenv("MANAGE_OPS_AS")
        if not opts["api_token"] and os.getenv("PALLY_API_TOKEN"):
            opts["api_token"] = os.getenv("PALLY_API_TOKEN")
        if not opts["api_url"] and os.getenv("PALLY_API_URL"):
            opts["api_url"] = os.getenv("PALLY_API_URL")

    if opts["list_commands"]:
        return {"opts": opts, "command": "", "tokens": [], "arg": None}
    if opts["help"] and not opts["task"] and not rest:
        return {"opts": opts, "command": "", "tokens": [], "arg": None}

    raw_command = opts["task"]
    tokens = list(rest)
    extra_arg = opts["arg"]
    if not raw_command:
        if not tokens:
            raise pally_ops.OpsError("دستور لازم است؛ مثلاً: manage_ops.py stats.overview")
        raw_command = tokens.pop(0)
        # Allow "feedback list" as two words when the first word is a group.
        if (len(tokens) > 0 and not str(tokens[0]).startswith("--")
                and "." not in str(raw_command) and str(raw_command) not in pally_ops.SINGLE_COMMANDS):
            candidate = f"{raw_command} {tokens[0]}"
            try:
                pally_ops.parse_task(candidate)
                raw_command = candidate
                tokens.pop(0)
            except pally_ops.OpsError:
                pass
    command = pally_ops.parse_task(raw_command)
    return {"opts": opts, "command": command, "tokens": tokens, "arg": extra_arg}


# --- transports -------------------------------------------------------------------------

def run_via_token(command: str, params: dict, *, token: str, api_url: str) -> dict:
    if not token:
        raise pally_ops.OpsError("برای حالت توکن، PALLY_API_TOKEN یا --api-token لازم است.")
    url = (api_url or "http://127.0.0.1:8000").rstrip("/") + "/api/pally/ops"
    body = json.dumps({"task": command, "params": params}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                 "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8", errors="replace"))
            detail = payload.get("detail") or payload.get("error") or ""
        except Exception:
            detail = ""
        raise pally_ops.OpsError(detail or f"API با کد {exc.code} پاسخ داد.", status=exc.code) from None
    except urllib.error.URLError as exc:
        raise pally_ops.OpsError(f"اتصال به API ممکن نشد: {getattr(exc, 'reason', exc)}", status=503) from None
    try:
        payload = json.loads(raw)
    except ValueError:
        raise pally_ops.OpsError("پاسخ API JSON معتبر نبود.", status=502) from None
    return payload.get("result") if isinstance(payload, dict) and "result" in payload else payload


def resolve_actor(db, as_name: str = ""):
    from sqlalchemy import func
    from app.models import User
    if as_name:
        user = pally_ops._resolve_user(db, as_name)
        if not user.is_active:
            raise pally_ops.OpsError("حساب انتخاب‌شده فعال نیست.", status=403)
        return user
    user = db.query(User).filter(func.lower(User.username) == "pally").first()
    if user is not None and user.is_active:
        return user
    owner = (db.query(User).filter(User.role == "owner", User.is_active.is_(True))
               .order_by(User.id.asc()).first())
    if owner is not None:
        return owner
    return (db.query(User).filter(User.role == "admin", User.is_active.is_(True))
              .order_by(User.id.asc()).first())


def run_direct(command: str, params: dict, *, as_name: str = "") -> dict:
    from app.db.session import SessionLocal
    db = SessionLocal()
    try:
        actor = resolve_actor(db, as_name)
        return pally_ops.dispatch(db, actor, command, params)
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        raise
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in argv
    command = ""
    try:
        invocation = resolve_invocation(argv)
        opts = invocation["opts"]
        json_mode = bool(opts.get("json"))
        if opts.get("list_commands"):
            lines = [f"{key}\t{spec.get('help', '')}" for key, spec in sorted(pally_ops.COMMAND_SPECS.items())]
            print("\n".join(lines))
            return 0
        if opts.get("help") and not invocation.get("command"):
            print(__doc__)
            return 0
        command = invocation["command"]
        params = pally_ops.parse_params(command, invocation["tokens"], extra_arg=invocation["arg"])
        if opts.get("force_direct"):
            via_token = False
        elif opts.get("via_token"):
            via_token = True
        elif opts.get("transport"):
            via_token = str(opts["transport"]).strip().lower() == "token"
        elif str(os.getenv("MANAGE_OPS_TRANSPORT") or "").strip().lower() == "token":
            via_token = True
        else:
            via_token = False
        if via_token:
            token = opts.get("api_token") or os.getenv("PALLY_API_TOKEN") or ""
            api_url = opts.get("api_url") or os.getenv("PALLY_API_URL") or "http://127.0.0.1:8000"
            result = run_via_token(command, params, token=token, api_url=api_url)
        else:
            result = run_direct(command, params, as_name=str(opts.get("as") or ""))
    except pally_ops.OpsError as exc:
        if json_mode:
            print(json.dumps({"ok": False, "command": command, "error": exc.message,
                              "status": exc.status}, ensure_ascii=False))
        else:
            print(f"خطا: {exc.message}")
        return 1
    except Exception as exc:  # noqa: BLE001 - the CLI always prints one structured line
        message = f"{type(exc).__name__}: {exc}"
        if json_mode:
            print(json.dumps({"ok": False, "command": command, "error": message}, ensure_ascii=False))
        else:
            print("خطای غیرمنتظره: " + message)
        if _env_flag("MANAGE_OPS_DEBUG"):
            import traceback
            traceback.print_exc()
        return 1
    if json_mode:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print(pally_ops.format_result(command, result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
