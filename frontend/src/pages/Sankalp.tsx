// Sankalp: a promise to yourself, said out loud, with a plan for the day it gets hard.
// Bro brings it back in the Coach. Nothing is saved until the last step, and never after a safety reply.

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Phone, X } from "lucide-react";
import { useDeleteSankalp, useMakeSankalp, useSankalp, useTranscribe } from "../api/queries";
import type { Reason, SankalpResult } from "../api/types";
import { AudioPlayer } from "../components/AudioPlayer";
import { Bro, type BroState } from "../components/Bro";
import { MicButton, MicError, RecordingPanel } from "../components/MicButton";
import { ErrorState, OfflineBanner, PageLoading } from "../components/States";
import { player, usePlayer } from "../hooks/player";
import { useRecorder } from "../hooks/useRecorder";
import { useI18n } from "../i18n";

const REASONS: Reason[] = ["no_time", "low_energy", "low_motivation", "illness_injury", "other"];

export default function Sankalp() {
  const { t } = useI18n();
  const saved = useSankalp();
  const make = useMakeSankalp();
  const [step, setStep] = useState<"view" | "promise" | "obstacle">("view");
  const [promise, setPromise] = useState("");
  const [obstacle, setObstacle] = useState("");
  useEffect(() => () => player.stop(), []);

  const save = (way: { obstacle: string } | { reason: Reason }) =>
    make.mutate({ promise: promise.trim(), ...way }, { onSuccess: () => setStep("view") });
  const again = () => { player.stop(); make.reset(); setStep("promise"); };
  const answer = make.data;
  const s = saved.data;
  return (
    <main className="page page--full coach">
      <Link className="icon-btn coach-close" to="/" aria-label={t("common.close")}><X size={22} aria-hidden="true" /></Link>
      <OfflineBanner />
      {step === "view" && answer ? <Answer result={answer} onAgain={again} />
        : step === "view" && saved.isPending ? <PageLoading />
        : step === "view" && saved.isError ? <ErrorState error={saved.error} onRetry={() => void saved.refetch()} />
        : step === "view" && s ? (
          <>
            <Bro state="idle" size={200} />
            <h1 className="h2">{t("sankalp.yours")}</h1>
            <Promise promise={s.promise} plan={s.plan} />
            <Manage onAgain={again} />
          </>
        ) : step === "obstacle" ? (
          <Ask key="obstacle" question={t("sankalp.askObstacle")} hint={t("sankalp.obstacleHint")} n={2} value={obstacle} onChange={setObstacle}
               action={t("sankalp.save")} onNext={() => save({ obstacle: obstacle.trim() })} onBack={() => { make.reset(); setStep("promise"); }}
               busy={make.isPending} error={make.error}>
            <p className="soft small">{t("coach.pickReason")}</p>
            <div className="days" role="group" aria-label={t("coach.pickReason")}>
              {REASONS.map((r) => <button key={r} type="button" className="day" disabled={make.isPending} onClick={() => save({ reason: r })}>{t(`sankalp.${r}`)}</button>)}
            </div>
            <p className="soft small">{t("sankalp.privacy")}</p>
          </Ask>
        ) : (
          <Ask key="promise" question={t("sankalp.askPromise")} hint={t("sankalp.promiseHint")} n={1} value={promise} onChange={setPromise}
               action={t("common.next")} onNext={() => setStep("obstacle")} onBack={s ? () => setStep("view") : undefined} />
        )}
    </main>
  );
}

