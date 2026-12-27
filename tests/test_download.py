"""Tests for shloka.data.download and scripts/download_scriptures.py (offline: no file is downloaded)."""

import importlib.util
import io
import urllib.error
import urllib.request

import pytest

from shloka import config
from shloka.data.download import sha256_of_file


def test_known_hash_of_abc(tmp_path):
    path = tmp_path / "abc.txt"
    path.write_bytes(b"abc")
    assert sha256_of_file(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_same_bytes_same_hash_different_bytes_different_hash(tmp_path):
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    a.write_bytes(b"same")
    b.write_bytes(b"same")
    c.write_bytes(b"different")
    assert sha256_of_file(a) == sha256_of_file(b)
    assert sha256_of_file(a) != sha256_of_file(c)


def test_file_larger_than_one_chunk(tmp_path):
    path = tmp_path / "big"
    path.write_bytes(b"x" * (200 * 1024))
    assert len(sha256_of_file(path)) == 64


@pytest.fixture
def script(monkeypatch):
    spec = importlib.util.spec_from_file_location("download_scriptures", config.PROJECT_ROOT / "scripts" / "download_scriptures.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    return module


def answers(monkeypatch, *replies):
    """urlopen gives these in turn: an error is raised, bytes are the file. Returns the list of asked addresses."""
    asked, left = [], list(replies)

    def urlopen(request, timeout):
        asked.append(request.full_url)
        reply = left.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(reply)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return asked


def http(code):
    return urllib.error.HTTPError("https://example.org/x", code, "busy", None, None)


def test_a_busy_server_is_asked_again(script, monkeypatch):
    asked = answers(monkeypatch, http(503), http(429), urllib.error.URLError("no route"), b"verses")
    assert script.get("https://example.org/x") == b"verses" and len(asked) == 4


def test_a_missing_file_is_not_asked_for_twice(script, monkeypatch):
    asked = answers(monkeypatch, http(404), b"never reached")
    with pytest.raises(urllib.error.HTTPError):
        script.get("https://example.org/x")
    assert len(asked) == 1


def test_a_server_that_stays_down_ends_in_its_error(script, monkeypatch):
    asked = answers(monkeypatch, *[http(503)] * 9)
    with pytest.raises(urllib.error.HTTPError):
        script.get("https://example.org/x")
    assert len(asked) == len(script.WAITS) + 1
