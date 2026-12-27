"""Seekable ChessDB archives. Callers own the binary streams."""

from dataclasses import dataclass
from hashlib import sha256
import json
import re
from tempfile import TemporaryFile
from types import MappingProxyType

import brotli
import chessdb


class ArchiveError(ValueError):
    """A required archive record is missing or corrupt."""


@dataclass(frozen=True)
class Chunk:
    offset: int
    length: int
    checksum: str


@dataclass(frozen=True)
class Entry:
    size: int
    checksum: str
    chunks: tuple[Chunk, ...]


def _json(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode("ascii")


def check_size(what, size, max_size):
    if max_size is not None and size > max_size:
        raise chessdb.SizeLimitError(
            f"{what} exceeds size limit: {size} bytes, limit {max_size}"
        )


def _write_all(destination, data):
    pending = memoryview(data)
    while pending:
        count = destination.write(pending)
        if type(count) is not int or not 0 < count <= len(pending):
            raise OSError("Incomplete archive write")
        pending = pending[count:]


def write_archive(destination, files, *, chunk_size=65536):
    """Write a new archive from a mapping of path strings to bytes."""
    write_entries(destination, files.items(), chunk_size=chunk_size)


def write_entries(
    destination, items, *, chunk_size=65536, previous=None, max_manifest=None
):
    """Consume (path, bytes) pairs, optionally retaining other files from previous."""
    if previous is not None:
        chunk_size = previous.chunk_size
    if type(chunk_size) is not int or chunk_size <= 0:
        raise ValueError("Expected a positive integer chunk size")
    entries = {}
    with TemporaryFile() as records:

        def append_record(chunks, record, digest):
            chunks.append([records.tell(), len(record), digest])
            _write_all(records, record)

        for path, data in items:
            if path in entries:
                raise ValueError("Duplicate archive path")
            if not isinstance(path, str) or not path:
                raise ValueError("Expected a nonempty path string")
            if json.loads(_json(path)) != path:
                raise ValueError("Path cannot round-trip through JSON")
            old = previous.entries.get(path) if previous else None
            chunks = []
            for start in range(0, len(data), chunk_size):
                part = data[start : start + chunk_size]
                digest = sha256(part).hexdigest()
                index = start // chunk_size
                if (
                    old
                    and index < len(old.chunks)
                    and old.chunks[index].checksum == digest
                ):
                    record, _ = previous._record(path, index)
                else:
                    record = chessdb.encode(part, chunk_size=chunk_size)
                append_record(chunks, record, digest)
            entries[path] = [len(data), sha256(data).hexdigest(), chunks]

        if previous is not None:
            for path, entry in previous.entries.items():
                if path in entries:
                    continue
                chunks = []
                checksum = sha256()
                for index, chunk in enumerate(entry.chunks):
                    record, data = previous._record(path, index)
                    checksum.update(data)
                    append_record(chunks, record, chunk.checksum)
                if checksum.hexdigest() != entry.checksum:
                    raise ArchiveError(f"File checksum failed for {path!r}")
                entries[path] = [entry.size, entry.checksum, chunks]

        raw = _json([chunk_size, entries])
        check_size("Archive manifest", len(raw), max_manifest)
        manifest = chessdb.encode(raw)
        _write_all(destination, f'[ArchiveIndex "1 {len(manifest)}"]\n'.encode("ascii"))
        _write_all(destination, manifest)
        records.seek(0)
        while block := records.read(1024 * 1024):
            _write_all(destination, block)


def _number(value):
    return type(value) is int and value >= 0


def _digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def _parse(raw, available):
    document = json.loads(raw)
    if type(document) is not list or _json(document) != raw:
        raise ArchiveError("Invalid manifest encoding")
    width, files = document
    if not _number(width) or not width or not isinstance(files, dict):
        raise ArchiveError("Invalid manifest structure")
    entries = {}
    spans = []
    for path, fields in files.items():
        if not path or not isinstance(fields, list):
            raise ArchiveError("Invalid manifest entry")
        size, checksum, locations = fields
        if (
            not _number(size)
            or not _digest(checksum)
            or not isinstance(locations, list)
        ):
            raise ArchiveError("Invalid manifest file metadata")
        if len(locations) != (size + width - 1) // width:
            raise ArchiveError(f"Missing or extra chunk in manifest for {path!r}")
        chunks = []
        for location in locations:
            if not isinstance(location, list):
                raise ArchiveError("Invalid manifest chunk")
            offset, length, digest = location
            if (
                not _number(offset)
                or not _number(length)
                or not length
                or not _digest(digest)
            ):
                raise ArchiveError("Invalid manifest chunk metadata")
            spans.append((offset, length))
            chunks.append(Chunk(offset, length, digest))
        entries[path] = Entry(size, checksum, tuple(chunks))
    cursor = 0
    for offset, length in sorted(spans):
        if offset != cursor:
            raise ArchiveError("Overlapping or missing chunk in manifest")
        cursor += length
    if cursor != available:
        raise ArchiveError("Missing chunk data or incorrect manifest length")
    return width, MappingProxyType(entries)


class Archive:
    def __init__(self, source, max_size=None):
        """Load only the manifest from a seekable binary stream.

        max_size separately limits the manifest and the total size of all files.
        """
        self._source = source
        end = source.seek(0, 2)
        source.seek(0)
        tag = re.fullmatch(
            rb'\[ArchiveIndex "1 ([1-9][0-9]*)"\]\n', source.readline(64)
        )
        if not tag:
            raise ArchiveError("Missing or unsupported archive manifest")
        length = int(tag[1])
        self._base = source.tell() + length
        if self._base > end:
            raise ArchiveError("Truncated archive manifest")
        manifest = source.read(length)
        if not manifest.startswith(b'[ArchiveDigest "'):
            raise ArchiveError("Invalid archive manifest format")
        try:
            raw = chessdb.decode(manifest, max_size=max_size)
            self.chunk_size, self.entries = _parse(raw, end - self._base)
        except ArchiveError:
            raise
        except chessdb.SizeLimitError as exc:
            raise chessdb.SizeLimitError(
                f"Archive manifest exceeds size limit of {max_size} bytes"
            ) from exc
        except (ValueError, TypeError, RecursionError, brotli.error) as exc:
            raise ArchiveError("Damaged archive manifest") from exc
        total = sum(entry.size for entry in self.entries.values())
        check_size("Total file size", total, max_size)

    def read(self, path, start=0, stop=None):
        """Return plaintext bytes in [start, stop). Bounds must lie in the file."""
        entry = self.entries[path]
        if stop is None:
            stop = entry.size
        if not _number(start) or not _number(stop) or not start <= stop <= entry.size:
            raise ValueError("Invalid byte range")
        result = bytearray()
        width = self.chunk_size
        if start < stop:
            for index in range(start // width, (stop - 1) // width + 1):
                pos = index * width
                _, data = self._record(path, index)
                result.extend(data[max(0, start - pos) : stop - pos])
        if (
            start == 0
            and stop == entry.size
            and sha256(result).hexdigest() != entry.checksum
        ):
            raise ArchiveError(f"File checksum failed for {path!r}")
        return bytes(result)

    def _record(self, path, index):
        entry = self.entries[path]
        chunk = entry.chunks[index]
        pos = index * self.chunk_size
        size = min(self.chunk_size, entry.size - pos)
        self._source.seek(self._base + chunk.offset)
        record = self._source.read(chunk.length)
        try:
            if len(record) != chunk.length:
                raise ArchiveError("Short record")
            data = chessdb.decode_chunk(record, max_size=size, standalone=True)
            if len(data) != size or sha256(data).hexdigest() != chunk.checksum:
                raise ArchiveError("Checksum mismatch")
        except (ValueError, brotli.error) as exc:
            raise ArchiveError(f"Missing or damaged chunk {index} of {path!r}") from exc
        return record, data
