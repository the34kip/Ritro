from pathlib import Path
import hashlib
import asyncio
import pytest
from app.sources.base import SourceNotSupported
from app.sources.catalog_only import CatalogOnlyAdapter
from app.sources.registry import build_default_registry
from app.sources.ritro_storage import RitroStorageAdapter
from app.sources.selection import choose_release


def test_registry_is_explicit_about_unverified_sources(tmp_path):
    registry = build_default_registry(tmp_path)
    assert set(registry) == {"steam", "ritro_storage", "gameup", "p30day", "pnegar"}
    assert registry["steam"].capabilities.resolve_download is False
    assert registry["gameup"].capabilities.search is False
    assert registry["p30day"].capabilities.search is True
    assert registry["p30day"].capabilities.resolve_download is False
    assert registry["pnegar"].capabilities.resolve_download is False

def test_catalog_only_never_invents_download_url():
    adapter = CatalogOnlyAdapter("pnegar", "https://pnegar.ir/")
    data = asyncio.run(adapter.fetch_metadata("localization-123"))
    assert data["distribution"] == "reference_only"
    assert "download_url" not in data
    with pytest.raises(SourceNotSupported):
        asyncio.run(adapter.resolve_download("localization-123"))


def test_storage_adapter_confines_paths_and_verifies_sha(tmp_path):
    root = tmp_path / "storage"
    root.mkdir()
    payload = b"ritro-stage235"
    (root / "file.bin").write_bytes(payload)
    adapter = RitroStorageAdapter(root)
    result = adapter.resolve_approved_file("file.bin", hashlib.sha256(payload).hexdigest())
    assert result["verified"] is True
    with pytest.raises(ValueError, match="Path traversal"):
        adapter.resolve_approved_file("../outside.bin", "0" * 64)
    with pytest.raises(ValueError, match="checksum"):
        adapter.resolve_approved_file("file.bin", "0" * 64)


def test_selection_requires_all_safety_gates():
    valid = {"source_id":"ritro_storage", "authorization_status":"approved", "availability":"available", "checksum_status":"verified", "compatibility_status":"compatible", "target_version":"1.0", "priority":1}
    denied = dict(valid, authorization_status="unknown")
    incompatible = dict(valid, compatibility_status="incompatible")
    assert choose_release([denied, incompatible]) is None
    assert choose_release([valid], target_version="1.0") == valid
    assert choose_release([valid], target_version="2.0") is None


def test_p30day_adapter_searches_only_owner_confirmed_catalog_matches():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.base import Base
    from app.models import SteamCatalogGame, SteamCatalogMatch
    from app.sources.p30day import P30DayCatalogAdapter
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        game = SteamCatalogGame(appid=570, name="Dota 2", slug="dota-2-570", steam_url="https://store.steampowered.com/app/570/")
        db.add(game); db.flush()
        db.add(SteamCatalogMatch(steam_appid=570, source_post_id=9001, source_title="دانلود Dota 2", source_url="https://www.p30day.ir/post/9001", match_score=94, status="confirmed"))
        db.add(SteamCatalogMatch(steam_appid=570, source_post_id=9002, source_title="Unconfirmed Dota 2", source_url="https://www.p30day.ir/post/9002", match_score=92, status="pending"))
        db.commit()
        result = asyncio.run(P30DayCatalogAdapter(db).search("Dota 2"))
        assert result.status == "reference_only"
        assert len(result.items) == 1
        assert result.items[0]["match_score"] == 94
        assert result.items[0]["distribution"] == "reference_only"
    engine.dispose()


def test_selection_orders_official_source_before_manual_priority():
    official = {"source_id": "steam", "authorization_status": "approved", "availability": "available",
        "checksum_status": "verified", "compatibility_status": "compatible", "target_version": "any",
        "priority": 90, "official_source": True, "source_health": "healthy", "file_size": 500}
    community = {"source_id": "ritro_storage", "authorization_status": "approved", "availability": "available",
        "checksum_status": "verified", "compatibility_status": "compatible", "target_version": "any",
        "priority": 0, "official_source": False, "source_health": "healthy", "file_size": 100}
    assert choose_release([community, official], preferred_source="ritro_storage") == official
