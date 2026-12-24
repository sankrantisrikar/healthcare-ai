import http.client
import json
import threading

import pytest

from denials.confidence import load_tables
from denials.intake import MAX_BYTES
from denials.model import Recording
from denials.server import Desk, recordings, start
from denials.store import Store

from .test_reading import LETTER


@pytest.fixture(scope="module")
def port():
    server = start(Desk(Store(), recordings()))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()
    server.server_close()


def call(port, method, path, body=None, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    connection.request(method, path, body, headers)
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, json.loads(data) if "json" in response.headers["Content-Type"] else data.decode()


def test_letter_without_a_recording_is_read_by_rules_only(port):
    status, letter = call(port, "POST", "/api/letters?name=mine.txt", LETTER)
    assert (status, letter["readers"], letter["name"]) == (201, "rules", "mine.txt")
    values = {f["field"]: f["value"] for f in letter["fields"]}
    assert values["denied_amount"] == "450.00"


def test_whole_way_from_sample_to_record(port):
    sample = call(port, "GET", "/api/options")[1]["samples"][0]["id"]
    letter = call(port, "POST", f"/api/samples/{sample}")[1]
    assert letter["readers"] == "both" and letter["waiting"]
    path = f"/api/letters/{letter['id']}"
    assert call(port, "GET", f"{path}/record")[0] == 422
    for f in letter["fields"]:
        if f["status"] == "waiting":
            body = json.dumps({"who": "Ana", "action": "not stated", "version": 1})
            assert call(port, "POST", f"{path}/fields/{f['field']}", body)[0] == 200
            assert call(port, "POST", f"{path}/fields/{f['field']}", body)[0] == 409
    assert call(port, "GET", f"{path}/record")[0] == 200
    assert call(port, "GET", path)[1]["history"][-1]["who"] == "Ana"


@pytest.mark.parametrize(("method", "path", "body", "status"), [
    ("POST", "/api/letters", b"%PDF-1.4", 422), ("POST", "/api/letters", b"", 422),
    ("POST", "/api/letters", b"x" * (MAX_BYTES + 5), 422), ("POST", "/api/letters/1/fields/member_id", b"{", 400),
    ("POST", "/api/letters/1/fields/member_id", b"\xff\xfe", 400),
    ("POST", "/api/letters/1/fields/member_id", b"[]", 422),
    ("GET", "/api/letters/999", None, 404), ("GET", "/../server.py", None, 404), ("GET", "/%2e%2e/store.py", None, 404),
    ("POST", "/api/samples/none", None, 404), ("GET", "/nothing", None, 404),
])
def test_bad_requests_get_a_clear_answer(port, method, path, body, status):
    found, content = call(port, method, path, body)
    assert found == status and content["error"].endswith(".")


def test_other_sites_cannot_use_the_server(port):
    assert call(port, "GET", "/api/options", Host="evil.example")[0] == 403
    assert call(port, "POST", "/api/letters", LETTER, Origin="http://evil.example")[0] == 403
    assert call(port, "GET", "/api/options", Origin=f"http://127.0.0.1:{port}")[0] == 200


def test_a_dead_model_server_falls_back_to_rules():
    from denials.model import Server
    desk = Desk(Store(), Server("http://127.0.0.1:9", timeout=2), load_tables())
    assert desk.take("a.txt", LETTER.encode())["readers"] == "rules"
    assert Recording().answers == {}
