# -*- coding: utf-8 -*-
import xbmc
import xbmcaddon
import threading
from resources.lib.httpserver import ThreadedHTTPServer, HTTPRequestHandler

ADDON = xbmcaddon.Addon('service.kanso.megacloud')

def get_settings():
    try:
        port_str = ADDON.getSetting('port')
        port = int(port_str) if port_str else 4000
    except ValueError:
        port = 4000
    
    autostart = ADDON.getSetting('autostart') != 'false'
    keys_url = ADDON.getSetting('keys_url') or "https://raw.githubusercontent.com/Kanso-Project/service.kanso.megacloud/main/keys/keys.json"
    
    fs_enable = ADDON.getSetting('fs_enable') == 'true'
    fs_url = ADDON.getSetting('fs_url') or "http://localhost:8191/v1"
    try:
        fs_timeout_str = ADDON.getSetting('fs_timeout')
        fs_timeout = int(fs_timeout_str) if fs_timeout_str else 30
    except ValueError:
        fs_timeout = 30
        
    return port, autostart, keys_url, fs_enable, fs_url, fs_timeout

class HTTPServerRunner(threading.Thread):
    def __init__(self, port, keys_url, fs_enable, fs_url, fs_timeout):
        super().__init__()
        self._port = port
        self._keys_url = keys_url
        self._fs_enable = fs_enable
        self._fs_url = fs_url
        self._fs_timeout = fs_timeout
        self._server = None

    def run(self):
        try:
            self._server = ThreadedHTTPServer(("", self._port), HTTPRequestHandler)
            self._server.keys_url = self._keys_url
            self._server.fs_enable = self._fs_enable
            self._server.fs_url = self._fs_url
            self._server.fs_timeout = self._fs_timeout
            xbmc.log(f"[service.kanso.megacloud] Server started at port {self._port} (FlareSolverr enabled: {self._fs_enable})", xbmc.LOGINFO)
            self._server.serve_forever()
        except Exception as e:
            xbmc.log(f"[service.kanso.megacloud] Server error: {str(e)}", xbmc.LOGERROR)
        finally:
            if self._server:
                self._server.server_close()
            xbmc.log("[service.kanso.megacloud] Server closed", xbmc.LOGINFO)

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server = None

class MegacloudServiceMonitor(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self._port, self._autostart, self._keys_url, self._fs_enable, self._fs_url, self._fs_timeout = get_settings()
        self._server_runner = None
        self._lock = threading.Lock()

    def start_server(self):
        with self._lock:
            if self._autostart and self._server_runner is None:
                xbmc.log(f"[service.kanso.megacloud] Launching server on port {self._port}", xbmc.LOGINFO)
                self._server_runner = HTTPServerRunner(
                    self._port, self._keys_url, self._fs_enable, self._fs_url, self._fs_timeout
                )
                self._server_runner.start()

    def stop_server(self):
        with self._lock:
            if self._server_runner is not None:
                xbmc.log("[service.kanso.megacloud] Stopping server", xbmc.LOGINFO)
                self._server_runner.stop()
                self._server_runner.join()
                self._server_runner = None

    def onSettingsChanged(self):
        new_port, new_autostart, new_keys_url, new_fs_enable, new_fs_url, new_fs_timeout = get_settings()
        
        restart = False
        with self._lock:
            if (new_port != self._port or 
                new_autostart != self._autostart or 
                new_keys_url != self._keys_url or
                new_fs_enable != self._fs_enable or
                new_fs_url != self._fs_url or
                new_fs_timeout != self._fs_timeout):
                restart = True
                
        if restart:
            xbmc.log("[service.kanso.megacloud] Settings changed, restarting server...", xbmc.LOGINFO)
            self.stop_server()
            with self._lock:
                self._port = new_port
                self._autostart = new_autostart
                self._keys_url = new_keys_url
                self._fs_enable = new_fs_enable
                self._fs_url = new_fs_url
                self._fs_timeout = new_fs_timeout
            self.start_server()


if __name__ == '__main__':
    monitor = MegacloudServiceMonitor()
    if not monitor.waitForAbort(2):
        monitor.start_server()
        monitor.waitForAbort()
        monitor.stop_server()
