# ChessDB

ChessDB stores any file or folder as legal chess games in PGN text and
restores the original bytes exactly. The choice of each move among the
legal moves carries the data. It is an experiment in using chess games
as a storage format, and it costs space. Random or already compressed
data grows to about 10.4 times its size, or about 4.1 times after
compressing the PGN with zstd. Compressible data grows less.

A file containing the 13 bytes `Hello, chess!` without a trailing newline
becomes two games. The output starts like this.

```
[ArchiveDigest "c4c5a00efc182740f6faf2bb1edd762b9be0a3ec600b152775f8e3f5ca55d81f"]
[Result "*"]

1. d4 g6 2. Na3 Nf6 3. Nf3 Rg8 4. b4 h5
5. Qd3 Rg7 6. Rg1 a6 7. Qd2 c6 8. h4 Qb6
```

## Choose a command

There are two archive types, and each command accepts only its own.

| To store | Write with | Read with | First tag in the PGN |
|---|---|---|---|
| One file | `encode` | `decode` | `ArchiveDigest` |
| A folder | `pack` or `update` | `unpack` or `update` | `ArchiveIndex` |

Running `decode` on a packed folder fails with `Corrupt archive or games
out of order`, even when the archive is intact. Running `unpack` or
`update` on a single-file archive fails with `Missing or unsupported
archive manifest`. Check the first tag before assuming damage.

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

Run the commands on macOS or Linux. Output paths must be new, with an
existing parent directory. Every command except `unpack` writes its output
in a private `.chessdb-` folder followed by 32 hexadecimal characters
beside the destination, then publishes the completed file. A failed write
leaves no output, so you can run the command again. Publishing requires
hard link support on that filesystem and fails if the destination already
exists. See [Clean up after a forced stop](#clean-up-after-a-forced-stop).

The library exposes `chessdb.encode(data)` and `chessdb.decode(pgn)` on
bytes. Preserve game order and exact formatting. Only decode trusted archives. This
provides no secrecy by default.

## Limit the decoded size

A small PGN can expand to a very large file. `decode`, `unpack` and
`update` accept `--max-size` with a whole number of bytes.

```sh
python3 chessdb.py decode games.pgn restored.tar --max-size 50000000
python3 chessdb.py unpack project.pgn restored --max-size 50000000
```

For folder archives the limit applies to the total size of all files and,
separately, to the manifest, which can outweigh very small files. `update`
applies it to both the existing and the new archive. A command over the
limit fails without leaving any output. There is no default limit. The
option does not limit memory for reading the PGN and its moves, which
grows with the PGN size.

## Pack and restore a folder

After setup, run these commands. Keep the archive outside the source
folder.

```sh
python3 chessdb.py pack project project.pgn
python3 chessdb.py unpack project.pgn restored
diff -r project restored
```

Pack includes hidden files, regular file contents and empty directories.
Permissions, timestamps and ownership are omitted. Folder operations
reject symlinks and special files. Use UTF-8 names without backslashes,
colons or conflicting case or Unicode spellings. Extraction rejects
absolute names, dot components and parent traversal. A failed unpack
can leave a partial output directory. Only open trusted archives.

## Add or replace a file

Give `update` the existing archive, a local file, its relative path inside
the archive and a new archive path. For example, to add or replace
`docs/notes.txt` from a local copy, run

```sh
python3 chessdb.py update project.pgn notes.txt docs/notes.txt revised.pgn
python3 chessdb.py unpack revised.pgn revised
```

The original archive stays intact. Update verifies and copies unchanged
PGN records, including matching chunks at the same positions within the
replaced file. It encodes changed chunks and a new manifest. Pack uses
64 KiB chunks. Allow temporary disk space for the encoded records and
memory for the largest file. See the [index format](docs/DESIGN.md).

## Clean up after a forced stop

A forcibly stopped `encode`, `decode`, `pack` or `update` can leave its
`.chessdb-` staging folder beside the destination. A stopped `unpack` can
leave a partial output directory. After confirming the command is no longer
running, list the destination's parent directory and remove only the exact
leftover folder from the interrupted run with `rm -rf`. Keep the source
and any archive.

## Single-file measurements

A 30 MB random input produced **312.33 MB of PGN** or **123.98 MB with
external zstd**. Decompress outer zstd before decoding. Two 100 MB random
round trips on an Apple M3 each produced 1,041.09 MB of PGN or 413.28 MB
with zstd. Encoding took 247 to 284 seconds and decoding took 140 to 143
seconds. Peak resident memory reached 2.83 GB for Python and 1.15 GB for
the Rust helper. See [measurements and format](docs/DESIGN.md).

The Rust helper uses GPL-3.0-or-later shakmaty. Account for its license
when distributing linked binaries.
