// One exercise at a time. Every set saves at once, so a refresh loses nothing.

import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useCompleteWorkout, useContentList, useLogSet, useWorkout } from "../api/queries";
import type { Workout as W, WorkoutExercise, WorkoutSet } from "../api/types";
import { Bro } from "../components/Bro";
import { ErrorState, OfflineBanner, PageLoading } from "../components/States";
import { Stepper } from "../components/Stepper";
import { todayIST } from "../dates";
import { useI18n } from "../i18n";
import { nextExercise, nextSet, setCount, startValues } from "../workoutProgress";

export default function Workout() {
  const { id = "" } = useParams();
  const { t, date } = useI18n();
  const q = useWorkout(id);
  const w = q.data;
  const message = !w ? null
    : w.status === "moved" ? t("workout.movedText")
    : w.status === "rested" ? t("workout.restedText")
    : w.status !== "completed" && w.date > todayIST() ? t("workout.futureText", { date: date(w.date) })
    : null;
  return (
    <main className="page page--full">
      <div className="spread nowrap">
        <h1 className="h3">{w?.title}</h1>
        <Link className="icon-btn" to="/" aria-label={t("common.close")}><X size={22} aria-hidden="true" /></Link>
      </div>
      <OfflineBanner />
      {q.isPending ? <PageLoading />
        : !w ? <ErrorState error={q.error} onRetry={() => void q.refetch()} />
        : message ? <div className="notice"><p>{message}</p></div>
        : w.status === "completed" ? <Done w={w} />
        : <Active w={w} />}
    </main>
  );
}

function Done({ w }: { w: W }) {
  const { t } = useI18n();
  return (
    <div className="stack-lg center" role="status">
      <Bro state="celebrating" size={200} />
      <h2>{t("workout.doneTitle")}</h2>
      <p className="soft">{t("workout.doneText", { n: setCount(w) })}</p>
      <Link className="btn btn--primary" to="/">{t("coach.goHome")}</Link>
    </div>
  );
}

function useSetText() {
  const { t, num } = useI18n();
  return (s: WorkoutSet) => [
    s.reps !== null && t("workout.repsShort", { n: s.reps }),
    s.seconds !== null && t("workout.secondsShort", { n: s.seconds }),
    s.weight_kg !== null && t("workout.kgShort", { n: num(s.weight_kg, 2) }),
  ].filter(Boolean).join(" · ");
}

function Active({ w }: { w: W }) {
  const { t } = useI18n();
  const setText = useSetText();
  const log = useLogSet(w.id);
  const complete = useCompleteWorkout(w.id);
  const guides = useContentList("exercises");
  const [index, setIndex] = useState(() => nextExercise(w) ?? 0);
  const [editing, setEditing] = useState<number | null>(null);
  const [restUntil, setRestUntil] = useState<number | null>(null);

  const e = w.exercises[index];
  if (!e) return null;
  const setNumber = editing ?? nextSet(e);
  const allDone = nextExercise(w) === null;
  const go = (i: number) => { setIndex(i); setEditing(null); log.reset(); };

  const save = (values: Omit<WorkoutSet, "set_number">) => {
    if (setNumber === null) return;
    const wasEdit = e.sets.some((s) => s.set_number === setNumber);
    log.mutate({ exerciseId: e.id, setNumber, ...values }, {
      onSuccess: (next) => {
        setEditing(null);
        if (wasEdit) return;
        const following = nextExercise(next, index);
        if (following === null) { setRestUntil(null); return; }
        setIndex(following);
        setRestUntil(e.rest_seconds > 0 ? Date.now() + e.rest_seconds * 1000 : null);
      },
    });
  };

  const finish = (
    <button type="button" className={`btn btn--block ${allDone ? "btn--primary" : ""}`}
            disabled={complete.isPending || setCount(w) === 0} onClick={() => complete.mutate(undefined)}>
      {t("workout.finish")}
    </button>
  );

  return (
    <>
      <div className="spread nowrap">
        <button type="button" className="icon-btn" aria-label={t("workout.previous")} disabled={index === 0} onClick={() => go(index - 1)}>
          <ChevronLeft size={22} aria-hidden="true" />
        </button>
        <span className="soft">{t("workout.exerciseOf", { n: index + 1, total: w.exercises.length })}</span>
        <button type="button" className="icon-btn" aria-label={t("common.next")} disabled={index === w.exercises.length - 1} onClick={() => go(index + 1)}>
          <ChevronRight size={22} aria-hidden="true" />
        </button>
      </div>

      {restUntil !== null && <RestTimer key={restUntil} until={restUntil} onClose={() => setRestUntil(null)} />}

      <section className="stack">
        <h2>{e.name}</h2>
        <p>{e.target_reps !== null
          ? t("workout.targetReps", { sets: e.target_sets, reps: e.target_reps })
          : t("workout.targetSeconds", { sets: e.target_sets, seconds: e.target_seconds ?? 0 })}</p>
        <p className="soft small">
          {e.last_time.length ? `${t("workout.lastTime")}: ${e.last_time.map(setText).join(", ")}` : t("workout.firstTime")}
        </p>
        {guides.data?.some((g) => g.slug === e.exercise_slug) && (
          <Link to={`/learn/exercises/${e.exercise_slug}`}>{t("workout.guide")}</Link>
        )}
      </section>

      {e.sets.length > 0 && (
        <div className="row">
          {[...e.sets].sort((a, b) => a.set_number - b.set_number).map((s) => (
            <button key={s.set_number} type="button" className="chip" aria-pressed={editing === s.set_number}
                    aria-label={`${t("workout.editSet", { n: s.set_number })}: ${setText(s)}`}
                    onClick={() => setEditing(editing === s.set_number ? null : s.set_number)}>
              <span className="small soft">{t("workout.set", { n: s.set_number })}</span>{setText(s)}
            </button>
          ))}
        </div>
      )}

      {setNumber !== null
        ? <SetLogger key={`${e.id}-${setNumber}`} exercise={e} setNumber={setNumber} busy={log.isPending} onSave={save} />
        : <p role="status">{t("workout.allDone")}</p>}
      {log.isError && <ErrorState error={log.error} />}
      {complete.isError && <ErrorState error={complete.error} />}
      {finish}
    </>
  );
}

