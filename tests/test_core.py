import json

import pytest

from ipfs_node.core import (
    BlockStore,
    InvalidCIDError,
    assemble_file,
    compute_cid,
    encode_manifest,
    split_chunks,
)


@pytest.mark.parametrize(
    ("data", "chunk_size", "expected"),
    [
        (b"abcdefgh", 4, [b"abcd", b"efgh"]),
        (b"abcdefghi", 4, [b"abcd", b"efgh", b"i"]),
        (b"hi", 1024, [b"hi"]),
        (b"", 16, []),
    ],
)
def test_split_chunks(data, chunk_size, expected):
    assert split_chunks(data, chunk_size) == expected


@pytest.mark.parametrize("bad_size", [0, -1])
def test_split_chunks_invalid_size(bad_size):
    with pytest.raises(ValueError):
        split_chunks(b"data", bad_size)


def test_compute_cid():
    assert (
        compute_cid(b"")
        == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
    assert (
        compute_cid(b"hello")
        == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    )
    assert compute_cid(b"hello") != compute_cid(b"hellp")


def test_manifest_encoding_and_order():
    c1 = compute_cid(b"first")
    c2 = compute_cid(b"second")
    m1 = encode_manifest({"size": 11, "chunks": [c1, c2]})
    m1_reordered = encode_manifest({"chunks": [c1, c2], "size": 11})
    m2 = encode_manifest({"size": 11, "chunks": [c2, c1]})
    assert m1 == m1_reordered
    assert compute_cid(m1) != compute_cid(m2)


def test_assemble_file():
    a, b = b"AAA", b"BBBB"
    cid_a, cid_b = compute_cid(a), compute_cid(b)
    blocks = {cid_a: a, cid_b: b}
    manifest = {"size": 10, "chunks": [cid_b, cid_a, cid_a]}

    assert assemble_file(manifest, blocks.get) == b"BBBBAAAAAA"


def test_assemble_file_missing_block():
    manifest = {"size": 3, "chunks": [compute_cid(b"missing")]}
    with pytest.raises(FileNotFoundError):
        assemble_file(manifest, lambda _: None)


def test_assemble_file_validation():
    good = b"original"
    good_cid = compute_cid(good)
    with pytest.raises(ValueError):
        assemble_file({"size": 8, "chunks": [good_cid]}, lambda _: b"modified")
    with pytest.raises(ValueError):
        assemble_file({"size": 99, "chunks": [good_cid]}, lambda _: good)


def test_block_store_roundtrip_and_dedup(tmp_path):
    store = BlockStore(tmp_path)
    original = b"1234" * 3 + b"5678"
    cid, manifest = store.save_file(original, chunk_size=4)

    assert manifest["size"] == len(original)
    assert len(manifest["chunks"]) == 4
    assert len(list((tmp_path / "blocks").iterdir())) == 2

    raw = store.get_manifest_raw(cid)
    assert raw is not None
    loaded = json.loads(raw)
    assert loaded == manifest
    assert assemble_file(loaded, store.get_block) == original

    empty_cid, empty_manifest = store.save_file(b"", chunk_size=16)
    assert empty_manifest == {"size": 0, "chunks": []}
    empty_raw = store.get_manifest_raw(empty_cid)
    assert empty_raw is not None
    assert assemble_file(json.loads(empty_raw), store.get_block) == b""


def test_block_store_validation(tmp_path):
    store = BlockStore(tmp_path)
    valid_cid = compute_cid(b"good")

    with pytest.raises(ValueError):
        store.save_block(b"corrupted", expected_cid=valid_cid)

    with pytest.raises(InvalidCIDError):
        store.get_block("../etc/passwd")

    with pytest.raises(InvalidCIDError):
        store.get_block(valid_cid + "\n")

    bad_manifest = b'{"size": 1}'
    with pytest.raises(ValueError):
        store.save_manifest_raw(compute_cid(bad_manifest), bad_manifest)
