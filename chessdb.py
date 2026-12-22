"""ChessDB version 1 library and command line."""

import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import brotli

ENGINE = Path(__file__).resolve().parent / "target/release/moves"
HEADER = struct.Struct(">4sBQQ32s")


def moves(mode, data):
    result = subprocess.run([ENGINE, mode], input=data, stdout=subprocess.PIPE)
    if result.returncode:
        raise ValueError("Invalid chess moves")
    return result.stdout


def encode(data: bytes, *, seal=None) -> bytes:
    """Return canonical PGN bytes. Optional seal takes and returns bytes."""
    packed = brotli.compress(data)
    compressed = len(packed) < len(data)
    body = packed if compressed else data
    if seal is not None:
        body = seal(body)
    frame = (
        HEADER.pack(
            b"CDB1",
            compressed + 2 * (seal is not None),
            len(data),
            len(body),
            hashlib.sha256(data).digest(),
        )
        + body
    )
    games = moves("encode", frame)
    return (
        b'[ArchiveDigest "'
        + hashlib.sha256(games).hexdigest().encode()
        + b'"]\n'
        + games
    )


def decode(pgn: bytes, *, unseal=None) -> bytes:
    tag, _, games = pgn.partition(b"\n")
    if tag != b'[ArchiveDigest "' + hashlib.sha256(games).hexdigest().encode() + b'"]':
        raise ValueError("Corrupt archive or games out of order")
    frame = moves("decode", games)
    if len(frame) < HEADER.size:
        raise ValueError("Incomplete archive")
    magic, flags, size, length, digest = HEADER.unpack_from(frame)
    end = HEADER.size + length
    if (
        magic != b"CDB1"
        or flags > 3
        or len(frame) != (end + 63) // 64 * 64
        or any(frame[end:])
    ):
        raise ValueError("Invalid archive frame")
    body = frame[HEADER.size : end]
    if flags & 2:
        if unseal is None:
            raise ValueError("Encrypted archive requires unseal")
        body = unseal(body)
    data = brotli.decompress(body) if flags & 1 else body
    if len(data) != size or hashlib.sha256(data).digest() != digest:
        raise ValueError("Payload checksum failed")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["encode", "decode"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        data = (encode if args.command == "encode" else decode)(
            args.source.read_bytes()
        )
        with args.destination.open("xb") as dest:
            dest.write(data)
    except (ValueError, OSError, brotli.error) as error:
        parser.error(str(error))
