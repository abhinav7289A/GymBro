import { Link, Navigate, useNavigate } from "react-router-dom";
import { getToken } from "../api/client";
import { useStartDemo } from "../api/queries";
import { Bro } from "../components/Bro";
import { ErrorState } from "../components/States";
import { dicts, LANGS, useI18n } from "../i18n";

export default function Welcome() {
  const { t, lang, setLang } = useI18n();
  const navigate = useNavigate();
  const session = useStartDemo();
  if (getToken() && !session.isPending && !session.isSuccess) return <Navigate to="/" replace />;

  return (
    <main className="page page--full welcome">
      <Bro state="idle" size={200} />
      <div className="stack center">
        <h1>{t("app.name")}</h1>
        <p>{t("welcome.tagline")}</p>
      </div>
      <div className="days" role="group" aria-label={t("lang.label")}>
        {LANGS.map((l) => (
          <button key={l} type="button" className="day" lang={l} aria-pressed={lang === l} onClick={() => setLang(l)}>
            {dicts[l].lang[l]}
          </button>
        ))}
      </div>
      <div className="stack wide">
        {session.isError && <ErrorState error={session.error} />}
        <Link className="btn btn--primary btn--block" to="/account">{t("welcome.start")}</Link>
        <Link className="btn btn--block" to="/account?mode=signin">{t("account.toSignIn")}</Link>
        <button type="button" className="btn btn--ghost btn--block" disabled={session.isPending}
                onClick={() => session.mutate(lang, { onSuccess: () => navigate("/", { replace: true }) })}>
          {t("welcome.demo")}
        </button>
      </div>
    </main>
  );
}
