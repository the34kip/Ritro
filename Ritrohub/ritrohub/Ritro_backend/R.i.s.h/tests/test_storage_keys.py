from app.services.storage_keys import is_valid_key, release_key, safe_remote_filename


def test_keys_are_ascii_and_stay_under_releases():
    for original, stored in [("My Mod v1.2.zip", "a.zip"), ("فارسی‌ساز.zip", "a.zip"), ("../../etc/passwd.zip", "a.zip"), ("", "")]:
        key = release_key(7, original, stored)
        assert key.startswith("releases/7/") and is_valid_key(key), key


def test_extension_comes_from_validated_stored_name():
    assert safe_remote_filename("evil.exe", "x.zip").endswith(".zip")
    assert safe_remote_filename("pack.7z", "u.7z") == "pack.7z"


def test_invalid_keys_rejected():
    for bad in ["/etc/passwd", "releases/1/../x", "releases/x/file.zip", "releases/1/.hidden", ""]:
        assert not is_valid_key(bad)
