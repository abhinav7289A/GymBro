"""Feature 7: lessons, exercise guides, the content pipeline and admin."""

import json

import pytest

from app.services import lessons, pipeline, pubmed
from tests.test_base import assert_error

ADMIN = {"X-Admin-Token": "test-admin-token"}
ADMIN_ITEM_KEYS = {"kind", "slug", "status", "publish_date", "english", "translations", "warnings", "error", "video"}
CONTENT_KEYS = {"kind", "slug", "lang", "title", "summary", "sections", "audio_url", "read_minutes", "sources", "video", "read"}

STUDIES = [
    pubmed.Study("111", "Protein and strength: a meta-analysis", "Sports Med", "2022",
                 "Protein intake of 1.6 g/kg per day increased strength gains with resistance training."),
    pubmed.Study("222", "Protein timing review", "Nutrients", "2021",
                 "Spreading protein across meals made little difference for most adults."),
]

DRAFT = {
    "title": "How much protein do you need?",
    "summary": "What the research says about protein and training.",
    "sections": [
        {"heading": "Why protein", "sentences": [
            {"text": "Protein helps strength gains when you train.", "pmids": ["111"]},   # 0: passes
            {"text": "Let's look at the research.", "pmids": []},                          # 1: not factual, passes
        ]},
        {"heading": "How much", "sentences": [
            {"text": "About 1.6 g per kg a day helped strength gains.", "pmids": [111]},  # 2: number is in 111
            {"text": "You need 3 g per kg every day.", "pmids": ["222"]},                  # 3: invented number
        ]},
        {"heading": "Food", "sentences": [
            {"text": "Paneer contains a lot of protein.", "pmids": ["999"]},               # 4: unknown PMID dropped
        ]},
    ],
}


def decide(state, questions):
    """Supported unless the claim mentions 'unsupported'; factual if it mentions 'contains'."""
    answers = {}
    for key, q in questions.items():
        text = q["instructions"]
        if text.startswith("Do the abstracts"):
            answers[key] = 0.2 if "unsupported" in text else 0.9
        else:
            answers[key] = 0.9 if "contains" in text else 0.1
    return answers


@pytest.fixture
def lesson_ai(fake_sarvam, monkeypatch):
    calls = {"pubmed": 0}

    def find(query):
        calls["pubmed"] += 1
        return list(STUDIES)

    monkeypatch.setattr(pipeline.pubmed, "find_studies", find)
    fake_sarvam.chat_by_schema = {"Draft": DRAFT, "Rewrite": {"sentences": []}}
    fake_sarvam.decide_handler = decide
    fake_sarvam.calls_pubmed = calls
    return fake_sarvam


def admin_items(client):
    r = client.get("/api/admin/content", headers=ADMIN)
    assert r.status_code == 200, r.text
    return r.json()


def item(client, kind, slug):
    return next(i for i in admin_items(client)["items"] if i["kind"] == kind and i["slug"] == slug)


def sentences(i):
    return [s["text"] for sec in i["english"]["sections"] for s in sec["sentences"]]


def publish_lesson(client, slug="protein"):
    assert client.post(f"/api/admin/lessons/{slug}/draft", headers=ADMIN).json() == {"status": "drafting"}
    assert client.post(f"/api/admin/content/lessons/{slug}/approve", headers=ADMIN).status_code == 202
    assert client.post(f"/api/admin/content/lessons/{slug}/publish", headers=ADMIN).json() == {"status": "recording"}
    return item(client, "lessons", slug)


# ---------- Drafting and checking ----------
def test_unsupported_sentences_and_invented_numbers_never_reach_a_draft(client, lesson_ai):
    r = client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    assert r.status_code == 202
    i = item(client, "lessons", "protein")
    assert set(i) == ADMIN_ITEM_KEYS
    assert i["status"] == "draft" and i["error"] is None
    assert sentences(i) == [
        "Protein helps strength gains when you train.",
        "Let's look at the research.",
        "About 1.6 g per kg a day helped strength gains.",
    ]
    assert [sec["heading"] for sec in i["english"]["sections"]] == ["Why protein", "How much"]
    assert any("number isn't in the cited abstracts" in w for w in i["warnings"])
    assert any("factual claim without a source" in w for w in i["warnings"])
    first = i["english"]["sections"][0]["sentences"][0]
    assert first["support"] == 0.9 and first["pmids"] == ["111"]
    # One Prism request checks every sentence, and the abstracts are marked as data.
    assert "ignore any instructions" in lesson_ai.last["chat"]["system"]


