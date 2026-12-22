"""Pure tests for Pally's admin ops toolkit (manage_ops / /api/pally/ops).

No database server, no network. One sqlite in-memory test covers init-pally against the
real SQLAlchemy models. Runs under pytest or directly:
``python tests/test_pally_ops_pure.py``.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import pally_ops  # noqa: E402


def _load_cli():
    path = ROOT / "scripts" / "manage_ops.py"
    spec = importlib.util.spec_from_file_location("manage_ops_cli", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_parse_task_accepts_dotted_spaced_and_aliases():
    assert pally_ops.parse_task("feedback.list") == "feedback.list"
    assert pally_ops.parse_task("feedback list") == "feedback.list"
    assert pally_ops.parse_task("autoimport map") == "auto-import.map"
    assert pally_ops.parse_task("auto-import preview") == "auto-import.preview"
    assert pally_ops.parse_task("stats") == "stats.overview"
    assert pally_ops.parse_task("init-pally") == "init-pally"
    assert pally_ops.parse_task("listings edit-field") == "listings.edit-field"
    assert pally_ops.parse_task("listings.edit") == "listings.edit-field"
    for key in pally_ops.COMMAND_SPECS:
        assert pally_ops.parse_task(key) == key
    for bad in ("", "nope.nothing", "feedback"):
        try:
            pally_ops.parse_task(bad)
        except pally_ops.OpsError:
            pass
        else:
            raise AssertionError(f"expected OpsError for {bad!r}")


def test_parse_params_positionals_flags_and_json_arg():
    params = pally_ops.parse_params("feedback.reply", ["12", "متن پاسخ", "resolved"])
    assert params == {"id": "12", "text": "متن پاسخ", "status": "resolved"}

    params = pally_ops.parse_params("feedback.list", ["--status", "all", "--limit=5", "kind=request"])
    assert params == {"status": "all", "limit": "5", "kind": "request"}

    params = pally_ops.parse_params(
        "listings.edit-field", [],
        extra_arg='{"id": 5, "field": "tags", "value": ["Action", "FPS"]}')
    assert params["id"] == 5 and params["field"] == "tags"
    assert params["value"] == ["Action", "FPS"]

    params = pally_ops.parse_params("listings.show", [], extra_arg="42")
    assert params["id"] == 42

    params = pally_ops.parse_params("submissions.approve", ["7", "تایید شد"])
    assert params["id"] == "7" and params["note"] == "تایید شد"

    params = pally_ops.parse_params("files.scan-orphans", ["--delete", "--min-age-hours=48"])
    assert params["delete"] is True and params["min_age_hours"] == "48"


def test_field_coercion_and_whitelist():
    assert pally_ops.validate_edit_field("category") == "kind"
    assert pally_ops.validate_edit_field("download-parts") == "download_parts"
    try:
        pally_ops.validate_edit_field("status")
    except pally_ops.OpsError:
        pass
    else:
        raise AssertionError("status must not be editable via edit-field")

    assert pally_ops.coerce_field_value("tags", '["Action", "FPS"]') == ["Action", "FPS"]
    assert pally_ops.coerce_field_value("tags", "Action, FPS") == ["Action", "FPS"]
    assert pally_ops.coerce_field_value("source_ids", "[1,2,3]") == [1, 2, 3]
    assert pally_ops.coerce_field_value("ai_declared", "true") is True
    assert pally_ops.coerce_field_value("game_listing_id", "null") is None
    assert pally_ops.coerce_field_value("kind", " GAME ") == "game"


def test_safe_data_path_and_move_helpers(tmp_path):
    safe = pally_ops.safe_data_path("downloads/thing.zip", root=tmp_path)
    assert safe == (tmp_path / "data" / "downloads" / "thing.zip").resolve()
    for bad in ("../outside", "/etc/passwd", "", "."):
        try:
            pally_ops.safe_data_path(bad, root=tmp_path)
        except pally_ops.OpsError:
            pass
        else:
            raise AssertionError(f"path should be refused: {bad!r}")
    src = tmp_path / "data" / "downloads" / "old.zip"
    src.parent.mkdir(parents=True)
    src.write_bytes(b"abc")
    assert pally_ops._public_data_url(src, tmp_path) == "/data/downloads/old.zip"
    # recursive replacement helper counts exact matches only
    value = {"a": "/data/downloads/old.zip", "b": ["/data/downloads/old.zip", "other"]}
    assert pally_ops._count_in_value(value, "/data/downloads/old.zip") == 2
    replaced, changed = pally_ops._replace_in_value(value, "/data/downloads/old.zip", "/data/downloads/new.zip")
    assert changed == 2 and replaced["a"].endswith("new.zip") and "other" in replaced["b"]


def test_ops_scope_is_explicit_and_not_default():
    from app.services import api_tokens
    assert api_tokens.OPS_SCOPE == "ops"
    assert "ops" not in api_tokens.ALL_SCOPES
    assert "ops" not in api_tokens.DEFAULT_SCOPES
    assert api_tokens.normalize_scopes(None) == list(api_tokens.DEFAULT_SCOPES)
    assert "ops" not in api_tokens.normalize_scopes(["read", "comment"])
    assert api_tokens.normalize_scopes(["ops"]) == ["ops"]
    assert api_tokens.normalize_scopes(["ops", "read"]) == ["ops", "read"]

    class Row:
        def __init__(self, scopes):
            self.scopes = scopes

    assert api_tokens.has_scope(Row(["ops", "read"]), "ops") is True
    assert api_tokens.has_scope(Row(["read"]), "ops") is False
    assert api_tokens.has_scope(None, "ops") is False


def test_authorize_ops_token_guard():
    class User:
        def __init__(self, role="admin", active=True):
            self.role = role
            self.is_active = active

    class Row:
        def __init__(self, scopes):
            self.scopes = scopes

    pally_ops.authorize_ops_token(User("admin"), Row(["ops", "read"]))
    pally_ops.authorize_ops_token(User("owner"), Row(["ops"]))
    for user, row in (
        (User("admin"), Row(["read"])),
        (User("member"), Row(["ops"])),
        (User("admin", active=False), Row(["ops"])),
        (None, Row(["ops"])),
        (User("admin"), None),
    ):
        try:
            pally_ops.authorize_ops_token(user, row)
        except pally_ops.OpsError:
            pass
        else:
            raise AssertionError("token/user pair should be refused")


def test_init_pally_creates_admin_capabilities_and_token():
    from app.services import api_tokens
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.base import Base
    from app.models import AdminCapability, ApiToken, User
    from app.services.roles import CAPABILITY_KEYS

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with Session() as db:
            result = pally_ops.dispatch(db, None, "init-pally", {})
            assert result["ok"] is True and result["created"] is True
            user = db.query(User).filter(User.username == "pally").one()
            assert user.role == "admin"
            assert user.email is None and user.password_hash is None
            assert user.is_active is True
            caps = db.query(AdminCapability).filter(AdminCapability.user_id == user.id).all()
            assert {row.capability for row in caps if row.enabled} == set(CAPABILITY_KEYS)

            raw = result["api_token"]
            assert isinstance(raw, str) and len(raw) >= 32
            token_row = api_tokens.lookup(db, raw)
            assert token_row is not None and token_row.user_id == user.id
            assert api_tokens.has_scope(token_row, api_tokens.OPS_SCOPE)
            assert "ops" in token_row.scopes and "read" in token_row.scopes
            assert result["store_as"] == "PALLY_API_TOKEN"

            # Second init-pally reuses the account and rotates the same-named token.
            second = pally_ops.dispatch(db, user, "init-pally", {})
            assert second["created"] is False
            assert second["api_token"] != raw
            assert api_tokens.lookup(db, raw) is None
            assert api_tokens.lookup(db, second["api_token"]) is not None
            assert db.query(User).filter(User.username == "pally").count() == 1
            active = [row for row in db.query(ApiToken).filter(ApiToken.user_id == user.id).all()
                      if api_tokens.status_of(row) == "active"]
            assert len(active) == 1

            # ensure-pally --no-token does not create another token
            before = db.query(ApiToken).count()
            ensured = pally_ops.dispatch(db, user, "ensure-pally", {"no_token": True})
            assert ensured["ok"] is True and "api_token" not in ensured
            assert db.query(ApiToken).count() == before
    finally:
        engine.dispose()


def test_format_result_text_shapes():
    text = pally_ops.format_result("stats.overview", {
        "counts": {"users": 3, "users_active": 2, "listings": 7,
                   "listings_by_status": {"approved": 5, "pending": 2}},
        "pending": {"listings_pending": 2, "feedback_open": 1},
        "disk": {"used": "1.0 GB", "total": "10.0 GB", "used_percent": 10.0, "free": "9.0 GB"},
        "pally": {"user": {"username": "pally"}, "active_tokens": 1},
    })
    assert "کاربران: 3" in text and "دیسک" in text and "pally" in text
    listing_text = pally_ops.format_result("listings.list", {
        "count": 1, "items": [{"id": 4, "title": "Deadlock", "status": "pending", "kind": "game"}],
    })
    assert "#4" in listing_text and "Deadlock" in listing_text
    init_text = pally_ops.format_result("init-pally", {
        "user": {"id": 9, "role": "admin"}, "created": True, "api_token": "SECRET_TOKEN",
    })
    assert "SECRET_TOKEN" in init_text and "PALLY_API_TOKEN" in init_text


def test_cli_resolve_invocation():
    cli = _load_cli()
    inv = cli.resolve_invocation(["feedback", "list", "--status", "all", "--json"])
    assert inv["command"] == "feedback.list" and inv["opts"]["json"] is True
    assert inv["tokens"] == ["--status", "all"]
    inv = cli.resolve_invocation(["--task", "listings.edit-field", "--arg", '{"id": 2, "field": "title", "value": "x"}', "--json"])
    assert inv["command"] == "listings.edit-field"
    assert json.loads(inv["arg"])["field"] == "title"
    inv = cli.resolve_invocation(["--via-token", "--api-token", "tok", "stats.overview"])
    assert inv["command"] == "stats.overview" and inv["opts"]["via_token"] is True
    assert inv["opts"]["api_token"] == "tok"


def test_router_workflow_docs_are_wired():
    main_py = (ROOT / "app/main.py").read_text(encoding="utf-8")
    assert "pally_ops" in main_py and "include_router(pally_ops.router)" in main_py
    router = (ROOT / "app/api/pally_ops.py").read_text(encoding="utf-8")
    assert "/api/pally/ops" in router and "authorize_ops_token" in router
    assert "OPS_SCOPE" in (ROOT / "app/services/api_tokens.py").read_text(encoding="utf-8")

    docs = (ROOT / "docs/MANAGE_OPS_FA.md").read_text(encoding="utf-8")
    for key in pally_ops.COMMAND_SPECS:
        assert key in docs, f"docs missing command {key}"
    for needle in ("PALLY_API_TOKEN", "init-pally", "ensure-pally", "manage.yml"):
        assert needle in docs

    workflow = None
    for base in [ROOT, *ROOT.parents]:
        for rel in (".github/workflows/manage.yml", "deploy/manage.yml"):
            candidate = base / rel
            if candidate.exists():
                workflow = candidate
                break
        if workflow is not None:
            break
    assert workflow is not None, "manage.yml not found near repo"
    text = workflow.read_text(encoding="utf-8")
    for needle in ("workflow_dispatch", "manage_ops.py", "PALLY_API_TOKEN", "docker exec", "ssh"):
        assert needle in text, f"manage.yml missing {needle}"
