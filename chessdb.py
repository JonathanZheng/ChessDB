"""ChessDB library and command line."""

import argparse
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import brotli

ENGINE = Path(__file__).resolve().parent / "target/release/moves"
HEADER = struct.Struct(">4sBQQ32s")


class SizeLimitError(ValueError):
    """Decoded data would exceed the caller's max_size."""


def moves(mode, data):
    result = subprocess.run([ENGINE, mode], input=data, stdout=subprocess.PIPE)
    if result.returncode:
        raise ValueError("Invalid chess moves")
    return result.stdout


CHUNK_INFO = struct.Struct(">QQ32s")
CHUNK_TAG = b'[ChunkDigest "'


def encode(data: bytes, *, seal=None, chunk_size=None) -> bytes:
    """Use the original format unless a plaintext chunk size is given."""
    if chunk_size is None:
        return _encode_frame(data, seal)
    return b"".join(encode_chunks(data, chunk_size, seal=seal))


def encode_chunks(data: bytes, chunk_size: int, *, seal=None):
    """Yield complete standalone PGN records in payload order."""
    if not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError("Expected a positive integer chunk size")
    count = max(1, (len(data) + chunk_size - 1) // chunk_size)
    digest = hashlib.sha256(data).digest()
    for index in range(count):
        start = index * chunk_size
        info = CHUNK_INFO.pack(index, count, digest)
        yield _encode_frame(data[start : start + chunk_size], seal, info)


def _encode_frame(data, seal, info=b""):
    """Return canonical PGN bytes. Optional seal takes and returns bytes."""
    packed = brotli.compress(data)
    compressed = len(packed) < len(data)
    body = packed if compressed else data
    if seal is not None:
        body = seal(body)
    frame = (
        HEADER.pack(
            b"CDB2" if info else b"CDB1",
            compressed + 2 * (seal is not None),
            len(data),
            len(body),
            hashlib.sha256(data).digest(),
        )
        + info
        + body
    )
    games = moves("encode", frame)
    return (
        (CHUNK_TAG if info else b'[ArchiveDigest "')
        + hashlib.sha256(games).hexdigest().encode()
        + b'"]\n'
        + games
    )


def decode(pgn: bytes, *, unseal=None, max_size=None) -> bytes:
    """Decode a single original archive or a complete chunk stream."""
    if not pgn.startswith(CHUNK_TAG):
        return _decode_frame(pgn, unseal, max_size, chunked=False)[0]

    output = bytearray()
    start = 0
    remaining = max_size
    expected = None
    index = 0
    while start < len(pgn):
        end = pgn.find(CHUNK_TAG, start + 1)
        if end == -1:
            end = len(pgn)
        data, (number, count, digest) = _decode_frame(
            pgn[start:end], unseal, remaining, chunked=True
        )
        if expected is None:
            expected = (count, digest)
            width = len(data)
        if number != index or expected != (count, digest):
            raise ValueError("Missing, mixed or out of order chunks")
        if index < count - 1 and len(data) != width:
            raise ValueError("Inconsistent chunk width")
        if len(data) > width:
            raise ValueError("Oversized final chunk")
        if remaining is not None:
            remaining -= len(data)
        output.extend(data)
        index += 1
        start = end
    if index != count or hashlib.sha256(output).digest() != digest:
        raise ValueError("Incomplete or corrupt chunk stream")
    return bytes(output)


def decode_chunk(pgn: bytes, *, unseal=None, max_size=None, standalone=False) -> bytes:
    """Decode one CDB2 record. With standalone=True it must be a complete payload."""
    data, info = _decode_frame(pgn, unseal, max_size, chunked=True)
    if standalone and info != (0, 1, hashlib.sha256(data).digest()):
        raise ValueError("Expected a complete single-record payload")
    return data


def _decode_frame(pgn, unseal, max_size, *, chunked):
    tag, _, games = pgn.partition(b"\n")
    prefix = CHUNK_TAG if chunked else b'[ArchiveDigest "'
    if tag != prefix + hashlib.sha256(games).hexdigest().encode() + b'"]':
        raise ValueError("Corrupt archive or games out of order")
    frame = moves("decode", games)
    if len(frame) < HEADER.size:
        raise ValueError("Incomplete archive")
    magic, flags, size, length, digest = HEADER.unpack_from(frame)
    offset = HEADER.size
    info = None
    if chunked:
        if len(frame) < offset + CHUNK_INFO.size:
            raise ValueError("Incomplete chunk header")
        info = CHUNK_INFO.unpack_from(frame, offset)
        if info[0] >= info[1]:
            raise ValueError("Invalid chunk number")
        if info[1] > 1 and size == 0:
            raise ValueError("Empty chunk in multi-record stream")
        offset += CHUNK_INFO.size
    end = offset + length
    if (
        magic != (b"CDB2" if chunked else b"CDB1")
        or flags > 3
        or len(frame) != (end + 63) // 64 * 64
        or any(frame[end:])
    ):
        raise ValueError("Invalid archive frame")
    if max_size is not None and size > max_size:
        raise SizeLimitError("Payload exceeds size limit")
    body = frame[offset:end]
    if flags & 2:
        if unseal is None:
            raise ValueError("Encrypted archive requires unseal")
        body = unseal(body)
    data = body
    if flags & 1:
        decoder = brotli.Decompressor()
        # Allow one extra byte to distinguish exact completion from overflow.
        data = decoder.process(body, output_buffer_limit=min(size + 1, sys.maxsize))
        if not decoder.is_finished():
            raise ValueError("Incomplete or oversized Brotli payload")
    if len(data) != size or hashlib.sha256(data).digest() != digest:
        raise ValueError("Payload checksum failed")
    return data, info


def _byte_count(text):
    if not (text.isascii() and text.isdigit()):
        raise argparse.ArgumentTypeError("expected a whole number of bytes")
    return int(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("encode", "decode", "pack", "unpack", "update"):
        sub = commands.add_parser(command)
        sub.add_argument("source", type=Path)
        if command == "update":
            sub.add_argument("file", type=Path)
            sub.add_argument("name")
        sub.add_argument("destination", type=Path)
        if command in ("decode", "unpack", "update"):
            sub.add_argument(
                "--max-size",
                type=_byte_count,
                metavar="BYTES",
                help="fail if the stored data is larger than this many bytes",
            )
    args = parser.parse_args()
    try:
        import folders

        if args.command == "encode":
            folders.write_file(args.destination, encode(args.source.read_bytes()))
        elif args.command == "decode":
            data = decode(args.source.read_bytes(), max_size=args.max_size)
            folders.write_file(args.destination, data)
        elif args.command == "update":
            folders.update(
                args.source,
                args.file,
                args.name,
                args.destination,
                max_size=args.max_size,
            )
        elif args.command == "pack":
            folders.pack(args.source, args.destination)
        else:
            folders.unpack(args.source, args.destination, max_size=args.max_size)
    except (ValueError, OSError, brotli.error) as error:
        parser.error(str(error))
