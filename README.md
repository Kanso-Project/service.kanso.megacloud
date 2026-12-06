# `service.kanso.megacloud` — Dual-Mode MegaCloud Decryptor for Kodi 21 & 22

`service.kanso.megacloud` is a pure-Python, zero-external-dependency Kodi add-on providing MegaCloud / Rabbitstream decryption in **three modes**:

1. **In-Process Python Library (`xbmc.python.module`, default for Kanso):**
   Any Kodi add-on declaring `<import addon="service.kanso.megacloud" version="1.1.0"/>` can import `kanso_megacloud` directly with zero HTTP overhead and an optional `http_get_fn` transport hook:
   ```python
   from kanso_megacloud import extract_megacloud_sources, MegacloudDecryptor

   data = extract_megacloud_sources("https://megacloud.blog/embed-2/v3/e-1/<id>?k=1")
   ```
2. **Kodi Local HTTP Webservice (Backwards Compatible with `Goldenfreddy0703/Otaku`):**
   Disabled by default (`autostart = false`) so Kanso users run with zero open ports. Toggle **Enable Local HTTP Webservice** on in `service.kanso.megacloud` settings to immediately start the local HTTP server (no Kodi restart required) on `127.0.0.1:4000` (or `0.0.0.0:4000` for LAN sharing).
3. **Standalone Bare-Python CLI (Outside Kodi / Docker / NAS):**
   ```bash
   PYTHONPATH=resources/lib python3 -m kanso_megacloud --host 127.0.0.1 --port 4000
   ```

## HTTP API Endpoints

| Method & Path | Description |
| :--- | :--- |
| `GET /get?url=<embedUrl>[&referer=<referer>]` | Primary `Goldenfreddy0703/Otaku` & `mega-embed-2` endpoint |
| `GET /api/mega?url=<embedUrl>[&referer=<referer>]` | Alias for `/get` |
| `GET /<xrax>` | Shorthand endpoint (`https://megacloud.blog/embed-2/v3/e-1/<xrax>?k=1`) |
| `GET /health` | JSON health check (`status`, `version`, `keys_loaded`, `flaresolverr_enabled`) |

## Features
- **V8/Node.js Parity:** Dual IEEE 754 float64 + exact integer `keygen2` derivation.
- **3-Tier Key Cache:** 12-hour in-memory cache → writable disk cache (`megacloud_keys.json`) → bundled `keys/keys.json` → automatic remote mirror refresh on decryption failure.
- **Kodi 21 (Omega) & Kodi 22 (Piers) Hardened:** Strict `<settings version="1">` XML, defensive typed settings getters, `ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)`, daemon HTTP threads with instant Kodi shutdown, and zero third-party dependencies.
