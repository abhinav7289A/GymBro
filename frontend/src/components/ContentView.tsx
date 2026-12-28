// One lesson or exercise guide. A lesson counts as read at 80% scrolled or listened.

import { useEffect, useRef } from "react";
import { useMarkRead } from "../api/queries";
import type { Content, Video } from "../api/types";
import { player, usePlayer } from "../hooks/player";
import { useI18n } from "../i18n";
import { AudioPlayer } from "./AudioPlayer";

const READ_AT = 0.8;
const SHORT_READ_MS = 5000;

export function ContentView({ content: c, level = 1 }: { content: Content; level?: 1 | 2 }) {
  const { t } = useI18n();
  const article = useRef<HTMLElement>(null);
  const sent = useRef(false);
  const { mutate } = useMarkRead();
  const audio = usePlayer(c.audio_url);
  const heard = audio.duration > 0 && audio.time / audio.duration >= READ_AT;
  const open = c.kind === "lessons" && !c.read;

  useEffect(() => () => player.stop(), [c.audio_url]);

  useEffect(() => {
    if (!open) return;
    const mark = () => {
      if (sent.current) return;
      sent.current = true;
      mutate(c.slug, { onError: () => { sent.current = false; } });
    };
    if (heard) { mark(); return; }
    const check = () => {
      const box = article.current?.getBoundingClientRect();
      if (box && box.height > 0 && (window.innerHeight - box.top) / box.height >= READ_AT) mark();
    };
    window.addEventListener("scroll", check, { passive: true });
    const timer = window.setTimeout(check, SHORT_READ_MS); // short enough to fit without scrolling
    return () => {
      window.removeEventListener("scroll", check);
      window.clearTimeout(timer);
    };
  }, [open, heard, c.slug, mutate]);

  const Title = level === 1 ? "h1" : "h2";
  const Heading = level === 1 ? "h2" : "h3";
  return (
    <article className="stack-lg" ref={article} lang={c.lang}>
      <div className="stack">
        <Title>{c.title}</Title>
        <div className="row">
          <span className="tag">{t("home.readMin", { n: c.read_minutes })}</span>
          {c.read && <span className="tag">{t("learn.read")}</span>}
        </div>
        <p className="soft">{c.summary}</p>
        <AudioPlayer url={c.audio_url} seek />
      </div>
      {c.video && <YouTube video={c.video} />}
      {c.sections.map((s, i) => (
        <section key={i} className="stack">
          <Heading className="h3">{s.heading}</Heading>
          <p className="prose">{s.text}</p>
        </section>
      ))}
      {c.sources.length > 0 && (
        <section className="stack">
          <Heading className="h3">{t("learn.sources")}</Heading>
          <ul className="sources">
            {c.sources.map((s) => (
              <li key={s.pmid} lang="en">
                <a href={s.url} target="_blank" rel="noreferrer">{s.title}</a>
                <span className="small soft"> {s.journal}, {s.year}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="notice small">{t("learn.disclaimer")}</p>
    </article>
  );
}

/** Plays inside the app. The no-cookie player only sets cookies once the video is played. */
function YouTube({ video }: { video: Video }) {
  const { t } = useI18n();
  const id = encodeURIComponent(video.id);
  return (
    <section className="stack" aria-label={t("learn.video")}>
      <iframe className="video" src={`https://www.youtube-nocookie.com/embed/${id}`} title={video.title || t("learn.video")} loading="lazy"
              referrerPolicy="strict-origin-when-cross-origin" allow="encrypted-media; picture-in-picture; fullscreen" allowFullScreen />
      <p className="small soft">
        {[video.title, video.channel].filter(Boolean).join(" · ")}{" "}
        <a href={`https://www.youtube.com/watch?v=${id}`} target="_blank" rel="noreferrer">{t("learn.openVideo")}</a>
      </p>
    </section>
  );
}
