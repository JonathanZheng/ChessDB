@AGENTS.md

## Workflow

1. Create a GitHub issue for each task with a `## Tasks` checklist and a milestone (`Codec v1` or `Scale and plausibility`).
2. In every PR body, use `Closes #n` for each completed issue and `Refs #n` for partial work. Keep these lines in every edit.
3. Subagents implement changes, push and open a PR. Start review immediately after each push. Check out the PR head, run the code and confirm the head is unchanged. Post a comment review with inline comments, permalinks and a short verdict. The same authors fix issues on the same branch. Review the new commits. Only the owner approves or merges.
4. Use one dedicated reviewer per project for all reviews and re-reviews.
