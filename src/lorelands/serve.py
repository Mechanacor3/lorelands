"""Phase 3: browse finished worlds. Serves only what the viewer needs."""

import gzip
import json
import re
import socket
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

VIEWER = Path(__file__).parent / "viewer"
TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json", ".webp": "image/webp", ".png": "image/png",
}
WORLD_FILE = re.compile(
    r"/worlds/([\w-]+)/((?:world|legend|places|documents|settlements)\.json|tiles/index\.json|maps/terrain\.png|tiles/\d+/\d+/\d+\.webp)"
)
VIEWER_FILE = re.compile(r"/([\w-]+\.(?:html|js|css))")


def worlds(folder):
    """List the worlds that have been surveyed, painted ones first."""
    found = []
    for path in sorted(Path(folder).glob("*/world.json")):
        index = path.parent / "tiles" / "index.json"
        tiles = len(json.loads(index.read_text())) if index.exists() else 0
        found.append({"name": path.parent.name, "tiles": tiles, "documents": json.loads(path.read_text())["documents"]})
    return sorted(found, key=lambda world: world["tiles"] == 0)


@lru_cache(maxsize=8)
def _squeezed(file, tag):
    """Compress a large file once per version; the tag changes when the file does."""
    return gzip.compress(file.read_bytes(), 6)


def make_server(folder, host, port):
    folder = Path(folder).resolve()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/worlds.json":
                return self._send(json.dumps(worlds(folder)).encode(), ".json")
            if match := WORLD_FILE.fullmatch(url.path):
                file = folder / match[1] / match[2]
            elif match := VIEWER_FILE.fullmatch("/index.html" if url.path == "/" else url.path):
                file = VIEWER / match[1]
            else:
                return self.send_error(404)
            try:
                stat = file.stat()
                tag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
                if self.headers.get("If-None-Match") == tag:
                    return self._send(None, file.suffix, tag)
                if file.suffix == ".json" and stat.st_size > 50_000 and "gzip" in self.headers.get("Accept-Encoding", ""):
                    return self._send(_squeezed(file, tag), ".json", tag, squeezed=True)
                body = file.read_bytes()
            except OSError:
                if file.name in ("index.json", "settlements.json") and (folder / match[1] / "world.json").exists():
                    return self._send(b"{}", ".json")  # not painted or settled yet
                return self.send_error(404)
            # Tile addresses carry a hash of their content, so browsers can keep them for good.
            self._send(body, file.suffix, tag, forever=file.suffix == ".webp" and url.query.startswith("v="))

        do_HEAD = do_GET

        def _send(self, body, suffix, tag=None, forever=False, squeezed=False):
            self.send_response(304 if body is None else 200)
            self.send_header("Cache-Control", "public, max-age=31536000, immutable" if forever else "no-cache")
            if tag:
                self.send_header("ETag", tag)
            if suffix == ".json":
                self.send_header("Vary", "Accept-Encoding")
            if squeezed:
                self.send_header("Content-Encoding", "gzip")
            if body is not None:
                self.send_header("Content-Type", TYPES[suffix])
                self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if body is not None and self.command == "GET":
                self.wfile.write(body)

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        daemon_threads = True
        request_queue_size = 64

        def server_bind(self):
            if self.address_family == socket.AF_INET6:  # "::" should answer IPv4 as well
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    return Server((host, port), Handler)
