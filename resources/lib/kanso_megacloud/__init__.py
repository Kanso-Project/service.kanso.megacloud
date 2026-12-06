# -*- coding: utf-8 -*-
"""kanso_megacloud — Dual-mode MegaCloud / Rabbitstream decryption package.

Can be imported directly in-process by Kodi add-ons (via ``xbmc.python.module``)
or launched as a standalone HTTP webservice (inside Kodi ``xbmc.service`` or
bare Python ``python3 -m kanso_megacloud``).
"""
from kanso_megacloud.decryptor import (
    KEYGEN_HASH_MULT_VAL,
    KEYGEN_SHIFT_VAL,
    KEYGEN_XOR_VAL,
    LCG_ADD,
    LCG_MULT,
    MegacloudDecryptor,
)
from kanso_megacloud.extractor import extract_megacloud_sources, extract_nonce
from kanso_megacloud.httpserver import (
    HTTPRequestHandler,
    SERVICE_VERSION,
    ThreadedHTTPServer,
    create_server,
)
from kanso_megacloud.keys import (
    BUNDLED_KEYS_PATH,
    CACHE_TTL_SECONDS,
    DEFAULT_KEYS,
    DEFAULT_KEY_URLS,
    KeyManager,
    get_decryption_keys,
)
from kanso_megacloud.transport import (
    DEFAULT_USER_AGENT,
    create_tls_context,
    fetch_via_flaresolverr,
    http_get,
    safe_json_loads,
    unwrap_html_json,
)

__version__ = SERVICE_VERSION

__all__ = [
    "__version__",
    "BUNDLED_KEYS_PATH",
    "CACHE_TTL_SECONDS",
    "DEFAULT_KEYS",
    "DEFAULT_KEY_URLS",
    "DEFAULT_USER_AGENT",
    "HTTPRequestHandler",
    "KEYGEN_HASH_MULT_VAL",
    "KEYGEN_SHIFT_VAL",
    "KEYGEN_XOR_VAL",
    "KeyManager",
    "LCG_ADD",
    "LCG_MULT",
    "MegacloudDecryptor",
    "SERVICE_VERSION",
    "ThreadedHTTPServer",
    "create_server",
    "create_tls_context",
    "extract_megacloud_sources",
    "extract_nonce",
    "fetch_via_flaresolverr",
    "get_decryption_keys",
    "http_get",
    "safe_json_loads",
    "unwrap_html_json",
]
