import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { clearToken } from "../api/client";
import { queryClient, useDeleteMe, useMe, usePatchMe, useSignOut } from "../api/queries";
import type { Nutrition, User } from "../api/types";
import { ShowDetails } from "../components/PersonFields";
import { BodyForm, Choices, DayPicker, DIETS, GOALS } from "../components/ProfileFields";
import { ErrorState } from "../components/States";
import { dicts, LANGS, useI18n } from "../i18n";

export default function Settings() {
  const { t } = useI18n();
  const me = useMe();
  if (!me.data) return null;
  const u = me.data;
  return (
    <main className="page">
      <h1>{t("settings.title")}</h1>
      <AccountCard user={u} />
      <Language user={u} />
      <Schedule user={u} />
      <Pick user={u} field="goal" />
      <Pick user={u} field="diet" />
      <BodyDetails user={u} />
      <section className="card"><h2 className="h3">{t("account.showTitle")}</h2><ShowDetails /></section>
      <Targets user={u} />
      <DeleteData />
    </main>
  );
}

function Section({ title, patch, children }: { title: string; patch: ReturnType<typeof usePatchMe>; children: ReactNode }) {
  const { t } = useI18n();
  return (
    <section className="card">
      <div className="spread">
        <h2 className="h3">{title}</h2>
        <span role="status" className="small soft">{patch.isSuccess && t("settings.saved")}</span>
      </div>
      {children}
      {patch.isError && <ErrorState error={patch.error} />}
    </section>
  );
}

function AccountCard({ user }: { user: User }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const out = useSignOut();
  // Offline or not, this device forgets the token.
  const leave = () => out.mutate(undefined, {
    onSettled: () => { clearToken(); queryClient.clear(); navigate("/welcome", { replace: true }); },
  });
  return (
    <section className="card">
      <h2 className="h3">{t("account.title")}</h2>
      <p><strong>{user.name}</strong><br /><span className="soft">@{user.handle}</span></p>
      {user.email && <p className="soft break">{user.email}</p>}
      <div className="row">
        <Link className="btn" to={`/community/${user.handle}`}>{t("community.editProfile")}</Link>
        {(user.email || user.is_demo) && <button type="button" className="btn" disabled={out.isPending} onClick={leave}>{t("account.signOut")}</button>}
      </div>
    </section>
  );
}

function Language({ user }: { user: User }) {
  const { t } = useI18n();
  const patch = usePatchMe();
  return (
    <Section title={t("lang.label")} patch={patch}>
      <div className="days" role="group" aria-label={t("lang.label")}>
        {LANGS.map((l) => (
          <button key={l} type="button" className="day" lang={l} aria-pressed={user.lang === l} disabled={patch.isPending}
                  onClick={() => patch.mutate({ lang: l })}>{dicts[l].lang[l]}</button>
        ))}
      </div>
    </Section>
  );
}

function Schedule({ user }: { user: User }) {
  const { t } = useI18n();
  const patch = usePatchMe();
  const [days, setDays] = useState(user.gym_days);
  const [time, setTime] = useState(user.gym_time ?? "");
  return (
    <Section title={t("settings.schedule")} patch={patch}>
      <DayPicker label={t("settings.days")} value={days} onChange={(d) => { patch.reset(); setDays(d); }} />
      {days.length === 0 && <p className="small" role="alert">{t("onboarding.daysHint")}</p>}
      <div className="field">
        <label htmlFor="gym-time">{t("settings.time")}</label>
        <input id="gym-time" type="time" className="input input--time" value={time}
               onChange={(e) => { patch.reset(); setTime(e.target.value); }} />
      </div>
      <button type="button" className="btn btn--primary" disabled={patch.isPending || days.length === 0 || !time}
              onClick={() => patch.mutate({ gym_days: days, gym_time: time.slice(0, 5) })}>{t("common.save")}</button>
    </Section>
  );
}

function Pick({ user, field }: { user: User; field: "goal" | "diet" }) {
  const { t } = useI18n();
  const patch = usePatchMe();
  const title = t(`settings.${field}`);
  return (
    <Section title={title} patch={patch}>
      {field === "goal"
        ? <Choices label={title} options={GOALS} value={user.goal} text={(g) => t(`goals.${g}`)} disabled={patch.isPending}
                   onPick={(goal) => patch.mutate({ goal })} />
        : <Choices label={title} options={DIETS} value={user.diet} text={(d) => t(`diets.${d}`)} disabled={patch.isPending}
                   onPick={(diet) => patch.mutate({ diet })} />}
    </Section>
  );
}

