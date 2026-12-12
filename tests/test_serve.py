import http.client
import json
import threading

import pytest

from src.rag.serve import host_ok, make_server, origin_ok, parse_question


def test_host_and_origin_rules():
    assert host_ok("127.0.0.1:8000", 8000) and host_ok("localhost:8000", 8000)
    assert not host_ok("evil.com", 8000) and not host_ok("127.0.0.1:9", 8000) and not host_ok(None, 8000)
    assert origin_ok(None, 8000) and origin_ok("http://localhost:8000", 8000)
    assert not origin_ok("http://evil.com", 8000)


def test_parse_question():
    assert parse_question(b'{"question": "  hi  "}') == ("hi", None)
    assert parse_question(b"not json")[0] is None
    assert parse_question(b'{"question": ""}')[0] is None
    assert parse_question(b'["x"]')[0] is None
    assert parse_question(json.dumps({"question": "x" * 1001}).encode())[0] is None


@pytest.fixture
def server(tmp_path):
    (tmp_path / "index.html").write_text("<h1>page</h1>", encoding="utf-8")
    seen = []

    def ask(question):
        seen.append(question)
        if question == "boom":
            raise RuntimeError("secret internals")
        return {"response_type": "answer", "answer": "echo " + question, "citations": []}

    srv = make_server(tmp_path, ask, {"pipeline": "designA", "prompt_version": "v4", "model": "m"})
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv, seen
    srv.shutdown()
    srv.server_close()


def call(srv, method, path, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(method, path, body=body, headers=headers or {})
    response = conn.getresponse()
    data = response.read()
    conn.close()
    return response.status, data


def test_only_loopback_is_bound(server):
    assert server[0].server_address[0] == "127.0.0.1"


def test_health_page_and_chat(server):
    srv, seen = server
    status, data = call(srv, "GET", "/api/health")
    assert status == 200 and json.loads(data) == {"ok": True, "pipeline": "designA", "prompt_version": "v4", "model": "m"}
    status, data = call(srv, "GET", "/")
    assert status == 200 and b"<h1>page</h1>" in data
    status, data = call(srv, "POST", "/api/chat", json.dumps({"question": "Can I swim?"}))
    assert status == 200 and json.loads(data)["answer"] == "echo Can I swim?" and seen == ["Can I swim?"]


def test_bad_requests_are_refused_without_calling_the_pipeline(server):
    srv, seen = server
    assert call(srv, "POST", "/api/chat", "not json")[0] == 400
    assert call(srv, "POST", "/api/chat", json.dumps({"question": ""}))[0] == 400
    assert call(srv, "POST", "/api/other", "{}")[0] == 404
    assert call(srv, "POST", "/api/chat", "x" * 20000, {"Content-Length": "20000"})[0] == 413
    assert seen == []


def test_requests_from_other_sites_or_hosts_are_refused(server):
    srv, seen = server
    body = json.dumps({"question": "hi"})
    assert call(srv, "POST", "/api/chat", body, {"Origin": "http://evil.com"})[0] == 403
    assert call(srv, "POST", "/api/chat", body, {"Host": "evil.com"})[0] == 403
    assert call(srv, "GET", "/api/health", None, {"Host": "evil.com"})[0] == 403
    assert seen == []


def test_a_crash_in_the_pipeline_does_not_leak_internals(server):
    status, data = call(server[0], "POST", "/api/chat", json.dumps({"question": "boom"}))
    assert status == 500 and b"secret internals" not in data
