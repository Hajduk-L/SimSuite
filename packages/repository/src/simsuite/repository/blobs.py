"""Blob store: the arrays of the cells as HDF5 files with one field per file, addressed by the field hash."""
from __future__ import annotations

import io
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import h5py
import numpy as np

from ..cell.store import FieldSource
from ..registry import Registered
from ..site import Node


class BlobStore(Registered, ABC):
    """Root of the blob store. Specializations provide only the location, format and hash are defined by the cell database."""

    package = "simsuite-repository"

    @abstractmethod
    def upload(self, data: bytes, key: str) -> str:
        """Stores data under the hash key and returns the file_id, a repeated upload creates no second file."""

    @abstractmethod
    def download(self, file_id: str) -> bytes: ...


@dataclass
class DirectoryBlobStore(BlobStore, name="directory"):
    """Files <path>/<key[:2]>/<key>.h5 on node, file_id is the path relative to path."""

    path: str
    node: Node = field(default_factory=Node)

    def upload(self, data: bytes, key: str) -> str:
        file_id = f"{key[:2]}/{key}.h5"
        self.node.write(f"{self.path}/{file_id}", data)
        return file_id

    def download(self, file_id: str) -> bytes:
        return self.node.read(f"{self.path}/{file_id}")


def encode(a: np.ndarray, unit: str | None) -> bytes:
    """Blob file: dataset "data" in the data type of the field, attribute unit."""
    buf, text = io.BytesIO(), a.dtype.kind == "U"
    with h5py.File(buf, "w") as f:
        d = f.create_dataset("data", data=a.astype(object) if text else a, dtype=h5py.string_dtype() if text else None)
        if unit:
            d.attrs["unit"] = unit
    return buf.getvalue()


def decode(data: bytes) -> np.ndarray:
    with h5py.File(io.BytesIO(data), "r") as f:
        d = f["data"]
        return np.array(d.asstr()[()], dtype=str) if h5py.check_string_dtype(d.dtype) else d[()]


class BlobFieldSource(FieldSource):
    """Loads a field through the file_id of its blob, the shape comes from the table blobs without download."""

    def __init__(self, store: BlobStore, file_ids: dict[str, str], shapes: dict[str, tuple[int, ...]]) -> None:
        self.store, self.file_ids, self.shapes = store, file_ids, shapes

    def keys(self) -> set[str]:
        return set(self.file_ids)

    def load(self, field: str) -> np.ndarray:
        return decode(self.store.download(self.file_ids[field]))

    def shape(self, field: str) -> tuple[int, ...]:
        return self.shapes[field]
