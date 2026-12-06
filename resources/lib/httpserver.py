# -*- coding: utf-8 -*-
"""Backwards-compatibility shim re-exporting ``kanso_megacloud.httpserver``."""
try:
    from kanso_megacloud.httpserver import (
        HTTPRequestHandler,
        SERVICE_VERSION,
        ThreadedHTTPServer,
        create_server,
    )
except ImportError:
    from resources.lib.kanso_megacloud.httpserver import (
        HTTPRequestHandler,
        SERVICE_VERSION,
        ThreadedHTTPServer,
        create_server,
    )

__all__ = [
    "HTTPRequestHandler",
    "SERVICE_VERSION",
    "ThreadedHTTPServer",
    "create_server",
]
