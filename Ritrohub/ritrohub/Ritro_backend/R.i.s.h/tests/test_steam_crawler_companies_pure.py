from app.services import companies, sources


def test_steam_company_entries_takes_developer_then_publisher_and_dedupes():
    lookup = {
        "developers": ["Valve", "Campo Santo"],
        "publishers": ["Valve", "Electronic Arts"],
    }
    entries = companies.steam_company_entries(lookup)
    assert [item["name"] for item in entries] == ["Valve", "Campo Santo"]
    assert [item["role"] for item in entries] == ["developer", "developer"]
    assert entries[0]["url"] == "https://store.steampowered.com/search/?developer=Valve"
    assert entries[0]["logo"] == ""


def test_steam_company_entries_uses_publisher_when_no_developer():
    entries = companies.steam_company_entries({"developers": [], "publishers": ["Devolver Digital"]})
    assert entries == [{
        "name": "Devolver Digital",
        "url": "https://store.steampowered.com/search/?publisher=Devolver+Digital",
        "logo": "",
        "role": "publisher",
    }]


def test_steam_company_entries_handles_empty_and_quotes_names():
    assert companies.steam_company_entries({}) == []
    assert companies.steam_company_entries(None) == []
    url = companies.steam_company_url("Rockstar Games", "publisher")
    assert url == "https://store.steampowered.com/search/?publisher=Rockstar+Games"


def test_source_url_key_ignores_scheme_www_and_trailing_slash():
    assert sources.source_url_key("https://www.P30Day.ir/") == sources.source_url_key("http://p30day.ir")
    assert sources.source_url_key("https://gameq.ir/") != sources.source_url_key("https://par30games.net/")
    assert sources.source_url_key("") == ""
