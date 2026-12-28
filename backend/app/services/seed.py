"""Copy the lessons and guides made on a laptop onto the server's permanent disk."""

import json
import shutil
from pathlib import Path

RANK = {"published": 2, "translated": 1}  # anything else counts as a draft


def _rank(path: Path) -> int:
    try:
        return RANK.get(json.loads(path.read_text(encoding="utf-8")).get("status"), 0)
    except (OSError, ValueError):
        return -1  # missing or damaged


def copy_content(source: Path, target: Path) -> list[str]:
    """Take an item only when it's further along than the server's copy, so nothing done live is lost."""
    copied = []
    for item in sorted(source.glob("*/*.json")):
        there = target / item.parent.name / item.name
        if _rank(item) <= _rank(there):
            continue
        there.parent.mkdir(parents=True, exist_ok=True)
        for sound in item.parent.glob(f"{item.stem}.*.mp3"):
            shutil.copyfile(sound, there.parent / sound.name)
        shutil.copyfile(item, there)  # last, so an item never appears before its audio
        copied.append(f"{item.parent.name}/{item.stem}")
    return copied
