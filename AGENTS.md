# ChessDB

ChessDB encodes arbitrary bytes as legal chess games in PGN format and recovers the original bytes from those games.

## Codec layout and checks

PR #1 adds the Python library and CLI in `chessdb.py`, Rust move handling in `src/`, and tests in `test_codec.py`. See `docs/DESIGN.md` for the file format and benchmark results.

Use a 64-bit machine with Python 3.12 and Rust 1.87 or newer. With the codec checked out, run these commands from the repository root.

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