function Ask({ question, hint, n, value, onChange, action, onNext, onBack, busy = false, error, children }: {
  question: string; hint: string; n: number; value: string; onChange: (v: string) => void; action: string;
  onNext: () => void; onBack?: () => void; busy?: boolean; error?: unknown; children?: React.ReactNode;
}) {
  const { t } = useI18n();
  const rec = useRecorder();
  const transcribe = useTranscribe();
  const hear = (audio: Blob) => transcribe.mutate({ audio, context: "coach" }, { onSuccess: ({ text }) => onChange(text) });
  const hearRef = useRef(hear);
  hearRef.current = hear;
  useEffect(() => { if (rec.blob) hearRef.current(rec.blob); }, [rec.blob]);
  const recording = rec.state === "recording";
  const wait = busy || transcribe.isPending;
  const bro: BroState = recording ? "listening" : wait ? "thinking" : "idle";
  return (
    <>
      <Bro state={bro} size={200} />
      <p className="soft small">{t("sankalp.step", { n, total: 2 })}</p>
      <h1 className="bubble bubble-text">{question}</h1>
      {recording ? <RecordingPanel rec={rec} /> : wait ? (
        <p className="soft center" role="status">{t(busy ? "sankalp.saving" : "coach.hearing")}</p>
      ) : (
        <>
          <MicButton rec={{ ...rec, start: () => { transcribe.reset(); rec.start(); } }} />
          <MicError rec={rec} />
          {transcribe.isError && <ErrorState error={transcribe.error} onRetry={rec.blob ? () => hear(rec.blob!) : undefined} />}
          <form className="stack wide" onSubmit={(e) => { e.preventDefault(); if (value.trim()) onNext(); }}>
            <div className="field">
              <label htmlFor="sankalp">{t(transcribe.isSuccess ? "coach.check" : "sankalp.orType")}</label>
              <textarea id="sankalp" className="input" rows={3} maxLength={500} placeholder={hint} value={value} onChange={(e) => onChange(e.target.value)} />
            </div>
            {error ? <ErrorState error={error} /> : null}
            <button className="btn btn--primary btn--block" disabled={!value.trim() || rec.state !== "idle"}>{action}</button>
          </form>
          {children && <div className="stack wide center">{children}</div>}
          {onBack && <button type="button" className="btn btn--ghost" onClick={onBack}>{t("common.back")}</button>}
        </>
      )}
    </>
  );
}

export function Promise({ promise, plan }: { promise: string; plan?: string }) {
  const { t } = useI18n();
  return (
    <figure className="promise wide">
      <figcaption className="small">{t("sankalp.title")}</figcaption>
      <blockquote>{promise}</blockquote>
      {plan && <p>{plan}</p>}
    </figure>
  );
}

function Answer({ result: r, onAgain }: { result: SankalpResult; onAgain: () => void }) {
  const { t } = useI18n();
  const audio = usePlayer(r.bro.audio_url);
  useEffect(() => { player.play(r.bro.audio_url); }, [r.bro.audio_url]);
  const good = r.sankalp !== null;
  return (
    <>
      <Bro state={!good ? "concerned" : audio.status === "playing" ? "talking" : "celebrating"} size={200} />
      <div className="bubble" aria-live="polite"><p className="bubble-text">{r.bro.text}</p></div>
      <AudioPlayer url={r.bro.audio_url} label={t("coach.playBro")} />
      {r.sankalp && <Promise promise={r.sankalp.promise} plan={r.sankalp.plan} />}
      {r.help_line && (
        <a className="btn btn--primary btn--block btn--call" href={`tel:${r.help_line.phone}`}><Phone size={24} aria-hidden="true" />{r.help_line.label}</a>
      )}
      {r.safety === "unsafe" && <button type="button" className="btn btn--primary btn--block" onClick={onAgain}>{t("sankalp.change")}</button>}
      {good ? <Manage onAgain={onAgain} /> : <Link className="btn btn--block" to="/">{t("coach.goHome")}</Link>}
    </>
  );
}

function Manage({ onAgain }: { onAgain: () => void }) {
  const { t } = useI18n();
  const remove = useDeleteSankalp();
  return (
    <div className="stack wide">
      <Link className="btn btn--primary btn--block" to="/">{t("coach.goHome")}</Link>
      {remove.isError && <ErrorState error={remove.error} />}
      <div className="row row--center">
        <button type="button" className="btn btn--ghost" onClick={onAgain}>{t("sankalp.change")}</button>
        <button type="button" className="btn btn--ghost" disabled={remove.isPending} onClick={() => remove.mutate(undefined, { onSuccess: onAgain })}>{t("common.remove")}</button>
      </div>
    </div>
  );
}
