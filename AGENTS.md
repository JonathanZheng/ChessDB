# ChessDB

ChessDB encodes arbitrary bytes as legal chess games in PGN format and recovers the original bytes from those games.

## Codec layout and checks

| Path | Purpose |
| --- | --- |
| `chessdb.py` | Codec library and the CLI for every command |
| `archive.py` | Indexed archives with random access to stored files |
| `folders.py` | Folder operations behind `pack`, `unpack` and `update`, and safe output files for `encode` and `decode` |
| `src/lib.rs`, `src/bin/moves.rs` | Rust conversion between bytes and moves, and the helper `chessdb.py` runs |
| `src/bin/legal.rs`, `src/bin/sample.rs` | Legal move listing for tests and the capacity sample for `measure.py` |
| `test_codec.py`, `test_chunks.py` | Tests for the CDB1 and CDB2 formats |
| `test_archive.py`, `test_folders.py` | Tests for indexed archives, folder commands and safe output files |
| `fixtures/v1.pgn` | Stored CDB1 archive that must keep decoding |
| `benchmark.py`, `benchmark_scale.py`, `measure.py` | Throughput, large input and representation measurements |
| `docs/DESIGN.md` | File formats, design decisions and benchmark results |
| `MEMORY.md` | Lessons from past bugs. Read it before changing the codec or archives |

`encode` and `decode` handle a single payload. `pack`, `unpack` and `update` handle indexed archives. The two archive types are not interchangeable.

Use a 64-bit machine with Python 3.12 and Rust 1.87 or newer. Run these commands from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cargo build --release --locked
python3 -m unittest
python3 benchmark.py 1000000
```

## Workflow

1. Create a GitHub issue for each task. Give it a `## Tasks` checklist and assign it to a milestone. The available milestones are `Codec v1` and `Scale and plausibility`.
2. In each PR body, add a separate `Closes #n` line for each issue the PR completes so GitHub closes it on merge. Use `Refs #n` for partial work. Never remove either kind of line when editing the body.
3. Subagents implement the changes, push the branch and open a PR. Start review immediately after each push. The reviewer checks out the PR head commit, runs the code and confirms the head still points to that commit before posting a comment review. Include inline comments, permalinks to the reviewed code and a short verdict. The same subagents address requested changes on the same branch. Review each new set of commits. Only the owner approves or merges.
4. Assign one dedicated reviewer per project and reuse that reviewer for every re-review.

## Contributions

- Choose a type from `feat`, `fix`, `chore`, `docs`, `test` or `refactor`. Name branches `type/description`. Format commit subjects and PR titles as `type: description`. Omit co-author lines.
- Avoid em and en dashes, references to weeks or timelines, and cryptic labels.
- Open PRs against `main` and mark them ready for review. The author is responsible for the PR until it is ready to merge.
- Include a `## Tasks` checklist in each PR body. Check only completed items and add a one-line note for each unchecked item. State what you verified and what remains unverified.
- Record lessons from bugs or major fixes in `MEMORY.md` or `memory/`.
