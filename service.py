# -*- coding: utf-8 -*-
"""Kodi 21 (Omega) & Kodi 22 (Piers) background service for service.kanso.megacloud.

Default mode is in-process library only (``autostart = false``) so Kanso users
incur zero open ports or background server threads. Enabling ``autostart`` in
add-on settings hot-starts the backwards-compatible HTTP webservice on port
4000 immediately via ``onSettingsChanged()`` for ``Goldenfreddy0703/Otaku`` or
LAN clients.
"""
import os
import sys
import threading

import xbmc
import xbmcaddon
import xbmcvfs

_ADDON_ID = 'service.kanso.megacloud'
_DEFAULT_KEYS_URL = (
    'https://raw.githubusercontent.com/Kanso-Project/'
    'service.kanso.megacloud/main/keys/keys.json'
)

# Ensure resources/lib is importable whether launched as xbmc.service or directly
_LIB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib')
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)

from kanso_megacloud.httpserver import create_server  # noqa: E402


def _kodi_log(message: str, level: str = 'info') -> None:
    level_map = {
        'debug': xbmc.LOGDEBUG,
        'info': xbmc.LOGINFO,
        'warning': xbmc.LOGWARNING,
        'error': xbmc.LOGERROR,
    }
    xbmc.log(f"[{_ADDON_ID}] {message}", level_map.get(level, xbmc.LOGINFO))


def _get_bool(addon, setting_id: str, default: bool) -> bool:
    try:
        if hasattr(addon, 'getSettingBool'):
            return bool(addon.getSettingBool(setting_id))
    except Exception:
        pass
    try:
        val = str(addon.getSetting(setting_id) or '').strip().lower()
        if val in ('true', '1', 'yes'):
            return True
        if val in ('false', '0', 'no'):
            return False
    except Exception:
        pass
    return default


def _get_int(addon, setting_id: str, default: int, minimum: int = 1, maximum: int = 65535) -> int:
    val = None
    try:
        if hasattr(addon, 'getSettingInt'):
            val = int(addon.getSettingInt(setting_id))
    except Exception:
        val = None
    if val is None:
        try:
            raw = str(addon.getSetting(setting_id) or '').strip()
            val = int(raw) if raw else default
        except Exception:
            val = default
    if val < minimum or val > maximum:
        return default
    return val


def _get_str(addon, setting_id: str, default: str) -> str:
    try:
        if hasattr(addon, 'getSettingString'):
            val = addon.getSettingString(setting_id)
            if val is not None and str(val).strip():
                return str(val).strip()
    except Exception:
        pass
    try:
        val = addon.getSetting(setting_id)
        if val is not None and str(val).strip():
            return str(val).strip()
    except Exception:
        pass
    return default


def get_settings() -> dict:
    """Read fresh add-on settings safely on both Kodi 21 (Omega) and Kodi 22 (Piers)."""
    addon = xbmcaddon.Addon(_ADDON_ID)
    autostart = _get_bool(addon, 'autostart', False)
    port = _get_int(addon, 'port', 4000, minimum=1024, maximum=65535)
    bind_host = _get_str(addon, 'bind_host', '127.0.0.1')
    if bind_host not in ('127.0.0.1', '0.0.0.0'):
        bind_host = '127.0.0.1'
    keys_url = _get_str(addon, 'keys_url', _DEFAULT_KEYS_URL)
    fs_enable = _get_bool(addon, 'fs_enable', False)
    fs_url = _get_str(addon, 'fs_url', 'http://localhost:8191/v1')
    fs_timeout = _get_int(addon, 'fs_timeout', 30, minimum=5, maximum=120)

    cache_dir = ''
    try:
        profile = addon.getAddonInfo('profile')
        if profile:
            cache_dir = xbmcvfs.translatePath(profile) or ''
            if cache_dir:
                os.makedirs(cache_dir, exist_ok=True)
    except Exception:
        cache_dir = ''

    version = '1.1.0'
    try:
        version = str(addon.getAddonInfo('version') or version)
    except Exception:
        pass

    return {
        'autostart': autostart,
        'bind_host': bind_host,
        'port': port,
        'keys_url': keys_url,
        'fs_enable': fs_enable,
        'fs_url': fs_url,
        'fs_timeout': fs_timeout,
        'cache_dir': cache_dir,
        'version': version,
    }


class HTTPServerRunner(threading.Thread):
    """Daemon thread hosting the standalone MegaCloud HTTP webservice."""

    def __init__(self, settings: dict):
        super().__init__(name='KansoMegacloudHTTP', daemon=True)
        self._settings = dict(settings)
        self._server = None
        self._ready = threading.Event()
        self._stop_requested = threading.Event()
        self._lock = threading.Lock()

    def run(self) -> None:
        cfg = self._settings
        try:
            server = create_server(
                host=cfg['bind_host'],
                port=cfg['port'],
                keys_url=cfg['keys_url'],
                fs_enable=cfg['fs_enable'],
                fs_url=cfg['fs_url'],
                fs_timeout=cfg['fs_timeout'],
                cache_dir=cfg['cache_dir'] or None,
                log_fn=_kodi_log,
                service_version=cfg['version'],
            )
            with self._lock:
                self._server = server
                stop_now = self._stop_requested.is_set()
            self._ready.set()
            if stop_now:
                return
            _kodi_log(
                f"HTTP webservice listening on http://{cfg['bind_host']}:{cfg['port']} "
                f"(FlareSolverr: {cfg['fs_enable']})",
                'info',
            )
            server.serve_forever(poll_interval=0.25)
        except OSError as exc:
            _kodi_log(
                f"Failed to bind HTTP webservice on {cfg['bind_host']}:{cfg['port']}: {exc}",
                'error',
            )
        except Exception as exc:
            _kodi_log(f"HTTP webservice error: {exc}", 'error')
        finally:
            self._ready.set()
            with self._lock:
                srv = self._server
                self._server = None
            if srv is not None:
                try:
                    srv.server_close()
                except Exception:
                    pass
            _kodi_log("HTTP webservice stopped", 'info')

    def stop(self) -> None:
        self._stop_requested.set()
        self._ready.wait(timeout=2.0)
        with self._lock:
            srv = self._server
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass


class MegacloudServiceMonitor(xbmc.Monitor):
    """Lifecycle monitor supporting zero-restart HTTP webservice toggle."""

    def __init__(self):
        super().__init__()
        self._settings = get_settings()
        self._server_runner = None
        self._lock = threading.Lock()

    def start_server(self) -> None:
        with self._lock:
            if self._settings['autostart'] and self._server_runner is None:
                _kodi_log(
                    f"Launching HTTP webservice on {self._settings['bind_host']}:{self._settings['port']}",
                    'info',
                )
                runner = HTTPServerRunner(self._settings)
                self._server_runner = runner
                runner.start()

    def stop_server(self) -> None:
        with self._lock:
            runner = self._server_runner
            self._server_runner = None
        if runner is not None:
            _kodi_log("Stopping HTTP webservice", 'info')
            runner.stop()
            runner.join(timeout=3.0)

    def onSettingsChanged(self) -> None:
        new_settings = get_settings()
        with self._lock:
            changed = new_settings != self._settings
        if not changed:
            return
        _kodi_log("Settings changed; applying updated HTTP webservice state", 'info')
        self.stop_server()
        with self._lock:
            self._settings = new_settings
        self.start_server()


if __name__ == '__main__':
    monitor = MegacloudServiceMonitor()
    if not monitor.waitForAbort(2):
        monitor.start_server()
        monitor.waitForAbort()
        monitor.stop_server()
