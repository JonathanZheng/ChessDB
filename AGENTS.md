# ChessDB

ChessDB encodes arbitrary bytes as legal chess games in PGN and decodes them back to the original bytes.

## Codec layout and checks

The codec in PR #1 uses `chessdb.py` for the Python library and CLI, `src/` for Rust move handling, `test_codec.py` for tests, and `docs/DESIGN.md` for format and benchmark notes.

With the codec present, run from the repo root using Python 3.12 and Rust 1.87 or newer.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cargo build --release --locked
python3 -m unittest
python3 benchmark.py 1000000
```

## Contributions

- Use `feat`, `fix`, `chore`, `docs`, `test`, or `refactor` as the type. Name branches `type/description` and start commit subjects and PR titles with `type: `. Omit co-author lines.
- Avoid em and en dashes, week or timeline references, and cryptic labels.
- Open PRs ready for review against `main`. The author owns the PR until it is ready to merge.
- Include `Closes #123` or `Refs #123` lines and a `## Tasks` checklist. Tick only completed items. Add a one-line note for each unchecked item. State what you verified and what remains unverified.
- Record lessons from bugs or major fixes in `MEMORY.md` or `memory/`.
