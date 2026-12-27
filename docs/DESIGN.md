# Storage experiment

Run cargo run --release --bin sample then python3 measure.py on arm64 macOS.
500 seeded games capped at 160 plies produced 77,310 moves in 72 ms with
Rust shakmaty bitboards including SAN and UCI formatting. Python chess
took 256 ms for 50 independently sampled games with SAN alone. Use a
Rust subprocess per file to amortize startup.

The sum of log2(branch count) was 363,501 bits (4.702 per ply),
versus 328,883 (4.254) rounding down at every move. Against those
45,438 theoretical bytes the sample measured as follows.

| Representation | Bytes | Expansion | zstd level 3 bytes | Expansion |
|---|---:|---:|---:|---:|
| SAN with Result |471356|10.37x|188237|4.14x|
| UCI lines |387428|8.53x|153271|3.37x|
| One byte per move index |77310|1.70x|50505|1.11x|

SAN carries 0.771 bits per text byte before framing. Binary assumes
implicit boundaries. Only SAN is the interchange format.

**Plausibility decision.** Keep the shortlist experimental. The default
codec continues to use all legal moves. With seed 42 and the same game
and ply limits, taking the first 16 generated moves produced 300,242
theoretical bits over 77,941 plies. Capacity fell from 4.702 to 3.852
bits per ply (18.1%), so a fixed payload would need about 22.1% more
plies at these rates, before framing. Generator order gives no evidence
that play looks more natural. An engine or frequency ranking would
change the positions visited and needs its own measurements of both
capacity and move quality.

On the 175411 byte python-chess module, xz gave 32068 bytes in 121 ms,
Brotli 30696 in 263 ms and zstd level 9 gave 35472 in 4 ms.
Choose Brotli for density with raw fallback. Compression can make PGN
smaller than highly repetitive originals, but expect substantial expansion
relative to compressed archives.

## Format

