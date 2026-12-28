// Foods waiting on the review list. The preview is only a preview: saved values come from the backend.

import type { Food, Nutrition, ParsedFood, Unit } from "./api/types";

export interface DraftItem { key: number; food: Food; quantity: string; unit: Unit; alternatives: Food[] }

export const maxQuantity = (unit: Unit) => (unit === "gram" ? 2000 : 50);

/** The typed amount as a number, or null if it can't be saved. */
export function parseQuantity(text: string, unit: Unit): number | null {
  const n = Number(text.trim().replace(",", "."));
  return text.trim() !== "" && Number.isFinite(n) && n > 0 && n <= maxQuantity(unit) ? n : null;
}

export function preview(food: Food, quantity: number, unit: Unit): { grams: number; nutrition: Nutrition } {
  const grams = quantity * (food.units.find((u) => u.unit === unit)?.grams ?? 0);
  const p = food.per_100g;
  const scale = (n: number) => (n * grams) / 100;
  return {
    grams,
    nutrition: { kcal: scale(p.kcal), protein: scale(p.protein), carbs: scale(p.carbs), fat: scale(p.fat), fibre: scale(p.fibre) },
  };
}

export const fromParsed = (p: ParsedFood, key: number): DraftItem =>
  ({ key, food: p.food, quantity: String(p.quantity), unit: p.unit, alternatives: p.alternatives });

export const fromFood = (food: Food, key: number): DraftItem =>
  ({ key, food, quantity: food.default_unit === "gram" ? "100" : "1", unit: food.default_unit, alternatives: [] });

/** Swap to an alternative. The old food stays available, so a swap can be undone. */
export function swap(item: DraftItem, foodId: string): DraftItem {
  const food = item.alternatives.find((f) => f.id === foodId);
  if (!food) return item;
  const unit = food.units.some((u) => u.unit === item.unit) ? item.unit : food.default_unit;
  return {
    ...item, food, unit,
    quantity: unit === item.unit ? item.quantity : unit === "gram" ? "100" : "1",
    alternatives: [item.food, ...item.alternatives.filter((f) => f.id !== foodId)],
  };
}
