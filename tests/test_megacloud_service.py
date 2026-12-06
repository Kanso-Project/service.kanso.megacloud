"""Hermetic unit and loopback HTTP tests for service.kanso.megacloud."""
import base64
import importlib
import json
import math
import os
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
LIB_DIR = os.path.join(REPO_ROOT, 'resources', 'lib')
for _p in (LIB_DIR, REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import kanso_megacloud  # noqa: E402
from kanso_megacloud import (  # noqa: E402
    KeyManager,
    MegacloudDecryptor,
    create_server,
    extract_megacloud_sources,
    extract_nonce,
)
from kanso_megacloud.__main__ import build_parser  # noqa: E402
from kanso_megacloud.decryptor import LCG_ADD, LCG_MULT  # noqa: E402
from kanso_megacloud.transport import safe_json_loads, unwrap_html_json  # noqa: E402


def _encrypt_megacloud_payload(
    decryptor: MegacloudDecryptor,
    plaintext: str,
    nonce: str,
    secret: str,
    use_float: bool = True,
) -> str:
    """Inverse of MegacloudDecryptor._decrypt_internal for true round-trip testing."""
    data = f"{len(plaintext):04d}{plaintext}"
    gen_key = decryptor.keygen2(secret, nonce, use_float_hash=use_float)
    char_index = {ch: idx for idx, ch in enumerate(decryptor.char_array)}

    for iteration in range(1, 4):
        layer_key = gen_key + str(iteration)

        # 1. Inverse of substitution (sub_values -> char_array becomes char_array -> sub_values)
        sub_values = decryptor.seed_shuffle2(decryptor.char_array, layer_key)
        inv_map = {decryptor.char_array[idx]: ch for idx, ch in enumerate(sub_values)}
        data = ''.join(inv_map.get(ch, ch) for ch in data)

        # 2. Inverse of columnar_cipher2 (write row-wise, read column-wise in sorted key order)
        col_count = len(layer_key)
        row_count = math.ceil(len(data) / col_count)
        padded = data.ljust(row_count * col_count, ' ')
        grid = [list(padded[r * col_count:(r + 1) * col_count]) for r in range(row_count)]
        sorted_map = sorted(
            [{'char': ch, 'idx': idx} for idx, ch in enumerate(layer_key)],
            key=lambda x: ord(x['char']),
        )
        col_chars = []
        for item in sorted_map:
            idx = item['idx']
            for r in range(row_count):
                col_chars.append(grid[r][idx])
        data = ''.join(col_chars)

        # 3. Inverse of PRNG shift (+rand_num mod 95)
        hash_val = 0
        for ch in layer_key:
            hash_val = (hash_val * 31 + ord(ch)) & 0xFFFFFFFF
        seed = hash_val

        def seed_rand(arg):
            nonlocal seed
            seed = (seed * LCG_MULT + LCG_ADD) & 0x7FFFFFFF
            return seed % arg

        out = []
        for ch in data:
            c_idx = char_index.get(ch)
            if c_idx is not None:
                rand_num = seed_rand(95)
                out.append(decryptor.char_array[(c_idx + rand_num) % 95])
            else:
                out.append(ch)
        data = ''.join(out)

    return base64.b64encode(data.encode('latin1')).decode('ascii')


class TestMegacloudDecryptor(unittest.TestCase):
    def setUp(self):
        self.dec = MegacloudDecryptor()

    def test_roundtrip_float_and_int_modes(self):
        payload = json.dumps([{"file": "https://cdn.example.com/master.m3u8", "type": "hls"}])
        nonce = "0123456789abcdef" * 3
        secret = "pXJdDCTByENrAOGFOyziD"

        for use_float in (True, False):
            ct = _encrypt_megacloud_payload(self.dec, payload, nonce, secret, use_float=use_float)
            decrypted = self.dec.decrypt(ct, nonce, secret)
            self.assertEqual(decrypted, payload, f"Round-trip failed for use_float={use_float}")

    def test_extract_nonce_variants(self):
        tok48 = "a" * 48
        self.assertEqual(extract_nonce(f'<script>const k = "{tok48}";</script>'), tok48)
        p1, p2, p3 = "1234567890abcdef", "fedcba0987654321", "abcdef1234567890"
        self.assertEqual(extract_nonce(f'<span>{p1}</span><div>{p2}</div><p>{p3}</p>'), p1 + p2 + p3)
        self.assertIsNone(extract_nonce("<html>no nonce here</html>"))


class TestKeyManager(unittest.TestCase):
    def test_three_tier_cache_and_force_refresh(self):
        km = KeyManager(ttl_seconds=60)
        with tempfile.TemporaryDirectory() as tmp:
            # Tier 2/3: bundled fallback when disk cache absent
            keys = km.get_keys(cache_dir=tmp)
            self.assertIn("vidstr", keys)

            # Force refresh writes disk cache atomically
            def fake_get(url, headers=None, timeout=5.0):
                return json.dumps({"vidstr": "ROTATED_TEST_KEY_999"})

            refreshed = km.get_keys(force_refresh=True, cache_dir=tmp, http_get_fn=fake_get)
            self.assertEqual(refreshed["vidstr"], "ROTATED_TEST_KEY_999")
            self.assertTrue(os.path.isfile(os.path.join(tmp, "megacloud_keys.json")))

            # Fresh KeyManager picks up disk cache without network call
            km2 = KeyManager(ttl_seconds=60)
            from_disk = km2.get_keys(cache_dir=tmp)
            self.assertEqual(from_disk["vidstr"], "ROTATED_TEST_KEY_999")


class TestExtractorAndTransport(unittest.TestCase):
    def test_encrypted_extraction_with_key_rotation_retry(self):
        dec = MegacloudDecryptor()
        nonce = "A" * 48
        rotated_secret = "NEW_SECRET_KEY_12345"
        sources_list = [{"file": "https://cdn.example.com/ep1.m3u8", "type": "hls"}]
        ciphertext = _encrypt_megacloud_payload(dec, json.dumps(sources_list), nonce, rotated_secret, use_float=True)

        calls = []

        def fake_get(url, headers=None, timeout=10.0):
            calls.append(url)
            if "keys.json" in url:
                return json.dumps({"vidstr": rotated_secret})
            if "getSources" in url:
                return json.dumps({"encrypted": True, "sources": ciphertext, "tracks": []})
            return f'<html><script>var _k = "{nonce}";</script></html>'

        with tempfile.TemporaryDirectory() as tmp:
            # Seed stale key on disk to verify automatic refresh retry
            with open(os.path.join(tmp, "megacloud_keys.json"), "w", encoding="utf-8") as f:
                json.dump({"vidstr": "STALE_KEY_0000000000"}, f)
            kanso_megacloud.keys._DEFAULT_KEY_MANAGER.clear()

            res = extract_megacloud_sources(
                "https://megacloud.blog/embed-2/v3/e-1/abc123?k=1",
                cache_dir=tmp,
                http_get_fn=fake_get,
            )
            self.assertIsNotNone(res)
            self.assertEqual(res["sources"], sources_list)
            self.assertTrue(any("keys.json" in c for c in calls))

    def test_unwrap_html_json_and_safe_json_loads(self):
        wrapped = '<html><body><pre>{"sources": []}</pre></body></html>'
        self.assertEqual(safe_json_loads(unwrap_html_json(wrapped)), {"sources": []})
        self.assertIsNone(safe_json_loads("<html>Cloudflare challenge</html>", default=None))


class TestHTTPServerAndBackwardsCompat(unittest.TestCase):
    def setUp(self):
        self.server = create_server(host="127.0.0.1", port=0, service_version="1.1.0")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2.0)

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8")
            return err.code, json.loads(body) if body else None

    def test_health_and_otaku_routes(self):
        status, data = self._get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["keys_loaded"])

        fake_result = {"sources": [{"file": "https://cdn.example.com/v.m3u8"}], "tracks": []}
        with patch("kanso_megacloud.httpserver.extract_megacloud_sources", return_value=fake_result) as mock_ext:
            # 1. Primary Goldenfreddy0703/Otaku /get route
            q = urllib.parse.quote("https://megacloud.blog/embed-2/v3/e-1/xyz?k=1", safe="")
            st, body = self._get(f"/get?url={q}")
            self.assertEqual(st, 200)
            self.assertEqual(body, fake_result)
            mock_ext.assert_called_once()

            # 2. /api/mega alias
            st2, body2 = self._get(f"/api/mega?url={q}&referer=https%3A%2F%2Fhianime.at%2F")
            self.assertEqual(st2, 200)
            self.assertEqual(body2, fake_result)
            self.assertEqual(mock_ext.call_args.kwargs["referer"], "https://hianime.at/")

            # 3. Shorthand /<xrax> route
            st3, body3 = self._get("/2b8AEgZybAgc")
            self.assertEqual(st3, 200)
            self.assertEqual(body3, fake_result)

        # 4. Invalid URL -> 404 JSON
        st4, err4 = self._get("/get?url=not_a_url")
        self.assertEqual(st4, 404)
        self.assertIn("Error", err4)

        # 5. favicon.ico -> 404
        st5, _ = self._get("/favicon.ico")
        self.assertEqual(st5, 404)

    def test_backwards_compat_shims_and_cli_parser(self):
        import httpserver as shim_http
        import megacloud as shim_mc
        self.assertIs(shim_mc.MegacloudDecryptor, MegacloudDecryptor)
        self.assertIs(shim_http.create_server, create_server)
        args = build_parser().parse_args(["--host", "0.0.0.0", "--port", "4040", "--fs-enable"])
        self.assertEqual((args.host, args.port, args.fs_enable), ("0.0.0.0", 4040, True))


