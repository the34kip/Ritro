import zipfile
from pathlib import Path
from app.services.zip_optimizer import optimize_zip


def test_optimizer_reduces_stored_text_and_preserves_contents(tmp_path: Path):
    source = tmp_path / 'input.zip'
    optimized = tmp_path / 'optimized.zip'
    payload = (b'Ritro HUB configuration and localization data\n' * 2000)
    with zipfile.ZipFile(source, 'w', compression=zipfile.ZIP_STORED) as archive:
        archive.writestr('readme.txt', payload)
        archive.writestr('config.json', b'{"enabled": true}\n' * 100)
    result = optimize_zip(source, optimized)
    assert result['used_optimized'] is True
    assert result['optimized_bytes'] < result['original_bytes']
    with zipfile.ZipFile(optimized) as archive:
        assert archive.read('readme.txt') == payload
        assert archive.read('config.json') == b'{"enabled": true}\n' * 100
        assert archive.testzip() is None


def test_optimizer_keeps_original_if_repacking_does_not_help(tmp_path: Path):
    source = tmp_path / 'input.zip'
    optimized = tmp_path / 'optimized.zip'
    payload = bytes(range(256)) * 8
    with zipfile.ZipFile(source, 'w', compression=zipfile.ZIP_STORED) as archive:
        archive.writestr('texture.png', payload)
    result = optimize_zip(source, optimized)
    assert result['used_optimized'] is False
    assert result['optimized_bytes'] == result['original_bytes']
    # Caller may delete the temporary optimized archive; source stays untouched.
    assert source.exists()
