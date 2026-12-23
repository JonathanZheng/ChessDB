import io
from pathlib import Path
import random
import unittest

import chess.pgn

from chessdb import decode, decode_chunk, encode, encode_chunks


class Chunks(unittest.TestCase):
    def test_legacy(self):
        original = Path(__file__).with_name("fixtures").joinpath("v1.pgn").read_bytes()
        self.assertEqual(decode(original), b"legacy")
        self.assertEqual(encode(b"legacy"), original)
        with self.assertRaises(ValueError):
            decode_chunk(original)

    def test_boundaries(self):
        for size in (0, 1, 511, 512, 513, 1024, 1025):
            with self.subTest(size=size):
                data = random.Random(42).randbytes(size)
                records = list(encode_chunks(data, 512))
                parts = [data[i:i + 512] for i in range(0, size, 512)] or [b""]
                self.assertEqual([decode_chunk(r) for r in records], parts)
                archive = encode(data, chunk_size=512)
                self.assertEqual(archive, b"".join(records))
                self.assertEqual(decode(archive), data)
                stream = io.StringIO(archive.decode())
                while game := chess.pgn.read_game(stream):
                    self.assertFalse(game.errors)

    def test_invalid_size(self):
        for size in (-1, 0, 1.5):
            with self.assertRaises(ValueError):
                encode(b"", chunk_size=size)

    def test_independent_integrity(self):
        def reverse(body):
            return body[::-1]

        first, middle, last = encode_chunks(b"a" * 2048 + b"xyz", 1024, seal=reverse)
        with self.assertRaisesRegex(ValueError, "Corrupt"):
            decode_chunk(first[:-1], unseal=reverse)
        with self.assertRaisesRegex(ValueError, "requires unseal"):
            decode_chunk(middle)
        self.assertEqual(decode_chunk(middle, unseal=reverse), b"a" * 1024)
        with self.assertRaisesRegex(ValueError, "checksum"):
            decode_chunk(last, unseal=lambda body: b"bad")
        self.assertEqual(decode(first + middle + last, unseal=reverse), b"a" * 2048 + b"xyz")

    def test_stream_integrity(self):
        a, b, c = encode_chunks(b"abcdef", 2)
        _, other, _ = encode_chunks(b"123456", 2)
        for bad in (a + c, b + a + c, a + b, a + b + b + c, a + other + c, a + b + c[:-1]):
            with self.assertRaises(ValueError):
                decode(bad)
        with self.assertRaises(ValueError):
            decode_chunk(a + b)

    def test_mixed_widths(self):
        data = b"x" * 28
        seven, nine, eight = [list(encode_chunks(data, n)) for n in (7, 9, 8)]
        with self.assertRaisesRegex(ValueError, "width"):
            decode(seven[0] + nine[1] + eight[2] + eight[3])

    def test_final_width(self):
        from chessdb import CHUNK_INFO, _encode_frame
        import hashlib

        for tail in (b"", b"xyz"):
            data = b"ab" + tail
            digest = hashlib.sha256(data).digest()
            stream = b"".join(
                _encode_frame(part, None, CHUNK_INFO.pack(i, 2, digest))
                for i, part in enumerate((b"ab", tail))
            )
            with self.assertRaisesRegex(ValueError, "chunk"):
                decode(stream)

    def test_size_limits(self):
        import brotli

        data = bytes(131072)
        first, last = encode_chunks(data, 65536)
        self.assertEqual(decode(first + last, max_size=len(data)), data)
        with self.assertRaisesRegex(ValueError, "size limit"):
            decode(first + last, max_size=len(data) - 1)
        with self.assertRaisesRegex(ValueError, "size limit"):
            decode_chunk(first, max_size=100)
        with self.assertRaisesRegex(ValueError, "size limit"):
            decode(encode(data), max_size=100)

        record = encode(bytes(100), chunk_size=100, seal=lambda body: body)
        oversized = brotli.compress(bytes(8 << 20), quality=1)
        with self.assertRaisesRegex(ValueError, "oversized Brotli"):
            decode_chunk(record, unseal=lambda body: oversized)
