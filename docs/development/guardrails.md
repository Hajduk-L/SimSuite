# Guardrails

The repository is public. Every push and pull request runs `.github/workflows/guard.yml`:

| Job | Checks |
|---|---|
| `guard` | the history descends from `main`, author and committer emails are noreply addresses, no forbidden term in added lines (except rendered `.svg`) or commit messages |
| `tests` | `pytest` with a PostgreSQL service, `sphinx-build -W` |

- Checked range: for a pull request the commits since its base, for a push to `main` the commits since the previous head, for any other branch the commits since `main`.
- Forbidden terms are a list of regular expressions in the repository secret `FORBIDDEN_TERMS`, one per line, matched case-insensitively. The list itself is never committed and hits are reported by file and line only.
- Allowed emails: `noreply@anthropic.com`, `noreply@github.com` and `<user>@users.noreply.github.com`.
- `main` accepts changes only through pull requests with both jobs green (branch ruleset), force pushes and deletion are blocked.
- Pull requests are merged by rebase only, so every commit keeps its noreply author. Merge commits and squash merges would carry the email of the person who merges.

```bash
FORBIDDEN_TERMS="$(cat ~/forbidden-terms.txt)" python3 .github/guard.py origin/main   # the same check locally before pushing
```
