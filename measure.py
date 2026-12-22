import chess, random, time, lzma, brotli, zstandard as z
from pathlib import Path


def measure():
    random.seed(42)
    start = time.perf_counter()
    for _ in range(50):
        b = chess.Board()
        for _ in range(160):
            moves = list(b.legal_moves)
            if not moves:
                break
            b.san_and_push(random.choice(moves))
    print("Python 50 games", time.perf_counter() - start)
    data = Path(chess.__file__).read_bytes()
    for f in [lzma.compress, brotli.compress, z.ZstdCompressor(level=9).compress]:
        start = time.perf_counter()
        print(len(data), len(f(data)), time.perf_counter() - start)
    for name in ["san", "uci", "bin"]:
        data = Path("target/" + name + str(2**64 - 1)).read_bytes()
        print(name, len(data), len(z.ZstdCompressor().compress(data)))


if __name__ == "__main__":
    measure()
