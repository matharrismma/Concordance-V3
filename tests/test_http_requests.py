"""What the HTTP server does with a request that is not well formed, asked over a real socket. Until 2026-12-10 a
Content-Length that was not a number, a `limit` that was not one and a deeply nested body each dropped the connection
with no answer, and a negative length held its thread until the caller hung up."""
from __future__ import annotations

import json
import socket
import threading

import pytest

from concordance_core import http_api


@pytest.fixture(scope="module")
def ask():
    srv = http_api.ThreadingHTTPServer(("127.0.0.1", 0), http_api.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def send(head: str, body: bytes = b""):
        with socket.create_connection(srv.server_address[:2], timeout=20) as s:
            s.sendall(head.replace("\n", "\r\n").encode() + b"\r\n\r\n" + body)
            got = b""
            while chunk := s.recv(65536):
                got += chunk
        top, _, rest = got.partition(b"\r\n\r\n")
        lines = top.decode("latin-1").split("\r\n")
        return int(lines[0].split()[1]), {k.lower(): v for k, v in (ln.split(": ", 1) for ln in lines[1:])}, rest
    yield send
    srv.shutdown()


@pytest.mark.parametrize("length, status", [("-1", 400), ("abc", 400), ("1e3", 400), ("300000", 413), ("9" * 5000, 413)], ids=["negative", "word", "exponent", "large", "huge"])
def test_a_length_that_cannot_be_read_is_refused_at_once(ask, length, status):
    got, _, body = ask(f"POST /verify HTTP/1.1\nHost: x\nContent-Length: {length}")
    assert got == status and "error" in json.loads(body)


@pytest.mark.parametrize("body", [b"{oops", b"[]", b"3", b"[" * 120000, b"\xff\xfe"], ids=["broken", "list", "number", "nested", "bytes"])
def test_a_body_that_is_not_a_json_object_is_told_so(ask, body):
    got, _, out = ask(f"POST /verify HTTP/1.1\nHost: x\nContent-Length: {len(body)}", body)
    assert got == 400 and "JSON" in json.loads(out)["error"]


def test_a_chunked_body_is_refused_rather_than_read_as_empty(ask):
    assert ask("POST /verify HTTP/1.1\nHost: x\nTransfer-Encoding: chunked", b"2\r\n{}\r\n0\r\n\r\n")[0] == 411


@pytest.mark.parametrize("line, takes", [("GET /verify", "POST"), ("GET /scribe", "POST"), ("POST /capabilities", "GET"), ("POST /", "GET")])
def test_the_wrong_method_is_told_the_right_one(ask, line, takes):
    got, headers, _ = ask(f"{line} HTTP/1.1\nHost: x\nContent-Length: 0")
    assert got == 405 and headers["allow"] == takes


def test_head_is_the_get_without_its_body(ask):
    got, headers, body = ask("HEAD /health HTTP/1.1\nHost: x")
    assert got == 200 and body == b"" and headers["content-length"] == str(len(b'{"ok": true}'))


def test_a_limit_that_is_not_a_number_is_the_default(ask):
    assert ask("GET /seals?limit=abc HTTP/1.1\nHost: x")[0] == 200


def test_the_server_names_itself_and_not_its_python(ask):
    assert ask("GET /health HTTP/1.1\nHost: x")[1]["server"].strip() == "concordance/3"


def test_a_fault_of_ours_is_a_500_the_log_explains(ask, monkeypatch, capfd):
    def broken(*a):
        raise RuntimeError("the store is gone")
    monkeypatch.setattr(http_api, "route", broken)
    got, _, body = ask("GET /health HTTP/1.1\nHost: x")
    assert got == 500 and b"store is gone" not in body
    assert "the store is gone" in capfd.readouterr().err
