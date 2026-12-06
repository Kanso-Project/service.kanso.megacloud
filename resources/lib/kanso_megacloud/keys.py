# -*- coding: utf-8 -*-
"""Thread-safe 3-tier MegaCloud decryption key manager.

Resolution order:
  1. In-memory cache (12-hour TTL)
  2. Writable disk cache (``megacloud_keys.json`` in ``cache_dir``)
  3. Bundled read-only ``keys/keys.json`` inside ``service.kanso.megacloud``
  4. Remote GitHub mirrors (on ``force_refresh=True`` or missing keys)
  5. Hardcoded ``DEFAULT_KEYS`` emergency fallback
"""
import json
import os
import tempfile
import threading
import time

from kanso_megacloud.transport import DEFAULT_USER_AGENT, http_get, safe_json_loads

CACHE_TTL_SECONDS = 43200  # 12 hours

DEFAULT_KEYS = {
    "vidstr": "pXJdDCTByENrAOGFOyziD",
    "_meta": {
        "source": "bundled_fallback",
        "description": "Megacloud decryption keys fallback",
        "last_updated": "2026-10-24T22:50:00Z",
    },
}

DEFAULT_KEY_URLS = [
    "https://raw.githubusercontent.com/Kanso-Project/service.kanso.megacloud/main/keys/keys.json",
]

# Resolve bundled keys/keys.json relative to this package:
# <addon_root>/resources/lib/kanso_megacloud/keys.py -> <addon_root>/keys/keys.json
_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED_KEYS_PATH = os.path.abspath(
    os.path.join(_PACKAGE_DIR, '..', '..', '..', 'keys', 'keys.json')
)


def _atomic_write_json(path: str, data: dict) -> None:
    """Write JSON atomically via temp file + os.replace."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix='.megacloud_keys_', suffix='.tmp', dir=parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _read_json_file(path: str):
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, dict) and data.get('vidstr'):
                return data
    except (OSError, ValueError, TypeError):
        return None
    return None


def _default_kodi_cache_dir() -> str:
    """Return Kodi profile dir for service.kanso.megacloud if running inside Kodi."""
    try:
        import xbmcaddon
        import xbmcvfs
        addon = xbmcaddon.Addon('service.kanso.megacloud')
        profile = addon.getAddonInfo('profile')
        if profile:
            translated = xbmcvfs.translatePath(profile)
            if translated:
                return translated
    except Exception:
        pass
    return ''


class KeyManager:
    """Thread-safe 3-tier key cache with remote mirror refresh."""

    def __init__(self, ttl_seconds: float = CACHE_TTL_SECONDS):
        self._ttl = float(ttl_seconds)
        self._lock = threading.Lock()
        self._cache = None
        self._cache_time = 0.0

    def clear(self) -> None:
        with self._lock:
            self._cache = None
            self._cache_time = 0.0

    def get_keys(
        self,
        *,
        force_refresh: bool = False,
        keys_url: str | None = None,
        cache_dir: str | None = None,
        bundled_path: str | None = None,
        http_get_fn=None,
        log_fn=None,
        timeout: float = 5.0,
    ) -> dict:
        now = time.time()
        with self._lock:
            if not force_refresh and self._cache and (now - self._cache_time < self._ttl):
                return self._cache

        resolved_cache_dir = cache_dir if cache_dir is not None else _default_kodi_cache_dir()
        cache_file = os.path.join(resolved_cache_dir, 'megacloud_keys.json') if resolved_cache_dir else ''

        # 1. Writable disk cache
        if not force_refresh and cache_file:
            disk_keys = _read_json_file(cache_file)
            if disk_keys:
                with self._lock:
                    self._cache = disk_keys
                    self._cache_time = now
                return disk_keys

        # 2. Bundled read-only keys/keys.json
        if not force_refresh:
            bundled = _read_json_file(bundled_path or BUNDLED_KEYS_PATH)
            if bundled:
                with self._lock:
                    self._cache = bundled
                    self._cache_time = now
                return bundled

        # 3. Remote mirror refresh
        urls = []
        if keys_url and keys_url.startswith(('http://', 'https://')):
            urls.append(keys_url)
        for url in DEFAULT_KEY_URLS:
            if url not in urls:
                urls.append(url)

        fetcher = http_get_fn or http_get
        headers = {"User-Agent": DEFAULT_USER_AGENT}
        for url in urls:
            try:
                raw = fetcher(url, headers=headers, timeout=float(timeout))
                data = raw if isinstance(raw, dict) else safe_json_loads(raw, default=None)
                if isinstance(data, dict) and data.get('vidstr'):
                    with self._lock:
                        self._cache = data
                        self._cache_time = now
                    if cache_file:
                        try:
                            _atomic_write_json(cache_file, data)
                        except OSError as exc:
                            if log_fn:
                                log_fn(f"Megacloud disk cache write error: {exc}", 'debug')
                    if log_fn:
                        log_fn("Megacloud: Keys refreshed from remote mirror", 'info')
                    return data
            except Exception as exc:
                if log_fn:
                    log_fn(f"Megacloud fetch keys failed from {url}: {exc}", 'debug')
                continue

        # 4. Final fallback: existing cache -> bundled -> DEFAULT_KEYS
        with self._lock:
            if self._cache:
                return self._cache
            bundled = _read_json_file(bundled_path or BUNDLED_KEYS_PATH)
            self._cache = bundled or dict(DEFAULT_KEYS)
            self._cache_time = now
            return self._cache


_DEFAULT_KEY_MANAGER = KeyManager()


def get_decryption_keys(**kwargs) -> dict:
    """Module-level convenience wrapper around the shared ``KeyManager``."""
    return _DEFAULT_KEY_MANAGER.get_keys(**kwargs)
