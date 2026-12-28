// Content review, for the team only. English on purpose (frontend.md, "Admin"), so its text lives here
// and not in the language files. The token stays in memory and is gone after a refresh.

import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import { Photos } from "../components/Photos";
import type { AdminEnglish, AdminItem, ContentStatus, Flagged, LocalText } from "../api/types";
import { AudioPlayer } from "../components/AudioPlayer";

const BUSY: ContentStatus[] = ["drafting", "translating", "recording"];
const ORDER: ContentStatus[] = ["drafting", "draft", "translating", "translated", "recording", "published"];
const LANGUAGES = { hi: "Hindi", bn: "Bengali" } as const;

function problem(e: unknown): string {
  const code = e instanceof ApiError ? e.code : "unknown";
  return ({
    unauthorized: "Wrong admin token.",
    wrong_state: "That isn't possible in the item's current state. The list has been refreshed.",
    invalid_request: "That was rejected. Check for empty or very long fields, or a link that isn't a YouTube video.",
    network: "No connection. Your edits are still here.",
    daily_limit: "Today's AI limit is reached.",
  } as Record<string, string>)[code] ?? `Failed (${code}).`;
}

const Problem = ({ error }: { error: unknown }) =>
  error ? <p className="notice notice--error" role="alert">{problem(error)}</p> : null;

export default function Admin() {
  const [token, setToken] = useState("");
  const [typed, setTyped] = useState("");
  const [attempt, setAttempt] = useState(0); // each try is a new query; the token itself stays out of the key
  const list = useQuery({
    queryKey: ["admin", attempt],
    queryFn: () => api.admin.list(token),
    enabled: token !== "",
    retry: false,
    gcTime: 0,
    refetchInterval: (q) => (q.state.data?.items.some((i) => BUSY.includes(i.status)) ? 3000 : false),
  });
  const [open, setOpen] = useState<string[]>([]); // kept here, so an item stays open when it moves to another group
  const refused = list.error instanceof ApiError && list.error.code === "unauthorized";

  if (!token || (refused && !list.data)) {
    return (
      <main className="page" lang="en">
        <h1>Content review</h1>
        <form className="stack" onSubmit={(e: FormEvent) => {
          e.preventDefault();
          setToken(typed.trim());
          setAttempt(attempt + 1);
        }}>
          <div className="field">
            <label htmlFor="token">Admin token</label>
            <input id="token" type="password" className="input" autoComplete="off" value={typed} onChange={(e) => setTyped(e.target.value)} />
          </div>
          {refused && <Problem error={list.error} />}
          <button className="btn btn--primary" disabled={!typed.trim() || list.isFetching}>Open</button>
        </form>
      </main>
    );
  }
  const items = list.data?.items ?? [];
  const started = new Set(items.filter((i) => i.kind === "lessons").map((i) => i.slug));
  return (
    <main className="page page--wide" lang="en">
      <h1>Content review</h1>
      <Problem error={list.error} />
      <Agent token={token} />
      <Reports token={token} />
      {list.data && <Topics token={token} topics={list.data.topics.filter((t) => !started.has(t.slug))} />}
      {ORDER.map((status) => {
        const group = items.filter((i) => i.status === status);
        return group.length === 0 ? null : (
          <section key={status} className="stack">
            <h2 className="h3">{status} ({group.length})</h2>
            {group.map((i) => {
              const id = `${i.kind}/${i.slug}`;
              return (
                <Item key={id} item={i} token={token} open={open.includes(id)}
                      onToggle={() => setOpen((old) => (old.includes(id) ? old.filter((x) => x !== id) : [...old, id]))} />
              );
            })}
          </section>
        );
      })}
    </main>
  );
}

function useAction<V>(fn: (v: V) => Promise<unknown>, after?: () => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: after,
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["admin"] });
      void qc.invalidateQueries({ queryKey: ["content"] });
    },
  });
}

