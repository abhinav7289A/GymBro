import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { ApiError } from "../api/client";
import { useContent, useContentList, useContentToday } from "../api/queries";
import type { Kind } from "../api/types";
import { ContentView } from "../components/ContentView";
import { EmptyState, ErrorState, PageLoading } from "../components/States";
import { useI18n } from "../i18n";

const KINDS: Kind[] = ["lessons", "exercises"];

export default function Learn() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const kind: Kind = params.get("tab") === "exercises" ? "exercises" : "lessons";
  return (
    <main className="page">
      <h1>{t("learn.title")}</h1>
      <div className="days" role="group" aria-label={t("learn.title")}>
        {KINDS.map((k) => (
          <button key={k} type="button" className="day" aria-pressed={kind === k}
                  onClick={() => setParams(k === "exercises" ? { tab: k } : {}, { replace: true })}>{t(`learn.${k}`)}</button>
        ))}
      </div>
      {kind === "lessons" && <TodayLesson />}
      <List key={kind} kind={kind} />
    </main>
  );
}

function TodayLesson() {
  const { t } = useI18n();
  const q = useContentToday("lessons");
  if (q.isPending) return <PageLoading />;
  if (!q.data) {
    if (q.error instanceof ApiError && q.error.code === "nothing_published") return <EmptyState text={t("learn.noLessons")} />;
    return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  }
  return (
    <section className="card" aria-label={t("learn.today")}>
      <span className="small soft">{t("learn.today")}</span>
      <ContentView content={q.data} level={2} />
    </section>
  );
}

function List({ kind }: { kind: Kind }) {
  const { t } = useI18n();
  const q = useContentList(kind);
  if (q.isPending) return kind === "exercises" ? <PageLoading /> : null;
  if (!q.data) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  if (q.data.length === 0) return kind === "exercises" ? <EmptyState text={t("learn.noGuides")} /> : null;
  return (
    <section className="stack">
      <h2 className="h3">{t(kind === "lessons" ? "learn.past" : "learn.exercises")}</h2>
      {q.data.map((c) => (
        <Link key={c.slug} className="card card--link" to={`/learn/${kind}/${c.slug}`}>
          <strong>{c.title}</strong>
          <span className="soft">{c.summary}</span>
          <span className="row">
            <span className="tag">{t("home.readMin", { n: c.read_minutes })}</span>
            {c.read && <span className="tag">{t("learn.read")}</span>}
          </span>
        </Link>
      ))}
    </section>
  );
}

export function ContentPage() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const { kind: raw, slug = "" } = useParams();
  const kind: Kind = raw === "exercises" ? "exercises" : "lessons";
  const q = useContent(kind, slug);
  const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate(kind === "exercises" ? "/learn?tab=exercises" : "/learn"));
  return (
    <main className="page">
      <div>
        <button type="button" className="btn" onClick={back}><ArrowLeft size={20} aria-hidden="true" />{t("common.back")}</button>
      </div>
      {q.isPending ? <PageLoading />
        : !q.data ? <ErrorState error={q.error} onRetry={() => void q.refetch()} />
        : <ContentView key={slug} content={q.data} />}
    </main>
  );
}
