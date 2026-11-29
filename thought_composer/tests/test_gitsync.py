"""The git round trip around a thought, against real throwaway repositories.

Nothing here leaves the machine: "GitHub" is a bare repository in
tmp_path, with two clones of it standing in for the laptop (where
./thought.sh runs) and the mail gateway (which pushes thoughts of its
own in between).
"""

import os
import shutil
import subprocess
import sys
import types
from datetime import UTC, datetime
from pathlib import Path

import pytest
from thought_composer.store import add_thought, load_thoughts

from thought_composer import cli, gitsync

GATEWAY_TIME = datetime(2020, 1, 1, 12, 0, 0, tzinfo=UTC)
LAPTOP_TIME = datetime(2020, 1, 2, 12, 0, 0, tzinfo=UTC)


def git(cwd, *args):
    done = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def repos(tmp_path, monkeypatch):
    # No global or system configuration: no commit signing, no hooks,
    # nothing of the operator's own setup leaking into the test.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test Author")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "author@example.org")

    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "--bare", "-b", "main", str(origin))

    seed = tmp_path / "seed"
    git(tmp_path, "clone", str(origin), str(seed))
    git(seed, "checkout", "-b", "main")
    (seed / "_data").mkdir()
    (seed / "_data" / "thoughts.yml").write_text(
        "- id: '20190101120000'\n"
        "  date: '2019-01-01T12:00:00+00:00'\n"
        "  text: The first thought.\n",
        encoding="utf-8",
    )
    (seed / "_webmentions").mkdir()
    (seed / "_webmentions" / "sent.json").write_text("{}\n", encoding="utf-8")
    (seed / "draft.md").write_text("A draft.\n", encoding="utf-8")
    git(seed, "add", "-A")
    git(seed, "commit", "-m", "seed")
    git(seed, "push", "-u", "origin", "main")

    laptop = tmp_path / "laptop"
    gateway = tmp_path / "gateway"
    git(tmp_path, "clone", str(origin), str(laptop))
    git(tmp_path, "clone", str(origin), str(gateway))
    return types.SimpleNamespace(origin=origin, laptop=laptop, gateway=gateway)


def on_github(repos, path):
    """The file's content at the tip of the shared repository's main."""
    return git(repos.origin, "show", f"main:{path}")


def github_head(repos):
    return git(repos.origin, "rev-parse", "main")


def gateway_posts(repos, text="Sent by email."):
    """The mail gateway stores a thought of its own and pushes it."""
    add_thought(repos.gateway, text, now=GATEWAY_TIME)
    git(repos.gateway, "add", "-A")
    git(repos.gateway, "commit", "-m", "gateway thought")
    git(repos.gateway, "push")


def cut_off_github(repos):
    git(repos.laptop, "remote", "set-url", "origin", str(repos.origin) + "-gone")


# --- pull -------------------------------------------------------------------


def test_pull_brings_in_a_thought_pushed_from_elsewhere(repos):
    gateway_posts(repos, "Sent by email.")
    assert gitsync.pull(repos.laptop) is True
    texts = [t["text"] for t in load_thoughts(repos.laptop)]
    assert texts == ["Sent by email.", "The first thought."]


def test_pull_keeps_unrelated_uncommitted_work(repos):
    (repos.laptop / "draft.md").write_text("A longer draft.\n", encoding="utf-8")
    gateway_posts(repos, "Sent by email.")
    assert gitsync.pull(repos.laptop) is True
    assert load_thoughts(repos.laptop)[0]["text"] == "Sent by email."
    assert (repos.laptop / "draft.md").read_text(encoding="utf-8") == "A longer draft.\n"


def test_pull_reports_failure_when_github_is_unreachable(repos):
    cut_off_github(repos)
    assert gitsync.pull(repos.laptop) is False


