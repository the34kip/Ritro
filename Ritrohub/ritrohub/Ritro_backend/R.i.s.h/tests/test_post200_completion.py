import io, json, time, zipfile
from app.api.projects import _download_ticket, _validate_download_ticket, _validate_ritro_manifest


def test_download_ticket_expires_and_is_bound_to_release():
    expires = int(time.time()) + 120
    sig = _download_ticket(42, expires)
    assert _validate_download_ticket(42, expires, sig)
    assert not _validate_download_ticket(43, expires, sig)
    assert not _validate_download_ticket(42, expires - 1000, sig)


def test_ritro_manifest_is_validated():
    payload = json.dumps({
        'schema_version': 1,
        'game': 'Example Game',
        'files': [{'source': 'game.exe', 'target': 'game/game.exe'}],
    }).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('ritro-manifest.json', payload)
        z.writestr('game.exe', b'example')
    buf.seek(0)
    with zipfile.ZipFile(buf) as z:
        manifest = _validate_ritro_manifest(z, required=True)
    assert manifest['game'] == 'Example Game'
