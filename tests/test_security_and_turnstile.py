import os
import tempfile
import unittest
from unittest.mock import Mock, patch


os.environ.setdefault("CONFIG_FILE", "/tmp/turk-arr-bridge-test-config.json")

import bridge  # noqa: E402


TURNSTILE_LOGIN_HTML = (
    '<form id="loginbox_form" action="">'
    '<input type="text" name="loginbox_membername" id="loginbox_membername" />'
    '<input type="password" name="loginbox_password" id="loginbox_password" />'
    '<center></br><div class="tsue-turnstile" data-sitekey="0x4AAAAAAGUfTXGXfLJGqV7z" '
    'data-theme="dark" data-size="compact" data-language="auto"></div></center>'
    '</form><script>var TSUESettings = {stKey: "0-1-abc", '
    'security_enable_captcha: "1", memberid: "0", membername: "Guest"};</script>'
)


class TurnstileDetectionTests(unittest.TestCase):
    def test_turnstile_login_form_is_detected(self):
        info = bridge._detect_tracker_captcha(TURNSTILE_LOGIN_HTML)
        self.assertEqual(info["kind"], "turnstile")
        self.assertEqual(info["sitekey"], "0x4AAAAAAGUfTXGXfLJGqV7z")

    def test_turnstile_key_is_never_used_as_hcaptcha_sitekey(self):
        # Genau das erzeugte "hCaptcha could not initialize due to config issue".
        self.assertEqual(bridge._extract_hcaptcha_sitekey(TURNSTILE_LOGIN_HTML), "")

    def test_hcaptcha_is_still_detected(self):
        html = (
            '<script src="https://hcaptcha.com/1/api.js"></script>'
            '<div class="h-captcha" data-sitekey="18b46fe7-6021-408e-b14c-f318dbae672a"></div>'
        )
        info = bridge._detect_tracker_captcha(html)
        self.assertEqual(info["kind"], "hcaptcha")
        self.assertEqual(info["sitekey"], "18b46fe7-6021-408e-b14c-f318dbae672a")

    def test_page_without_captcha(self):
        self.assertEqual(bridge._detect_tracker_captcha("<html></html>")["kind"], "")

    def test_flaresolverr_turnstile_token_is_returned(self):
        response = Mock(status_code=200, content=b"x")
        response.json.return_value = {
            "status": "ok",
            "solution": {"turnstile_token": "1.token-value"},
        }
        with patch.object(bridge.requests, "post", return_value=response) as post:
            result = bridge._solve_turnstile_via_flaresolverr(
                "http://fs.test/v1", "sess", "https://turktorrent.us/"
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["token"], "1.token-value")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["session"], "sess")
        self.assertIn("tabs_till_verify", payload)

    def test_old_flaresolverr_without_token_fails_clearly(self):
        response = Mock(status_code=200, content=b"x")
        response.json.return_value = {"status": "ok", "solution": {}}
        with patch.object(bridge.requests, "post", return_value=response):
            result = bridge._solve_turnstile_via_flaresolverr(
                "http://fs.test/v1", "sess", "https://turktorrent.us/"
            )
        self.assertFalse(result["ok"])
        self.assertIn("3.5", result["error"])

    def test_automatic_login_never_waits_for_manual_hcaptcha(self):
        fs_response = Mock(ok=True)
        fs_response.json.return_value = {
            "status": "ok",
            "solution": {
                "userAgent": "UA",
                "cookies": [{"name": "cf_clearance", "value": "cf"}],
                "response": (
                    '<div class="h-captcha" data-sitekey="18b46fe7-6021-408e-b14c-f318dbae672a">'
                    '</div><script>stKey: "0-1-abc"</script>'
                ),
            },
        }
        direct = Mock(ok=False, text="")
        with patch.object(bridge.requests, "post", return_value=fs_response), patch.object(
            bridge.requests.Session, "get", return_value=direct
        ), patch.object(bridge, "_request_manual_captcha") as manual:
            result = bridge._turktorrent_login(
                "user", "pw", "https://turktorrent.us", "http://fs.test",
                allow_manual_captcha=False,
            )
        manual.assert_not_called()
        self.assertFalse(result["ok"])
        self.assertIn("hCaptcha", result["error"])


class GuiSecurityTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(bridge._config)
        self.client = bridge.app.test_client()
        bridge._login_failures.clear()

    def tearDown(self):
        bridge._config.clear()
        bridge._config.update(self.saved)
        bridge._save_config(bridge._config)
        bridge._login_failures.clear()

    def _setup_user(self, password="supersecret"):
        bridge._config.update({
            "gui_user": "admin",
            "gui_pass": bridge._hash_gui_password(password),
            "sonarr_api_key": "SONARR-KEY",
            "telegram_bot_token": "123:TOKEN",
            "turktorrent_password": "tt-pass",
        })
        bridge._save_config(bridge._config)

    def _login(self, password="supersecret"):
        return self.client.post(
            "/gui/login", data={"username": "admin", "password": password}
        )

    def test_leaked_default_secret_key_is_not_used(self):
        self.assertNotEqual(bridge.app.secret_key, "turk-arr-bridge-secret-2024")
        self.assertGreaterEqual(len(bridge.app.secret_key), 32)

    def test_leaked_env_secret_is_ignored_and_random_key_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_file = os.path.join(tmp, "key")
            with patch.dict(os.environ, {
                "TAB_SECRET_KEY": "turk-arr-bridge-secret-2024",
                "TAB_SECRET_KEY_FILE": key_file,
            }):
                first = bridge._load_or_create_secret_key()
                second = bridge._load_or_create_secret_key()
            self.assertNotEqual(first, "turk-arr-bridge-secret-2024")
            self.assertEqual(first, second)
            self.assertEqual(os.stat(key_file).st_mode & 0o777, 0o600)

    def test_forged_session_with_old_key_is_rejected(self):
        self._setup_user()
        from flask.sessions import SecureCookieSessionInterface
        old_app = bridge.Flask("forger")
        old_app.secret_key = "turk-arr-bridge-secret-2024"
        serializer = SecureCookieSessionInterface().get_signing_serializer(old_app)
        forged = serializer.dumps({"gui_authenticated": True})
        self.client.set_cookie("tab_session", forged)
        self.client.set_cookie("session", forged)
        response = self.client.get("/gui/api/config")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/gui/login", response.headers["Location"])

    def test_config_api_masks_secrets(self):
        self._setup_user()
        self.assertEqual(self._login().status_code, 302)
        data = self.client.get("/gui/api/config").get_json()
        self.assertNotIn("gui_pass", data)
        self.assertEqual(data["sonarr_api_key"], bridge._SECRET_MASK)
        self.assertEqual(data["telegram_bot_token"], bridge._SECRET_MASK)
        self.assertEqual(data["turktorrent_password"], bridge._SECRET_MASK)
        self.assertNotIn("SONARR-KEY", str(data))

    def test_saving_mask_keeps_real_secret(self):
        self._setup_user()
        self._login()
        with patch.object(bridge, "_request_arr_indexer_heal"):
            self.client.post("/gui/api/config", json={
                "sonarr_api_key": bridge._SECRET_MASK,
                "radarr_api_key": "NEW-RADARR",
                "gui_pass": "",
            })
        self.assertEqual(bridge._config["sonarr_api_key"], "SONARR-KEY")
        self.assertEqual(bridge._config["radarr_api_key"], "NEW-RADARR")
        self.assertTrue(bridge._is_password_hash(bridge._config["gui_pass"]))

    def test_backup_without_password_has_no_secrets(self):
        self._setup_user()
        self._login()
        body = self.client.get("/gui/api/backup").get_data(as_text=True)
        for secret in ("SONARR-KEY", "123:TOKEN", "tt-pass", "scrypt:", "pbkdf2:"):
            self.assertNotIn(secret, body)

    def test_full_backup_requires_password(self):
        self._setup_user()
        self._login()
        bad = self.client.post("/gui/api/backup", json={"password": "wrong"})
        self.assertEqual(bad.status_code, 403)
        good = self.client.post("/gui/api/backup", json={"password": "supersecret"})
        self.assertEqual(good.status_code, 200)
        body = good.get_data(as_text=True)
        self.assertIn("SONARR-KEY", body)
        self.assertNotIn("gui_pass", body)

    def test_plaintext_password_is_migrated_on_login(self):
        bridge._config.update({"gui_user": "admin", "gui_pass": "legacy-plain"})
        bridge._save_config(bridge._config)
        self.assertEqual(self._login("legacy-plain").status_code, 302)
        self.assertTrue(bridge._is_password_hash(bridge._config["gui_pass"]))
        self.assertTrue(bridge._verify_gui_password("legacy-plain", bridge._config["gui_pass"]))

    def test_login_is_rate_limited(self):
        self._setup_user()
        for _ in range(bridge._LOGIN_MAX_FAILURES):
            self._login("wrong")
        self.assertEqual(self._login("supersecret").status_code, 429)

    def test_public_captcha_status_contains_no_secrets(self):
        self._setup_user()
        data = self.client.get("/captcha-status").get_json()
        self.assertEqual(set(data), {"active", "waiting", "login_running", "last_result"})
        self.assertNotIn("tt-pass", str(data))


class TorznabAuthTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(bridge._config)
        bridge._config["bridge_api_key"] = "bridge-test-key-1234567890"
        self.client = bridge.app.test_client()
        self.upstream = Mock(content=b"<caps/>", headers={"Content-Type": "application/xml"})

    def tearDown(self):
        bridge._config.clear()
        bridge._config.update(self.saved)

    def test_torznab_without_key_is_rejected(self):
        for path in ("/torznab/api?t=caps", "/api?t=caps", "/mappings", "/test/Deneme"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertIn(b'code="100"', response.data)

    def test_torznab_with_wrong_key_is_rejected(self):
        response = self.client.get("/torznab/api?t=caps&apikey=wrong")
        self.assertEqual(response.status_code, 401)

    def test_torznab_with_key_reaches_upstream(self):
        with patch.object(bridge.requests, "get", return_value=self.upstream) as get:
            response = self.client.get("/torznab/api?t=caps&apikey=bridge-test-key-1234567890")
        self.assertEqual(response.status_code, 200)
        # Upstream bekommt den Jackett-Key, nie den Bridge-Key.
        self.assertNotEqual(get.call_args.kwargs["params"]["apikey"], "bridge-test-key-1234567890")

    def test_torznab_accepts_key_header(self):
        with patch.object(bridge.requests, "get", return_value=self.upstream):
            response = self.client.get(
                "/torznab/api?t=caps", headers={"X-Api-Key": "bridge-test-key-1234567890"}
            )
        self.assertEqual(response.status_code, 200)

    def test_movie_year_off_by_one_is_aligned(self):
        xml = (b'<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
               b'<item><title>Hababam Sinifi Sinifta Kaldi 1975 2160p WEB-DL</title><guid>a</guid></item>'
               b'<item><title>Hababam Sinifi Sinifta Kaldi 1980 1080p</title><guid>b</guid></item>'
               b'<item><title>Baska Film 1975 1080p</title><guid>c</guid></item>'
               b'</channel></rss>')
        out = bridge.align_movie_release_years(
            xml, "Hababam Sinifi Sinifta Kaldi 1976", ["Hababam Sinifi Sinifta Kaldi"]).decode()
        self.assertIn("Sinifta Kaldi 1976 2160p", out)
        self.assertIn("Sinifta Kaldi 1980 1080p", out)  # mehr als 1 Jahr: unveraendert
        self.assertIn("Baska Film 1975", out)            # fremder Titel: unveraendert
        self.assertEqual(bridge.align_movie_release_years(xml, "Ohne Jahr", ["x"]), xml)

    def test_bridge_key_is_masked_in_gui_config(self):
        self.assertEqual(
            bridge._mask_config({"bridge_api_key": "secret-value"})["bridge_api_key"],
            bridge._SECRET_MASK,
        )


class LogRedactionTests(unittest.TestCase):
    def test_set_cookie_header_is_logged_without_value(self):
        header = "tsue_member=MV81MzIwOF9zZWNyZXQ%3D; expires=Thu, 01 Jan 2027 00:00:00 GMT; path=/"
        described = bridge._describe_set_cookie(header)
        self.assertNotIn("MV81MzIwOF9zZWNyZXQ", described)
        self.assertTrue(described.startswith("tsue_member=<"))
        self.assertIn("path=/", described)

    def test_request_errors_are_redacted(self):
        msg = ("HTTPConnectionPool(host='sonarr', port=80): Max retries exceeded with url: "
               "/api/v3/series?apikey=abc123def456&term=x (jackett_apikey=zzz999)")
        redacted = bridge._redact_secrets(msg)
        self.assertNotIn("abc123def456", redacted)
        self.assertNotIn("zzz999", redacted)
        self.assertIn("apikey=***", redacted)
        self.assertIn("term=x", redacted)

    def test_log_filter_redacts_formatted_args(self):
        import logging
        record = logging.LogRecord("t", logging.ERROR, __file__, 1, "Fehler: %s", ("url?api_key=SECRET1",), None)
        bridge._RedactingLogFilter().filter(record)
        self.assertNotIn("SECRET1", record.getMessage())

    def test_secret_len_only_reveals_length(self):
        self.assertEqual(bridge._secret_len("abcdef"), "<6 Zeichen>")
        self.assertEqual(bridge._secret_len(None), "<0 Zeichen>")


if __name__ == "__main__":
    unittest.main()
