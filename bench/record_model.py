"""Record the model's answers for a letter set. Needs llama-server and the model file; nothing else does.

python -m bench.record_model --server PATH/llama-server --model PATH/Qwen3-1.7B-Q8_0.gguf develop
"""

import argparse
import datetime
import gzip
import hashlib
import json
import os
import platform
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from denials.model import Server, make_request, request_key
from letters.make import load

RECORDINGS = Path(__file__).parent.parent / "data" / "recordings"
WORKERS = 4


def start_server(binary, model):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    process = subprocess.Popen(
        [binary, "-m", model, "--host", "127.0.0.1", "--port", str(port), "--jinja", "-ngl", "99",
         "-c", str(4096 * WORKERS), "-np", str(WORKERS)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(240):
        try:
            urllib.request.urlopen(f"{url}/health", timeout=2)
            return process, url
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(0.5)
    process.terminate()
    raise SystemExit("llama-server did not start")


def checksum(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("sets", nargs="+")
    args = parser.parse_args()
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    version = subprocess.run([args.server, "--version"], capture_output=True, text=True)
    process, url = start_server(args.server, args.model)
    try:
        for name in args.sets:
            load_average, start = round(os.getloadavg()[0], 1), time.time()
            requests = [make_request(letter["text"]) for letter in load(name)]
            with ThreadPoolExecutor(WORKERS) as pool:
                answers = list(pool.map(Server(url).ask, requests))
            seconds = round(time.time() - start, 1)
            about = {
                "model": Path(args.model).name,
                "model_sha256": checksum(args.model),
                "llama_cpp": (version.stdout + version.stderr).strip().splitlines()[0],
                "machine": f"{platform.machine()} {platform.system()}, {WORKERS} letters at a time",
                "recorded": datetime.date.today().isoformat(), "load_average": load_average,
                "letters": len(requests), "seconds": seconds,
            }
            lines = [about] + sorted(({"key": request_key(r), "tokens": a} for r, a in zip(requests, answers,
                                     strict=True)), key=lambda x: x["key"])
            data = "".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines).encode()
            (RECORDINGS / f"{name}.jsonl.gz").write_bytes(gzip.compress(data, mtime=0))
            print(f"{name}: {len(requests)} letters in {seconds} s", flush=True)
    finally:
        process.terminate()
        process.wait()


if __name__ == "__main__":
    main()
