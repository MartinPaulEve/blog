"""Command-line entry points for short thoughts.

    thought                       # open the composer, post, quick-deploy
    thought --image shot.png      # with an attachment (repeatable)
    thought --text "..."          # skip the TUI
    thought --dry-run --text "…"  # show how it would thread, touch nothing
    thought --no-post --no-deploy # keep it local
    thought --git-sync            # pull first, commit and push the thought after
    thought-probe                 # check both services' credentials
    thought-resyndicate ID        # post a stored thought to the service(s) it never reached

Credentials come from BLUESKY_APP_PASSWORD and MASTODON_ACCESS_TOKEN
(the .env file via thought.sh); BLUESKY_IDENTIFIER and
MASTODON_BASE_URL override the account defaults.
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import bluesky as bluesky_module
from . import gitsync
from . import mastodon as mastodon_module
from .linkcard import fetch_card
from .store import (
    add_thought,
    load_image_file,
    load_thoughts,
    save_image,
    set_syndication,
)
from .text import find_links, split_thread, split_thread_mastodon, status_line


def _bluesky_client():
    password = os.environ.get("BLUESKY_APP_PASSWORD")
    if not password:
        return None
    return bluesky_module.BlueskyClient(
        os.environ.get("BLUESKY_IDENTIFIER", "eve.gd"),
        password,
        base_url=os.environ.get("BLUESKY_BASE_URL", bluesky_module.BASE_URL),
    )


def _mastodon_client():
    token = os.environ.get("MASTODON_ACCESS_TOKEN")
    if not token:
        return None
    return mastodon_module.MastodonClient(
        os.environ.get("MASTODON_BASE_URL", mastodon_module.BASE_URL),
        token,
    )


SERVICES = ("bluesky", "mastodon")


def store_thought(root: Path, text: str, images: list[dict]) -> dict:
    """Persist the thought and its images; return the stored entry.

    Images are written (and constrained) first so the entry can carry
    their final paths; each image dict gains the final ``data``/``mime``
    that syndication must upload.
    """
    now = datetime.now().astimezone()
    thought_id = now.strftime("%Y%m%d%H%M%S")
    stored_images = []
    for seq, image in enumerate(images, 1):
        entry, final_data, final_mime = save_image(
            root,
            image["data"],
            image["mime"],
            thought_id,
            seq,
            alt=image.get("alt", ""),
        )
        image["data"], image["mime"] = final_data, final_mime
        stored_images.append(entry)
    return add_thought(root, text, images=stored_images, now=now)


def syndicate(
    root: Path,
    entry: dict,
    bluesky_segments: list[str],
    mastodon_segments: list[str],
    images: list[dict],
    echo=print,
    services=SERVICES,
) -> dict:
    """Post to Bluesky and Mastodon; record the URLs.

    Each service gets its own thread split (Bluesky's 300-grapheme
    limit threads sooner than Mastodon's character limit). Each is
    tried independently — one failing must not stop the other, or the
    blog publish. Returns {"bluesky": url, "mastodon": url} with None
    for any service that failed, lacks credentials or was left out of
    ``services``.
    """
    card = None
    links = find_links(" ".join(bluesky_segments))
    if links and not images:
        card = fetch_card(links[0]["url"])

    result = {"bluesky": None, "mastodon": None}

    if "bluesky" in services:
        client = _bluesky_client()
        if client is None:
            echo("Bluesky: no BLUESKY_APP_PASSWORD set; skipped.")
        else:
            try:
                urls = client.post_thread(
                    bluesky_segments, images=images or None, card=card
                )
                result["bluesky"] = urls[0]
                echo(f"Bluesky: {urls[0]}")
            except Exception as exc:  # noqa: BLE001 — one service down must not stop the rest
                echo(f"WARNING: Bluesky post failed: {exc}")

    if "mastodon" in services:
        client = _mastodon_client()
        if client is None:
            echo("Mastodon: no MASTODON_ACCESS_TOKEN set; skipped.")
        else:
            try:
                media_ids = [
                    client.upload_media(
                        image["data"], image["mime"], alt=image.get("alt", "")
                    )
                    for image in images[:4]
                ]
                urls = client.post_thread(
                    mastodon_segments, media_ids=media_ids or None
                )
                result["mastodon"] = urls[0]
                echo(f"Mastodon: {urls[0]}")
            except Exception as exc:  # noqa: BLE001 — one service down must not stop the rest
                echo(f"WARNING: Mastodon post failed: {exc}")

    if result["bluesky"] or result["mastodon"]:
        set_syndication(
            root,
            entry["id"],
            bluesky=result["bluesky"],
            mastodon=result["mastodon"],
        )
    return result


def resyndicate(root: Path, thought_id: str, services=None, echo=print) -> dict:
    """Post a stored thought to the services it never reached.

    For a thought whose syndication partly failed (a flaky link during
    the image upload, a service outage): re-reads the entry and its
    images from the blog, re-splits the text per service, and posts to
    each service in ``services`` (default: both) that the entry has no
    link for yet. Already-syndicated services are never re-posted, so
    this is safe to run repeatedly. Returns the links gained; raises
    KeyError for an unknown id.
    """
    root = Path(root)
    entry = next((t for t in load_thoughts(root) if t["id"] == thought_id), None)
    if entry is None:
        raise KeyError(f"no thought with id {thought_id}")
    wanted = [s for s in (services or SERVICES) if s in SERVICES]
    missing = [s for s in wanted if not entry.get(s)]
    if not missing:
        echo(f"Thought {thought_id} already has its {' and '.join(wanted)} link(s).")
        return {}

    images = []
    for image in entry.get("images", []):
        data, mime = load_image_file(root / image["src"].lstrip("/"))
        images.append({"data": data, "mime": mime, "alt": image.get("alt", "")})

    text = entry["text"]
    result = syndicate(
        root, entry, split_thread(text), split_thread_mastodon(text), images,
        echo=echo, services=missing,
    )
    return {service: url for service, url in result.items() if url}


def resyndicate_main(argv=None):
    parser = argparse.ArgumentParser(
        description="Post a stored thought to the service(s) it never reached"
    )
    parser.add_argument("id", help="the thought id (the YYYYMMDDHHMMSS key)")
    parser.add_argument(
        "--service", action="append", choices=SERVICES,
        help="only this service (repeatable; default: whichever is missing)",
    )
    parser.add_argument(
        "--git-sync",
        action="store_true",
        help="git pull first, then commit and push the recorded link(s) "
        "(what ./thought.sh resyndicate does)",
    )
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    if args.git_sync and not gitsync.pull(args.root):
        print(
            "WARNING: git pull failed; carrying on from the local checkout.",
            file=sys.stderr,
        )
    try:
        gained = resyndicate(args.root, args.id, services=args.service)
    except KeyError as exc:
        print(f"ERROR: {exc.args[0]}", file=sys.stderr)
        return 1
    if not gained:
        return 0
    recorded = f"Recorded {', '.join(gained)} link(s) on thought {args.id}"
    if not args.git_sync:
        print(f"{recorded}; commit _data/thoughts.yml to keep them.")
        return 0
    print(f"{recorded}.")
    if not gitsync.publish(args.root, args.id):
        print(
            "WARNING: the link(s) could not be pushed to GitHub; run "
            "git pull --rebase && git push.",
            file=sys.stderr,
        )
        return 1
    return 0


def _parser():
    parser = argparse.ArgumentParser(description="Post a short thought")
    parser.add_argument("--text", help="the thought (skips the composer)")
    parser.add_argument(
        "--image",
        action="append",
        type=Path,
        default=[],
        help="attach an image file (repeatable, up to 4)",
    )
    parser.add_argument(
        "--alt",
        action="append",
        default=[],
        help="alt text for the matching --image (repeatable)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-post", action="store_true")
    parser.add_argument("--no-deploy", action="store_true")
    parser.add_argument(
        "--git-sync",
        action="store_true",
        help="git pull before storing the thought, then commit and push it "
        "(what ./thought.sh does; the mail gateway does its own git)",
    )
    parser.add_argument("--root", type=Path, default=Path("."))
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)

    git_sync = args.git_sync and not args.dry_run
    if git_sync and not gitsync.pull(args.root):
        # Before the composer opens, so the thought starts from GitHub's
        # tip; a failure must not cost the thought itself.
        print(
            "WARNING: git pull failed; carrying on from the local checkout.",
            file=sys.stderr,
        )

    images = []
    for index, path in enumerate(args.image[:4]):
        data, mime = load_image_file(path)
        alt = args.alt[index] if index < len(args.alt) else ""
        images.append({"data": data, "mime": mime, "alt": alt})

    if args.text is not None:
        text = args.text
    else:
        from . import tui

        text = tui.compose(images)
        if text is None or not text.strip():
            print("Cancelled; nothing posted.")
            return 1
        tui.ask_alt_text(images)

    bluesky_segments = split_thread(text)
    mastodon_segments = split_thread_mastodon(text)
    if not bluesky_segments:
        print("Empty thought; nothing to do.")
        return 1

    if args.dry_run:
        print(status_line(text, images=len(images)))
        if bluesky_segments == mastodon_segments:
            for number, segment in enumerate(bluesky_segments, 1):
                print(f"--- post {number} ---")
                print(segment)
        else:
            for number, segment in enumerate(bluesky_segments, 1):
                print(f"--- Bluesky post {number} ---")
                print(segment)
            for number, segment in enumerate(mastodon_segments, 1):
                print(f"--- Mastodon post {number} ---")
                print(segment)
        return 0

    entry = store_thought(args.root, text, images)
    print(
        f"Stored thought {entry['id']} ({len(bluesky_segments)} Bluesky "
        f"post(s), {len(mastodon_segments)} Mastodon)."
    )

    if not args.no_post:
        syndicate(args.root, entry, bluesky_segments, mastodon_segments, images)

    status = 0
    if not args.no_deploy:
        # Through the container launcher, not the host toolchain: the
        # host need not carry the locked gem set at all.
        deploy = subprocess.run(
            ["./deploy.sh", "--quick"],
            cwd=args.root,
            check=False,
        )
        if deploy.returncode != 0:
            print(
                "WARNING: quick deploy failed; run ./deploy.sh --quick "
                "to publish the page.",
                file=sys.stderr,
            )
            status = 1

    # After the deploy (its webmention pass writes the sent ledger) and
    # whether or not it worked: the thought is stored and syndicated, so
    # it belongs on GitHub before the gateway next builds from there.
    if git_sync and not gitsync.publish(args.root, entry["id"]):
        print(
            "WARNING: the thought could not be pushed to GitHub; run "
            "git pull --rebase && git push.",
            file=sys.stderr,
        )
        status = 1
    return status


def probe_main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check Bluesky and Mastodon credentials"
    )
    parser.parse_args(argv)
    failed = False

    client = _bluesky_client()
    if client is None:
        print("Bluesky: BLUESKY_APP_PASSWORD not set (see .env)")
        failed = True
    else:
        try:
            did = client.login()
            print(f"Bluesky: authenticated as {client.identifier} ({did})")
        except Exception as exc:  # noqa: BLE001 — probe reports, never crashes
            print(f"Bluesky: FAILED — {exc}")
            failed = True

    client = _mastodon_client()
    if client is None:
        print("Mastodon: MASTODON_ACCESS_TOKEN not set (see .env)")
        failed = True
    else:
        try:
            acct = client.verify()
            print(f"Mastodon: authenticated as @{acct} on {client.base_url}")
        except Exception as exc:  # noqa: BLE001 — probe reports, never crashes
            print(f"Mastodon: FAILED — {exc}")
            failed = True
    return 1 if failed else 0