class TestKodiServiceMonitorAndTransform(unittest.TestCase):
    def test_service_monitor_hot_toggle_kodi22(self):
        settings_store = {
            "autostart": False,
            "bind_host": "127.0.0.1",
            "port": 0,  # will fall back to 4000 due to min=1024 unless valid
            "keys_url": "",
            "fs_enable": False,
            "fs_url": "http://localhost:8191/v1",
            "fs_timeout": 30,
        }

        class FakeAddon:
            def __init__(self, addon_id=None):
                self._id = addon_id

            def getSettingBool(self, key):
                return bool(settings_store[key])

            def getSettingInt(self, key):
                return int(settings_store[key])

            def getSettingString(self, key):
                return str(settings_store[key])

            def getSetting(self, key):
                return str(settings_store.get(key, ""))

            def getAddonInfo(self, key):
                return "1.1.0" if key == "version" else ""

        fake_xbmc = types.ModuleType("xbmc")
        fake_xbmc.LOGDEBUG = 0
        fake_xbmc.LOGINFO = 1
        fake_xbmc.LOGWARNING = 2
        fake_xbmc.LOGERROR = 3
        fake_xbmc.log = lambda msg, level=1: None
        fake_xbmc.Monitor = type("Monitor", (), {"waitForAbort": lambda self, t=0: False})

        fake_xbmcaddon = types.ModuleType("xbmcaddon")
        fake_xbmcaddon.Addon = FakeAddon

        fake_xbmcvfs = types.ModuleType("xbmcvfs")
        fake_xbmcvfs.translatePath = lambda p: p

        with patch.dict(sys.modules, {"xbmc": fake_xbmc, "xbmcaddon": fake_xbmcaddon, "xbmcvfs": fake_xbmcvfs}):
            sys.modules.pop("service", None)
            svc = importlib.import_module("service")
            cfg = svc.get_settings()
            self.assertFalse(cfg["autostart"])
            self.assertEqual(cfg["port"], 4000)
            self.assertEqual(cfg["bind_host"], "127.0.0.1")

            mon = svc.MegacloudServiceMonitor()
            mon.start_server()
            self.assertIsNone(mon._server_runner)

            # Hot-enable autostart on a free high port via onSettingsChanged
            settings_store["autostart"] = True
            settings_store["port"] = 18499
            mon.onSettingsChanged()
            self.assertIsNotNone(mon._server_runner)
            self.assertTrue(mon._server_runner.daemon)
            mon.stop_server()
            self.assertIsNone(mon._server_runner)

    def test_transform_script_patches_decryptor_constants(self):
        import tools.transform as tf
        sample_js = (
            "var keygenHashMultVal = 37n;\n"
            "var keygenXORVal = 249;\n"
            "var keygenShiftVal = 7;\n"
            "shuffleNum = (shuffleNum * 1103515245n + 12349n);\n"
        )
        with open(os.path.join(LIB_DIR, "kanso_megacloud", "decryptor.py"), "r", encoding="utf-8") as f:
            py_src = f.read()
        patched, changed = tf.extract_and_patch(sample_js, py_src)
        self.assertTrue(changed)
        self.assertIn("KEYGEN_HASH_MULT_VAL = 37", patched)
        self.assertIn("KEYGEN_XOR_VAL = 249", patched)
        self.assertIn("KEYGEN_SHIFT_VAL = 7", patched)
        self.assertIn("LCG_ADD = 12349", patched)


if __name__ == "__main__":
    unittest.main()