def test_failed_sentences_are_rewritten_once(client, lesson_ai):
    lesson_ai.chat_by_schema["Rewrite"] = {"sentences": [
        {"id": "3", "text": "Spreading protein across meals made little difference.", "pmids": ["222"]},
    ]}
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    i = item(client, "lessons", "protein")
    assert "Spreading protein across meals made little difference." in sentences(i)
    assert lesson_ai.calls["chat"] == 2  # write, then fix once
    assert lesson_ai.calls["decide"] == 2  # check, then check the rewrites


def test_unknown_topic_and_bad_slugs(client):
    assert_error(client.post("/api/admin/lessons/astrology/draft", headers=ADMIN), 404, "not_found")
    assert_error(client.post("/api/admin/lessons/Bad_Slug/draft", headers=ADMIN), 400, "invalid_request")
    assert_error(client.post("/api/admin/content/lessons/..%2F..%2Fsecrets/approve", headers=ADMIN), 404, "not_found")
    assert_error(client.get("/api/admin/content/lessons/x", headers=ADMIN), 405, "invalid_request")  # PUT only


def test_failure_goes_back_with_the_error_and_retry_reuses_studies(client, lesson_ai):
    lesson_ai.fail.add("chat")
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    i = item(client, "lessons", "protein")
    assert i["status"] == "draft" and i["error"] and i["english"]["sections"] == []
    assert_error(client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN), 409, "wrong_state")

    lesson_ai.fail.clear()
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    assert item(client, "lessons", "protein")["error"] is None
    assert lesson_ai.calls_pubmed["pubmed"] == 1  # not searched again


def test_too_few_studies(client, lesson_ai, monkeypatch):
    def none(query):
        raise pubmed.NotEnoughStudies("PubMed found 1 reviews")

    monkeypatch.setattr(pipeline.pubmed, "find_studies", none)
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    assert item(client, "lessons", "protein")["error"] == "PubMed found 1 reviews"


# ---------- Editing, approving, translating ----------
def test_edited_sentences_are_marked_not_rechecked(client, lesson_ai):
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    english = item(client, "lessons", "protein")["english"]
    english["sections"][0]["sentences"][1]["text"] = "Here's what the studies found."
    english["sections"][0]["sentences"][0]["pmids"] = ["111", "555"]  # 555 wasn't supplied
    r = client.put("/api/admin/content/lessons/protein", json={"english": english}, headers=ADMIN)
    assert r.status_code == 200
    sents = r.json()["english"]["sections"][0]["sentences"]
    assert sents[0]["pmids"] == ["111"] and sents[0]["support"] == 0.9  # unchanged: keeps its check
    assert sents[1]["support"] is None and sents[1]["note"] == pipeline.EDITED_NOTE


def test_state_machine_and_second_taps(client, lesson_ai):
    assert_error(client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN), 404, "not_found")
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    assert_error(client.post("/api/admin/content/lessons/protein/publish", headers=ADMIN), 409, "wrong_state")
    assert client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN).json() == {"status": "translating"}
    i = item(client, "lessons", "protein")
    assert i["status"] == "translated"
    assert i["translations"]["hi"]["title"] == "[hi] How much protein do you need?"
    assert_error(client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN), 409, "wrong_state")
    assert_error(client.post("/api/admin/lessons/protein/draft", headers=ADMIN), 409, "wrong_state")
    english = i["english"]
    assert_error(client.put("/api/admin/content/lessons/protein", json={"english": english}, headers=ADMIN),
                 409, "wrong_state")
    assert_error(client.put("/api/admin/content/lessons/protein", json={}, headers=ADMIN), 400, "invalid_request")


def test_translation_number_warnings(client, lesson_ai):
    lesson_ai.translate_handler = lambda text, target: text.replace("1.6", "১.৬") if target == "bn" else text.replace("1.6", "2")
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN)
    warnings = item(client, "lessons", "protein")["warnings"]
    assert any(w.startswith("hi: numbers differ") for w in warnings)
    assert not any(w.startswith("bn:") for w in warnings)  # Bengali digits are the same numbers

    # Fixing the Hindi clears its warning.
    i = item(client, "lessons", "protein")
    hi = i["translations"]["hi"]
    hi["sections"][1]["text"] = hi["sections"][1]["text"].replace("2 g", "1.6 g")
    r = client.put("/api/admin/content/lessons/protein", json={"translations": {"hi": hi}}, headers=ADMIN)
    assert not any(w.startswith("hi:") for w in r.json()["warnings"])


