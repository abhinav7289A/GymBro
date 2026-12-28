// Make an account or sign in: Google, or an email and password.

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { getToken } from "../api/client";
import { useAccountOptions, useSignIn } from "../api/queries";
import { ErrorState } from "../components/States";
import { useI18n } from "../i18n";

interface GoogleId {
  initialize(o: { client_id: string; callback: (r: { credential: string }) => void }): void;
  renderButton(el: HTMLElement, o: Record<string, string | number>): void;
}
const googleId = () => (window as { google?: { accounts?: { id?: GoogleId } } }).google?.accounts?.id;

/** Google's own button; its rules don't allow a home-made one. If it can't load, email still works. */
function GoogleButton({ clientId, onCredential }: { clientId: string; onCredential: (c: string) => void }) {
  const { lang } = useI18n();
  const box = useRef<HTMLDivElement>(null);
  const callback = useRef(onCredential);
  callback.current = onCredential;
  useEffect(() => {
    let live = true;
    const draw = () => {
      const id = googleId();
      if (!live || !id || !box.current) return;
      id.initialize({ client_id: clientId, callback: (r) => callback.current(r.credential) });
      box.current.replaceChildren();
      id.renderButton(box.current, {
        theme: window.matchMedia("(prefers-color-scheme: dark)").matches ? "filled_black" : "outline",
        size: "large", shape: "pill", text: "continue_with", locale: lang, width: Math.min(400, box.current.clientWidth),
      });
    };
    if (googleId()) { draw(); return () => { live = false; }; }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = draw;
    document.head.append(script);
    return () => { live = false; };
  }, [clientId, lang]);
  return <div ref={box} className="google-button" />;
}

export default function Account() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const signingIn = params.get("mode") === "signin";
  const options = useAccountOptions();
  const send = useSignIn();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [bad, setBad] = useState(false);
  if (getToken() && !send.isPending && !send.isSuccess) return <Navigate to="/" replace />;

  const done = { onSuccess: () => navigate("/", { replace: true }) };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const ok = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim()) && (signingIn ? password !== "" : password.length >= 8);
    setBad(!ok);
    if (ok) send.mutate({ way: signingIn ? "signin" : "signup", email: email.trim(), password, lang }, done);
  };
  const clientId = options.data?.google_client_id;
  return (
    <main className="page page--full">
      <div><Link className="btn btn--ghost" to="/welcome"><ArrowLeft size={20} aria-hidden="true" />{t("common.back")}</Link></div>
      <h1>{t(signingIn ? "account.signInTitle" : "account.createTitle")}</h1>
      {clientId && (
        <>
          <GoogleButton clientId={clientId} onCredential={(credential) => send.mutate({ way: "google", credential, lang }, done)} />
          <p className="soft small or">{t("account.or")}</p>
        </>
      )}
      <form className="stack" onSubmit={submit} noValidate>
        <div className="field">
          <label htmlFor="email">{t("account.email")}</label>
          <input id="email" className="input" type="email" maxLength={254} autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="password">{t("account.password")}</label>
          <input id="password" className="input" type={visible ? "text" : "password"} maxLength={128} aria-describedby={signingIn ? undefined : "password-hint"}
                 autoComplete={signingIn ? "current-password" : "new-password"} value={password} onChange={(e) => setPassword(e.target.value)} />
          {!signingIn && <span id="password-hint" className="small soft">{t("account.passwordHint")}</span>}
        </div>
        <label className="row"><input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} />{t("account.showPassword")}</label>
        {bad && <p className="notice notice--error" role="alert">{t(signingIn ? "account.badSignIn" : "account.badSignUp")}</p>}
        {send.isError && <ErrorState error={send.error} />}
        <button className="btn btn--primary btn--block" disabled={send.isPending}>{t(signingIn ? "account.signIn" : "account.create")}</button>
      </form>
      <button type="button" className="btn btn--ghost btn--block" disabled={send.isPending}
              onClick={() => { setBad(false); send.reset(); setParams(signingIn ? {} : { mode: "signin" }, { replace: true }); }}>
        {t(signingIn ? "account.toCreate" : "account.toSignIn")}
      </button>
    </main>
  );
}
