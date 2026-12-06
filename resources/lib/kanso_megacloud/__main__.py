# -*- coding: utf-8 -*-
"""Standalone CLI entrypoint for running kanso_megacloud outside Kodi.

Example:
    PYTHONPATH=resources/lib python3 -m kanso_megacloud --host 127.0.0.1 --port 4000
"""
import argparse
import signal
import sys

from kanso_megacloud.httpserver import create_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kanso_megacloud",
        description="Run the Kanso MegaCloud decryption HTTP webservice standalone (no Kodi required).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1; use 0.0.0.0 for LAN)")
    parser.add_argument("--port", type=int, default=4000, help="TCP port (default: 4000)")
    parser.add_argument("--keys-url", default=None, help="Custom keys.json URL override")
    parser.add_argument("--cache-dir", default="", help="Directory for megacloud_keys.json disk cache")
    parser.add_argument("--fs-enable", action="store_true", help="Enable FlareSolverr bypass")
    parser.add_argument("--fs-url", default="http://localhost:8191/v1", help="FlareSolverr /v1 URL")
    parser.add_argument("--fs-timeout", type=float, default=30.0, help="FlareSolverr timeout in seconds")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    def _log(msg, level='info'):
        sys.stderr.write(f"[kanso_megacloud:{level}] {msg}\n")
        sys.stderr.flush()

    server = create_server(
        host=args.host,
        port=args.port,
        keys_url=args.keys_url,
        fs_enable=args.fs_enable,
        fs_url=args.fs_url,
        fs_timeout=args.fs_timeout,
        cache_dir=args.cache_dir or None,
        log_fn=_log,
    )

    def _handle_signal(signum, _frame):
        _log(f"Received signal {signum}, shutting down...", "info")
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, _handle_signal)
    _log(f"Listening on http://{args.host}:{args.port} (FlareSolverr: {args.fs_enable})", "info")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        _log("Server stopped.", "info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
