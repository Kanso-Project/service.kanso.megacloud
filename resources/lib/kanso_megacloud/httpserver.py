# -*- coding: utf-8 -*-
"""Backwards-compatible standalone HTTP webservice for MegaCloud decryption.

Implements the full ``mega-embed-2`` / ``Goldenfreddy0703/Otaku`` HTTP API:
  - ``GET /get?url=<embedUrl>[&referer=<referer>]``
  - ``GET /api/mega?url=<embedUrl>[&referer=<referer>]``
  - ``GET /<xrax>``
  - ``GET /health``
  - ``GET /favicon.ico`` -> 404

Uses ``daemon_threads = True`` and ``block_on_close = False`` so Kodi 21/22
shutdown never hangs waiting on stalled client or FlareSolverr sockets.
"""
import json
import re
import urllib.parse as urlparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

from kanso_megacloud.extractor import extract_megacloud_sources
from kanso_megacloud.keys import get_decryption_keys

_XRAX_RE = re.compile(r'^/([a-zA-Z0-9_-]+)$')
SERVICE_VERSION = "1.1.0"


class HTTPRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        try:
            parsed = urlparse.urlsplit(self.path)
            query = dict(urlparse.parse_qsl(parsed.query))

            keys_url = getattr(self.server, 'keys_url', None)
            fs_enable = getattr(self.server, 'fs_enable', False)
            fs_url = getattr(self.server, 'fs_url', 'http://localhost:8191/v1')
            fs_timeout = getattr(self.server, 'fs_timeout', 30.0)
            cache_dir = getattr(self.server, 'cache_dir', None)
            log_fn = getattr(self.server, 'log_fn', None)

            # Route 1: favicon.ico
            if parsed.path == "/favicon.ico":
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                return

            # Route 2: Health check
            if parsed.path == "/health":
                keys = get_decryption_keys(keys_url=keys_url, cache_dir=cache_dir)
                self.send_json(200, {
                    "status": "ok",
                    "addon_id": "service.kanso.megacloud",
                    "version": getattr(self.server, 'service_version', SERVICE_VERSION),
                    "keys_loaded": bool(isinstance(keys, dict) and keys.get("vidstr")),
                    "flaresolverr_enabled": bool(fs_enable),
                })
                return

            # Route 3: GET /get?url=<embedUrl> and alias GET /api/mega?url=<embedUrl>
            if parsed.path in ("/get", "/api/mega"):
                embed_url = query.get("url")
                if not embed_url:
                    self.send_error_json(404, "No URL provided.")
                    return

                try:
                    embed_url = urlparse.unquote(embed_url)
                    url_parsed = urlparse.urlparse(embed_url)
                    if url_parsed.scheme not in ("http", "https") or not url_parsed.netloc:
                        raise ValueError("Invalid URL scheme or host")
                except Exception:
                    self.send_error_json(404, "Invalid URL provided.")
                    return

                referer = urlparse.unquote(query.get("referer", "")) or "https://hianime.to/"
                try:
                    result = extract_megacloud_sources(
                        embed_url,
                        referer=referer,
                        keys_url=keys_url,
                        fs_enable=fs_enable,
                        fs_url=fs_url,
                        fs_timeout=fs_timeout,
                        cache_dir=cache_dir,
                        log_fn=log_fn,
                        raise_on_error=True,
                    )
                    self.send_json(200, result)
                except Exception as exc:
                    self.send_error_json(500, f"Decryption error: {exc}")
                return

            # Route 4: GET /<xrax> (mega-embed-2 / Goldenfreddy0703/Otaku shorthand)
            xrax_match = _XRAX_RE.match(parsed.path)
            if xrax_match:
                xrax = xrax_match.group(1)
                embed_url = f"https://megacloud.blog/embed-2/v3/e-1/{xrax}?k=1"
                referer = urlparse.unquote(query.get("referer", "")) or "https://hianime.to/"
                try:
                    result = extract_megacloud_sources(
                        embed_url,
                        referer=referer,
                        keys_url=keys_url,
                        fs_enable=fs_enable,
                        fs_url=fs_url,
                        fs_timeout=fs_timeout,
                        cache_dir=cache_dir,
                        log_fn=log_fn,
                        raise_on_error=True,
                    )
                    self.send_json(200, result)
                except Exception as exc:
                    self.send_error_json(500, f"Decryption error: {exc}")
                return

            # Route 5: Fallback 404
            self.send_error_json(404, "Invalid API request")

        except Exception as exc:
            self.send_error_json(500, f"Internal server error: {exc}")

    def send_json(self, status_code: int, data) -> None:
        try:
            body = json.dumps(data).encode('utf-8')
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            # Connection closed by client early
            pass

    def send_error_json(self, status_code: int, message: str) -> None:
        self.send_json(status_code, {"Error": message})

    def log_message(self, fmt, *args):
        # Silence stderr request spam to keep Kodi logs clean
        pass


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """Threaded HTTP server safe for instant Kodi 21/22 shutdown."""

    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False


def create_server(
    host: str = "127.0.0.1",
    port: int = 4000,
    *,
    keys_url: str | None = None,
    fs_enable: bool = False,
    fs_url: str = "http://localhost:8191/v1",
    fs_timeout: float = 30.0,
    cache_dir: str | None = None,
    log_fn=None,
    service_version: str = SERVICE_VERSION,
) -> ThreadedHTTPServer:
    """Create and configure a ``ThreadedHTTPServer`` instance."""
    server = ThreadedHTTPServer((host, int(port)), HTTPRequestHandler)
    server.keys_url = keys_url
    server.fs_enable = bool(fs_enable)
    server.fs_url = fs_url
    server.fs_timeout = float(fs_timeout)
    server.cache_dir = cache_dir
    server.log_fn = log_fn
    server.service_version = service_version
    return server
