"""Serving the built frontend from one origin."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.errors import install_error_handlers
from app.main import install_frontend
from tests.test_base import assert_error


def test_frontend_and_api_share_one_origin(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")

    app = FastAPI()
    install_error_handlers(app)

    @app.get("/api/ping")
    def ping() -> dict:
        return {"ok": True}

    install_frontend(app, dist)
    c = TestClient(app)
    assert c.get("/api/ping").json() == {"ok": True}
    assert c.get("/").text == "<html>app</html>"
    assert c.get("/coach/123").text == "<html>app</html>"  # client-side routes
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/..%2Fsecret.txt").text == "<html>app</html>"  # can't leave dist
    assert_error(c.get("/api/nope"), 404, "not_found")
    assert_error(c.post("/api/nope"), 404, "not_found")


def test_no_build_means_api_only(tmp_path):
    app = FastAPI()
    install_error_handlers(app)
    install_frontend(app, tmp_path / "missing")
    assert_error(TestClient(app).get("/"), 404, "not_found")
