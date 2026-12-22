"""Stage 19 pure-logic tests (stdlib only; run with `python -m unittest tests/test_stage19_pure.py` or pytest)."""
import sys, unittest, urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import steam_openid as so
from app.services import phone as ph

RT = "https://ritro.example.com/api/auth/steam/callback?s=abc123"
SID = "76561198000000001"
NOW = datetime(2026, 10, 24, 12, 0, 0, tzinfo=timezone.utc)


def good_params(**over):
    p = {"openid.ns": so.OPENID_NS, "openid.mode": "id_res", "openid.op_endpoint": so.STEAM_OPENID_URL,
         "openid.claimed_id": f"https://steamcommunity.com/openid/id/{SID}", "openid.identity": f"https://steamcommunity.com/openid/id/{SID}",
         "openid.return_to": RT, "openid.response_nonce": "2026-10-24T11:59:30Zabc", "openid.assoc_handle": "1234567890",
         "openid.signed": "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle", "openid.sig": "xyz="}
    p.update(over)
    return p


class SteamOpenId(unittest.TestCase):
    def ok_post(self, url, body):
        self.sent = (url, urllib.parse.parse_qs(body.decode()))
        return "ns:http://specs.openid.net/auth/2.0\nis_valid:true\n"

    def test_valid_login(self):
        self.assertEqual(so.verify_callback(good_params(), RT, post=self.ok_post, now=NOW), SID)
        url, body = self.sent
        self.assertEqual(url, "https://steamcommunity.com/openid/login")
        self.assertEqual(body["openid.mode"], ["check_authentication"])
        self.assertEqual(body["openid.sig"], ["xyz="])

    def rejects(self, params=None, post=None, code=None, now=NOW):
        with self.assertRaises(so.SteamOpenIDError) as c:
            so.verify_callback(params or good_params(), RT, post=post or self.ok_post, now=now)
        if code: self.assertEqual(str(c.exception), code)

    def test_steam_says_invalid(self):
        self.rejects(post=lambda u, b: "is_valid:false\n", code="not_valid")

    def test_wrong_return_to(self):
        self.rejects(good_params(**{"openid.return_to": "https://evil.example/cb?s=abc123"}), code="return_to_mismatch")

    def test_wrong_endpoint_and_mode(self):
        self.rejects(good_params(**{"openid.op_endpoint": "https://evil.example/openid"}), code="bad_endpoint")
        self.rejects(good_params(**{"openid.mode": "cancel"}), code="bad_mode")

    def test_claimed_id_must_be_steam_and_match_identity(self):
        self.rejects(good_params(**{"openid.claimed_id": "https://evil.example/openid/id/" + SID}), code="bad_claimed_id")
        self.rejects(good_params(**{"openid.identity": "https://steamcommunity.com/openid/id/76561198000000002"}), code="bad_claimed_id")
        self.rejects(good_params(**{"openid.claimed_id": "https://steamcommunity.com/openid/id/123", "openid.identity": "https://steamcommunity.com/openid/id/123"}), code="bad_claimed_id")

    def test_unsigned_fields_rejected(self):
        self.rejects(good_params(**{"openid.signed": "signed,op_endpoint,return_to"}), code="unsigned_fields")

    def test_stale_or_garbage_nonce(self):
        self.rejects(now=NOW + timedelta(minutes=30), code="stale_nonce")
        self.rejects(good_params(**{"openid.response_nonce": "garbage"}), code="bad_nonce")

    def test_duplicate_openid_params(self):
        with self.assertRaises(so.SteamOpenIDError):
            so.params_from_pairs([("openid.claimed_id", "a"), ("openid.claimed_id", "b")])
        self.assertEqual(so.params_from_pairs([("s", "1"), ("s", "2")])["s"], "2")

    def test_login_url(self):
        u = so.build_login_url("https://ritro.example.com", RT)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
        self.assertTrue(u.startswith("https://steamcommunity.com/openid/login?"))
        self.assertEqual(q["openid.return_to"], [RT]); self.assertEqual(q["openid.realm"], ["https://ritro.example.com"])
        with self.assertRaises(ValueError): so.build_login_url("https://a.example", "https://b.example/x")

    def test_profile(self):
        import json
        body = json.dumps({"response": {"players": [{"steamid": SID, "personaname": "Pla\u202eyer\x00 One", "avatarfull": "https://avatars.steamstatic.com/a_full.jpg",
                                                      "profileurl": "https://steamcommunity.com/id/x/"}]}}).encode()
        p = so.fetch_player_summary(SID, "KEY", get=lambda u: body)
        self.assertEqual(p["persona"], "Player One"); self.assertTrue(p["avatar_url"].startswith("https://avatars.steamstatic.com/"))
        evil = json.dumps({"response": {"players": [{"steamid": SID, "personaname": "x", "avatarfull": "https://evil.example/a.jpg", "profileurl": "javascript:alert(1)"}]}}).encode()
        p = so.fetch_player_summary(SID, "KEY", get=lambda u: evil)
        self.assertEqual((p["avatar_url"], p["profile_url"]), ("", ""))
        self.assertEqual(so.fetch_player_summary(SID, "", get=lambda u: 1 / 0), {})
        with self.assertRaises(so.SteamOpenIDError): so.fetch_player_summary(SID, "KEY", get=lambda u: b"not json")


class Phone(unittest.TestCase):
    def test_normalize(self):
        for raw in ("09123456789", "9123456789", "989123456789", "+989123456789", "00989123456789", "۰۹۱۲۳۴۵۶۷۸۹", "0912 345 6789", "0912-345-6789"):
            self.assertEqual(ph.normalize_phone(raw), "+989123456789", raw)

    def test_rejects(self):
        for raw in ("", "0912", "02112345678", "+98912345678", "abc", "+441234567890", "1" * 30, "+989123456789012"):
            with self.assertRaises(ValueError, msg=raw): ph.normalize_phone(raw)
        self.assertEqual(ph.normalize_phone("+441234567890", ("+98", "+44")), "+441234567890")

    def test_mask(self):
        self.assertEqual(ph.mask_phone("+989123456789"), "+98912***6789"); self.assertEqual(ph.mask_phone(""), "")

    def test_codes(self):
        c = ph.generate_code(); self.assertRegex(c, r"^\d{6}$")
        h = ph.hash_code("secret", "+989123456789", "login", "123456")
        self.assertTrue(ph.codes_match(h, "secret", "+989123456789", "login", " 123456 "))
        self.assertFalse(ph.codes_match(h, "secret", "+989123456789", "login", "123457"))
        self.assertFalse(ph.codes_match(h, "secret", "+989123456789", "link", "123456"))
        self.assertFalse(ph.codes_match(h, "other", "+989123456789", "login", "123456"))

    def test_sms_config_errors_hide_secrets(self):
        with self.assertRaises(ph.SmsError): ph.send_code("kavenegar", "+989123456789", "123456", {})
        with self.assertRaises(ph.SmsError): ph.send_code("smsir", "+989123456789", "123456", {})
        with self.assertRaises(ph.SmsError): ph.send_code("nope", "+989123456789", "123456", {})
        ph.send_code("console", "+989123456789", "123456", {})


if __name__ == "__main__":
    unittest.main()
