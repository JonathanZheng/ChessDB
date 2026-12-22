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
the final block. Pin the legal list order to shakmaty 0.29.4.

The first game adds ArchiveDigest, a hex SHA-256 over all bytes starting
at the first Result tag. Physical order is authoritative. Preserve the
file exactly, including whitespace. Reordering is detected, not repaired.
The frame starts with CDB1, one flag byte (bit 0 Brotli, bit 1 sealed),
big endian u64 original and stored lengths, then the 32 byte SHA-256 of
the original, stored bytes and zero padding. Callers can supply seal and
unseal functions for authenticated encryption after compression. Lengths
and plaintext hash remain visible. Checksums alone cannot prevent forgery.
Use trusted inputs since decoding and decompression are unbounded in memory.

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
