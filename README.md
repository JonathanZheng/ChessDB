# ChessDB
chess as a database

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

A 1 MB random input measured **4.68 bits per ply**, **10.41x PGN size**
and **4.14x with external zstd**. Encoding reached 24 MB/min and decoding
58 MB/min. Budget about 312 MB of PGN for a 30 MB compressed project
or 124 MB with zstd. Decompress outer zstd before decoding. Tens of MB
are practical on a desktop with several GB free RAM since the codec
holds multiple copies in memory. See [measurements and format](docs/DESIGN.md).

The Rust helper uses GPL-3.0-or-later shakmaty. Account for its license
when distributing linked binaries.
