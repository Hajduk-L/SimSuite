"""Repository guard: history related to main, allowed author emails and no forbidden terms in the commits since base."""
from __future__ import annotations

import os
import re
import subprocess
import sys

ALLOWED_EMAIL = re.compile(r"^(noreply@anthropic\.com|noreply@github\.com|[\w.+-]+@users\.noreply\.github\.com|l\.hajduk04@gmail\.com)$")   # noreply or the maintainer
SKIP = (".svg",)                                                     # rendered from the checked .puml sources, encoded data gives false hits


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def related(base: str) -> bool:
    return subprocess.run(["git", "merge-base", base, "HEAD"], capture_output=True).returncode == 0


def bad_emails(commits: list[str]) -> list[str]:
    """Commits whose author or committer email is neither a noreply address nor the maintainer's."""
    return [c[:7] for c in commits if not all(ALLOWED_EMAIL.match(e) for e in git("log", "-1", "--format=%ae%n%ce", c).split())]


def term_hits(base: str, pattern: re.Pattern) -> list[str]:
    """Places of forbidden terms in added lines and commit messages, never the term itself."""
    hits, path, line = [], None, 0
    for text in git("diff", "-U0", f"{base}...HEAD").splitlines():
        if text.startswith("+++ "):
            path = text[6:] if text.startswith("+++ b/") else None
        elif text.startswith("@@"):
            line = int(re.match(r"@@ -\S+ \+(\d+)", text)[1])
        elif text.startswith("+") and path and not path.endswith(SKIP):
            if pattern.search(text):
                hits.append(f"{path}:{line}")
            line += 1
    hits += [f"commit message {c[:7]}" for c in git("rev-list", f"{base}..HEAD").split() if pattern.search(git("log", "-1", "--format=%B", c))]
    return hits


def main(base: str) -> int:
    """base: the commit the checked commits start after (main for branches, the previous head for pushes to main)."""
    if not related(base):
        print(f"::error::history is not related to {base}, a branch from an old or foreign history must never be pushed here")
        return 1
    errors = [f"author or committer email is not allowed in commit {c}" for c in bad_emails(git("rev-list", f"{base}..HEAD").split())]
    terms = [t.strip() for t in os.environ.get("FORBIDDEN_TERMS", "").splitlines() if t.strip()]
    if not terms:
        errors.append("secret FORBIDDEN_TERMS is not set")
    else:
        errors += [f"forbidden term in {h}" for h in term_hits(base, re.compile("|".join(terms), re.IGNORECASE))]
    for e in errors:
        print(f"::error::{e}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
