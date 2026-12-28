// The profile questions, shared by onboarding and Settings.

import { useState, type FormEvent, type ReactNode } from "react";
import { Check } from "lucide-react";
import type { Body, Day, Diet, Goal } from "../api/types";
import { useI18n } from "../i18n";

export const GOALS: Goal[] = ["stay_fit", "get_stronger", "build_muscle", "lose_fat"];
export const DIETS: Diet[] = ["vegetarian", "eggetarian", "non_vegetarian", "vegan"];
const DAYS: Day[] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

export function Choices<T extends string>({ label, options, value, text, onPick, disabled }: {
  label: string; options: readonly T[]; value: T | null; text: (o: T) => string; onPick: (o: T) => void; disabled?: boolean;
}) {
  return (
    <div className="choices" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o} type="button" className="choice" aria-pressed={value === o} disabled={disabled} onClick={() => onPick(o)}>
          <span>{text(o)}</span>
          {value === o && <Check size={20} aria-hidden="true" />}
        </button>
      ))}
    </div>
  );
}

export function DayPicker({ label, value, onChange }: { label: string; value: Day[]; onChange: (d: Day[]) => void }) {
  const { date } = useI18n();
  return (
    <div className="days" role="group" aria-label={label}>
      {DAYS.map((d, i) => {
        const on = value.includes(d);
        const sample = `2024-01-0${i + 1}`; // a Monday, then the days after it
        return (
          <button key={d} type="button" className="day" aria-pressed={on} aria-label={date(sample, { weekday: "long" })}
                  onClick={() => onChange(on ? value.filter((x) => x !== d) : DAYS.filter((x) => x === d || value.includes(x)))}>
            {date(sample, { weekday: "short" })}
          </button>
        );
      })}
    </div>
  );
}

const number = (s: string) => (s.trim() === "" ? NaN : Number(s.trim().replace(",", ".")));
const within = (n: number, min: number, max: number) => n >= min && n <= max;

export function BodyForm({ body, busy, submit, extra, onSave }: {
  body: Body | null; busy: boolean; submit: string; extra?: ReactNode; onSave: (b: Body) => void;
}) {
  const { t } = useI18n();
  const [age, setAge] = useState(body ? String(body.age) : "");
  const [sex, setSex] = useState<Body["sex"] | null>(body?.sex ?? null);
  const [height, setHeight] = useState(body ? String(body.height_cm) : "");
  const [weight, setWeight] = useState(body ? String(body.weight_kg) : "");
  const [invalid, setInvalid] = useState(false);

  const save = (e: FormEvent) => {
    e.preventDefault();
    const b = { age: number(age), height_cm: number(height), weight_kg: number(weight) };
    const ok = Number.isInteger(b.age) && within(b.age, 13, 100) && within(b.height_cm, 120, 230) && within(b.weight_kg, 30, 250);
    setInvalid(!ok || !sex);
    if (ok && sex) onSave({ ...b, sex });
  };
  const field = (id: string, label: string, value: string, set: (s: string) => void) => (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} className="input" inputMode="decimal" autoComplete="off" value={value} onChange={(e) => set(e.target.value)} />
    </div>
  );
  return (
    <form className="stack" onSubmit={save} noValidate>
      {field("body-age", t("body.age"), age, setAge)}
      <div className="field">
        <span className="small soft">{t("body.sex")}</span>
        <div className="days" role="group" aria-label={t("body.sex")}>
          {(["female", "male"] as const).map((s) => (
            <button key={s} type="button" className="day" aria-pressed={sex === s} onClick={() => setSex(s)}>{t(`body.${s}`)}</button>
          ))}
        </div>
      </div>
      {field("body-height", t("body.height"), height, setHeight)}
      {field("body-weight", t("body.weight"), weight, setWeight)}
      {invalid && <p className="notice notice--error" role="alert">{t("body.invalid")}</p>}
      <button className="btn btn--primary btn--block" disabled={busy}>{submit}</button>
      {extra}
    </form>
  );
}
