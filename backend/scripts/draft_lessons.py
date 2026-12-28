"""Top up the queue of unpublished lesson drafts. It never approves or publishes.

From the backend folder, with SARVAM_API_KEY set:

    python scripts/draft_lessons.py --count 7

Topics come from app/data/topics.json, in order. A nightly GitHub Actions workflow runs this
and commits the new drafts; a person then reviews them in /admin.
"""

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.db import create_tables  # noqa: E402
from app.services import lessons, pipeline  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Top up unpublished lesson drafts")
    parser.add_argument("--count", type=int, default=7, help="How many unpublished drafts to keep ready")
    args = parser.parse_args()

    create_tables()  # AI usage is counted in the database
    pipeline.run_job = lambda fn: fn()  # run each draft now, not in the background

    def waiting() -> int:
        return sum(1 for i in lessons.all_items("lessons") if i["status"] == "draft" and i["english"]["sections"])

    made, failed = 0, 0
    for t in pipeline.topics():
        if waiting() >= args.count:
            break
        if lessons.load("lessons", t["slug"]) is not None:
            continue
        print(f"Drafting {t['slug']} ...")
        pipeline.start_draft(t["slug"])
        item = lessons.load("lessons", t["slug"])
        if item["error"]:
            failed += 1
            print(f"  failed: {item['error']}")
        else:
            made += 1
            print(f"  done, {len(item['warnings'])} warning(s)")
    print(f"{made} drafted, {failed} failed, {waiting()} waiting for review.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