function Agent({ token }: { token: string }) {
  const qc = useQueryClient();
  const status = useQuery({
    queryKey: ["admin", "agent"], queryFn: () => api.admin.agent(token), retry: false, gcTime: 0,
    refetchInterval: (q) => (q.state.data?.running ? 3000 : false),
  });
  const run = useAction(() => api.admin.runAgent(token));
  const a = status.data;
  const running = a?.running ?? false;
  useEffect(() => { if (!running) void qc.invalidateQueries({ queryKey: ["admin"], predicate: (q) => q.queryKey[1] !== "agent" }); }, [running, qc]);
  return (
    <section className="card">
      <h2 className="h3">Daily agent</h2>
      {a && (
        <>
          <p className="soft">
            {a.scheduled ? "Runs by itself every day after 2 am." : "The daily schedule is off (DAILY_AGENT)."}{" "}
            {!a.youtube && "Videos aren't searched until YOUTUBE_API_KEY is set, but you can paste links."}
          </p>
          <div role="status">
            {a.running ? <p>Working. This takes a few minutes.</p> : a.date && (
              <><p>Last run: {a.date}{a.ok ? "" : ", with problems"}</p><ul>{a.log.map((l, i) => <li key={i} className="small">{l}</li>)}</ul></>
            )}
          </div>
        </>
      )}
      <Problem error={run.error ?? status.error} />
      <button type="button" className="btn btn--primary" disabled={!a || a.running || run.isPending} onClick={() => run.mutate(undefined)}>Run now</button>
    </section>
  );
}

function Reports({ token }: { token: string }) {
  const list = useQuery({ queryKey: ["admin", "reports"], queryFn: () => api.admin.reports(token), retry: false, gcTime: 0 });
  const act = useAction((v: { kind: Flagged["kind"]; id: string; action: "keep" | "remove" }) => api.admin.moderate(token, v.kind, v.id, v.action));
  if (!list.data?.length) return <Problem error={list.error} />;
  return (
    <section className="card">
      <h2 className="h3">Reported by the community ({list.data.length})</h2>
      <Problem error={act.error} />
      {list.data.map((r) => (
        <div key={r.id} className="stack edit">
          <p className="small soft">{r.kind} by @{r.author}, {r.reports} report(s){r.hidden && ", hidden"}</p>
          <p className="prose">{r.text}</p>
          <Photos photos={r.photos} alt={`Photo by @${r.author}`} admin={token} />
          <div className="row">
            <button type="button" className="btn" disabled={act.isPending} onClick={() => act.mutate({ ...r, action: "keep" })}>Keep</button>
            <button type="button" className="btn btn--danger" disabled={act.isPending} onClick={() => act.mutate({ ...r, action: "remove" })}>Remove</button>
          </div>
        </div>
      ))}
    </section>
  );
}

function VideoEditor({ item, token }: { item: AdminItem; token: string }) {
  const [url, setUrl] = useState("");
  const save = useAction((link: string | null) => api.admin.video(token, item.kind, item.slug, link));
  const id = `${item.kind}-${item.slug}-video`;
  return (
    <div className="stack edit">
      {item.video && (
        <p className="small">
          Video: <a href={`https://www.youtube.com/watch?v=${item.video.id}`} target="_blank" rel="noreferrer">{item.video.title || item.video.id}</a> {item.video.channel}
        </p>
      )}
      <div className="field">
        <label htmlFor={id}>{item.video ? "Replace the YouTube link" : "YouTube link"}</label>
        <input id={id} className="input" type="url" value={url} onChange={(e) => setUrl(e.target.value)} />
      </div>
      <Problem error={save.error} />
      <div className="row">
        <button type="button" className="btn" disabled={!url.trim() || save.isPending} onClick={() => save.mutate(url.trim())}>Save video</button>
        {item.video && <button type="button" className="btn btn--ghost" disabled={save.isPending} onClick={() => save.mutate(null)}>Remove video</button>}
      </div>
    </div>
  );
}

function Topics({ token, topics }: { token: string; topics: { slug: string; title: string }[] }) {
  const [slug, setSlug] = useState("");
  const draft = useAction((s: string) => api.admin.draft(token, s), () => setSlug(""));
  if (topics.length === 0) return null;
  return (
    <section className="card">
      <h2 className="h3">Draft a new lesson</h2>
      <div className="field">
        <label htmlFor="topic">Topic</label>
        <select id="topic" className="input" value={slug} onChange={(e) => setSlug(e.target.value)}>
          <option value="">Choose a topic</option>
          {topics.map((t) => <option key={t.slug} value={t.slug}>{t.title}</option>)}
        </select>
      </div>
      <Problem error={draft.error} />
      <button type="button" className="btn btn--primary" disabled={!slug || draft.isPending} onClick={() => draft.mutate(slug)}>Draft</button>
    </section>
  );
}

