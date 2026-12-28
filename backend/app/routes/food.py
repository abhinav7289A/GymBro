"""Food: parse, search, days and entries. All values are estimates from the food table."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.auth import DB, CurrentUser
from app.errors import not_found
from app.models import FoodEntry
from app.schemas import EntriesIn, EntryPatch, FoodDayOut, FoodOut, ParseIn, ParseOut
from app.services import food as food_service

router = APIRouter(prefix="/api/food", tags=["food"])


@router.post("/parse", response_model=ParseOut)
def parse_food(payload: ParseIn, user: CurrentUser) -> ParseOut:
    """Saves nothing."""
    items, missing = food_service.parse(user, payload.text.strip())
    return ParseOut(items=items, not_found=missing)


@router.get("/search", response_model=list[FoodOut])
def search_food(user: CurrentUser, q: Annotated[str, Query(min_length=1, max_length=100)]) -> list[FoodOut]:
    return [food_service.food_out(f, user.lang) for f in food_service.search(q)]


@router.get("/days/{day}", response_model=FoodDayOut)
def get_day(day: date, user: CurrentUser, db: DB) -> FoodDayOut:
    return food_service.day(db, user, day)


@router.post("/entries", status_code=201, response_model=FoodDayOut)
def add_entries(payload: EntriesIn, user: CurrentUser, db: DB) -> FoodDayOut:
    food_service.check_date(payload.date)
    food_service.add_entries(db, user, payload.date, payload.meal, payload.items)
    return food_service.day(db, user, payload.date)


def load_entry(db: DB, user_id: str, entry_id: str) -> FoodEntry:
    entry = db.scalar(select(FoodEntry).where(FoodEntry.id == entry_id, FoodEntry.user_id == user_id))
    if entry is None:
        raise not_found("Food entry not found")
    return entry


@router.patch("/entries/{entry_id}", response_model=FoodDayOut)
def update_entry(entry_id: str, payload: EntryPatch, user: CurrentUser, db: DB) -> FoodDayOut:
    entry = load_entry(db, user.id, entry_id)
    _, grams, nutrition = food_service.entry_values(entry.food_id, payload.quantity, payload.unit)
    entry.quantity = payload.quantity
    entry.unit = payload.unit
    entry.grams = grams
    entry.nutrition = nutrition
    db.commit()
    return food_service.day(db, user, entry.date)


@router.delete("/entries/{entry_id}", response_model=FoodDayOut)
def delete_entry(entry_id: str, user: CurrentUser, db: DB) -> FoodDayOut:
    entry = load_entry(db, user.id, entry_id)
    d = entry.date
    db.delete(entry)
    db.commit()
    return food_service.day(db, user, d)
