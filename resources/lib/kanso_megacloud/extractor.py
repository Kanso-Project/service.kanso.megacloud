# -*- coding: utf-8 -*-
"""Unified MegaCloud / Rabbitstream embed source extractor.

Works identically when imported in-process (optionally injecting an add-on's
own HTTP transport via ``http_get_fn``) or when invoked by the standalone
HTTP webservice (with optional FlareSolverr bypass).
"""
import re
import urllib.parse

from kanso_megacloud.decryptor import MegacloudDecryptor
from kanso_megacloud.keys import get_decryption_keys
from kanso_megacloud.transport import (
    DEFAULT_USER_AGENT,
    fetch_via_flaresolverr,
    http_get,
    safe_json_loads,
    unwrap_html_json,
)

_NONCE_48_RE = re.compile(r'\b[a-zA-Z0-9]{48}\b')
_NONCE_3X16_RE = re.compile(
    r'\b([a-zA-Z0-9]{16})\b.*?\b([a-zA-Z0-9]{16})\b.*?\b([a-zA-Z0-9]{16})\b',
    re.DOTALL,
)


def extract_nonce(html: str) -> str | None:
    """Extract 48-char or 3x16-char concatenated client nonce from embed HTML."""
    if not html:
        return None
    match = _NONCE_48_RE.search(html)
    if match:
        return match.group(0)
    match2 = _NONCE_3X16_RE.search(html)
    if match2:
        return ''.join(match2.groups())
    return None


def _log(log_fn, msg: str, level: str = 'info') -> None:
    if log_fn:
        try:
            log_fn(msg, level)
        except TypeError:
            log_fn(msg)


