"""Tests for shloka.data.download (offline only; the download itself runs in the build script)."""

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
