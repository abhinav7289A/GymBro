// Community: friend requests, feeds, people, posts and comments. The backend decides who can see what.

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Dumbbell, Flag, Heart, ImagePlus, MessageCircle, Share2, Trash2, X } from "lucide-react";
import {
  useAddComment, useBlock, useComments, useCreatePost, useDeleteComment, useDeletePost, useFeed, useFriend, useLike,
  usePeople, usePerson, usePost, useProfile, useRecentWorkouts, useReportContent, useRequests,
} from "../api/queries";
import type { Audience, Detail, Person, PersonPage, Post } from "../api/types";
import { DETAIL_LABELS, ProfileForm, ShowDetails } from "../components/PersonFields";
import { Photos } from "../components/Photos";
import { EmptyState, ErrorState, PageLoading } from "../components/States";
import { addDays, todayIST } from "../dates";
import { useI18n } from "../i18n";
import { base64Of, MAX_PHOTOS, shrinkPhoto } from "../photo";

const TABS = ["friends", "discover", "people"] as const;
const PREVIEW = 280;

/** Onboarding makes the profile, so everyone here has one. */
function Members({ children }: { children: (me: Person) => ReactNode }) {
  const profile = useProfile();
  if (profile.isPending) return <PageLoading />;
  if (!profile.data?.profile) return <ErrorState error={profile.error} onRetry={() => void profile.refetch()} />;
  return <>{children(profile.data.profile)}</>;
}

export default function Community() {
  const { t, num } = useI18n();
  const [params, setParams] = useSearchParams();
  const tab = TABS.find((x) => x === params.get("tab")) ?? "friends";
  const asking = useRequests().data?.received.length ?? 0;
  return (
    <main className="page">
      <h1>{t("community.title")}</h1>
      <Members>{(me) => (
        <>
          <div className="spread nowrap"><PersonLink person={me} /></div>
          <Composer />
          <div className="days" role="group" aria-label={t("community.title")}>
            {TABS.map((x) => (
              <button key={x} type="button" className="day" aria-pressed={tab === x}
                      onClick={() => setParams(x === "friends" ? {} : { tab: x }, { replace: true })}>{t(`community.${x}`)}{x === "people" && asking > 0 && ` (${num(asking)})`}</button>
            ))}
          </div>
          {tab === "people" ? <People />
            : <Posts key={tab} source={{ scope: tab }} empty={t(tab === "friends" ? "community.emptyFriends" : "community.emptyDiscover")} />}
        </>
      )}</Members>
    </main>
  );
}

function PersonLink({ person: p, note }: { person: Person; note?: string }) {
  return (
    <Link className="person" to={`/community/${p.handle}`}>
      <span className="avatar" aria-hidden="true">{[...p.name][0]}</span>
      <span><strong>{p.name}</strong><br /><span className="small soft">@{p.handle}{note && ` · ${note}`}</span></span>
    </Link>
  );
}

/** Add, cancel, accept or decline. Removing a friend is on their page, where it asks first. */
function FriendButton({ person: p }: { person: Person }) {
  const { t } = useI18n();
  const friend = useFriend();
  const act = (key: "addFriend" | "cancelRequest" | "accept" | "decline", on: boolean) => (
    <button type="button" className={`btn ${on ? "btn--primary" : ""}`} disabled={friend.isPending} aria-label={`${t(`community.${key}`)}: ${p.name}`}
            onClick={() => friend.mutate({ handle: p.handle, on })}>{t(`community.${key}`)}</button>
  );
  if (p.relation === "me") return null;
  return (
    <div className="row">
      {p.relation === "none" && act("addFriend", true)}
      {p.relation === "requested" && act("cancelRequest", false)}
      {p.relation === "asks_you" && <>{act("accept", true)}{act("decline", false)}</>}
      {p.relation === "friends" && <span className="tag">{t("community.friends")}</span>}
      {friend.isError && <ErrorState error={friend.error} />}
    </div>
  );
}

function Persons({ title, people }: { title: string; people: Person[] }) {
  if (people.length === 0) return null;
  return (
    <section className="stack">
      <h2 className="h3">{title}</h2>
      <ul className="list">
        {people.map((p) => <li key={p.handle} className="spread edit"><PersonLink person={p} /><FriendButton person={p} /></li>)}
      </ul>
    </section>
  );
}

