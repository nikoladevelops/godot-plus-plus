"""Serves a Godot web export locally and opens it in your browser.

    python setup.py serve-web                       # serves test_project/export/web (python setup.py export-web)
    python setup.py serve-web path/to/export        # any folder with an exported index.html
    python setup.py serve-web --port 8080 --no-open

Why not `python -m http.server`: a web export with Thread Support needs
SharedArrayBuffer, which browsers enable only on a cross-origin-isolated page
(Cross-Origin-Opener-Policy: same-origin + Cross-Origin-Embedder-Policy:
require-corp), and the .wasm files must be served as application/wasm. Without
them the game stops at a blank page or "SharedArrayBuffer is not defined".
Caching is off, so a fresh export is always what loads. Only localhost is
served (pass --host 0.0.0.0 to test on a phone in your network).

Press Ctrl+C to stop.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "test_project" / "export" / "web"

# Headers every response gets (cross-origin isolation for threads, no cache).
ISOLATION_HEADERS: dict[str, str] = {
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}
MIME_TYPES: dict[str, str] = {
    ".wasm": "application/wasm",
    ".pck": "application/octet-stream",
    ".js": "text/javascript",
    ".html": "text/html",
    ".json": "application/json",
}


class GodotWebHandler(http.server.SimpleHTTPRequestHandler):
    """SimpleHTTPRequestHandler with the headers a Godot web export needs."""

    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **MIME_TYPES}

    def end_headers(self) -> None:
        for name, value in ISOLATION_HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - stdlib signature
        sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))


def make_server(directory: Path, host: str = "127.0.0.1", port: int = 8060) -> http.server.ThreadingHTTPServer:
    """A server for `directory` (port 0 picks a free port: tests use it)."""
    handler = functools.partial(GodotWebHandler, directory=str(directory))
    return http.server.ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py serve-web", description=(__doc__ or "").split("\n\n", 1)[0])
    ap.add_argument("directory", nargs="?", default=str(DEFAULT_DIR), help="folder with the exported index.html")
    ap.add_argument("--port", type=int, default=8060)
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = this machine only; 0.0.0.0 = your network")
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    directory = Path(args.directory).resolve()
    if not (directory / "index.html").is_file():
        print(f"No index.html in {directory}: export the project for the web first (python setup.py export-web).")
        return 2
    try:
        server = make_server(directory, args.host, args.port)
    except OSError as e:
        print(f"Cannot listen on {args.host}:{args.port} ({e}). Pick another port with --port.")
        return 2
    url = f"http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{server.server_address[1]}/"
    print(f"Serving {directory}\n  -> {url}   (Ctrl+C to stop)")
    if not args.no_open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