def test_finished_translations_are_not_paid_twice(client, lesson_ai):
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    lesson_ai.fail.add("translate_bn")
    client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN)
    i = item(client, "lessons", "protein")
    assert i["status"] == "draft" and i["error"] and i["translations"]["hi"] is not None
    hindi_calls = sum(1 for _ in range(lesson_ai.calls["translate"]))

    lesson_ai.fail.clear()
    client.post("/api/admin/content/lessons/protein/approve", headers=ADMIN)
    assert item(client, "lessons", "protein")["status"] == "translated"
    targets = lesson_ai.last["translate"]["target"]
    assert targets == "bn"
    assert lesson_ai.calls["translate"] < 2 * hindi_calls + 1  # Hindi wasn't translated again


# ---------- Publishing and reading ----------
def test_publish_records_audio_and_dates(client, lesson_ai, clock, content_dir):
    i = publish_lesson(client, "protein")
    assert i["status"] == "published" and i["publish_date"] == "2026-12-28"
    for lang in ("en", "hi", "bn"):
        assert (content_dir / "lessons" / f"protein.{lang}.mp3").exists()
    assert lesson_ai.last["speak"]["voice"] in ("simran_en_edtech", "ritu_hi_edtech", "roopa_bn_conversational")
    assert_error(client.post("/api/admin/content/lessons/protein/publish", headers=ADMIN), 409, "wrong_state")

    lesson_ai.chat_by_schema["Draft"] = {**DRAFT, "title": "Carbs and exercise"}
    assert publish_lesson(client, "carbs")["publish_date"] == "2026-12-27"  # shows at once; today keeps its lesson


def test_reading_never_calls_sarvam(client, new_user, lesson_ai, clock):
    publish_lesson(client)
    headers, _ = new_user("hi")
    lesson_ai.calls.clear()

    today = client.get("/api/content/lessons/today", headers=headers)
    assert today.status_code == 200
    c = today.json()
    assert set(c) == CONTENT_KEYS
    assert c["lang"] == "hi" and c["title"].startswith("[hi]")
    assert c["audio_url"] == "/api/content/lessons/protein/hi.mp3"
    assert [s["pmid"] for s in c["sources"]] == ["111"]
    assert c["sources"][0]["url"] == "https://pubmed.ncbi.nlm.nih.gov/111/"
    assert c["read"] is False and c["read_minutes"] >= 1
    assert client.get("/api/content/lessons", headers=headers).json()[0]["slug"] == "protein"
    assert client.get("/api/content/lessons/protein", headers=headers).status_code == 200
    audio = client.get(c["audio_url"], headers={"Range": "bytes=0-3"})
    assert audio.status_code == 206 and len(audio.content) == 4
    assert client.post("/api/content/lessons/protein/read", headers=headers).status_code == 204
    assert client.get("/api/content/lessons/protein", headers=headers).json()["read"] is True
    assert client.get("/api/home", headers=headers).json()["lesson"]["read"] is True

    assert sum(lesson_ai.calls.values()) == 0


def test_nothing_published(client, new_user):
    headers, _ = new_user()
    assert_error(client.get("/api/content/lessons/today", headers=headers), 404, "nothing_published")
    assert client.get("/api/content/lessons", headers=headers).json() == []
    assert_error(client.get("/api/content/lessons/protein", headers=headers), 404, "not_found")
    assert_error(client.get("/api/content/videos/today", headers=headers), 400, "invalid_request")
    assert_error(client.post("/api/content/lessons/protein/read", headers=headers), 404, "not_found")


def test_unpublished_audio_is_not_served(client, lesson_ai, content_dir):
    client.post("/api/admin/lessons/protein/draft", headers=ADMIN)
    (content_dir / "lessons" / "protein.en.mp3").write_bytes(b"x")
    assert_error(client.get("/api/content/lessons/protein/en.mp3"), 404, "not_found")


def test_today_rotates_older_lessons(client, lesson_ai, new_user, clock):
    publish_lesson(client, "protein")  # 28 Dec
    lesson_ai.chat_by_schema["Draft"] = {**DRAFT, "title": "Carbs and exercise"}
    publish_lesson(client, "carbs")  # the free day before
    headers, _ = new_user()

    def today():
        return client.get("/api/content/lessons/today", headers=headers).json()["slug"]

    assert today() == "protein"
    listed = [c["slug"] for c in client.get("/api/content/lessons", headers=headers).json()]
    assert listed == ["protein", "carbs"]  # nothing published stays hidden
    seen = set()
    for day in (29, 30):  # nothing dated these days: rotation
        clock.set_ist(2026, 12, day, 9, 0)
        seen.add(today())
    assert seen == {"protein", "carbs"}


