from pathlib import Path

import numpy as np
import pytest

from simsuite.repository.blobs import BlobFieldSource, DirectoryBlobStore, decode, encode


def test_directory(tmp_path: Path) -> None:
    store = DirectoryBlobStore(str(tmp_path))
    assert store.upload(b"x", "ab12") == "ab/ab12.h5" and store.upload(b"x", "ab12") == "ab/ab12.h5"
    assert store.download("ab/ab12.h5") == b"x" and [p.name for p in tmp_path.rglob("*") if p.is_file()] == ["ab12.h5"]


def test_blob_roundtrip() -> None:
    for a in (np.arange(6.0).reshape(2, 3), np.array(["C", "Cl"]), np.array([True, False])):
        b = decode(encode(a, "Å"))
        assert b.dtype == a.dtype and (b == a).all()


def test_blob_field_source() -> None:
    files = type("Files", (), {"download": lambda self, fid: encode(np.array([True, True, False]), None)})()
    src = BlobFieldSource(files, {"structure/pbc": "file-1"}, {"structure/pbc": (3,)})
    assert src.keys() == {"structure/pbc"} and src.shape("structure/pbc") == (3,)
    assert src.load("structure/pbc").tolist() == [True, True, False]
