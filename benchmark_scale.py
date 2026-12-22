"""Time one round trip on macOS. Pass the input size in bytes."""

import os
import random
import resource
import sys
import time

import zstandard

from chessdb import decode, encode


def report(stage, elapsed, size):
    # macOS reports peak RSS in bytes. Child peaks are separate from Python.
    print(
        stage, "seconds", elapsed, "bytes", size,
        "load", os.getloadavg()[0],
        "python_peak", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "child_peak", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        flush=True,
    )


def main(size):
    data = random.Random(42).randbytes(size)
    report("start", 0, size)
    start = time.perf_counter()
    pgn = encode(data)
    report("encode", time.perf_counter() - start, len(pgn))
    start = time.perf_counter()
    if decode(pgn) != data:
        raise ValueError("Round trip failed")
    report("decode", time.perf_counter() - start, size)
    print("zstd bytes", len(zstandard.ZstdCompressor().compress(pgn)))


if __name__ == "__main__":
    main(int(sys.argv[1]))
