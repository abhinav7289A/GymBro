// The Comeback Coach. Bro asks what happened, listens, and changes the plan.
// Safety replies never show a plan, a workout button or a celebration.

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Keyboard, Phone, X } from "lucide-react";
import { keys, useCheckin, useChoose, useReply, useTranscribe } from "../api/queries";
import type { Checkin, Choice, Reason, Workout } from "../api/types";
import { AudioPlayer } from "../components/AudioPlayer";
import { Bro, type BroState } from "../components/Bro";
import { MicButton, MicError, RecordingPanel } from "../components/MicButton";
import { PlanChange } from "../components/PlanCard";
import { Promise } from "./Sankalp";
import { ErrorState, OfflineBanner, PageLoading } from "../components/States";
import { player, usePlayer } from "../hooks/player";
import { useRecorder } from "../hooks/useRecorder";
import { useI18n } from "../i18n";

const REASONS: Reason[] = ["no_time", "low_energy", "low_motivation", "illness_injury", "other"];

export default function Coach() {
  const { workoutId = "" } = useParams();
  const { t } = useI18n();
  const checkin = useCheckin(workoutId);
  useEffect(() => () => player.stop(), []);
  return (
    <main className="page page--full coach">
      <Link className="icon-btn coach-close" to="/" aria-label={t("common.close")}><X size={22} aria-hidden="true" /></Link>
      <OfflineBanner />
      {checkin.data ? <Talk checkin={checkin.data} /> : checkin.isError ? (
        <div className="stack">
          <ErrorState error={checkin.error} onRetry={() => void checkin.refetch()} />
          <Link className="btn" to="/">{t("coach.goHome")}</Link>
        </div>
      ) : <PageLoading />}
    </main>
  );
}

