// One question per screen. Each step is saved, so a refresh continues where the user left off.

import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { api } from "../api/client";
import { useMe, usePatchMe, useProfile } from "../api/queries";
import type { Day, User } from "../api/types";
import { ProfileForm, ShowDetails } from "../components/PersonFields";
import { BodyForm, Choices, DayPicker, DIETS, GOALS } from "../components/ProfileFields";
import { ErrorState } from "../components/States";
import { useI18n } from "../i18n";

const STEPS = ["profile", "goal", "days", "time", "diet", "body", "show"] as const;

/** The first unanswered step, or STEPS.length when nothing is left. The last step has a default: everything private. */
function firstOpen(u: User): number {
  const open = [!u.handle, !u.goal, u.gym_days.length === 0, !u.gym_time, !u.diet, !u.body].indexOf(true);
  return open === -1 ? STEPS.length : open;
}

export default function Onboarding() {
  const me = useMe();
  if (!me.data) return null;
  return <Steps user={me.data} />;
}

function Steps({ user }: { user: User }) {
  const { t } = useI18n();
  const navigate = useNavigate();
  const patch = usePatchMe();
  const profile = useProfile();
  const [step, setStep] = useState(() => firstOpen(user));
  const [days, setDays] = useState<Day[]>(user.gym_days);
  const [time, setTime] = useState(user.gym_time ?? "19:00");

  const name = STEPS[step];
  if (!name) return <Navigate to="/" replace />;

  const save = (values: Parameters<typeof api.patchMe>[0]) =>
    patch.mutate(values, { onSuccess: () => setStep(step + 1) });
  const next = (disabled: boolean, onClick: () => void) => (
    <button type="button" className="btn btn--primary btn--block" disabled={disabled || patch.isPending} onClick={onClick}>
      {t("common.next")}
    </button>
  );

  return (
    <main className="page page--full">
      <div className="spread">
        <button type="button" className="btn btn--ghost" disabled={step === 0 || patch.isPending}
                onClick={() => { patch.reset(); setStep(step - 1); }}>
          <ArrowLeft size={20} aria-hidden="true" />{t("common.back")}
        </button>
        <span className="small soft">{t("onboarding.step", { n: step + 1, total: STEPS.length })}</span>
      </div>
      <div className="bar bar--lime" aria-hidden="true"><span style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
      <h1 aria-live="polite">{t(`onboarding.${name}`)}</h1>
      {name === "profile" && (
        <>
          <p className="soft">{t("onboarding.profileHint")}</p>
          {!profile.isPending && <ProfileForm person={profile.data?.profile} submit={t("common.next")} onDone={() => setStep(step + 1)} />}
        </>
      )}
      {name === "goal" && (
        <Choices label={t("onboarding.goal")} options={GOALS} value={user.goal} text={(g) => t(`goals.${g}`)}
                 disabled={patch.isPending} onPick={(goal) => save({ goal })} />
      )}
      {name === "days" && (
        <>
          <p className="soft">{t("onboarding.daysHint")}</p>
          <DayPicker label={t("onboarding.days")} value={days} onChange={setDays} />
          {next(days.length === 0, () => save({ gym_days: days }))}
        </>
      )}
      {name === "time" && (
        <>
          <input type="time" className="input input--time" aria-label={t("onboarding.time")} value={time}
                 onChange={(e) => setTime(e.target.value)} />
          {next(!time, () => save({ gym_time: time.slice(0, 5) }))}
        </>
      )}
      {name === "diet" && (
        <Choices label={t("onboarding.diet")} options={DIETS} value={user.diet} text={(d) => t(`diets.${d}`)}
                 disabled={patch.isPending} onPick={(diet) => save({ diet })} />
      )}
      {name === "body" && (
        <>
          <p className="soft">{t("onboarding.bodyHint")}</p>
          <BodyForm body={user.body} busy={patch.isPending} submit={t("common.next")} onSave={(body) => save({ body })}
                    extra={
                      <button type="button" className="btn btn--block" disabled={patch.isPending}
                              onClick={() => { patch.reset(); setStep(step + 1); }}>{t("common.skip")}</button>
                    } />
        </>
      )}
      {name === "show" && (
        <>
          <ShowDetails />
          <button type="button" className="btn btn--primary btn--block" onClick={() => navigate("/", { replace: true })}>{t("onboarding.finish")}</button>
        </>
      )}
      {patch.isError && <ErrorState error={patch.error} />}
    </main>
  );
}
