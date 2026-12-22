# ChessDB

## Store a file as chess games

Use Python 3.12 and Rust 1.87 or newer on a 64 bit machine.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cargo build --release --locked
python3 chessdb.py encode project.tar games.pgn
python3 chessdb.py decode games.pgn restored.tar
python3 -m unittest
python3 benchmark.py 1000000
```

Archive a directory first with `tar -cf project.tar project`. Output paths
must be new. The library exposes `chessdb.encode(data)` and
`chessdb.decode(pgn)` on bytes. Preserve game order and exact formatting.
Only decode trusted archives. This provides no secrecy by default.

A 30 MB random input produced **312.33 MB of PGN** or **123.98 MB with
external zstd**. Decompress outer zstd before decoding. Two 100 MB random
round trips on an Apple M3 each produced 1,041.09 MB of PGN or 413.28 MB
with zstd. Encoding took 247 to 284 seconds and decoding took 140 to 143
seconds. Peak resident memory reached 2.83 GB for Python and 1.15 GB for
the Rust helper. See [measurements and format](docs/DESIGN.md).

The Rust helper uses GPL-3.0-or-later shakmaty. Account for its license
when distributing linked binaries.