def test_failed_pull_leaves_the_checkout_as_it_was(repos):
    # An unpushed local thought and a gateway thought both sit at the top
    # of the file, so the rebase cannot apply cleanly.
    add_thought(repos.laptop, "Never pushed.", now=LAPTOP_TIME)
    git(repos.laptop, "commit", "-am", "local thought")
    before = git(repos.laptop, "rev-parse", "HEAD")
    gateway_posts(repos, "Sent by email.")

    assert gitsync.pull(repos.laptop) is False

    assert git(repos.laptop, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert git(repos.laptop, "rev-parse", "HEAD") == before
    texts = [t["text"] for t in load_thoughts(repos.laptop)]
    assert texts == ["Never pushed.", "The first thought."]


# --- publish ----------------------------------------------------------------


def test_publish_pushes_the_thought_its_images_and_the_ledger(repos):
    add_thought(repos.laptop, "From the laptop.", now=LAPTOP_TIME)
    images = repos.laptop / "assets" / "thoughts"
    images.mkdir(parents=True)
    (images / "20200102120000-1.jpg").write_bytes(b"jpeg bytes")
    (repos.laptop / "_webmentions" / "sent.json").write_text(
        '{"sent": true}\n', encoding="utf-8"
    )

    assert gitsync.publish(repos.laptop, "20200102120000") is True

    assert "From the laptop." in on_github(repos, "_data/thoughts.yml")
    assert on_github(repos, "assets/thoughts/20200102120000-1.jpg") == "jpeg bytes"
    assert on_github(repos, "_webmentions/sent.json") == '{"sent": true}'
    assert "20200102120000" in git(repos.origin, "log", "-1", "--format=%s", "main")
    assert git(repos.laptop, "status", "--porcelain") == ""


def test_publish_leaves_other_work_out_of_the_commit(repos):
    add_thought(repos.laptop, "From the laptop.", now=LAPTOP_TIME)
    (repos.laptop / "draft.md").write_text("A longer draft.\n", encoding="utf-8")
    (repos.laptop / "staged.md").write_text("Staged for later.\n", encoding="utf-8")
    git(repos.laptop, "add", "staged.md")

    assert gitsync.publish(repos.laptop, "20200102120000") is True

    assert "From the laptop." in on_github(repos, "_data/thoughts.yml")
    assert on_github(repos, "draft.md") == "A draft."
    assert "staged.md" not in git(repos.origin, "ls-tree", "-r", "--name-only", "main")
    status = git(repos.laptop, "status", "--porcelain").splitlines()
    assert sorted(line.strip() for line in status) == ["A  staged.md", "M draft.md"]


def test_publish_succeeds_when_github_moved_on_meanwhile(repos):
    add_thought(repos.laptop, "From the laptop.", now=LAPTOP_TIME)
    # The gateway pushes something that does not collide with the thought
    # after the laptop's last pull: the first push is rejected.
    (repos.gateway / "draft.md").write_text("Edited elsewhere.\n", encoding="utf-8")
    git(repos.gateway, "commit", "-am", "edit elsewhere")
    git(repos.gateway, "push")

    assert gitsync.publish(repos.laptop, "20200102120000") is True

    assert "From the laptop." in on_github(repos, "_data/thoughts.yml")
    assert on_github(repos, "draft.md") == "Edited elsewhere."


def test_publish_with_nothing_new_changes_nothing(repos):
    before = github_head(repos)
    assert gitsync.publish(repos.laptop, "20200102120000") is True
    assert github_head(repos) == before
    assert git(repos.laptop, "rev-parse", "HEAD") == before


def test_publish_reports_failure_but_keeps_the_thought_committed(repos):
    add_thought(repos.laptop, "From the laptop.", now=LAPTOP_TIME)
    before = github_head(repos)
    cut_off_github(repos)

    assert gitsync.publish(repos.laptop, "20200102120000") is False

    assert github_head(repos) == before
    assert "From the laptop." in git(repos.laptop, "show", "HEAD:_data/thoughts.yml")


# --- the thought CLI with --git-sync ----------------------------------------


def post(repos, *extra):
    return cli.main(
        ["--text", "From the laptop.", "--no-post", "--no-deploy",
         "--root", str(repos.laptop), *extra]
    )


def test_synced_thought_lands_on_github_alongside_the_gateways(repos):
    # The collision this exists to prevent: the gateway has pushed a
    # thought the laptop has not seen, then a thought is posted locally.
    gateway_posts(repos, "Sent by email.")

    assert post(repos, "--git-sync") == 0

    texts = [t["text"] for t in load_thoughts(repos.laptop)]
    assert texts == ["From the laptop.", "Sent by email.", "The first thought."]
    assert on_github(repos, "_data/thoughts.yml") == (
        repos.laptop / "_data" / "thoughts.yml"
    ).read_text(encoding="utf-8").strip()
    assert git(repos.laptop, "status", "--porcelain") == ""


def test_without_the_flag_git_is_left_alone(repos):
    gateway_posts(repos, "Sent by email.")
    before = git(repos.laptop, "rev-parse", "HEAD")
    github_before = github_head(repos)

    assert post(repos) == 0

    assert git(repos.laptop, "rev-parse", "HEAD") == before
    assert github_head(repos) == github_before
    texts = [t["text"] for t in load_thoughts(repos.laptop)]
    assert texts == ["From the laptop.", "The first thought."]


def test_dry_run_with_sync_touches_nothing(repos):
    gateway_posts(repos, "Sent by email.")
    before = git(repos.laptop, "rev-parse", "HEAD")
    github_before = github_head(repos)

    assert post(repos, "--git-sync", "--dry-run") == 0

    assert git(repos.laptop, "rev-parse", "HEAD") == before
    assert github_head(repos) == github_before
    assert [t["text"] for t in load_thoughts(repos.laptop)] == ["The first thought."]


def test_unreachable_github_still_stores_the_thought_and_says_so(repos, capsys):
    cut_off_github(repos)

    assert post(repos, "--git-sync") == 1

    assert load_thoughts(repos.laptop)[0]["text"] == "From the laptop."
    assert "From the laptop." in git(repos.laptop, "show", "HEAD:_data/thoughts.yml")
    assert "WARNING" in capsys.readouterr().err


def test_thought_is_pushed_even_when_the_deploy_fails(repos, monkeypatch):
    real_run = subprocess.run

    def run(command, **kwargs):
        if command[0] == "./deploy.sh":
            return types.SimpleNamespace(returncode=1)
        return real_run(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)

    status = cli.main(
        ["--text", "From the laptop.", "--no-post", "--git-sync",
         "--root", str(repos.laptop)]
    )

    assert status == 1
    assert "From the laptop." in on_github(repos, "_data/thoughts.yml")


# --- resyndicating with --git-sync --------------------------------------------


class FakeService:
    def __init__(self, url):
        self.url = url

    def upload_media(self, data, mime, alt=""):
        return "m1"

    def post_thread(self, segments, **kwargs):
        return [self.url]


@pytest.fixture
def services(monkeypatch):
    monkeypatch.setattr(
        cli, "_bluesky_client", lambda: FakeService("https://bsky.example/post/1")
    )
    monkeypatch.setattr(
        cli, "_mastodon_client", lambda: FakeService("https://masto.example/@me/1")
    )


def test_synced_resyndicate_puts_the_new_links_on_github(repos, services):
    gateway_posts(repos, "Sent by email.")

    status = cli.resyndicate_main(
        ["20190101120000", "--git-sync", "--root", str(repos.laptop)]
    )

    assert status == 0
    remote = on_github(repos, "_data/thoughts.yml")
    assert "https://bsky.example/post/1" in remote
    assert "https://masto.example/@me/1" in remote
    assert "Sent by email." in remote
    assert git(repos.laptop, "status", "--porcelain") == ""


def test_resyndicate_without_the_flag_leaves_git_alone(repos, services):
    before = github_head(repos)

    status = cli.resyndicate_main(["20190101120000", "--root", str(repos.laptop)])

    assert status == 0
    assert github_head(repos) == before
    assert git(repos.laptop, "rev-parse", "HEAD") == before


def test_synced_resyndicate_reports_a_failed_push(repos, services, capsys):
    cut_off_github(repos)

    status = cli.resyndicate_main(
        ["20190101120000", "--git-sync", "--root", str(repos.laptop)]
    )

    assert status == 1
    assert "https://bsky.example/post/1" in (
        repos.laptop / "_data" / "thoughts.yml"
    ).read_text(encoding="utf-8")
    assert "WARNING" in capsys.readouterr().err


# --- thought.sh ---------------------------------------------------------------


@pytest.fixture
def thought_sh(tmp_path):
    """A copy of thought.sh beside a stand-in `uv` that prints its arguments."""
    script = tmp_path / "blog" / "thought.sh"
    script.parent.mkdir()
    shutil.copy(Path(__file__).resolve().parents[2] / "thought.sh", script)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_uv = bin_dir / "uv"
    fake_uv.write_text(
        f"#!{sys.executable}\nimport sys\nprint('\\n'.join(sys.argv[1:]))\n",
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)

    def run(*args):
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
        done = subprocess.run(
            ["bash", str(script), *args],
            check=True, capture_output=True, text=True, env=env,
        )
        return done.stdout.splitlines()

    return run


def test_thought_sh_posts_with_git_sync(thought_sh):
    argv = thought_sh("--text", "hello there")
    assert "--git-sync" in argv
    assert argv[-2:] == ["--text", "hello there"]


def test_thought_sh_resyndicates_with_git_sync(thought_sh):
    argv = thought_sh("resyndicate", "20190101120000")
    assert "thought-resyndicate" in argv
    assert "--git-sync" in argv
    assert argv[-1] == "20190101120000"


@pytest.mark.parametrize("subcommand", ["probe", "import-bluesky", "import-twitter"])
def test_thought_sh_other_subcommands_are_not_given_the_flag(thought_sh, subcommand):
    assert "--git-sync" not in thought_sh(subcommand)