function Talk({ checkin }: { checkin: Checkin }) {
  const { t, date } = useI18n();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const rec = useRecorder();
  const transcribe = useTranscribe();
  const reply = useReply();
  const choose = useChoose();
  /** What the user said or is typing. Null means nothing yet. Never cleared by an error. */
  const [words, setWords] = useState<string | null>(null);
  const [result, setResult] = useState<Workout | null>(null);
  const audio = usePlayer(checkin.bro.audio_url);

  const safe = checkin.safety === "none";
  const done = result !== null && safe;
  const asking = checkin.state === "asked" || checkin.state === "clarifying";
  const recording = rec.state === "recording";
  const said = reply.variables?.said;

  // Bro speaks each new line. If the browser refuses, the play button stays on screen.
  useEffect(() => { player.play(checkin.bro.audio_url); }, [checkin.bro.audio_url]);

  const hear = (blob: Blob) =>
    transcribe.mutate({ audio: blob, context: "coach" }, { onSuccess: ({ text }) => setWords(text) });
  const hearRef = useRef(hear);
  hearRef.current = hear;
  useEffect(() => { if (rec.blob) hearRef.current(rec.blob); }, [rec.blob]);

  const target = result && checkin.state === "closed" && result.status === "planned" && startsNow(result, checkin)
    ? `/workout/${result.id}` : "/";

  // Move on once Bro has finished speaking.
  const speaking = audio.status === "playing" || audio.status === "loading";
  useEffect(() => {
    if (!done) return;
    const timer = window.setTimeout(() => navigate(target, { replace: true }), speaking ? 8000 : 2500);
    return () => window.clearTimeout(timer);
  }, [done, speaking, navigate, target]);

  const send = () => {
    const text = (words ?? "").trim();
    if (!text) return;
    answer({ text });
  };
  const answer = (said: { text: string } | { reason: Reason }) => {
    player.stop();
    reply.mutate({ id: checkin.id, said }, {
      onSuccess: (next) => {
        setWords(null);
        transcribe.reset();
        qc.setQueryData(keys.checkin(checkin.workout_id), next);
      },
    });
  };
  const pick = (choice: Choice) =>
    choose.mutate({ id: checkin.id, choice }, {
      onSuccess: ({ checkin: next, workout }) => {
        if (next.safety !== "none") {
          navigate("/", { replace: true }); // straight home, no celebration
          return;
        }
        setResult(workout);
        qc.setQueryData(keys.checkin(checkin.workout_id), next);
      },
    });
  const record = () => { transcribe.reset(); reply.reset(); setWords(null); rec.start(); };

  const bro: BroState =
    !safe ? "concerned"
    : done ? "celebrating"
    : recording ? "listening"
    : transcribe.isPending || reply.isPending ? "thinking"
    : audio.status === "playing" ? "talking"
    : "idle";

  return (
    <>
      <Bro state={bro} size={200} />
      <div className="bubble" aria-live="polite">
        <p className="bubble-text">{checkin.bro.text}</p>
      </div>
      {!recording && !done && <AudioPlayer url={checkin.bro.audio_url} label={t("coach.playBro")} />}

      {asking && recording && <RecordingPanel rec={rec} />}

      {asking && transcribe.isPending && <p className="soft center" role="status">{t("coach.hearing")}</p>}

      {asking && !recording && !transcribe.isPending && reply.isPending && (
        <div className="stack wide" role="status">
          <div className="said"><span className="small soft">{t("coach.you")}</span><p>{said && ("reason" in said ? t(`reasons.${said.reason}`) : said.text)}</p></div>
          <p className="soft center">{t("coach.thinking")}</p>
        </div>
      )}

      {asking && !recording && !transcribe.isPending && !reply.isPending && (words === null ? (
        <div className="stack wide center">
          <MicButton rec={{ ...rec, start: record }} />
          <button type="button" className="btn btn--ghost" onClick={() => { rec.cancel(); transcribe.reset(); setWords(""); }}>
            <Keyboard size={20} aria-hidden="true" />{t("coach.typeInstead")}
          </button>
          <MicError rec={rec} />
          {reply.isError && <ErrorState error={reply.error} />}
          {transcribe.isError && (
            <ErrorState error={transcribe.error} onRetry={rec.blob ? () => hear(rec.blob!) : undefined} />
          )}
        </div>
      ) : (
        <form className="stack wide" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <div className="field">
            <label htmlFor="words">{transcribe.isSuccess ? t("coach.check") : t("coach.yourWords")}</label>
            <textarea id="words" className="input" maxLength={500} autoFocus value={words} placeholder={t("coach.placeholder")}
                      onChange={(e) => setWords(e.target.value)} />
          </div>
          {reply.isError && <ErrorState error={reply.error} />}
          <MicError rec={rec} />
          <button className="btn btn--primary btn--block" disabled={!words.trim()}>{t("common.send")}</button>
          <button type="button" className="btn btn--block" disabled={rec.state !== "idle"} onClick={record}>
            {transcribe.isSuccess ? t("coach.sayAgain") : t("mic.speak")}
          </button>
        </form>
      ))}

      {/* Tapping a reason needs no AI, so it also works when Sarvam doesn't. */}
      {asking && !recording && !transcribe.isPending && !reply.isPending && (
        <div className="stack wide center">
          <p className="soft small">{t("coach.pickReason")}</p>
          <div className="days" role="group" aria-label={t("coach.pickReason")}>
            {REASONS.map((r) => (
              <button key={r} type="button" className="day" disabled={rec.state !== "idle"} onClick={() => answer({ reason: r })}>{t(`reasons.${r}`)}</button>
            ))}
          </div>
          <p className="soft small">{t("coach.pickSafety")}</p>
        </div>
      )}

      {checkin.state === "proposed" && (
        <div className="stack wide">
          {safe && checkin.sankalp && <Promise promise={checkin.sankalp} />}
          {safe && checkin.after && <PlanChange before={checkin.before} after={checkin.after} />}
          {checkin.help_line && (
            <a className="btn btn--primary btn--block btn--call" href={`tel:${checkin.help_line.phone}`}>
              <Phone size={24} aria-hidden="true" />{checkin.help_line.label}
            </a>
          )}
          {choose.isError && <ErrorState error={choose.error} />}
          {checkin.choices.map((c, i) => (
            <button key={c.id} type="button" disabled={choose.isPending} onClick={() => pick(c.id)}
                    className={`btn btn--block ${i === 0 && !checkin.help_line ? "btn--primary" : ""}`}>
              {c.label}{c.id === "move" && c.date && ` · ${date(c.date)}`}
            </button>
          ))}
        </div>
      )}

      {done && (
        <Link className="btn btn--primary" replace to={target}>
          {target === "/" ? t("coach.goHome") : t("coach.openWorkout")}
        </Link>
      )}
    </>
  );
}

/** "Start now" gives the short plan for today; "move" keeps the old plan on a later day. */
function startsNow(result: Workout, checkin: Checkin): boolean {
  return checkin.after !== null && result.date === checkin.after.date;
}
