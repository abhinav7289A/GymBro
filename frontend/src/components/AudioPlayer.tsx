// Play, pause and seek for one sound. Hidden if the sound can't be played; the text is always on screen.

import { LoaderCircle, Pause, Play } from "lucide-react";
import { player, usePlayer } from "../hooks/player";
import { useI18n } from "../i18n";

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export function AudioPlayer({ url, label, seek = false }: { url: string; label?: string; seek?: boolean }) {
  const { t } = useI18n();
  const { status, time, duration } = usePlayer(url);
  if (status === "error") return null;
  const active = status === "playing" || status === "loading";
  return (
    <div className="player">
      <button type="button" className="btn" onClick={() => (active ? player.pause() : player.play(url))}>
        {status === "loading" ? <LoaderCircle size={20} className="spin" aria-hidden="true" />
          : active ? <Pause size={20} aria-hidden="true" /> : <Play size={20} aria-hidden="true" />}
        {active ? t("audio.pause") : label ?? t("audio.listen")}
      </button>
      {seek && duration > 0 && (
        <>
          <input type="range" min={0} max={Math.floor(duration)} value={Math.floor(time)} aria-label={t("audio.listen")}
                 aria-valuetext={`${clock(time)} / ${clock(duration)}`} onChange={(e) => player.seek(Number(e.target.value))} />
          <span className="num small soft">{clock(time)} / {clock(duration)}</span>
        </>
      )}
    </div>
  );
}
