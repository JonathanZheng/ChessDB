import hashlib
import io
import unittest
from unittest.mock import patch

import chess.pgn
import chessdb
from archive import Archive, ArchiveError, write_archive, _json


class TrackingStream(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.reads = []

    def read(self, size=-1):
        self.reads.append((self.tell(), size))
        return super().read(size)


class IndexedArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = {"z/棋.txt": b"abcdefghijklmn", "empty": b"", "a": bytes(8)}
        stream = io.BytesIO()
        write_archive(stream, cls.files, chunk_size=4)
        cls.pgn = stream.getvalue()
        cls.base = cls.pgn.index(b'[ChunkDigest "')

    def test_list_and_range(self):
        source = TrackingStream(self.pgn)
        with patch("chessdb.decode_chunk", wraps=chessdb.decode_chunk) as decode:
            archive = Archive(source)
            self.assertEqual(set(archive.entries), set(self.files))
            for path, entry in archive.entries.items():
                self.assertEqual(entry.size, len(self.files[path]))
                self.assertEqual(
                    entry.checksum, hashlib.sha256(self.files[path]).hexdigest()
                )
            header = self.pgn.index(b"\n") + 1
            self.assertEqual(source.reads, [(header, self.base - header)])
            source.reads.clear()
            self.assertEqual(archive.read("a", 3, 3), b"")
            self.assertEqual(archive.read("empty"), b"")
            decode.assert_not_called()
            self.assertEqual(archive.read("z/棋.txt", 7, 12), b"hijkl")
            self.assertEqual(decode.call_count, 2)
            self.assertEqual(
                source.reads,
                [
                    (self.base + c.offset, c.length)
                    for c in archive.entries["z/棋.txt"].chunks[1:3]
                ],
            )

    def test_round_trip(self):
        archive = Archive(io.BytesIO(self.pgn))
        for path, data in self.files.items():
            self.assertEqual(archive.read(path), data)
        self.assertEqual(archive.read("z/棋.txt", 12), b"mn")
        for bounds in [(-1, 1), (1, 0), (0, 15), (0.5, 1)]:
            with self.assertRaises(ValueError):
                archive.read("z/棋.txt", *bounds)
        with self.assertRaises(KeyError):
            archive.read("missing")
        games = io.StringIO(self.pgn.decode())
        while game := chess.pgn.read_game(games):
            self.assertFalse(game.errors)

    def test_empty_and_compressed(self):
        for files in ({}, {"large": bytes(100000)}):
            stream = io.BytesIO()
            write_archive(stream, files)
            archive = Archive(stream)
            self.assertEqual({p: archive.read(p) for p in archive.entries}, files)

    def test_corrupt_records(self):
        for bad in (
            b"",
            self.pgn[self.base :],
            self.pgn[:100],
            self.pgn.replace(b"1.", b"2.", 1),
        ):
            with self.assertRaisesRegex(ArchiveError, "manifest"):
                Archive(io.BytesIO(bad))
        with self.assertRaisesRegex(ArchiveError, "chunk"):
            Archive(io.BytesIO(self.pgn[:-1]))
        damaged = bytearray(self.pgn)
        damaged[self.base + 30] ^= 1
        archive = Archive(io.BytesIO(damaged))
        self.assertEqual(archive.read("z/棋.txt", 4), b"efghijklmn")
        with self.assertRaisesRegex(ArchiveError, "chunk 0"):
            archive.read("z/棋.txt")

    def test_invalid_locations_and_checksums(self):
        record = chessdb.encode(b"abcd", chunk_size=4)
        digest = hashlib.sha256(b"abcd").hexdigest()
        for offset, length, checksum, error in [
            (1, len(record), digest, "manifest"),
            (0, -1, digest, "manifest"),
            (0, len(record), "0" * 64, "chunk 0"),
        ]:
            fields = [4, digest, [[offset, length, checksum]]]
            manifest = chessdb.encode(_json([4, {"file": fields}]))
            tag = f'[ArchiveIndex "1 {len(manifest)}"]\n'.encode()
            with self.assertRaisesRegex(ArchiveError, error):
                Archive(io.BytesIO(tag + manifest + record)).read("file", 1, 2)

    def test_file_checksum(self):
        data = b"abcd"
        record = chessdb.encode(data, chunk_size=4)
        chunks = [[0, len(record), hashlib.sha256(data).hexdigest()]]
        manifest = chessdb.encode(_json([4, {"file": [4, "0" * 64, chunks]}]))
        tag = f'[ArchiveIndex "1 {len(manifest)}"]\n'.encode()
        archive = Archive(io.BytesIO(tag + manifest + record))
        self.assertEqual(archive.read("file", 1, 2), b"b")
        with self.assertRaisesRegex(ArchiveError, "File checksum"):
            archive.read("file")

    def test_short_writes(self):
        class ShortWriter(io.BytesIO):
            def write(self, data):
                return super().write(data[:10])

        stream = ShortWriter()
        write_archive(stream, {"x": b"abc"})
        self.assertEqual(Archive(stream).read("x"), b"abc")
        for count in (0, None):
            with patch.object(stream, "write", return_value=count):
                with self.assertRaises(OSError):
                    write_archive(stream, {})

    def test_foreign_records(self):
        data = b"yyyy"
        digest = hashlib.sha256(data).hexdigest()
        foreign = list(chessdb.encode_chunks(b"xxxxyyyy", 4))[1]
        wrong_hash = chessdb.CHUNK_INFO.pack(0, 1, bytes(32))
        for record in (
            foreign,
            chessdb.encode(data),
            chessdb._encode_frame(data, None, wrong_hash),
        ):
            chunks = [[0, len(record), digest]]
            manifest = chessdb.encode(_json([4, {"file": [4, digest, chunks]}]))
            tag = f'[ArchiveIndex "1 {len(manifest)}"]\n'.encode()
            archive = Archive(io.BytesIO(tag + manifest + record))
            with self.assertRaisesRegex(ArchiveError, "chunk 0"):
                archive.read("file")

    def test_surrogate_collision(self):
        pair = "\ud83d\ude00"
        scalar = "😀"
        for files in ({pair: b""}, {scalar: b"", pair: b""}):
            stream = io.BytesIO()
            with self.assertRaises(ValueError):
                write_archive(stream, files)
            self.assertEqual(stream.getvalue(), b"")
        stream = io.BytesIO()
        write_archive(stream, {scalar: b"ok"})
        self.assertEqual(Archive(stream).read(scalar), b"ok")
