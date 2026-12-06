# -*- coding: utf-8 -*-
"""Backwards-compatibility shim re-exporting ``kanso_megacloud`` symbols."""
try:
    from kanso_megacloud.decryptor import MegacloudDecryptor
    from kanso_megacloud.extractor import extract_megacloud_sources, extract_nonce
    from kanso_megacloud.keys import DEFAULT_KEYS, KeyManager, get_decryption_keys
    from kanso_megacloud.transport import fetch_via_flaresolverr
except ImportError:
    from resources.lib.kanso_megacloud.decryptor import MegacloudDecryptor
    from resources.lib.kanso_megacloud.extractor import extract_megacloud_sources, extract_nonce
    from resources.lib.kanso_megacloud.keys import DEFAULT_KEYS, KeyManager, get_decryption_keys
    from resources.lib.kanso_megacloud.transport import fetch_via_flaresolverr

__all__ = [
    "DEFAULT_KEYS",
    "KeyManager",
    "MegacloudDecryptor",
    "extract_megacloud_sources",
    "extract_nonce",
    "fetch_via_flaresolverr",
    "get_decryption_keys",
]
