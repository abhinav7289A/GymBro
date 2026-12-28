// The microphone: the button, the panel shown while recording, and what to do when it fails.

import { Mic, Square } from "lucide-react";
import { COUNTDOWN_FROM, MAX_SECONDS, type Recorder } from "../hooks/useRecorder";
import { useI18n } from "../i18n";

export function MicButton({ rec, disabled }: { rec: Recorder; disabled?: boolean }) {
  const { t } = useI18n();
  return (
    <button type="button" className="mic" onClick={rec.start} disabled={disabled || rec.state !== "idle"}>
      <span className="mic-circle"><Mic size={32} aria-hidden="true" /></span>
      <span>{rec.state === "starting" ? t("mic.starting") : t("mic.speak")}</span>
    </button>
  );
}

const BARS = [0.5, 0.8, 1, 0.8, 0.5];

export function RecordingPanel({ rec }: { rec: Recorder }) {
  const { t } = useI18n();
  const left = Math.max(0, Math.ceil(MAX_SECONDS - rec.seconds));
  const s = Math.floor(rec.seconds);
  return (
    <div className="recording">
      <p role="status">{t("mic.listening")}</p>
      <div className="level" aria-hidden="true">
        {BARS.map((b, i) => <span key={i} style={{ transform: `scaleY(${0.12 + 0.88 * rec.level * b})` }} />)}
      </div>
      <p className="num" role="timer">
        {rec.seconds >= COUNTDOWN_FROM ? t("mic.secondsLeft", { n: left }) : `0:${String(s).padStart(2, "0")}`}
      </p>
      <div className="row row--center">
        <button type="button" className="btn" onClick={rec.cancel}>{t("common.cancel")}</button>
        <button type="button" className="btn btn--lime" onClick={rec.stop}>
          <Square size={18} fill="currentColor" aria-hidden="true" />{t("mic.stop")}
        </button>
      </div>
    </div>
  );
}

export function MicError({ rec }: { rec: Recorder }) {
  const { t } = useI18n();
  if (!rec.error) return null;
  return <div className="notice notice--error" role="alert"><p>{t(`mic.${rec.error}`)}</p></div>;
}
