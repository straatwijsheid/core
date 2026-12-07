"""A local web server for the tiled map, which needs HTTP range requests (Python's http.server has none).

  python src/serve.py [DIR] [--port 8772]       default: build/output/maplibre; listens on this machine only (127.0.0.1)"""
from __future__ import annotations

import argparse
import os
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import config


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """(first, last) byte for a single `bytes=a-b`, `bytes=a-` or `bytes=-n` header, else None (serve the whole file)."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", header or "")
    if not m or m.group(1) == m.group(2) == "":
        return None
    if m.group(1) == "":
        first, last = max(size - int(m.group(2)), 0), size - 1
    else:
        first, last = int(m.group(1)), int(m.group(2)) if m.group(2) else size - 1
    last = min(last, size - 1)
    return (first, last) if first <= last else None


class RangeHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript", ".pmtiles": "application/octet-stream"}
    _left = None

    def send_head(self):
        self._left = None
        path = self.translate_path(self.path)
        rng = parse_range(self.headers.get("Range"), os.path.getsize(path)) if os.path.isfile(path) else None
        if rng is None:
            return super().send_head()
        first, last = rng
        f = open(path, "rb")
        f.seek(first)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {first}-{last}/{os.path.getsize(path)}")
        self.send_header("Content-Length", str(last - first + 1))
        self.end_headers()
        self._left = last - first + 1
        return f

    def copyfile(self, source, outputfile):
        if self._left is None:
            return super().copyfile(source, outputfile)
        left = self._left
        while left > 0:
            buf = source.read(min(65536, left))
            if not buf:
                break
            outputfile.write(buf)
            left -= len(buf)

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def log_message(self, *args):
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", nargs="?", default=str(config.OUTPUT / "maplibre"))
    ap.add_argument("--port", type=int, default=8772)
    a = ap.parse_args(argv)
    if not os.path.isdir(a.dir):
        sys.exit(f"no such directory: {a.dir}")
    print(f"http://127.0.0.1:{a.port}/  ({a.dir})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), partial(RangeHandler, directory=a.dir)).serve_forever()


if __name__ == "__main__":
    main()
