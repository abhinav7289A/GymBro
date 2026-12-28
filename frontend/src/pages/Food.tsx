// Food log: the day's totals and entries, and adding food by voice, typing or search.
// Nothing is saved until the review list is confirmed.

import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Trash2 } from "lucide-react";
import { useAddEntries, useDeleteEntry, useFoodDay, useFoodSearch, useParseFood, usePatchEntry, useTranscribe } from "../api/queries";
import type { Food as FoodT, FoodEntry, Meal, Unit } from "../api/types";
import { FoodSearch } from "../components/FoodSearch";
import { MacroLine, Macros } from "../components/MacroBar";
import { MicButton, MicError, RecordingPanel } from "../components/MicButton";
import { ErrorState, PageLoading } from "../components/States";
import { addDays, mealNow, todayIST } from "../dates";
import { fromFood, fromParsed, maxQuantity, parseQuantity, preview, swap, type DraftItem } from "../foodDraft";
import { useRecorder } from "../hooks/useRecorder";
import { useI18n } from "../i18n";

const MEALS: Meal[] = ["breakfast", "lunch", "snack", "dinner"];

export default function Food() {
  const { t, date } = useI18n();
  const today = todayIST();
  const [day, setDay] = useState(today);
  const q = useFoodDay(day);
  const label = day === today ? t("common.today") : day === addDays(today, -1) ? t("common.yesterday") : date(day);
  return (
    <main className="page page--wide">
      <h1>{t("food.title")}</h1>
      <div className="columns">
        <AddFood day={day} />
        <div className="stack-lg">
          <div className="spread nowrap">
            <button type="button" className="icon-btn" aria-label={t("food.previousDay")} onClick={() => setDay(addDays(day, -1))}>
              <ChevronLeft size={22} aria-hidden="true" />
            </button>
            <h2 className="h3" aria-live="polite">{label}</h2>
            <button type="button" className="icon-btn" aria-label={t("food.nextDay")} disabled={day >= today} onClick={() => setDay(addDays(day, 1))}>
              <ChevronRight size={22} aria-hidden="true" />
            </button>
          </div>
          {q.isPending ? <PageLoading /> : !q.data ? <ErrorState error={q.error} onRetry={() => void q.refetch()} /> : (
            <>
              <section className="card">
                <Macros values={q.data.totals} targets={q.data.targets} />
                <p className="small soft">{t("food.estimates")}</p>
              </section>
              {q.data.entries.length === 0 && <p className="soft">{t("food.emptyDay")}</p>}
              {MEALS.map((m) => {
                const entries = q.data.entries.filter((e) => e.meal === m);
                return entries.length === 0 ? null : (
                  <section key={m} className="stack">
                    <h3>{t(`meals.${m}`)}</h3>
                    <ul className="list">{entries.map((e) => <Entry key={e.id} entry={e} />)}</ul>
                  </section>
                );
              })}
            </>
          )}
        </div>
      </div>
    </main>
  );
}

function Amount({ id, quantity, unit, units, onChange }: {
  id: string; quantity: string; unit: Unit; units: Unit[]; onChange: (quantity: string, unit: Unit) => void;
}) {
  const { t } = useI18n();
  const bad = parseQuantity(quantity, unit) === null;
  return (
    <>
      <div className="amount">
        <div className="field">
          <label htmlFor={`${id}-q`}>{t("food.quantity")}</label>
          <input id={`${id}-q`} className="input" inputMode="decimal" autoComplete="off" value={quantity} aria-invalid={bad}
                 onChange={(e) => onChange(e.target.value, unit)} />
        </div>
        <div className="field">
          <label htmlFor={`${id}-u`}>{t("food.unit")}</label>
          <select id={`${id}-u`} className="input" value={unit} onChange={(e) => {
            const next = e.target.value as Unit;
            // "2 pieces" and "2 grams" are very different, so start again when changing to or from grams.
            onChange((next === "gram") === (unit === "gram") ? quantity : next === "gram" ? "100" : "1", next);
          }}>
            {units.map((u) => <option key={u} value={u}>{t(`units.${u}`)}</option>)}
          </select>
        </div>
      </div>
      {bad && <p className="small" role="alert">{t("food.badQuantity", { max: maxQuantity(unit) })}</p>}
    </>
  );
}

