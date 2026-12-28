import { Check, Coffee, Minus, MoveRight, CircleDashed, X } from "lucide-react";
import { useReport } from "../api/queries";
import type { Report, WorkoutStatus } from "../api/types";
import { AudioPlayer } from "../components/AudioPlayer";
import { Bro } from "../components/Bro";
import { Macros } from "../components/MacroBar";
import { ErrorState, PageLoading } from "../components/States";
import { useI18n } from "../i18n";
import { usePlayer } from "../hooks/player";

const ICONS: Record<WorkoutStatus, typeof Check> = {
  completed: Check, missed: X, moved: MoveRight, rested: Coffee, planned: CircleDashed,
};

export default function Progress() {
  const { t } = useI18n();
  const q = useReport();
  return (
    <main className="page page--wide">
      <h1>{t("progress.title")}</h1>
      {q.isPending ? <PageLoading />
        : !q.data ? <ErrorState error={q.error} onRetry={() => void q.refetch()} />
        : <Week r={q.data} />}
    </main>
  );
}

function Week({ r }: { r: Report }) {
  const { t, date, num } = useI18n();
  const audio = usePlayer(r.audio_url);
  const top = r.reasons[0];
  return (
    <div className="columns">
      <div className="stack-lg">
        <section className="card">
          <div className="row">
            <Bro state={audio.status === "playing" ? "talking" : "idle"} size={96} />
            <p className="beside">{r.summary}</p>
          </div>
          <AudioPlayer url={r.audio_url} label={t("progress.hear")} seek />
        </section>
        <section className="card">
          <h2 className="h3">{t("progress.workouts")}</h2>
          <p className="num">{t("progress.workoutCount", { done: r.workouts.completed, planned: r.workouts.planned })}</p>
          <div className="bar bar--lime" aria-hidden="true">
            <span style={{ width: `${r.workouts.planned ? Math.min(100, (r.workouts.completed / r.workouts.planned) * 100) : 0}%` }} />
          </div>
        </section>
        <section className="card">
          <h2 className="h3">{t("progress.days")}</h2>
          <ul className="list">
            {r.days.map((d) => {
              const Icon = d.workout ? ICONS[d.workout] : Minus;
              return (
                <li key={d.date} className="day-row">
                  <span>{date(d.date, { weekday: "short", day: "numeric" })}</span>
                  <span className={`day-status ${d.workout === "completed" ? "on" : ""}`}>
                    <Icon size={18} aria-hidden="true" />{d.workout ? t(`status.${d.workout}`) : t("progress.noWorkout")}
                  </span>
                  <span className="small soft">
                    {d.kcal === null ? t("progress.notLogged") : `${num(d.kcal)} ${t("macros.unitKcal")}`}
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      </div>
      <div className="stack-lg">
        <section className="card">
          <div className="spread">
            <h2 className="h3">{t("progress.average")}</h2>
            <span className="tag">{t("app.estimate")}</span>
          </div>
          {r.food.average ? (
            <>
              <Macros values={r.food.average} targets={r.food.targets} />
              <p className="small soft">{t("progress.averageNote", { n: r.food.days_logged })}</p>
            </>
          ) : <p className="soft">{t("progress.noFood")}</p>}
        </section>
        <section className="card">
          <h2 className="h3">{t("progress.reason")}</h2>
          {top ? (
            <div>
              <p><strong>{t(`reasons.${top.reason}`)}</strong></p>
              <p className="small soft">{t("progress.reasonNote", { n: top.count })}</p>
            </div>
          ) : <p className="soft">{t("progress.noReasons")}</p>}
        </section>
        <section className="card">
          <h2 className="h3">{t("progress.suggestion")}</h2>
          <p>{r.suggestion}</p>
        </section>
      </div>
    </div>
  );
}