function SetLogger({ exercise: e, setNumber, busy, onSave }: {
  exercise: WorkoutExercise; setNumber: number; busy: boolean; onSave: (v: Omit<WorkoutSet, "set_number">) => void;
}) {
  const { t } = useI18n();
  const [v, setV] = useState(() => startValues(e, setNumber));
  const logged = e.sets.some((s) => s.set_number === setNumber);
  return (
    <section className="card">
      {v.reps !== null && (
        <Stepper label={t("workout.reps")} value={v.reps} step={1} min={0} max={500} onChange={(reps) => setV({ ...v, reps })} />
      )}
      {v.seconds !== null && (
        <Stepper label={t("workout.seconds")} value={v.seconds} step={5} min={5} max={3600} onChange={(seconds) => setV({ ...v, seconds })} />
      )}
      {v.weight_kg !== null ? (
        <>
          <Stepper label={t("workout.weight")} value={v.weight_kg} step={2.5} min={0} max={500} onChange={(weight_kg) => setV({ ...v, weight_kg })} />
          <button type="button" className="btn btn--ghost" onClick={() => setV({ ...v, weight_kg: null })}>{t("workout.removeWeight")}</button>
        </>
      ) : (
        <button type="button" className="btn btn--ghost" onClick={() => setV({ ...v, weight_kg: 5 })}>{t("workout.addWeight")}</button>
      )}
      <button type="button" className="btn btn--primary btn--block btn--tall" disabled={busy} onClick={() => onSave(v)}>
        {logged ? t("workout.updateSet", { n: setNumber }) : t("workout.logSet", { n: setNumber })}
      </button>
    </section>
  );
}

/** Counts from the clock, so it's still right after the phone has been locked. */
function RestTimer({ until, onClose }: { until: number; onClose: () => void }) {
  const { t } = useI18n();
  const left = () => Math.max(0, Math.ceil((until - Date.now()) / 1000));
  const [seconds, setSeconds] = useState(left);
  useEffect(() => {
    const tick = () => setSeconds(Math.max(0, Math.ceil((until - Date.now()) / 1000)));
    const timer = window.setInterval(tick, 250);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [until]);
  return (
    <section className="card rest">
      {seconds > 0 ? (
        <>
          <span>{t("workout.rest")}</span>
          <span className="num rest-time" role="timer">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}</span>
          <button type="button" className="btn" onClick={onClose}>{t("common.skip")}</button>
        </>
      ) : <p role="status">{t("workout.restOver")}</p>}
    </section>
  );
}
