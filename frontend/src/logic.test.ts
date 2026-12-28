import { describe, expect, it } from "vitest";
import type { Food, Workout, WorkoutExercise } from "./api/types";
import { addDays, mealNow, todayIST } from "./dates";
import { fromFood, parseQuantity, preview, swap } from "./foodDraft";
import { errorFor } from "./hooks/useRecorder";
import { nextExercise, nextSet, startValues } from "./workoutProgress";

const food = (id: string, units: Food["units"]): Food =>
  ({ id, name: id, default_unit: units[0]!.unit, units, per_100g: { kcal: 200, protein: 10, carbs: 20, fat: 5, fibre: 1 } });
const exercise = (logged: number[], over: Partial<WorkoutExercise> = {}): WorkoutExercise => ({
  id: "e", exercise_slug: "x", name: "X", target_sets: 3, target_reps: 10, target_seconds: null, rest_seconds: 60,
  sets: logged.map((n) => ({ set_number: n, reps: 8, seconds: null, weight_kg: 20 })), last_time: [], ...over,
});

describe("dates", () => {
  it("uses the Indian calendar day on both sides of midnight", () => {
    expect(todayIST(new Date("2026-12-28T18:29:00Z"))).toBe("2026-12-28");
    expect(todayIST(new Date("2026-12-28T18:31:00Z"))).toBe("2026-12-29");
  });
  it("moves across months and years", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
  });
  it("suggests a meal by time of day in India", () => {
    expect(mealNow(new Date("2026-12-28T03:00:00Z"))).toBe("breakfast"); // 08:30
    expect(mealNow(new Date("2026-12-28T08:00:00Z"))).toBe("lunch"); // 13:30
    expect(mealNow(new Date("2026-12-28T12:00:00Z"))).toBe("snack"); // 17:30
    expect(mealNow(new Date("2026-12-28T18:45:00Z"))).toBe("dinner"); // 00:15
  });
});

describe("food review", () => {
  const roti = food("roti", [{ unit: "piece", grams: 50 }, { unit: "gram", grams: 1 }]);
  const dal = food("dal", [{ unit: "katori", grams: 150 }, { unit: "gram", grams: 1 }]);
  it("scales the preview by weight", () => {
    const p = preview(roti, 3, "piece");
    expect(p.grams).toBe(150);
    expect(p.nutrition.kcal).toBe(300);
  });
  it("accepts only amounts the backend accepts", () => {
    expect(parseQuantity("1,5", "piece")).toBe(1.5);
    expect(parseQuantity("200", "gram")).toBe(200);
    for (const bad of ["", "0", "-1", "abc", "51"]) expect(parseQuantity(bad, "piece")).toBeNull();
  });
  it("swaps to an alternative and back", () => {
    const item = { ...fromFood(roti, 1), quantity: "3", alternatives: [dal] };
    const swapped = swap(item, "dal");
    expect([swapped.food.id, swapped.unit, swapped.quantity]).toEqual(["dal", "katori", "1"]);
    expect(swap(swapped, "roti").food.id).toBe("roti");
  });
});

describe("workout progress", () => {
  it("finds the next set, filling gaps", () => {
    expect(nextSet(exercise([1, 3]))).toBe(2);
    expect(nextSet(exercise([1, 2, 3]))).toBeNull();
  });
  it("finds the next unfinished exercise, wrapping round", () => {
    const w = { exercises: [exercise([]), exercise([1, 2, 3])] } as unknown as Workout;
    expect(nextExercise(w, 1)).toBe(0);
    expect(nextExercise({ ...w, exercises: [exercise([1, 2, 3])] })).toBeNull();
  });
  it("starts from the set before, then last time's weight", () => {
    expect(startValues(exercise([1]), 2)).toEqual({ reps: 8, seconds: null, weight_kg: 20 });
    const e = exercise([], { last_time: [{ set_number: 1, reps: 12, seconds: null, weight_kg: 30 }] });
    expect(startValues(e, 1)).toEqual({ reps: 10, seconds: null, weight_kg: 30 });
  });
});

describe("recorder errors", () => {
  it("tells blocked, missing and broken microphones apart", () => {
    const named = (name: string) => Object.assign(new Error(), { name });
    expect(errorFor(named("NotAllowedError"))).toBe("denied");
    expect(errorFor(named("NotFoundError"))).toBe("noMic");
    expect(errorFor(named("NotReadableError"))).toBe("failed");
  });
});
