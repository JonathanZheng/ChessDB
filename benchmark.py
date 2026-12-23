import random, time, sys, statistics
import zstandard
from chessdb import encode, decode

data = random.Random(42).randbytes(int(sys.argv[1]) if len(sys.argv) > 1 else 1000000)
start = time.perf_counter()
chunk_size = int(sys.argv[2]) if len(sys.argv) > 2 else None
pgn = encode(data, chunk_size=chunk_size)
mid = time.perf_counter()
if decode(pgn) != data:
    raise ValueError("Round trip failed")
stop = time.perf_counter()
lengths = [
    sum(not t.endswith(b".") for t in game.split(b"\n\n")[-1].split())
    for game in pgn.rstrip().removesuffix(b"*").split(b"*\n\n")
]
extra = b'[Event "Open"]\n[Site "London"]\n[Date "2026.01.01"]\n[Round "1"]\n[White "Smith"]\n[Black "Jones"]\n'
print(
    len(lengths), min(lengths), statistics.median(lengths), max(lengths), sum(lengths)
)
print(
    "PGN bytes", len(pgn), "bits/ply", 8 * len(data) / sum(lengths), "bits/text byte", 8 * len(data) / len(pgn)
)
print(
    "expansion, with extra headers, zstd",
    len(pgn) / len(data),
    (len(pgn) + len(extra) * len(lengths)) / len(data),
    len(zstandard.ZstdCompressor().compress(pgn)) / len(data),
)
print(
    "MB/min encode decode",
    *[60 * len(data) / 1e6 / t for t in (mid - start, stop - mid)]
)
