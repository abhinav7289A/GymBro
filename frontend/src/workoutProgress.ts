import type { Workout, WorkoutExercise, WorkoutSet } from "./api/types";

/** The next set to log, or null when every target set is logged. */
export function nextSet(e: WorkoutExercise): number | null {
  for (let n = 1; n <= e.target_sets; n++) if (!e.sets.some((s) => s.set_number === n)) return n;
  return null;
}

/** The first unfinished exercise from `from` onwards, then from the start. Null when all are done. */
export function nextExercise(w: Workout, from = 0): number | null {
  const order = w.exercises.map((_, i) => (i + from) % w.exercises.length);
  return order.find((i) => nextSet(w.exercises[i]!) !== null) ?? null;
}

/** Where the plus and minus buttons start: this set, the set before it, last time, then the target. */
export function startValues(e: WorkoutExercise, setNumber: number): Omit<WorkoutSet, "set_number"> {
  const before = [...e.sets].filter((s) => s.set_number < setNumber).sort((a, b) => b.set_number - a.set_number)[0];
  const last = e.last_time.find((s) => s.set_number === setNumber) ?? e.last_time[e.last_time.length - 1];
  const known = e.sets.find((s) => s.set_number === setNumber) ?? before;
  return {
    reps: e.target_reps === null ? null : known?.reps ?? e.target_reps,
    seconds: e.target_seconds === null ? null : known?.seconds ?? e.target_seconds,
    weight_kg: known ? known.weight_kg : last?.weight_kg ?? null,
  };
}

export const setCount = (w: Workout) => w.exercises.reduce((n, e) => n + e.sets.length, 0);
