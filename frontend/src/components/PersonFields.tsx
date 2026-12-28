// The public profile: name, username, and which details friends can see. Used by onboarding, Settings and Community.

import { useEffect, useState, type FormEvent } from "react";
import { useHandleCheck, useMe, useProfile, useSaveProfile, useShowDetails } from "../api/queries";
import type { Detail, Person } from "../api/types";
import { useI18n } from "../i18n";
import { ErrorState } from "./States";

const HANDLE = /^[a-z0-9_]{3,20}$/;

export function ProfileForm({ person, submit, onDone }: { person?: Person | null; submit: string; onDone?: (p: Person) => void }) {
  const { t } = useI18n();
  const me = useMe();
  const save = useSaveProfile();
  const [handle, setHandle] = useState(person?.handle ?? "");
  const [name, setName] = useState(person?.name ?? me.data?.name ?? "");
  const [bio, setBio] = useState(person?.bio ?? "");
  const [bad, setBad] = useState(false);
  const [settled, setSettled] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(handle), 400);
    return () => window.clearTimeout(timer);
  }, [handle]);
  const checking = HANDLE.test(handle) && handle !== person?.handle;
  const check = useHandleCheck(checking && settled === handle ? handle : null);
  const found = checking && settled === handle ? check.data : undefined;
  const pick = (h: string) => { save.reset(); setHandle(h); };
  const go = (e: FormEvent) => {
    e.preventDefault();
    const ok = HANDLE.test(handle) && name.trim() !== "";
    setBad(!ok);
    if (ok) save.mutate({ handle, name: name.trim(), bio: bio.trim() }, { onSuccess: (r) => { if (r.profile) onDone?.(r.profile); } });
  };
  return (
    <form className="stack" onSubmit={go} noValidate>
      <div className="field">
        <label htmlFor="p-name">{t("community.name")}</label>
        <input id="p-name" className="input" maxLength={50} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="p-handle">{t("community.handle")}</label>
        <input id="p-handle" className="input" maxLength={20} autoComplete="off" autoCapitalize="none" spellCheck={false}
               aria-describedby="p-hint" value={handle} onChange={(e) => pick(e.target.value.trim().toLowerCase())} />
        <span id="p-hint" className="small soft" role="status">
          {found ? t(found.available ? "community.handleFree" : "community.handleUsed", { name: handle })
            : checking && !check.isError ? t("community.handleChecking") : t("community.handleHint")}
        </span>
        {found && !found.available && (
          <div className="days" role="group" aria-label={t("community.handleIdeas")}>
            {found.suggestions.map((s) => <button key={s} type="button" className="day" onClick={() => pick(s)}>{s}</button>)}
          </div>
        )}
      </div>
      <div className="field">
        <label htmlFor="p-bio">{t("community.bio")}</label>
        <input id="p-bio" className="input" maxLength={200} value={bio} onChange={(e) => setBio(e.target.value)} />
      </div>
      {bad && <p className="notice notice--error" role="alert">{t("community.badProfile")}</p>}
      {save.isError && <ErrorState error={save.error} />}
      <button className="btn btn--primary btn--block" disabled={save.isPending}>{submit}</button>
    </form>
  );
}

export const DETAIL_LABELS = {
  height: "body.height", weight: "body.weight", age: "body.age", goal: "settings.goal", diet: "settings.diet",
} as const satisfies Record<Detail, string>;

/** Each tap is saved at once. Everything starts private. */
export function ShowDetails() {
  const { t } = useI18n();
  const me = useMe();
  const profile = useProfile();
  const save = useShowDetails();
  if (!me.data || !profile.data) return profile.isError ? <ErrorState error={profile.error} onRetry={() => void profile.refetch()} /> : null;
  const { show } = profile.data;
  const all = Object.keys(DETAIL_LABELS) as Detail[];
  const options = me.data.body ? all : all.filter((d) => d === "goal" || d === "diet");
  return (
    <div className="stack">
      <p className="soft small">{t("account.showHint")}</p>
      <div className="days" role="group" aria-label={t("account.showTitle")}>
        {options.map((d) => (
          <button key={d} type="button" className="day" aria-pressed={show.includes(d)} disabled={save.isPending}
                  onClick={() => save.mutate(show.includes(d) ? show.filter((x) => x !== d) : [...show, d])}>{t(DETAIL_LABELS[d])}</button>
        ))}
      </div>
      {save.isError && <ErrorState error={save.error} />}
    </div>
  );
}
