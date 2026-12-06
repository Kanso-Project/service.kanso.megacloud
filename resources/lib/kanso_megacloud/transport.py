# -*- coding: utf-8 -*-
"""Hardened pure-stdlib HTTP transport and FlareSolverr helper for kanso_megacloud.

Uses modern ``ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)``, float timeout
precision, defensive JSON parsing, and JA3/JA4-compliant FlareSolverr direct
HTML retrieval (``returnOnlyCookies: False``).
"""
import json
import re
import ssl
import urllib.error
import urllib.request

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) "
    "Gecko/20100101 Firefox/133.0"
)


def create_tls_context() -> ssl.SSLContext:
    """Create a Python 3.11-3.14 clean TLS client context."""
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    if hasattr(ssl, 'TLSVersion'):
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def safe_json_loads(raw, default=None):
    """Parse JSON defensively without raising on HTML/challenge payloads."""
    if raw is None:
        return default
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8', errors='replace')
    if not isinstance(raw, str):
        return default
    text = raw.strip()
    if not text:
        return default
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return default


def unwrap_html_json(raw_resp: str) -> str:
    """Extract embedded JSON from FlareSolverr HTML wrappers (e.g. ``<pre>{...}</pre>``)."""
    if not isinstance(raw_resp, str):
        return ''
    lower = raw_resp.lower()
    if '<pre' in lower or '<body' in lower or '<html' in lower:
        json_match = re.search(r'(\{.*\}|\[.*\])', raw_resp, re.DOTALL)
        if json_match:
            return json_match.group(1)
    return raw_resp


def http_get(url: str, headers: dict | None = None, timeout: float = 10.0) -> str:
    """Perform a GET request using stdlib urllib with modern TLS and float timeout."""
    req_headers = dict(headers or {})
    if 'User-Agent' not in req_headers:
        req_headers['User-Agent'] = DEFAULT_USER_AGENT
    req = urllib.request.Request(url, headers=req_headers, method='GET')
    ctx = create_tls_context()
    with urllib.request.urlopen(req, timeout=float(timeout), context=ctx) as resp:
        return resp.read().decode('utf-8', errors='replace')


def fetch_via_flaresolverr(
    url: str,
    referer: str,
    fs_url: str = "http://localhost:8191/v1",
    fs_timeout: float = 30.0,
) -> dict:
    """Fetch a URL directly through FlareSolverr (``returnOnlyCookies: False``)."""
    timeout_s = max(1.0, float(fs_timeout))
    payload = {
        "cmd": "request.get",
        "url": url,
        "maxTimeout": int(timeout_s * 1000),
        "returnOnlyCookies": False,
        "headers": {
            "Referer": referer,
            "X-Requested-With": "XMLHttpRequest",
        },
    }
    req_body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(
        fs_url,
        data=req_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    ctx = create_tls_context()
    with urllib.request.urlopen(req, timeout=timeout_s + 10.0, context=ctx) as resp:
        raw = resp.read().decode('utf-8', errors='replace')

    parsed = safe_json_loads(raw, default=None)
    if not isinstance(parsed, dict):
        raise RuntimeError("FlareSolverr returned non-JSON response")
    if parsed.get("status") != "ok":
        raise RuntimeError(f"FlareSolverr error: {parsed.get('message')}")
    solution = parsed.get("solution")
    return solution if isinstance(solution, dict) else {}