Use 64 byte little endian integers. Repeatedly take remainder and divide
by the legal count until the product reaches 2^512. Decode by summing
each index times the preceding product. This wastes less than one move
of capacity per block and bounds integer work. One choice consumes no bits.
Reset the board at 160 plies, insufficient material or no legal moves,
carrying the unfinished integer across games. End immediately after
the final block. The legal list order comes from shakmaty 0.29.4 and is
specified under [Legal move order](#legal-move-order).

The first game adds ArchiveDigest, a hex SHA-256 over all bytes starting
at the first Result tag. Physical order is authoritative. Preserve the
file exactly, including whitespace. Reordering is detected, not repaired.
The frame starts with CDB1, one flag byte (bit 0 Brotli, bit 1 sealed),
big endian u64 original and stored lengths, then the 32 byte SHA-256 of
the original, stored bytes and zero padding. Callers can supply seal and
unseal functions for authenticated encryption after compression. Lengths
and plaintext hash remain visible. Checksums alone cannot prevent forgery.
Use trusted inputs. Both decode and decode_chunk accept max_size in
plaintext bytes. For a stream the budget applies across all chunks.
The decoder rejects declarations above the remaining budget before
unsealing and limits Brotli output to the declared size plus a sentinel
byte, rounded up by Brotli's buffer allocation. It checks completion and
exact length. This does not limit PGN parsing, hook memory or Brotli's
internal state. Without max_size the declared length can be arbitrarily
large.

### PGN text layout

The text is ASCII with LF line endings. Every game has this form.

1. The line `[Result "*"]`, then an empty line.
2. The moves. Before each White move, write the move number, a period and
   a space, restarting from 1 in each game. After each move, write one
   space, or LF instead when the game's ply count is a multiple of 8.
3. `*`, then LF twice.

In a CDB1 archive, the ArchiveDigest tag is its own line directly before
the first game's Result tag, and no other tags appear. CDB2 instead puts a
ChunkDigest line before the first game of every record, as described under
[Independent chunks](#independent-chunks-cdb2). An indexed archive starts
with an ArchiveIndex line, followed by a CDB1 manifest and CDB2 records, as
described under [Indexed archives](#indexed-archives-version-1).

A game that ends on a multiple of 8 plies has `*` on its own line, and any
other game has it after a space. Every record, and so every file, ends with
its final game's two LF bytes.

Moves use standard algebraic notation.

- Pieces are `K`, `Q`, `R`, `B` and `N`. Pawn moves have no piece letter.
- Captures use `x`. Pawn captures, including en passant, start with the
  origin file. En passant has no other marker.
- Promotions append `=` and the piece letter. Castling is `O-O` or `O-O-O`.
- When another piece of the same type can legally move to the same square,
  add the origin file if no such piece shares that file. Otherwise add the
  origin rank if no such piece shares that rank, or the file then the rank
  if both are shared.
- Append `#` for checkmate, or `+` for any other check.

### Blocks and game boundaries

Zero-pad the frame to a multiple of 64 bytes and encode the blocks in
order. Each block is one little endian integer. For each move, the
remainder is the zero-based index in the legal move order below and the
quotient carries to the next move. A block always starts a new product
of 1, but it continues the current game.

Start each game from the standard position. After each move, end the game
if it has 160 plies, is checkmate or stalemate, or has insufficient
material. Insufficient material means no pawns, rooks or queens remain and
the other pieces are nothing, a single knight, or only bishops that all
stand on squares of one color. Repetition and the fifty-move rule do not
end a game. Start the next game only when another move is needed, so the
output never contains a game without moves. After the last block, end an
unfinished game at once. A decoder must finish a block exactly on the last
move and reject a block value of 2^512 or more.

### Legal move order

Number the squares a1, b1 to h1, then a2 to h2, up to h8. Lower and higher
squares below refer to this numbering for both colors. Build the list from
these groups and keep only legal moves without changing the order.

When the side to move is not in check, the groups are

1. En passant captures, by origin square from low to high.
2. Pawn moves, in the order given below.
3. Knight, bishop, rook, then queen moves. Within each type, order by
   origin square and then by destination square, both from low to high.
4. King moves other than castling, by destination square from low to high.
5. Kingside castling, then queenside castling.

When the side to move is in check, the king moves come directly after the
en passant captures. The pawn, knight, bishop, rook and queen moves follow
in the order above. In double check only king moves are legal.

Pawn moves have four parts for both colors.

1. Captures toward the a file.
2. Captures toward the h file.
3. Single advances.
4. Double advances.

Within each part, list every move that does not promote by destination
square from low to high, then the promotions by destination square from low
to high. Each promotion destination gives queen, rook, bishop and knight in
that order.

## End to end

On 1,000,000 seeded random bytes the codec used 1,708,826 plies
across 11,012 games (minimum 5, median 160, maximum 160).
That is 4.682 bits per ply and 0.768 bits per PGN byte. PGN took
10,414,583 bytes. Adding six conventional tournament tags per game
would take 11,460,723 bytes. Whole file zstd took 4,135,186 bytes.
Encoding reached 24.1 MB/min and decoding 58.4 MB/min including pipes.
Games are legal move sequences with open results, without adjudicating
repetition or claiming draws. Random play is readily distinguishable
from human play. Preserve Cargo.lock for move order compatibility.

A 10 MB seeded random round trip produced 104,111,949 PGN bytes in
110,190 games at 25.27 MB/min encode and 59.57 MB/min decode.
Outer zstd reduced this to 41,331,875 bytes.

### Larger round trips

On a 16 GB Apple M3 running macOS, two 100 MB runs each produced
1,041,091,623 PGN bytes and 413,281,628 bytes with external zstd.
All sizes use decimal units. Each run used a fresh Python 3.12 process,
seed 42 and the release helper built with Rust 1.87. To repeat, run
`python benchmark_scale.py 100000000` twice and then use `30000000`.

| Input and run | Encode (s) | Decode (s) | Encode (MB/min) | Decode (MB/min) | Python peak (MB) | Helper peak (MB) | Load |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 100 MB first | 284.3 | 142.6 | 21.1 | 42.1 | 2,621 | 1,052 | 5.25 / 4.01 / 2.63 |
| 100 MB second | 247.1 | 139.7 | 24.3 | 42.9 | 2,827 | 1,146 | 2.53 / 2.82 / 3.21 |
| 30 MB | 71.7 | 41.7 | 25.1 | 43.2 | 1,092 | 347 | 3.28 / 2.50 / 2.40 |

The 30 MB random input produced 312,329,433 PGN bytes and 123,981,708
bytes with external zstd. Actual project sizes depend on compressibility.

Load shows the one-minute system load average before encoding, after
encoding and after decoding. Other work ran concurrently. Wall times
include pipes and the decoded byte comparison, excluding input generation
and outer compression. Peak resident memory comes from getrusage through
the end of decoding. Python and its largest child can peak at different
times, so these figures do not give a combined peak.

## Independent chunks (CDB2)

The Python API and CLI still write CDB1 by default. For CDB2, use
`encode(data, chunk_size=65536)` or concatenate the PGN records yielded
by `encode_chunks(data, 65536)`. The size is a positive plaintext byte
count. All non-final chunks must match the first chunk's width.
In a multi-record stream the final chunk must contain between one byte
and that width, inclusive. Empty input yields one empty
chunk. Each record starts a fresh board and integer block and ends at a
game boundary, including the usual final blank line.

Each record begins with `[ChunkDigest "<hex>"]` and LF. The lowercase
SHA-256 covers exactly the remaining PGN bytes of that record, starting
with the first Result tag. The next ChunkDigest tag or EOF ends the
record. This marker cannot occur in canonical Result tags or SAN.
A writer can record the byte offset and length of each yielded record
and pass exactly that slice to `decode_chunk(record)` later.

The move frame uses the CDB1 layout with magic CDB2. Flags, both lengths
and the plaintext SHA-256 apply to this chunk alone. Before the stored
body, insert 48 bytes in this order.

| Offset in frame | Field |
|---:|---|
| 53 | Zero-based chunk number, big endian u64 |
| 61 | Chunk count, big endian u64, greater than the number |
| 69 | Raw 32-byte SHA-256 of the complete plaintext payload |
| 101 | Stored chunk bytes, then zero padding to a 64-byte boundary |

Brotli with raw fallback and optional sealing run independently for each
chunk. Hooks must support independent calls and handle nonce uniqueness
when applicable. A single read checks the PGN digest, framing, chunk
length and plaintext digest. Only `decode(pgn)` checks the entire sequence
from zero, matching counts and payload hashes, and the reconstructed
payload hash. Use a separate payload per file to keep changes local to
that file. An isolated read needs an external reference to establish
that the selected record belongs to the intended file and position.

### Chunk overhead

Run `python3 benchmark.py 1000000` and `python3 benchmark.py 1000000 65536`
on the same machine. Both use seed 42 and verify the full round trip.
Median throughput from three alternating runs on a shared machine follows.

| Format | PGN bytes | Bits/ply | Encode MB/min | Decode MB/min |
|---|---:|---:|---:|---:|
| CDB1 | 10,414,583 | 4.682 | 9.54 | 13.77 |
| CDB2, 16 chunks | 10,437,422 | 4.672 | 10.92 | 13.55 |

PGN grew by 0.22%. Median encode throughput rose 14.5% and decode
throughput fell 1.6%. Timing ranges overlapped in both directions and
some runs overlapped tests, so these measurements cannot establish a
speed advantage. Each chunk adds a subprocess per direction and loses
compression context across boundaries. Smaller chunks and compressible
data may cost more.

## Indexed archives, version 1

Use a fresh binary destination and a mapping of logical path strings
to bytes. Keep the seekable source open while reading.

```python
from archive import Archive, write_archive

with open("files.pgn", "xb") as dest:
    write_archive(dest, {"notes/a": b"abcdef", "b": b"xyz"}, chunk_size=4)

with open("files.pgn", "rb") as source:
    archive = Archive(source)
    print(archive.entries)                 # manifest only
    assert archive.read("notes/a", 3, 5) == b"de"
    assert archive.read("b") == b"xyz"
```

The first game starts with `[ArchiveIndex "1 N"]` and LF. N is the
positive decimal byte length of the immediately following CDB1 manifest
record, including its ArchiveDigest tag and trailing blank line. File
records follow the manifest. Keep all bytes intact. The additional tag
selects the index format and is outside the CDB1 digest. A wrong length
changes the digest input or exceeds the file bounds.

The manifest is ASCII JSON written with Python json.dumps, sorted keys,
ASCII escaping and separators comma and colon without spaces. Its shape
is `[chunk_size, {path: [size, file_sha256, [[offset, length, chunk_sha256], ...]]}]`.
All checksums are lowercase hex SHA-256 of plaintext. Each nonempty path
is a logical name. No names are resolved on disk. Sizes and offsets are
in bytes. The common positive plaintext chunk size defaults to 65536.
Chunk arrays follow plaintext order and empty files have no records.
Every offset is relative to the first byte after the manifest. Positive
PGN lengths include the ChunkDigest tag and final blank line. Together
the spans cover the data area exactly once.

Each span is an independent one-record CDB2 payload. Its internal index
is zero and count is one. File order and whole-file integrity belong to
the manifest. A future writer can copy matching records verbatim when
other chunks change, including changes within a file.

Opening checks manifest integrity, shape, offsets and total extent.
Reads use half-open bounds within the file and seek directly to each
intersecting record. Each selected chunk must match its expected size
and digest. Full reads also verify the file digest. Damage to an
unselected record of unchanged length is detected only when read.
ArchiveError reports missing or damaged records. Unknown paths raise
KeyError. As with the underlying codec, only open trusted archives.

`Archive(source, max_size=n)` limits the decoded manifest to n bytes and
then rejects a total of all file sizes above n, before decoding any file
record. The two limits are separate, so n must cover the larger of the
manifest and the file total. A breach raises `chessdb.SizeLimitError`, a
ValueError that is not an ArchiveError. The command option `--max-size`
passes this limit. Updating also applies it to the new total and the new
manifest, so the result opens under the same limit. As with `decode`, the
limit does not cover PGN parsing or memory in the Rust helper.

### Folder convention

Folder commands store paths relative to the input root with slash
separators. A zero-byte entry ending in a single slash marks a directory,
so empty directories survive a round trip. Other directories are implicit
in the file paths. The root itself needs no entry. Adding a file below an
explicit directory preserves that marker. There are no link entries.

Updating creates a separate archive. It compares the replacement's
plaintext chunks with the prior checksums at the same path and index,
validates reused records by decoding them and copies their original PGN
bytes. Unrelated files also retain their records. Only new or changed
records and the manifest pass through the encoder.