function BodyDetails({ user }: { user: User }) {
  const { t } = useI18n();
  const patch = usePatchMe();
  return (
    <Section title={t("settings.body")} patch={patch}>
      <p className="soft small">{t("onboarding.bodyHint")}</p>
      <BodyForm key={user.body ? "set" : "empty"} body={user.body} busy={patch.isPending} submit={t("common.save")}
                onSave={(body) => patch.mutate({ body })}
                extra={user.body && (
                  <button type="button" className="btn btn--ghost" disabled={patch.isPending} onClick={() => patch.mutate({ body: null })}>
                    {t("settings.removeBody")}
                  </button>
                )} />
    </Section>
  );
}

const FIELDS: (keyof Nutrition)[] = ["kcal", "protein", "carbs", "fat", "fibre"];

function Targets({ user }: { user: User }) {
  const { t } = useI18n();
  const patch = usePatchMe();
  return (
    <Section title={t("settings.targets")} patch={patch}>
      <p className="soft small">{t("settings.targetsHint")}</p>
      {/* New targets from the backend start a fresh form. */}
      <TargetsForm key={JSON.stringify(user.targets)} user={user} patch={patch} />
    </Section>
  );
}

function TargetsForm({ user, patch }: { user: User; patch: ReturnType<typeof usePatchMe> }) {
  const { t } = useI18n();
  const [values, setValues] = useState(() =>
    Object.fromEntries(FIELDS.map((f) => [f, user.targets ? String(user.targets[f]) : ""])) as Record<keyof Nutrition, string>);
  const [bad, setBad] = useState(false);
  const save = (e: FormEvent) => {
    e.preventDefault();
    const n = Object.fromEntries(FIELDS.map((f) => [f, Number(values[f].replace(",", ".") || NaN)])) as unknown as Nutrition;
    const ok = FIELDS.every((f) => Number.isFinite(n[f]) && n[f] >= 0);
    setBad(!ok);
    if (ok) patch.mutate({ targets: { ...n, kcal: Math.round(n.kcal) } });
  };
  return (
      <form className="stack" onSubmit={save} noValidate>
        {FIELDS.map((f) => (
          <div key={f} className="field">
            <label htmlFor={`target-${f}`}>{t(`macros.${f}`)} ({f === "kcal" ? t("macros.unitKcal") : t("macros.unitG")})</label>
            <input id={`target-${f}`} className="input" inputMode="decimal" autoComplete="off" value={values[f]}
                   onChange={(e) => setValues({ ...values, [f]: e.target.value })} />
          </div>
        ))}
        {bad && <p className="notice notice--error" role="alert">{t("settings.badTargets")}</p>}
        <button className="btn btn--primary" disabled={patch.isPending}>{t("common.save")}</button>
        {user.body && (
          <button type="button" className="btn btn--ghost" disabled={patch.isPending} onClick={() => patch.mutate({ targets: null })}>
            {t("settings.autoTargets")}
          </button>
        )}
      </form>
  );
}

function DeleteData() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const remove = useDeleteMe();
  const [asking, setAsking] = useState(false);
  return (
    <section className="card">
      <h2 className="h3">{t("settings.delete")}</h2>
      <p>{t("settings.deleteText")}</p>
      {remove.isError && <ErrorState error={remove.error} />}
      {!asking ? <button type="button" className="btn" onClick={() => setAsking(true)}>{t("settings.delete")}</button> : (
        <div className="row" role="alert">
          <button type="button" className="btn btn--danger" disabled={remove.isPending}
                  onClick={() => remove.mutate(undefined, { onSuccess: () => { clearToken(); navigate("/welcome", { replace: true }); } })}>
            {t("settings.deleteConfirm")}
          </button>
          <button type="button" className="btn" autoFocus disabled={remove.isPending} onClick={() => setAsking(false)}>{t("common.cancel")}</button>
        </div>
      )}
    </section>
  );
}
