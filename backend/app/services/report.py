"""The weekly report: code calculates every number; Sarvam 105B only puts them into words.

Text containing a number that isn't in the facts is rejected for a template. Reports are
cached by day, language and facts, so reopening costs nothing.
"""

import hashlib
import json
from collections import Counter
from datetime import timedelta

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config
from app.errors import ApiError
from app.models import Checkin, FoodEntry, Report, User, Workout
from app.schemas import ReasonCount, ReportDay, ReportFood, ReportOut
from app.services import audio, coach, home, pipeline, planner, sarvam
from app.services.targets import round_nutrition

REASON_DAYS = 28
DAY_PRIORITY = {"completed": 0, "planned": 1, "missed": 2, "rested": 3}
KEYS = ("kcal", "protein", "carbs", "fat", "fibre")


class ReportText(BaseModel):
    summary: str = Field(min_length=1, max_length=400)
    suggestion: str = Field(min_length=1, max_length=200)


PROMPT = """You are Bro, a warm, lightly funny fitness buddy. Write a short weekly report from FACTS.

Rules:
- Write in {language}, in a natural spoken style. Write common words such as "workout" and "protein" in {language} script.
- "summary": 2 or 3 short sentences. "suggestion": 1 short, practical sentence.
- Use only the facts given. Only use numbers that appear in FACTS.
- A day with no food logged means nothing was logged, not that they didn't eat.
- Never blame, shame, diagnose, comment on weight or body, or suggest skipping food. Never praise eating less.

Answer only with JSON: {{"summary": "...", "suggestion": "..."}}"""


def facts(db: Session, user: User) -> tuple[dict, list[ReportDay], ReportFood, list[ReasonCount]]:
    now = config.now_ist()
    today = now.date()
    start = today - timedelta(days=6)

    workouts = [w for w in db.scalars(select(Workout).where(
        Workout.user_id == user.id, Workout.date >= start, Workout.date <= today)) if w.status != "moved"]
    entries = list(db.scalars(select(FoodEntry).where(
        FoodEntry.user_id == user.id, FoodEntry.date >= start, FoodEntry.date <= today)))

    days, logged = [], []
    for offset in range(7):
        d = start + timedelta(days=offset)
        todays = sorted((w for w in workouts if w.date == d), key=lambda w: DAY_PRIORITY.get(w.status, 9))
        food_rows = [e for e in entries if e.date == d]
        totals = round_nutrition({k: sum(float(e.nutrition[k]) for e in food_rows) for k in KEYS}) if food_rows else None
        if totals:
            logged.append(totals)
        days.append(ReportDay(
            date=d, workout=todays[0].status if todays else None,
            kcal=totals["kcal"] if totals else None,  # not logged is null, never zero
            protein=totals["protein"] if totals else None,
        ))
    average = round_nutrition({k: sum(t[k] for t in logged) / len(logged) for k in KEYS}) if logged else None
    food = ReportFood(days_logged=len(logged), average=average, targets=user.targets)

    since = today - timedelta(days=REASON_DAYS - 1)
    rows = db.execute(
        select(Checkin.reason)
        .join(Workout, Workout.id == Checkin.workout_id)
        .where(Checkin.user_id == user.id, Checkin.reason.is_not(None), Workout.date >= since, Workout.date <= today)
    ).scalars()
    counts = Counter(rows)
    reasons = [ReasonCount(reason=r, count=n) for r, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]

    week = home.week(db, user, now)
    f = {
        "workouts_completed": week.completed,
        "workouts_due": week.planned,
        "days_in_week": 7,
        "days_food_logged": len(logged),
        "average_kcal": average["kcal"] if average else None,
        "average_protein_g": round(average["protein"]) if average else None,
        "target_kcal": user.targets["kcal"] if user.targets else None,
        "target_protein_g": round(user.targets["protein"]) if user.targets else None,
        "missed_reasons_last_28_days": {r.reason: r.count for r in reasons},
    }
    return f, days, food, reasons


def template(user: User, f: dict, reasons: list[ReasonCount]) -> tuple[str, str]:
    m = coach.msg(user.lang)["report"]
    parts = [m["workouts"].format(completed=f["workouts_completed"], planned=f["workouts_due"])
             if f["workouts_due"] else m["no_workouts"]]
    parts.append(m["food"].format(days_logged=f["days_food_logged"]) if f["days_food_logged"] else m["no_food"])
    if reasons:
        parts.append(m["reason"].format(reason=m["reasons"][reasons[0].reason]))
    if reasons:
        suggestion = m["suggestion"][reasons[0].reason]
    elif f["target_protein_g"] and f["average_protein_g"] is not None and f["average_protein_g"] < 0.8 * f["target_protein_g"]:
        suggestion = m["suggestion"]["protein"]
    else:
        suggestion = m["suggestion"]["default"]
    return " ".join(parts), suggestion


def write(user: User, f: dict, reasons: list[ReasonCount]) -> tuple[str, str]:
    fallback = template(user, f, reasons)
    try:
        sarvam.charge(user.id)
        text = sarvam.get_sarvam().chat_json(
            system=PROMPT.format(language=coach.PROMPT_LANGUAGES[user.lang]),
            user="FACTS:\n" + json.dumps(f, ensure_ascii=False),
            schema=ReportText,
            max_tokens=400,
        )
    except ApiError:  # AI unavailable or the daily limit: use the template
        return fallback
    allowed = set(pipeline.numbers(json.dumps(f)))
    if not all(n in allowed for n in pipeline.numbers(text.summary + " " + text.suggestion)):
        return fallback  # a number that isn't in the facts
    return text.summary.strip(), text.suggestion.strip()


def report(db: Session, user: User) -> ReportOut:
    planner.refresh_missed(db, user.id)
    today = config.today_ist()
    f, days, food, reasons = facts(db, user)
    key = hashlib.sha256(json.dumps(f, sort_keys=True).encode()).hexdigest()

    cached = db.get(Report, (user.id, today, user.lang, key))
    if cached is None:
        summary, suggestion = write(user, f, reasons)
        speech = audio.create_speech(db, user_id=user.id, lang=user.lang, text=f"{summary} {suggestion}")
        cached = Report(user_id=user.id, date=today, lang=user.lang, facts_hash=key,
                        summary=summary, suggestion=suggestion, speech_id=speech.id)
        db.add(cached)
        try:
            db.commit()
        except IntegrityError:  # the same report was saved by another request
            db.rollback()
            cached = db.get(Report, (user.id, today, user.lang, key))

    return ReportOut(
        from_=today - timedelta(days=6), to=today,
        workouts=home.week(db, user, config.now_ist()), days=days, food=food, reasons=reasons,
        summary=cached.summary, suggestion=cached.suggestion, audio_url=audio.speech_url(cached.speech_id),
    )
