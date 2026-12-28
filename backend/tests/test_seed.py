import json

from app.services.seed import copy_content


def put(root, slug, status, title="x", sound=None):
    folder = root / "lessons"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{slug}.json").write_text(json.dumps({"status": status, "title": title}), encoding="utf-8")
    if sound:
        (folder / f"{slug}.en.mp3").write_bytes(sound)


def title(root, slug):
    return json.loads((root / "lessons" / f"{slug}.json").read_text(encoding="utf-8"))["title"]


def test_only_items_that_are_further_along_are_copied(tmp_path):
    laptop, server = tmp_path / "a", tmp_path / "b"
    put(laptop, "new", "published", sound=b"mp3")
    put(laptop, "done", "published", "laptop")
    put(server, "done", "draft", "server")
    put(laptop, "live", "draft", "laptop")
    put(server, "live", "published", "server")
    put(laptop, "same", "published", "laptop")
    put(server, "same", "published", "server")
    assert copy_content(laptop, server) == ["lessons/done", "lessons/new"]
    assert (server / "lessons" / "new.en.mp3").read_bytes() == b"mp3"
    assert (title(server, "done"), title(server, "live"), title(server, "same")) == ("laptop", "server", "server")
    assert copy_content(laptop, server) == []
