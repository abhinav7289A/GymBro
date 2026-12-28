import { Link } from "react-router-dom";
import { ArrowRight, Settings } from "lucide-react";
import { useHome } from "../api/queries";
import type { Home as HomeData, Workout } from "../api/types";
import { addDays } from "../dates";
import { Bro } from "../components/Bro";
import { Macros } from "../components/MacroBar";
import { ErrorState, PageLoading } from "../components/States";
import { useI18n } from "../i18n";
import { setCount } from "../workoutProgress";

function Missed({ missed, today }: { missed: NonNullable<HomeData["missed"]>; today: string }) {
  const { t, date } = useI18n();
  const title = missed.date === today ? t("home.missedTitleToday")
    : missed.date === addDays(today, -1) ? t("home.missedTitle")
    : t("home.missedTitleOn", { date: date(missed.date) });
  return (
    <section className="card">
      <h2 className="h3">{title}</h2>
      <p className="soft">{missed.title}</p>
      <Link className="btn btn--primary" to={`/coach/${missed.workout_id}`}>{t("home.missedAction")}</Link>
    </section>
  );
}

function Today({ workout }: { workout: Workout | null }) {
  const { t, time } = useI18n();
  return (
    <section className="card">
      <div className="spread">
        <h2 className="h3">{t("home.todayWorkout")}</h2>
        {workout && <span className="tag">{t(`status.${workout.status}`)}</span>}
      </div>
      {!workout ? <p className="soft">{t("home.restDay")}</p> : (
        <>
          <div>
            <p><strong>{workout.title}</strong></p>
            <p className="soft">
              {time(workout.time)} · {t("coach.planLine", { min: workout.duration_min, place: t(`common.${workout.place}`) })}
            </p>
          </div>
          {workout.status === "completed" && <p>{t("home.completed")}</p>}
          {workout.status === "planned" && (
            <>
              <Link className="btn btn--primary" to={`/workout/${workout.id}`}>
                {setCount(workout) > 0 ? t("home.continue") : t("home.start")}
              </Link>
              {setCount(workout) === 0 && <Link className="btn" to={`/coach/${workout.id}`}>{t("home.cantMakeIt")}</Link>}
            </>
          )}
        </>
      )}
    </section>
  );
}

/** Asks for a promise first; once made, it stays in sight. */
function SankalpCard({ promise }: { promise: string | null }) {
  const { t } = useI18n();
  return (
    <section className="card promise">
      <h2 className="small">{t("sankalp.title")}</h2>
      {promise ? <><blockquote>{promise}</blockquote><Link to="/sankalp">{t("sankalp.open")}</Link></> : (
        <><p className="h3">{t("sankalp.invite")}</p><Link className="btn btn--primary" to="/sankalp">{t("sankalp.start")}</Link></>
      )}
    </section>
  );
}

export default function Home() {
  const { t } = useI18n();
  const home = useHome();
  if (home.isPending) return <main className="page"><PageLoading /></main>;
  if (!home.data) return <main className="page"><ErrorState error={home.error} onRetry={() => void home.refetch()} /></main>;
  const h = home.data;
  return (
    <main className="page page--wide">
      <header className="spread nowrap">
        <div className="row nowrap">
          <Bro state="idle" size={48} />
          <h1 className="h2">{h.greeting}</h1>
        </div>
        <Link className="icon-btn" to="/settings" aria-label={t("nav.settings")}><Settings size={22} aria-hidden="true" /></Link>
      </header>
      <div className="columns">
        <div className="stack-lg">
          {h.missed && <Missed missed={h.missed} today={h.date} />}
          {!h.sankalp && <SankalpCard promise={null} />}
          <Today workout={h.workout} />
          {h.sankalp && <SankalpCard promise={h.sankalp} />}
          <section className="card">
            <h2 className="h3">{t("home.week")}</h2>
            <p>{t("home.weekCount", { done: h.week.completed, planned: h.week.planned })}</p>
            <div className="week-dots" aria-hidden="true">
              {Array.from({ length: Math.max(h.week.planned, h.week.completed) }, (_, i) => (
                <span key={i} className={i < h.week.completed ? "on" : ""} />
              ))}
            </div>
            <Link to="/progress">{t("home.seeProgress")}</Link>
          </section>
        </div>
        <div className="stack-lg">
          <section className="card">
            <div className="spread">
              <h2 className="h3">{t("home.food")}</h2>
              <span className="tag">{t("app.estimate")}</span>
            </div>
            <Macros values={h.food.totals} targets={h.food.targets} />
            {!h.food.targets && <Link to="/settings">{t("home.addDetails")}</Link>}
            <Link className="btn" to="/food">{t("home.logFood")}</Link>
          </section>
          {h.nudge && (
            <section className="card">
              <h2 className="h3">{t("home.nudgeTitle")}</h2>
              <p>{h.nudge.text}</p>
              <div className="row">{h.nudge.foods.map((f) => <span key={f.id} className="tag">{f.name}</span>)}</div>
            </section>
          )}
          {h.lesson && (
            <Link className="card card--link" to={`/learn/lessons/${h.lesson.slug}`}>
              <div className="spread">
                <h2 className="h3">{t("home.lesson")}</h2>
                <span className="tag">{h.lesson.read ? t("learn.read") : t("home.readMin", { n: h.lesson.read_minutes })}</span>
              </div>
              <p><strong>{h.lesson.title}</strong></p>
              <p className="soft">{h.lesson.summary}</p>
              <ArrowRight size={20} aria-hidden="true" />
            </Link>
          )}
        </div>
      </div>
    </main>
  );
}