function People() {
  const { t } = useI18n();
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(text.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [text]);
  const people = usePeople(q);
  const requests = useRequests();
  return (
    <div className="stack-lg">
      <div className="field">
        <label htmlFor="people">{t("community.searchPeople")}</label>
        <input id="people" className="input" type="search" maxLength={21} autoComplete="off" autoCapitalize="none" spellCheck={false}
               value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      {!q && requests.isError && <ErrorState error={requests.error} onRetry={() => void requests.refetch()} />}
      {!q && requests.data && <Persons title={t("community.requests")} people={requests.data.received} />}
      {people.isPending ? <PageLoading /> : !people.data ? <ErrorState error={people.error} onRetry={() => void people.refetch()} />
        : people.data.length === 0 ? <EmptyState text={t(q ? "community.noPeople" : "community.noFriends")} />
          : <Persons title={t(q ? "community.people" : "community.friends")} people={people.data} />}
      {!q && requests.data && <Persons title={t("community.sent")} people={requests.data.sent} />}
    </div>
  );
}

function Composer() {
  const { t, date, num } = useI18n();
  const today = todayIST();
  const create = useCreatePost();
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<Post["kind"]>("progress");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [workout, setWorkout] = useState("");
  const [audience, setAudience] = useState<Audience>("friends");
  const [photos, setPhotos] = useState<string[]>([]);
  const [preparing, setPreparing] = useState(false);
  const [badPhoto, setBadPhoto] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const pick = async (files: File[]) => {
    setPreparing(true);
    setBadPhoto(false);
    for (const file of files.slice(0, MAX_PHOTOS - photos.length)) {
      try {
        const small = await shrinkPhoto(file);
        setPhotos((old) => [...old, small]);
      } catch { setBadPhoto(true); }
    }
    setPreparing(false);
  };
  const recent = useRecentWorkouts(addDays(today, -13), today);
  const done = (recent.data ?? []).filter((w) => w.status === "completed").reverse();
  if (!open) {
    return (
      <div className="stack">
        <button type="button" className="btn btn--primary btn--block" onClick={() => { create.reset(); setOpen(true); }}>{t("community.newPost")}</button>
        <p role="status" className="small soft">{create.isSuccess && t("community.posted")}</p>
      </div>
    );
  }
  const send = (e: FormEvent) => {
    e.preventDefault();
    create.mutate({ kind, title: kind === "article" ? title.trim() : null, text: text.trim(), audience, workout_id: workout || null, photos: photos.map(base64Of) }, {
      onSuccess: () => { setText(""); setTitle(""); setWorkout(""); setPhotos([]); setOpen(false); },
    });
  };
  const pills = <T extends string>(label: string, options: readonly T[], value: T, pick: (v: T) => void, name: (v: T) => string) => (
    <div className="days" role="group" aria-label={label}>
      {options.map((o) => <button key={o} type="button" className="day" aria-pressed={value === o} onClick={() => pick(o)}>{name(o)}</button>)}
    </div>
  );
  return (
    <form className="card" onSubmit={send}>
      <h2 className="h3">{t("community.newPost")}</h2>
      {pills(t("community.newPost"), ["progress", "article"] as const, kind, setKind, (k) => t(`community.${k}`))}
      {kind === "article" && (
        <div className="field">
          <label htmlFor="post-title">{t("community.articleTitle")}</label>
          <input id="post-title" className="input" maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
      )}
      <div className="field">
        <label htmlFor="post-text">{t("community.postText")}</label>
        <textarea id="post-text" className="input" rows={kind === "article" ? 10 : 3} maxLength={kind === "article" ? 10000 : 1000} autoFocus
                  placeholder={t(kind === "article" ? "community.articlePlaceholder" : "community.progressPlaceholder")}
                  value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      {photos.length > 0 && (
        <ul className="photo-picks">
          {photos.map((src, i) => (
            <li key={i}>
              <img src={src} alt={t("community.photoN", { n: num(i + 1) })} />
              <button type="button" className="icon-btn" aria-label={`${t("common.remove")}: ${t("community.photoN", { n: num(i + 1) })}`} disabled={create.isPending}
                      onClick={() => setPhotos(photos.filter((_, j) => j !== i))}><X size={16} aria-hidden="true" /></button>
            </li>
          ))}
        </ul>
      )}
      <input ref={picker} type="file" accept="image/*" multiple hidden data-testid="photos"
             onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ""; void pick(files); }} />
      <button type="button" className="btn" disabled={preparing || create.isPending || photos.length >= MAX_PHOTOS} onClick={() => picker.current?.click()}>
        <ImagePlus size={20} aria-hidden="true" />{t("community.addPhotos", { n: num(photos.length), max: num(MAX_PHOTOS) })}
      </button>
      {badPhoto && <p className="notice small" role="alert">{t("community.badPhoto")}</p>}
      {done.length > 0 && (
        <div className="field">
          <label htmlFor="post-workout">{t("community.addWorkout")}</label>
          <select id="post-workout" className="input" value={workout} onChange={(e) => setWorkout(e.target.value)}>
            <option value="">{t("community.noWorkout")}</option>
            {done.map((w) => <option key={w.id} value={w.id}>{date(w.date)}: {w.title}</option>)}
          </select>
        </div>
      )}
      <span className="small soft">{t("community.audience")}</span>
      {pills(t("community.audience"), ["friends", "everyone"] as const, audience, setAudience, (a) => t(`community.${a}`))}
      <p className="small soft">{t("community.friendsHint")}</p>
      {create.isError && <ErrorState error={create.error} />}
      <button className="btn btn--primary btn--block"
              disabled={create.isPending || preparing || (!text.trim() && (kind === "article" || photos.length === 0)) || (kind === "article" && !title.trim()) || (kind === "progress" && text.trim().length > 1000)}>
        {t(create.isPending ? "community.posting" : "community.post")}
      </button>
      <button type="button" className="btn btn--ghost" disabled={create.isPending} onClick={() => setOpen(false)}>{t("common.cancel")}</button>
    </form>
  );
}