function Entry({ entry }: { entry: FoodEntry }) {
  const { t, num } = useI18n();
  const [open, setOpen] = useState(false);
  return (
    <li>
      <button type="button" className="list-btn" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span>
          <strong>{entry.name}</strong><br />
          <span className="small soft">{num(entry.quantity, 2)} {t(`units.${entry.unit}`)}</span>
        </span>
        <MacroLine n={entry.nutrition} />
      </button>
      {open && <EditEntry entry={entry} onClose={() => setOpen(false)} />}
    </li>
  );
}

function EditEntry({ entry, onClose }: { entry: FoodEntry; onClose: () => void }) {
  const { t } = useI18n();
  const patch = usePatchEntry();
  const remove = useDeleteEntry();
  const found = useFoodSearch(entry.name); // for the units this food can be measured in
  const units = found.data?.find((f) => f.id === entry.food_id)?.units.map((u) => u.unit) ?? [entry.unit];
  const [quantity, setQuantity] = useState(String(entry.quantity));
  const [unit, setUnit] = useState<Unit>(entry.unit);
  const amount = parseQuantity(quantity, unit);
  const busy = patch.isPending || remove.isPending;
  return (
    <div className="stack edit">
      <Amount id={entry.id} quantity={quantity} unit={unit} units={units} onChange={(a, u) => { setQuantity(a); setUnit(u); }} />
      {patch.isError && <ErrorState error={patch.error} />}
      {remove.isError && <ErrorState error={remove.error} />}
      <div className="row">
        <button type="button" className="btn btn--primary" disabled={busy || amount === null}
                onClick={() => amount !== null && patch.mutate({ id: entry.id, quantity: amount, unit }, { onSuccess: onClose })}>
          {t("common.save")}
        </button>
        <button type="button" className="btn" disabled={busy} onClick={() => remove.mutate(entry.id)}>
          <Trash2 size={18} aria-hidden="true" />{t("common.remove")}
        </button>
      </div>
    </div>
  );
}

