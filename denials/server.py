"""The review desk: a small local web server.

python -m denials.server                     read letters with recorded model answers
python -m denials.server --model-url URL     read letters with a running llama.cpp server
"""

import argparse
import json
import re
import urllib.error
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import model
from .confidence import ACCEPT_AT, load_tables
from .fields import FIELDS, REASONS
from .intake import MAX_BYTES, Refused, read_letter
from .pipeline import as_dict, decide
from .pipeline import read_letter as ask_readers
from .store import NotFound, Outdated, Rejected, Store

STATIC = Path(__file__).parent / "static"
DATA = Path(__file__).parent.parent / "data"
RESULTS = Path(__file__).parent.parent / "results" / "evaluation.json"
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
LETTER = re.compile(r"/api/letters/(\d{1,9})")
FIELD = re.compile(r"/api/letters/(\d{1,9})/fields/(\w+)")
RECORD = re.compile(r"/api/letters/(\d{1,9})/record")
SAMPLE = re.compile(r"/api/samples/([\w-]+)")


class Desk:
    """Everything the page can do, without HTTP."""

    def __init__(self, store, source, tables=None):
        self.store, self.source, self.tables = store, source, tables or load_tables()
        self.samples = {s["id"]: s for s in json.loads((DATA / "samples.json").read_text())}

    def options(self):
        return {"samples": [{k: s[k] for k in ("id", "title")} for s in self.samples.values()],
                "fields": FIELDS, "reasons": REASONS, "accept_at": ACCEPT_AT}

    def open_sample(self, name):
        if name not in self.samples:
            raise NotFound("There is no such sample.")
        return self.take(f"{name}.txt", self.samples[name]["text"].encode())

    def take(self, name, data):
        """Check the file, read it, decide each field, save it."""
        text = read_letter(data)
        try:
            answers, mode = ask_readers(text, self.source), "both"
        except (model.NotRecorded, urllib.error.URLError, TimeoutError):
            answers, mode = ask_readers(text), "rules"
        readings = [as_dict(r) for r in decide(answers, self.tables[mode])]
        return self.store.get(self.store.add(name[:120], text, mode, readings))

    def review(self, letter, field, body):
        if not isinstance(body, dict) or not isinstance(body.get("version"), int):
            raise Rejected("The request is incomplete.")
        return self.store.review(letter, field, body.get("who"), body.get("action"), body["version"],
                                 body.get("quote"), body.get("reason"))


class Handler(BaseHTTPRequestHandler):
    desk = None

    def do_GET(self):
        self.answer(self.get)

    def do_POST(self):
        self.answer(self.post)

    def answer(self, action):
        """Run the action and turn known problems into a status and a sentence."""
        try:
            if not self.is_local():
                self.reply_json(403, {"error": "Only pages from this computer may use this server."})
                return
            action(urlparse(self.path))
        except (Refused, Rejected) as problem:
            self.reply_json(422, {"error": str(problem)})
        except NotFound as problem:
            self.reply_json(404, {"error": str(problem)})
        except Outdated as problem:
            self.reply_json(409, {"error": str(problem)})
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.reply_json(400, {"error": "The request is not valid JSON."})

    def is_local(self):
        """Refuse other host names and other sites' pages, which could otherwise reach this server."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        return host.rsplit(":", 1)[0] in ("127.0.0.1", "localhost") and origin in (None, f"http://{host}")

    def get(self, url):
        if url.path == "/api/options":
            self.reply_json(200, self.desk.options())
        elif url.path == "/api/evaluation":
            self.reply(200, "application/json", RESULTS.read_bytes())
        elif match := LETTER.fullmatch(url.path):
            self.reply_json(200, self.desk.store.get(int(match[1])))
        elif match := RECORD.fullmatch(url.path):
            self.reply_json(200, self.desk.store.record(int(match[1])))
        else:
            file = STATIC / (url.path.lstrip("/") or "index.html")
            if file.parent != STATIC or file.suffix not in TYPES or not file.is_file():
                raise NotFound("Not found.")
            self.reply(200, TYPES[file.suffix], file.read_bytes())

    def post(self, url):
        body = self.body()
        if match := SAMPLE.fullmatch(url.path):
            self.reply_json(201, self.desk.open_sample(match[1]))
        elif url.path == "/api/letters":
            name = parse_qs(url.query).get("name", ["letter.txt"])[0]
            self.reply_json(201, self.desk.take(name, body))
        elif match := FIELD.fullmatch(url.path):
            self.reply_json(200, self.desk.review(int(match[1]), match[2], json.loads(body)))
        else:
            raise NotFound("Not found.")

    def body(self):
        length = self.headers.get("Content-Length", "0")
        if not re.fullmatch(r"\d{1,9}", length, re.ASCII) or int(length) > MAX_BYTES + 1:
            self.close_connection = True  # the rest of the request is not read
            raise Refused(f"The file is larger than {MAX_BYTES // 1024} KB. A letter is much smaller.")
        return self.rfile.read(int(length))

    def reply_json(self, status, content):
        self.reply(status, "application/json", json.dumps(content).encode())

    def reply(self, status, kind, content):
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_):
        pass


def start(desk, port=0):
    """Port 0 picks a free one. The socket is already listening when this returns."""
    handler = type("DeskHandler", (Handler,), {"desk": desk})
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def recordings():
    return model.Recording(*sorted((DATA / "recordings").glob("*.jsonl.gz")))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=0, help="default: any free port")
    parser.add_argument("--no-open", action="store_true", help="do not open a browser")
    parser.add_argument("--db", default=":memory:", help="a file keeps the letters and history between runs")
    parser.add_argument("--model-url", help="address of a llama.cpp server")
    args = parser.parse_args()
    source = model.Server(args.model_url) if args.model_url else recordings()
    server = start(Desk(Store(args.db), source), args.port)
    link = f"http://127.0.0.1:{server.server_port}/"
    print(f"The review desk is running at {link}  (Ctrl+C to stop)", flush=True)
    if not args.no_open:
        webbrowser.open(link)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