function Posts({ source, empty }: { source: Parameters<typeof useFeed>[0]; empty: string }) {
  const { t } = useI18n();
  const feed = useFeed(source);
  if (feed.isPending) return <PageLoading />;
  if (!feed.data) return <ErrorState error={feed.error} onRetry={() => void feed.refetch()} />;
  const posts = feed.data.pages.flatMap((p) => p.posts);
  if (posts.length === 0) return <EmptyState text={empty} />;
  return (
    <div className="stack-lg">
      {posts.map((p) => <PostCard key={p.id} post={p} />)}
      {feed.isFetchNextPageError && <ErrorState error={feed.error} />}
      {feed.hasNextPage && (
        <button type="button" className="btn" disabled={feed.isFetchingNextPage} onClick={() => void feed.fetchNextPage()}>{t("community.older")}</button>
      )}
    </div>
  );
}

function PostCard({ post: p, full = false, onDeleted }: { post: Post; full?: boolean; onDeleted?: () => void }) {
  const { t, moment, num, date } = useI18n();
  const like = useLike();
  const remove = useDeletePost();
  const report = useReportContent();
  const [asking, setAsking] = useState(false);
  const [copied, setCopied] = useState(false);
  const url = `/community/post/${p.id}`;
  const long = !full && p.text.length > PREVIEW;

  const share = async () => {
    const link = window.location.origin + url;
    try {
      if (navigator.share) { await navigator.share({ title: p.title ?? p.author.name, url: link }); return; }
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch { /* closed the share sheet, or copying isn't allowed */ }
  };
  const Title = full ? "h1" : "h2";
  return (
    <article className="card">
      <PersonLink person={p.author} note={`${moment(p.created_at)} · ${t(`community.${p.audience}`)}`} />
      {p.hidden && <p className="notice small">{t("community.hidden")}</p>}
      {p.title && <Title className="h3">{full ? p.title : <Link to={url}>{p.title}</Link>}</Title>}
      {full ? <Photos photos={p.photos} alt={t("community.photoBy", { name: p.author.name })} full />
        : p.photos.length > 0 && <Link to={url}><Photos photos={p.photos} alt={t("community.photoBy", { name: p.author.name })} /></Link>}
      {p.text && <p className="prose">{long ? `${[...p.text].slice(0, PREVIEW).join("").trimEnd()}…` : p.text}</p>}
      {long && <Link to={url}>{t("community.readMore")}</Link>}
      {p.workout && (
        <div className="shared-workout">
          <span className="row"><Dumbbell size={18} aria-hidden="true" /><strong>{p.workout.title}</strong></span>
          <span className="small soft">{date(p.workout.date)} · {t("community.workoutLine", { min: p.workout.duration_min, sets: p.workout.sets })}</span>
        </div>
      )}
      <div className="post-actions">
        <button type="button" className="btn btn--ghost" aria-pressed={p.liked} aria-label={`${t("community.like")}: ${p.likes}`} disabled={like.isPending}
                onClick={() => like.mutate({ id: p.id, on: !p.liked })}><Heart size={20} aria-hidden="true" />{num(p.likes)}</button>
        <Link className="btn btn--ghost" to={url} aria-label={`${t("community.comment")}: ${p.comments}`}>
          <MessageCircle size={20} aria-hidden="true" />{num(p.comments)}
        </Link>
        {p.audience === "everyone" && !p.hidden && (
          <button type="button" className="btn btn--ghost" onClick={() => void share()}><Share2 size={20} aria-hidden="true" />{t("community.share")}</button>
        )}
        {p.author.relation === "me" ? (
          <button type="button" className="btn btn--ghost push" aria-label={t("community.deletePost")} onClick={() => setAsking(true)}><Trash2 size={18} aria-hidden="true" /></button>
        ) : (
          <button type="button" className="btn btn--ghost push" aria-label={t("community.report")} disabled={report.isPending || report.isSuccess}
                  onClick={() => report.mutate({ kind: "post", id: p.id })}><Flag size={18} aria-hidden="true" /></button>
        )}
      </div>
      <p role="status" className="small soft">{report.isSuccess ? t("community.reported") : copied && t("community.linkCopied")}</p>
      {asking && (
        <div className="row" role="alert">
          <span>{t("community.deleteSure")}</span>
          <button type="button" className="btn btn--danger" disabled={remove.isPending} onClick={() => remove.mutate(p.id, { onSuccess: onDeleted })}>{t("community.deletePost")}</button>
          <button type="button" className="btn" autoFocus onClick={() => setAsking(false)}>{t("common.cancel")}</button>
        </div>
      )}
      {(like.error ?? remove.error ?? report.error) && <ErrorState error={like.error ?? remove.error ?? report.error} />}
    </article>
  );
}

function Back() {
  const { t } = useI18n();
  const navigate = useNavigate();
  return (
    <div>
      <button type="button" className="btn" onClick={() => (window.history.state?.idx > 0 ? navigate(-1) : navigate("/community"))}>
        <ArrowLeft size={20} aria-hidden="true" />{t("common.back")}
      </button>
    </div>
  );
}

export function PostScreen() {
  const { id = "" } = useParams();
  return <main className="page"><Back /><Members>{() => <OnePost key={id} id={id} />}</Members></main>;
}

function OnePost({ id }: { id: string }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const post = usePost(id);
  if (post.isPending) return <PageLoading />;
  if (!post.data) return <ErrorState error={post.error} onRetry={() => void post.refetch()} />;
  return (
    <>
      <PostCard post={post.data} full onDeleted={() => navigate("/community", { replace: true })} />
      <h2 className="h3">{t("community.comment")}</h2>
      <Comments id={id} />
    </>
  );
}

function Comments({ id }: { id: string }) {
  const { t, moment } = useI18n();
  const list = useComments(id);
  const add = useAddComment(id);
  const remove = useDeleteComment();
  const report = useReportContent();
  const [text, setText] = useState("");
  return (
    <section className="stack">
      <form className="stack" onSubmit={(e) => { e.preventDefault(); if (text.trim()) add.mutate(text.trim(), { onSuccess: () => setText("") }); }}>
        <div className="field">
          <label htmlFor="comment">{t("community.writeComment")}</label>
          <textarea id="comment" className="input" rows={2} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        {add.isError && <ErrorState error={add.error} />}
        <button className="btn btn--primary" disabled={add.isPending || !text.trim()}>{t("common.send")}</button>
      </form>
      {(remove.error ?? report.error) && <ErrorState error={remove.error ?? report.error} />}
      <p role="status" className="small soft">{report.isSuccess && t("community.reported")}</p>
      {list.isPending ? <PageLoading /> : !list.data ? <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        : list.data.length === 0 ? <p className="soft">{t("community.noComments")}</p> : (
          <ul className="list">
            {list.data.map((c) => (
              <li key={c.id} className="stack edit">
                <div className="spread nowrap">
                  <PersonLink person={c.author} note={moment(c.created_at)} />
                  <div className="row nowrap">
                    {c.author.relation !== "me" && (
                      <button type="button" className="icon-btn" aria-label={`${t("community.report")}: ${c.author.name}`} disabled={report.isPending}
                              onClick={() => report.mutate({ kind: "comment", id: c.id })}><Flag size={16} aria-hidden="true" /></button>
                    )}
                    {c.can_delete && (
                      <button type="button" className="icon-btn" aria-label={`${t("common.remove")}: ${c.author.name}`} disabled={remove.isPending}
                              onClick={() => remove.mutate(c.id)}><Trash2 size={16} aria-hidden="true" /></button>
                    )}
                  </div>
                </div>
                <p className="prose">{c.text}</p>
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}

export function PersonScreen() {
  const { handle = "" } = useParams();
  return <main className="page"><Back /><Members>{() => <OnePerson key={handle} handle={handle} />}</Members></main>;
}

/** What they chose to show. On your own page, this is what your friends see. */
function Details({ person: p }: { person: PersonPage }) {
  const { t, num } = useI18n();
  const d = p.details;
  if (!d) return null;
  const values: Record<Detail, string | null> = {
    height: d.height_cm && num(d.height_cm), weight: d.weight_kg && num(d.weight_kg), age: d.age && num(d.age),
    goal: d.goal && t(`goals.${d.goal}`), diet: d.diet && t(`diets.${d.diet}`),
  } as Record<Detail, string | null>;
  const shown = (Object.keys(DETAIL_LABELS) as Detail[]).filter((k) => values[k]);
  if (shown.length === 0) return null;
  return (
    <dl className="details">
      {shown.map((k) => <div key={k}><dt className="small soft">{t(DETAIL_LABELS[k])}</dt><dd>{values[k]}</dd></div>)}
    </dl>
  );
}

function OnePerson({ handle }: { handle: string }) {
  const { t, num } = useI18n();
  const navigate = useNavigate();
  const person = usePerson(handle);
  const block = useBlock();
  const friend = useFriend();
  const [mode, setMode] = useState<"view" | "edit" | "block" | "remove">("view");
  if (person.isPending) return <PageLoading />;
  if (!person.data) return <ErrorState error={person.error} onRetry={() => void person.refetch()} />;
  const p = person.data;
  return (
    <>
      <section className="card">
        <div className="row nowrap">
          <span className="avatar" aria-hidden="true">{[...p.name][0]}</span>
          <div><h1 className="h2">{p.name}</h1><p className="soft">@{p.handle}</p></div>
        </div>
        {p.bio && <p>{p.bio}</p>}
        <div className="row small soft">
          <span>{t("community.posts", { n: num(p.posts) })}</span>
          <span>{t("community.friendCount", { n: num(p.friends) })}</span>
        </div>
        <Details person={p} />
        {p.relation === "me" ? (
          mode === "edit"
            ? (
              <>
                <h2 className="h3">{t("account.showTitle")}</h2>
                <ShowDetails />
                <ProfileForm person={p} submit={t("common.save")} onDone={(next) => { setMode("view"); navigate(`/community/${next.handle}`, { replace: true }); }} />
              </>
            )
            : <button type="button" className="btn" onClick={() => setMode("edit")}>{t("community.editProfile")}</button>
        ) : p.blocked ? (
          <button type="button" className="btn" disabled={block.isPending} onClick={() => block.mutate({ handle, on: false })}>{t("community.unblock")}</button>
        ) : (
          <div className="row">
            <FriendButton person={p} />
            {p.relation === "friends" && <button type="button" className="btn btn--ghost" onClick={() => setMode("remove")}>{t("community.removeFriend")}</button>}
            <button type="button" className="btn btn--ghost" onClick={() => setMode("block")}>{t("community.block")}</button>
          </div>
        )}
        {(mode === "block" || mode === "remove") && !p.blocked && (
          <div className="stack" role="alert">
            <p>{t(mode === "block" ? "community.blockSure" : "community.removeSure", { name: p.name })}</p>
            <div className="row">
              <button type="button" className="btn btn--danger" disabled={block.isPending || friend.isPending}
                      onClick={() => (mode === "block" ? block : friend).mutate({ handle, on: mode === "block" }, { onSuccess: () => setMode("view") })}>
                {t(mode === "block" ? "community.block" : "community.removeFriend")}
              </button>
              <button type="button" className="btn" autoFocus onClick={() => setMode("view")}>{t("common.cancel")}</button>
            </div>
          </div>
        )}
        {(block.error ?? friend.error) && <ErrorState error={block.error ?? friend.error} />}
      </section>
      {!p.blocked && <Posts source={{ handle }} empty={t("community.emptyPerson")} />}
    </>
  );
}