def extract_megacloud_sources(
    embed_url: str,
    referer: str = "https://hianime.to/",
    keys_url: str | None = None,
    fs_enable: bool = False,
    fs_url: str = "http://localhost:8191/v1",
    fs_timeout: float = 30.0,
    timeout: float = 10.0,
    cache_dir: str | None = None,
    http_get_fn=None,
    log_fn=None,
    raise_on_error: bool = False,
) -> dict | None:
    """Extract video sources, subtitle tracks, and skip markers from a MegaCloud embed URL.

    Args:
        embed_url: Full embed URL or bare ``xrax`` video ID.
        referer: HTTP Referer header sent to embed/API endpoints.
        keys_url: Optional custom ``keys.json`` URL override.
        fs_enable: When True (and ``http_get_fn`` is not provided), use FlareSolverr.
        fs_url: FlareSolverr ``/v1`` endpoint URL.
        fs_timeout: FlareSolverr timeout in seconds.
        timeout: Direct HTTP GET timeout in seconds.
        cache_dir: Optional directory for disk key cache (``megacloud_keys.json``).
        http_get_fn: Optional callable ``(url, headers=..., timeout=...) -> str``.
        log_fn: Optional callable ``(message, level) -> None``.
        raise_on_error: When True, raise ``RuntimeError`` on failure (HTTP server mode).
            When False (default), log and return ``None`` (in-process library mode).
    """
    if not embed_url:
        if raise_on_error:
            raise ValueError("Empty embed URL")
        return None

    try:
        # Normalize bare xrax token to full embed URL
        if not embed_url.startswith(('http://', 'https://')):
            embed_url = f"https://megacloud.blog/embed-2/v3/e-1/{embed_url}?k=1"

        parsed = urllib.parse.urlparse(embed_url)
        scheme = parsed.scheme or 'https'
        domain = parsed.netloc
        parts = parsed.path.rstrip('/').split('/')
        xrax = parts[-1].split('?')[0]
        path = '/'.join(parts[:-1])
        get_sources_base = f"{scheme}://{domain}{path}/getSources?id="

        ua = DEFAULT_USER_AGENT
        cookies = []
        fetcher = http_get_fn or http_get
        req_timeout = float(timeout)

        # Step 1: Fetch embed HTML to extract client nonce
        if fs_enable and http_get_fn is None:
            solution = fetch_via_flaresolverr(embed_url, referer, fs_url, fs_timeout)
            html = solution.get("response", "")
            cookies = solution.get("cookies", []) or []
            ua = solution.get("userAgent") or ua
        else:
            headers = {
                "User-Agent": ua,
                "Referer": referer,
                "X-Requested-With": "XMLHttpRequest",
            }
            html = fetcher(embed_url, headers=headers, timeout=req_timeout)

        if not html:
            msg = f"Megacloud: Failed to load embed page: {embed_url}"
            _log(log_fn, msg, 'info')
            if raise_on_error:
                raise RuntimeError(msg)
            return None

        nonce = extract_nonce(html)
        if not nonce:
            msg = "Megacloud: Could not find nonce in embed page"
            _log(log_fn, msg, 'info')
            if raise_on_error:
                raise RuntimeError(msg)
            return None

        # Step 2: Fetch getSources JSON payload
        get_sources_url = f"{get_sources_base}{xrax}&_k={nonce}"
        headers = {
            "User-Agent": ua,
            "Referer": referer,
            "X-Requested-With": "XMLHttpRequest",
        }
        cookie_str = "; ".join(
            f"{c['name']}={c['value']}"
            for c in cookies
            if isinstance(c, dict) and 'name' in c and 'value' in c
        )
        if cookie_str:
            headers["Cookie"] = cookie_str

        raw_sources = None
        try:
            raw_sources = fetcher(get_sources_url, headers=headers, timeout=req_timeout)
        except Exception as exc:
            if fs_enable and http_get_fn is None:
                sol_sources = fetch_via_flaresolverr(get_sources_url, referer, fs_url, fs_timeout)
                raw_sources = unwrap_html_json(sol_sources.get("response", ""))
            else:
                raise exc

        response_json = (
            raw_sources
            if isinstance(raw_sources, dict)
            else safe_json_loads(unwrap_html_json(raw_sources or ''), default=None)
        )
        if not isinstance(response_json, dict):
            msg = f"Megacloud: getSources returned invalid JSON for {get_sources_url}"
            _log(log_fn, msg, 'error')
            if raise_on_error:
                raise RuntimeError(msg)
            return None

        # Step 3: Decrypt if encrypted (with automatic remote key refresh retry)
        if response_json.get("encrypted"):
            decryptor = MegacloudDecryptor()
            encrypted_payload = response_json.get("sources", "")

            keys = get_decryption_keys(
                force_refresh=False,
                keys_url=keys_url,
                cache_dir=cache_dir,
                http_get_fn=http_get_fn,
                log_fn=log_fn,
            )
            key = keys.get("vidstr") if isinstance(keys, dict) else None
            decrypted = decryptor.decrypt(encrypted_payload, nonce, key) if key else ""

            if not decrypted or not (decrypted.startswith('[') or decrypted.startswith('{')):
                _log(
                    log_fn,
                    "Megacloud: Decryption failed with cached key, refreshing keys from mirror...",
                    'info',
                )
                keys = get_decryption_keys(
                    force_refresh=True,
                    keys_url=keys_url,
                    cache_dir=cache_dir,
                    http_get_fn=http_get_fn,
                    log_fn=log_fn,
                )
                key = keys.get("vidstr") if isinstance(keys, dict) else None
                if key:
                    decrypted = decryptor.decrypt(encrypted_payload, nonce, key)

            parsed_sources = safe_json_loads(decrypted, default=None) if decrypted else None
            if parsed_sources is not None:
                response_json["sources"] = parsed_sources
            else:
                msg = "Megacloud: Failed to decrypt or parse sources JSON"
                _log(log_fn, msg, 'error')
                if raise_on_error:
                    raise RuntimeError(msg)
                response_json["sources"] = [{"file": ""}]

        return response_json

    except Exception as exc:
        _log(log_fn, f"Megacloud: Extractor error: {exc}", 'error')
        if raise_on_error:
            raise
        return None
