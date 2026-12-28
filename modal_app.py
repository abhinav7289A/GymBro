"""Puts the GymBro backend online with Modal; the frontend is on Vercel (frontend/vercel.json). From this folder:  modal deploy modal_app.py

Needs the secret "gymbro" (README.md, Deploying). backend/.env itself is never uploaded with the code.
"""

from pathlib import Path

import modal

HERE = Path(__file__).parent
# Each request makes several trips to the database, which is in Singapore. India is a steady 50 ms from it.
# "ap-southeast" is a lottery: 3 ms from Singapore, or 95 ms when Modal picks Australia, and it can't be pinned.
REGION = "in"
ENTRANCE = "ap-south"  # Mumbai; it adds ".ap-south" to the address. Modal fixes this when a function is first deployed; changing it needs a new function name.

app = modal.App("gymbro")
content = modal.Volume.from_name("gymbro-content", create_if_missing=True)

image = modal.Image.debian_slim(python_version="3.11")
if modal.is_local():  # these files exist only on the laptop
    packages = [p for p in (HERE / "backend" / "requirements.lock.txt").read_text(encoding="utf-8").split() if p]
    image = (
        image.pip_install(*packages)
        .env({"TRUST_PROXY": "on"})
        .add_local_dir(HERE / "backend" / "app", "/srv/backend/app", ignore=["**/__pycache__/**"])
        .add_local_dir(HERE / "backend" / "content", "/srv/seed", ignore=["**/*.tmp", "agent.json"])
    )


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("gymbro")],
    volumes={"/srv/backend/content": content},
    region=REGION,
    routing_region=ENTRANCE,
    memory=512,
    # Exactly one, always on: locks and sign-in limits live in memory, and lessons are made in the background.
    min_containers=1,
    max_containers=1,
    timeout=600,
)
@modal.concurrent(max_inputs=100)
@modal.asgi_app()
def api():
    import os
    import sys

    if not os.environ.get("DATABASE_URL", "").strip().startswith(("postgres://", "postgresql://")):
        raise RuntimeError("DATABASE_URL must be the Neon address: a SQLite file here is lost at every restart")
    sys.path.insert(0, "/srv/backend")
    from app.main import app as gymbro
    from app.services import lessons, seed

    print("Copied content:", seed.copy_content(Path("/srv/seed"), lessons.CONTENT_DIR))
    content.commit()
    return gymbro