function Item({ item, token, open, onToggle }: { item: AdminItem; token: string; open: boolean; onToggle: () => void }) {
  return (
    <div className="card">
      <button type="button" className="list-btn" aria-expanded={open} onClick={onToggle}>
        <span><strong>{item.english.title || item.slug}</strong><br /><span className="small soft">{item.kind} / {item.slug}</span></span>
        <span className="tag">{item.publish_date ?? item.status}</span>
      </button>
      {item.error && <p className="notice notice--error" role="alert">Last step failed: {item.error}</p>}
      {item.warnings.length > 0 && (
        <details>
          <summary>{item.warnings.length} warning(s)</summary>
          <ul>{item.warnings.map((w, i) => <li key={i} className="small">{w}</li>)}</ul>
        </details>
      )}
      {BUSY.includes(item.status) && <p role="status">Working: {item.status}. This refreshes by itself.</p>}
      {/* Kept mounted when closed, so unsaved edits survive. A new status starts a new editor. */}
      <div hidden={!open}>
        {!BUSY.includes(item.status) && <VideoEditor key={item.video?.id ?? "none"} item={item} token={token} />}
        {item.status === "draft" && <EnglishEditor key="en" item={item} token={token} />}
        {item.status === "translated" && <TranslationEditor key="tr" item={item} token={token} />}
        {item.status === "published" && (
          <div className="stack">
            {(["en", "hi", "bn"] as const).map((l) => (
              <AudioPlayer key={l} seek url={`/api/content/${item.kind}/${item.slug}/${l}.mp3`}
                           label={`Listen: ${l === "en" ? "English" : LANGUAGES[l]}`} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function Text({ id, label, value, onChange, rows = 2 }: { id: string; label: string; value: string; onChange: (s: string) => void; rows?: number }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <textarea id={id} className="input" rows={rows} style={{ minHeight: 0 }} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  );
}

const replace = <T,>(list: T[], at: number, value: T): T[] => list.map((x, i) => (i === at ? value : x));

function EnglishEditor({ item, token }: { item: AdminItem; token: string }) {
  const [edited, setEdited] = useState<AdminEnglish | null>(null); // null means no unsaved edits
  const text = edited ?? item.english;
  const id = `${item.kind}-${item.slug}`;
  const save = useAction((english: AdminEnglish) => api.admin.put(token, item.kind, item.slug, { english }), () => setEdited(null));
  const approve = useAction(async () => {
    if (edited) await api.admin.put(token, item.kind, item.slug, { english: edited });
    await api.admin.approve(token, item.kind, item.slug);
  });
  const redraft = useAction(() => api.admin.draft(token, item.slug));
  const busy = save.isPending || approve.isPending || redraft.isPending;
  if (item.english.sections.length === 0) {
    return (
      <div className="stack">
        <p>There's no draft yet.</p>
        <Problem error={redraft.error} />
        <button type="button" className="btn" disabled={busy} onClick={() => redraft.mutate(undefined)}>Draft again</button>
      </div>
    );
  }
  return (
    <div className="stack">
      <Text id={`${id}-title`} label="Title" rows={1} value={text.title} onChange={(title) => setEdited({ ...text, title })} />
      <Text id={`${id}-summary`} label="Summary" value={text.summary} onChange={(summary) => setEdited({ ...text, summary })} />
      {text.sections.map((s, si) => {
        const section = (next: typeof s) => setEdited({ ...text, sections: replace(text.sections, si, next) });
        return (
          <fieldset key={si} className="stack">
            <legend className="small soft">Section {si + 1}</legend>
            <Text id={`${id}-${si}`} label="Heading" rows={1} value={s.heading} onChange={(heading) => section({ ...s, heading })} />
            {s.sentences.map((x, xi) => (
              <div key={xi} className="stack edit">
                <Text id={`${id}-${si}-${xi}`} label={`Sentence ${xi + 1}`} value={x.text}
                      onChange={(t) => section({ ...s, sentences: replace(s.sentences, xi, { ...x, text: t }) })} />
                <div className="row small">
                  <span className="tag">{x.support === null ? "Not checked" : `Support ${x.support.toFixed(2)}`}</span>
                  {x.pmids.map((p) => (
                    <a key={p} href={`https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(p)}/`} target="_blank" rel="noreferrer">PMID {p}</a>
                  ))}
                  {x.note && <span className="soft">{x.note}</span>}
                  <button type="button" className="btn btn--ghost" disabled={s.sentences.length === 1}
                          onClick={() => section({ ...s, sentences: s.sentences.filter((_, i) => i !== xi) })}>Remove</button>
                </div>
              </div>
            ))}
          </fieldset>
        );
      })}
      <Problem error={save.error ?? approve.error ?? redraft.error} />
      <div className="row">
        <button type="button" className="btn" disabled={busy || !edited} onClick={() => edited && save.mutate(edited)}>Save</button>
        <button type="button" className="btn btn--primary" disabled={busy} onClick={() => approve.mutate(undefined)}>
          {edited ? "Save, approve and translate" : "Approve and translate"}
        </button>
        {item.kind === "lessons" && (
          <button type="button" className="btn btn--ghost" disabled={busy || edited !== null} onClick={() => redraft.mutate(undefined)}>Draft again</button>
        )}
      </div>
    </div>
  );
}

type Both = { hi: LocalText | null; bn: LocalText | null };

function TranslationEditor({ item, token }: { item: AdminItem; token: string }) {
  const [edited, setEdited] = useState<Both | null>(null);
  const [lang, setLang] = useState<"hi" | "bn">("hi");
  const both = edited ?? item.translations;
  const body = (b: Both) => ({ translations: { ...(b.hi && { hi: b.hi }), ...(b.bn && { bn: b.bn }) } });
  const save = useAction((b: Both) => api.admin.put(token, item.kind, item.slug, body(b)), () => setEdited(null));
  const publish = useAction(async () => {
    if (edited) await api.admin.put(token, item.kind, item.slug, body(edited));
    await api.admin.publish(token, item.kind, item.slug);
  });
  const busy = save.isPending || publish.isPending;
  const text = both[lang];
  const change = (next: LocalText) => setEdited({ ...both, [lang]: next });
  const id = `${item.kind}-${item.slug}-${lang}`;
  const pair = (key: string, english: string, value: string, onChange: (s: string) => void, rows = 2) => (
    <div key={key} className="pair">
      <p className="small">{english}</p>
      <Text id={`${id}-${key}`} label={LANGUAGES[lang]} value={value} onChange={onChange} rows={rows} />
    </div>
  );
  return (
    <div className="stack">
      <div className="days" role="group" aria-label="Translation">
        {(["hi", "bn"] as const).map((l) => (
          <button key={l} type="button" className="day" aria-pressed={lang === l} onClick={() => setLang(l)}>{LANGUAGES[l]}</button>
        ))}
      </div>
      {!text ? <p>There's no {LANGUAGES[lang]} translation.</p> : (
        <>
          {pair("title", item.english.title, text.title, (title) => change({ ...text, title }))}
          {pair("summary", item.english.summary, text.summary, (summary) => change({ ...text, summary }), 3)}
          {text.sections.map((s, i) => {
            const source = item.english.sections[i];
            const section = (next: typeof s) => change({ ...text, sections: replace(text.sections, i, next) });
            return [
              pair(`h${i}`, source?.heading ?? "", s.heading, (heading) => section({ ...s, heading })),
              pair(`t${i}`, source?.sentences.map((x) => x.text).join(" ") ?? "", s.text, (t) => section({ ...s, text: t }), 6),
            ];
          })}
        </>
      )}
      <Problem error={save.error ?? publish.error} />
      <div className="row">
        <button type="button" className="btn" disabled={busy || !edited} onClick={() => edited && save.mutate(edited)}>Save</button>
        <button type="button" className="btn btn--primary" disabled={busy || !both.hi || !both.bn} onClick={() => publish.mutate(undefined)}>
          {edited ? "Save, record and publish" : "Record and publish"}
        </button>
      </div>
    </div>
  );
}
