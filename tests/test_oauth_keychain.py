"""OAuth and Keychain: secrets go only to the Keychain, rotated refresh tokens are saved before use."""
import base64
import hashlib
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import _path  # noqa: F401

from mealth import keychain, oauth
from mealth.http import ApiError
from mealth.sources import oura, whoop, withings

PROVIDER = oura.PROVIDER


class MemoryKeychain:
    def __init__(self, items=None):
        self.items = dict(items or {})
        self.saves = 0

    def load(self, service, account):
        return self.items.get((service, account))

    def save(self, service, account, payload):
        self.saves += 1
        self.items[(service, account)] = dict(payload)


class OAuthTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.lock_dir = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_pkce_challenge_is_s256_base64url_without_padding(self):
        verifier, challenge = oauth.pkce_pair()
        self.assertTrue(43 <= len(verifier) <= 128)
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        self.assertEqual(challenge, expected)

    def test_authorize_url_carries_state_scopes_and_pkce_only_where_supported(self):
        url = oauth.authorize_url(PROVIDER, "cid", "http://localhost:8781/callback", "st", "ch")
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(urlsplit(url).netloc, "cloud.ouraring.com")
        self.assertEqual((query["state"], query["code_challenge_method"], query["redirect_uri"]),
                         (["st"], ["S256"], ["http://localhost:8781/callback"]))
        whoop_url = oauth.authorize_url(whoop.PROVIDER, "cid", "http://localhost:8781/callback", "st", "ch")
        self.assertNotIn("code_challenge", whoop_url)

    def test_withings_token_request_uses_action_and_reads_the_body(self):
        sent = {}

        def post(url, **kwargs):
            sent.update(kwargs["form"], url=url)
            return {"status": 0, "body": {"access_token": "a", "refresh_token": "r", "expires_in": 10800}}

        tokens = oauth.exchange_code(withings.PROVIDER, {"client_id": "c", "client_secret": "s"}, "code",
                                     "http://localhost:8781/callback", "v", post=post)
        self.assertEqual((sent["action"], sent["url"]), ("requesttoken", "https://wbsapi.withings.net/v2/oauth2"))
        self.assertNotIn("code_verifier", sent)
        self.assertEqual(tokens["refresh_token"], "r")
        with self.assertRaises(ApiError):
            oauth.exchange_code(withings.PROVIDER, {"client_id": "c", "client_secret": "s"}, "code", "u", None,
                                post=lambda url, **kw: {"status": 503})

    def test_a_valid_token_is_used_without_refresh(self):
        chain = MemoryKeychain({("MEALTH Oura", "oauth"): {"access_token": "live", "refresh_token": "r",
                                                          "expires_at": time.time() + 3600}})
        self.assertEqual(oauth.access_token(PROVIDER, self.lock_dir, store=chain, post=None), "live")
        lock = self.lock_dir / f".{PROVIDER['name']}.lock"
        self.assertEqual(lock.stat().st_mode & 0o777, 0o600)
        self.assertEqual(chain.saves, 0)

    def test_an_expiring_token_is_refreshed_and_the_rotated_refresh_token_saved(self):
        chain = MemoryKeychain({("MEALTH Oura", "oauth"): {"client_id": "c", "client_secret": "s",
                                                          "access_token": "old", "refresh_token": "r1",
                                                          "expires_at": time.time() + 30}})
        sent = {}

        def post(url, **kwargs):
            sent.update(kwargs["form"])
            return {"access_token": "new", "refresh_token": "r2", "expires_in": 86400}

        token = oauth.access_token(PROVIDER, self.lock_dir, store=chain, post=post, wake=lambda: True)
        self.assertEqual((token, sent["refresh_token"], sent["grant_type"]), ("new", "r1", "refresh_token"))
        self.assertEqual(chain.items[("MEALTH Oura", "oauth")]["refresh_token"], "r2")

    def test_a_dark_wake_defers_and_a_refused_token_asks_for_authorization(self):
        chain = MemoryKeychain({("MEALTH Oura", "oauth"): {"client_id": "c", "client_secret": "s",
                                                          "access_token": "old", "refresh_token": "r1", "expires_at": 0}})
        with self.assertRaises(oauth.RefreshDeferred):
            oauth.access_token(PROVIDER, self.lock_dir, store=chain, post=None, wake=lambda: False)

        def refuse(url, **kwargs):
            raise ApiError(400, "invalid_grant")

        with self.assertRaises(oauth.NeedsAuthorization):
            oauth.access_token(PROVIDER, self.lock_dir, store=chain, post=refuse, wake=lambda: True)
        with self.assertRaises(oauth.NeedsAuthorization):
            oauth.access_token(PROVIDER, self.lock_dir, store=MemoryKeychain(), post=None)

    def test_full_wake_reads_pmset(self):
        def run(state):
            return lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=state)

        self.assertTrue(oauth.full_wake(run("Current System Capabilities are: CPU Graphics Audio Network\n")))
        self.assertFalse(oauth.full_wake(run("Current System Capabilities are: CPU Network\n")))

    def test_pasted_address_must_match_the_state(self):
        self.assertEqual(oauth.parse_pasted("http://localhost:8781/callback?code=abc&state=s1", "s1"), "abc")
        with self.assertRaises(oauth.NeedsAuthorization):
            oauth.parse_pasted("http://localhost:8781/callback?code=abc&state=other", "s1")


class KeychainTests(unittest.TestCase):
    def test_the_secret_goes_through_stdin_as_hex_never_argv(self):
        seen = {}

        def run(argv, **kwargs):
            seen.update(argv=argv, input=kwargs["input"])
            return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")

        keychain.save("MEALTH Oura", "oauth", {"refresh_token": 'a"b c'}, run=run)
        self.assertEqual(seen["argv"], ["/usr/bin/security", "-i"])
        self.assertNotIn(b"refresh_token", seen["input"])
        hexed = seen["input"].decode().split(" -X ")[1].strip()
        self.assertEqual(json.loads(bytes.fromhex(hexed)), {"refresh_token": 'a"b c'})

    def test_load_reads_json_hex_and_missing_items(self):
        payload = json.dumps({"a": 1}).encode()
        self.assertEqual(keychain.load("MEALTH X", "oauth", run=lambda *a, **k: subprocess.CompletedProcess(a, 0, payload + b"\n", b"")), {"a": 1})
        self.assertEqual(keychain.load("MEALTH X", "oauth", run=lambda *a, **k: subprocess.CompletedProcess(a, 0, payload.hex().encode(), b"")), {"a": 1})
        self.assertIsNone(keychain.load("MEALTH X", "oauth", run=lambda *a, **k: subprocess.CompletedProcess(a, 44, b"", b"")))

    def test_tests_never_reach_the_real_keychain(self):
        with self.assertRaises(keychain.KeychainError):
            keychain.load("MEALTH Oura", "oauth")

    def test_odd_item_names_are_refused(self):
        with self.assertRaises(keychain.KeychainError):
            keychain.save('MEALTH "; rm', "oauth", {})


if __name__ == "__main__":
    unittest.main()
