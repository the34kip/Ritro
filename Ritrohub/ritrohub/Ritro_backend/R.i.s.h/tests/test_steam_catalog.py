from app.api.steam_catalog import _slug, _norm


def test_steam_catalog_slug_is_stable_and_appid_disambiguates_titles():
    assert _slug('Half-Life 2', 220) == 'half-life-2-220'
    assert _slug('Half-Life 2', 999) == 'half-life-2-999'
    assert _slug('東京', 123) == 'steam-game-123'


def test_steam_catalog_normalization_matches_punctuation_and_case():
    assert _norm('A Game: Deluxe Edition') == _norm('a-game deluxe edition')


def test_p30day_title_matching_handles_persian_download_prefix_and_subtitle():
    from app.api.steam_catalog import _clean_source_title, _match_score
    assert "Hades II" in _clean_source_title("دانلود بازی Hades II کامپیوتر")
    assert _match_score("دانلود بازی Hades II کامپیوتر", "Hades II") == 100


def test_p30day_match_rejects_weak_single_token_overlap():
    from app.api.steam_catalog import _match_score
    assert _match_score("دانلود بازی The Last of Us", "The Last") == 0


def test_steam_catalog_payload_includes_enrichment_fields():
    from app.api.steam_catalog import _payload
    from app.models import SteamCatalogGame
    game = SteamCatalogGame(appid=123, name="Example", slug="example-123", steam_type="game")
    payload = _payload(game)
    assert payload["steam_type"] == "game"
    assert payload["steam_metadata_checked_at"] is None


def test_steam_metadata_endpoint_is_registered():
    from app.api.steam_catalog import router
    paths = {route.path for route in router.routes}
    assert "/api/admin/steam-catalog/{appid}/enrich" in paths
    assert "/api/admin/steam-catalog/p30day-reset" in paths


def test_p30day_matching_supports_persian_titles_and_arabic_letter_variants():
    from app.api.steam_catalog import _match_score, _norm
    assert _norm("ك") == _norm("ک")
    assert _norm("ي") == _norm("ی")
    assert _match_score("دانلود بازی هیتمن ۳", "هیتمن ۳") == 100


def test_p30day_token_matching_handles_persian_subtitle():
    from app.api.steam_catalog import _match_score
    assert _match_score("دانلود بازی هیتمن ۳: قرارداد", "هیتمن ۳") >= 82