function AddFood({ day }: { day: string }) {
  const { t, num } = useI18n();
  const rec = useRecorder();
  const transcribe = useTranscribe();
  const parse = useParseFood();
  const add = useAddEntries();
  const [text, setText] = useState("");
  const [items, setItems] = useState<DraftItem[]>([]);
  const [missing, setMissing] = useState<string[]>([]);
  const [meal, setMeal] = useState<Meal>(() => mealNow());
  const nextKey = useRef(1);
  const review = useRef<HTMLElement>(null);
  const [params, setParams] = useSearchParams();

  const find = (words: string) => {
    if (!words.trim()) return;
    add.reset();
    parse.mutate(words.trim(), {
      onSuccess: (r) => {
        setItems((old) => [...old, ...r.items.map((p) => fromParsed(p, nextKey.current++))]);
        setMissing((old) => [...new Set([...old, ...r.not_found])]);
        setText("");
        window.setTimeout(() => review.current?.focus(), 0);
      },
    });
  };
  const hear = (blob: Blob) =>
    transcribe.mutate({ audio: blob, context: "food" }, {
      onSuccess: (r) => { setText(r.text); find(r.text); },
    });
  const hearRef = useRef(hear);
  hearRef.current = hear;
  useEffect(() => { if (rec.blob) hearRef.current(rec.blob); }, [rec.blob]);

  // The microphone in the navigation opens this page with ?listen=1.
  const listen = params.get("listen") === "1";
  const { start, state } = rec;
  const startRef = useRef(start);
  startRef.current = start;
  useEffect(() => { if (listen) startRef.current(); }, [listen]);
  useEffect(() => {
    if (listen && (state === "recording" || rec.error)) setParams({}, { replace: true });
  }, [listen, state, rec.error, setParams]);

  const update = (key: number, fn: (i: DraftItem) => DraftItem) => setItems((old) => old.map((i) => (i.key === key ? fn(i) : i)));
  const pick = (food: FoodT) => { add.reset(); setItems((old) => [...old, fromFood(food, nextKey.current++)]); };
  const amounts = items.map((i) => parseQuantity(i.quantity, i.unit));
  const save = () => {
    const ready = items.flatMap((i, n) => {
      const quantity = amounts[n];
      return quantity == null ? [] : [{ food_id: i.food.id, quantity, unit: i.unit }];
    });
    if (ready.length !== items.length) return;
    add.mutate({ date: day, meal, items: ready }, { onSuccess: () => { setItems([]); setMissing([]); } });
  };
  const busy = transcribe.isPending || parse.isPending;

  return (
    <div className="stack-lg">
      <section className="card">
        <h2 className="h3">{t("food.add")}</h2>
        {rec.state === "recording" ? <RecordingPanel rec={rec} /> : (
          <>
            <div className="center"><MicButton rec={rec} disabled={busy} /></div>
            <MicError rec={rec} />
            <form className="stack" onSubmit={(e) => { e.preventDefault(); find(text); }}>
              <div className="field">
                <label htmlFor="ate">{t("food.inputLabel")}</label>
                <textarea id="ate" className="input" maxLength={500} placeholder={t("food.placeholder")} value={text}
                          onChange={(e) => setText(e.target.value)} />
              </div>
              <button className="btn btn--primary btn--block" disabled={busy || !text.trim()}>{t("food.find")}</button>
            </form>
          </>
        )}
        <div aria-live="polite">
          {busy && <p className="soft">{transcribe.isPending ? t("food.hearing") : t("food.finding")}</p>}
          {add.isSuccess && items.length === 0 && <p>{t("food.saved")}</p>}
        </div>
        {transcribe.isError && !busy && (
          <ErrorState error={transcribe.error} onRetry={rec.blob ? () => hear(rec.blob!) : undefined} />
        )}
        {parse.isError && !busy && <ErrorState error={parse.error} onRetry={() => find(text)} />}
        <FoodSearch onPick={pick} />
      </section>

      {(items.length > 0 || missing.length > 0) && (
        <section className="card" ref={review} tabIndex={-1} aria-labelledby="review">
          <h2 className="h3" id="review">{t("food.review")}</h2>
          <div className="days" role="group" aria-label={t("food.meal")}>
            {MEALS.map((m) => (
              <button key={m} type="button" className="day" aria-pressed={meal === m} onClick={() => setMeal(m)}>{t(`meals.${m}`)}</button>
            ))}
          </div>
          <ul className="list">
            {items.map((i, n) => {
              const p = preview(i.food, amounts[n] ?? 0, i.unit);
              return (
                <li key={i.key} className="stack edit">
                  <div className="spread nowrap">
                    <strong>{i.food.name}</strong>
                    <button type="button" className="icon-btn" aria-label={`${t("common.remove")}: ${i.food.name}`}
                            onClick={() => setItems(items.filter((x) => x.key !== i.key))}>
                      <Trash2 size={18} aria-hidden="true" />
                    </button>
                  </div>
                  <Amount id={`d${i.key}`} quantity={i.quantity} unit={i.unit} units={i.food.units.map((u) => u.unit)}
                          onChange={(quantity, unit) => update(i.key, (x) => ({ ...x, quantity, unit }))} />
                  <div><MacroLine n={p.nutrition} /> <span className="small soft">· {t("food.grams", { n: num(p.grams) })}</span></div>
                  {i.alternatives.length > 0 && (
                    <div className="field">
                      <label htmlFor={`swap${i.key}`}>{t("food.swap")}</label>
                      <select id={`swap${i.key}`} className="input" value={i.food.id} onChange={(e) => update(i.key, (x) => swap(x, e.target.value))}>
                        {[i.food, ...i.alternatives].map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                      </select>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          {missing.map((name) => (
            <div key={name} className="stack edit">
              <p>{t("food.notFound", { name })}</p>
              <FoodSearch initial={name} onPick={(f) => { pick(f); setMissing((old) => old.filter((x) => x !== name)); }} />
              <button type="button" className="btn btn--ghost" onClick={() => setMissing(missing.filter((x) => x !== name))}>{t("common.skip")}</button>
            </div>
          ))}
          <p className="small soft">{t("food.estimates")}</p>
          {add.isError && <ErrorState error={add.error} />}
          <button type="button" className="btn btn--primary btn--block" onClick={save}
                  disabled={add.isPending || items.length === 0 || items.length > 20 || amounts.includes(null)}>{t("food.saveAll")}</button>
          <button type="button" className="btn btn--ghost" disabled={add.isPending}
                  onClick={() => { setItems([]); setMissing([]); }}>{t("food.discard")}</button>
        </section>
      )}
    </div>
  );
}
