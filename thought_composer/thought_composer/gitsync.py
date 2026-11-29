"""Keeping the blog checkout level with GitHub around a thought.

The mail gateway publishes thoughts from its own clone and pushes them,
so a thought posted from this checkout has to start from GitHub's tip
and be pushed back afterwards — otherwise both sides prepend to
_data/thoughts.yml and the next pull collides. `pull` runs before the
thought is stored, `publish` after the quick deploy has written the
webmention ledger.
"""

import subprocess
from pathlib import Path

# What a thought changes: the entry, its images, and the ledger the
# quick deploy's webmention pass updates.
THOUGHT_PATHS = ("_data/thoughts.yml", "assets/thoughts", "_webmentions/sent.json")


def _git(root: Path, *args: str) -> bool:
    return subprocess.run(["git", *args], cwd=root, check=False).returncode == 0


def pull(root: Path) -> bool:
    """Rebase onto GitHub's tip, carrying uncommitted work across.

    Returns False when the pull fails (offline, or local commits that
    will not rebase cleanly); a rebase left half-done is abandoned so
    the checkout is exactly as it was.
    """
    if _git(root, "pull", "--rebase", "--autostash"):
        return True
    subprocess.run(
        ["git", "rebase", "--abort"], cwd=root, check=False, capture_output=True
    )
    return False


def publish(root: Path, thought_id: str) -> bool:
    """Commit the thought's files — nothing else — and push them.

    Other staged or modified work is left out of the commit. A push
    rejected because GitHub moved on is retried once after a pull.
    Returns False when the thought could not be committed or pushed;
    True when it is on GitHub, or there was nothing new to send.
    """
    root = Path(root)
    paths = [path for path in THOUGHT_PATHS if (root / path).exists()]
    if not paths:
        return True
    if not _git(root, "add", "-A", "--", *paths):
        return False
    if _git(root, "diff", "--cached", "--quiet", "--", *paths):
        return True  # nothing staged: already committed elsewhere
    if not _git(root, "commit", "-m", f"chore(thoughts): add {thought_id}",
                "--", *paths):
        return False
    if _git(root, "push"):
        return True
    return pull(root) and _git(root, "push")
