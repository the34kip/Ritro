from types import SimpleNamespace

import export_site_library as ex


def row(status, kind="localization", note=""):
    return SimpleNamespace(status=status, kind=kind, moderation_note=note)


def test_bot_visible_includes_approved_and_hidden_tg_posts():
    assert ex.bot_visible(row("approved"), ["localization"])
    assert ex.bot_visible(row("unpublished", note="bot_only_tg_post | hidden from site"), ["localization"])
    assert not ex.bot_visible(row("pending"), ["localization"])
    assert not ex.bot_visible(row("unpublished", note="other reason"), ["localization"])
    assert not ex.bot_visible(row("approved", kind="game"), ["localization"])