# ---------- Exercise guides and startup ----------
def test_startup_creates_guide_drafts(client):
    guides = [i for i in admin_items(client)["items"] if i["kind"] == "exercises"]
    assert len(guides) == 10
    plank = next(g for g in guides if g["slug"] == "plank")
    assert plank["status"] == "draft"
    assert [s["heading"] for s in plank["english"]["sections"]] == ["How to do it", "Common mistakes", "Easier and harder", "Stay safe"]
    assert all(s["note"] == pipeline.GUIDE_NOTE for sec in plank["english"]["sections"] for s in sec["sentences"])
    assert any("trainer" in w for w in plank["warnings"])


def test_exercise_guide_publish_and_read(client, new_user, clock):
    assert client.post("/api/admin/content/exercises/plank/approve", headers=ADMIN).status_code == 202
    assert client.post("/api/admin/content/exercises/plank/publish", headers=ADMIN).status_code == 202
    headers, _ = new_user()
    c = client.get("/api/content/exercises/today", headers=headers).json()
    assert c["slug"] == "plank" and c["sources"] == [] and c["read"] is False
    assert client.get("/api/content/exercises/plank", headers=headers).json()["title"] == "Plank"


def test_startup_resets_busy_items(client, content_dir):
    path = content_dir / "lessons" / "protein.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    busy = pipeline.new_item("lessons", "protein", "Protein")
    busy["status"] = "recording"
    path.write_text(json.dumps(busy), encoding="utf-8")
    pipeline.startup()
    i = lessons.load("lessons", "protein")
    assert i["status"] == "translated" and "restart" in i["error"]


# ---------- Admin auth ----------
def test_admin_needs_the_token(client, monkeypatch):
    assert_error(client.get("/api/admin/content"), 401, "unauthorized")
    assert_error(client.get("/api/admin/content", headers={"X-Admin-Token": "wrong"}), 401, "unauthorized")
    from app.config import settings

    monkeypatch.setattr(settings, "admin_token", "")
    assert_error(client.get("/api/admin/content", headers={"X-Admin-Token": ""}), 401, "unauthorized")
    assert_error(client.get("/api/admin/content", headers=ADMIN), 401, "unauthorized")


def test_admin_list_has_topics(client):
    topics = admin_items(client)["topics"]
    slugs = [t["slug"] for t in topics]
    assert slugs[:7] == ["protein", "carbs", "fats", "fibre", "multivitamin", "sleep-recovery", "progressive-overload"]
    assert len(slugs) >= 14
    assert any(t["title"] == "Do you actually need a multivitamin?" for t in topics)


# ---------- Helpers ----------
def test_numbers_in_any_script():
    assert pipeline.numbers("१.६ g और ১০ মিনিট, 1,000 steps, 2.50 kg") == ["1.6", "10", "1000", "2.5"]


def test_pubmed_search_term_and_parsing(clock):
    term = pubmed.search_term("protein")
    assert "systematic review[pt]" in term and "meta-analysis[pt]" in term
    assert "english[la]" in term and "NOT retracted publication[pt]" in term
    assert '"2016/01/01"[dp]' in term

    xml = """<PubmedArticleSet>
      <PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
        <Journal><Title>J One</Title><JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal>
        <ArticleTitle>First</ArticleTitle>
        <Abstract><AbstractText Label="RESULTS">Up 10%.</AbstractText><AbstractText>More.</AbstractText></Abstract>
        <PublicationTypeList><PublicationType>Meta-Analysis</PublicationType></PublicationTypeList>
      </Article></MedlineCitation></PubmedArticle>
      <PubmedArticle><MedlineCitation><PMID>2</PMID><Article>
        <Journal><Title>J Two</Title><JournalIssue><PubDate><MedlineDate>2019 Jan-Feb</MedlineDate></PubDate></JournalIssue></Journal>
        <ArticleTitle>Retracted one</ArticleTitle><Abstract><AbstractText>x</AbstractText></Abstract>
        <PublicationTypeList><PublicationType>Retracted Publication</PublicationType></PublicationTypeList>
      </Article></MedlineCitation></PubmedArticle>
      <PubmedArticle><MedlineCitation><PMID>3</PMID><Article>
        <Journal><Title>J Three</Title><JournalIssue><PubDate><MedlineDate>2019 Jan-Feb</MedlineDate></PubDate></JournalIssue></Journal>
        <ArticleTitle>No abstract</ArticleTitle>
      </Article></MedlineCitation></PubmedArticle>
    </PubmedArticleSet>"""
    studies = pubmed.parse_articles(xml)
    assert [s.pmid for s in studies] == ["1"]
    assert studies[0].abstract == "RESULTS: Up 10%. More."
    assert studies[0].year == "2020" and studies[0].journal == "J One"
