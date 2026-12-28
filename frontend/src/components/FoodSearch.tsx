import { useEffect, useId, useState } from "react";
import { Plus } from "lucide-react";
import { useFoodSearch } from "../api/queries";
import type { Food } from "../api/types";
import { useI18n } from "../i18n";
import { ErrorState } from "./States";

export function FoodSearch({ initial = "", onPick }: { initial?: string; onPick: (f: Food) => void }) {
  const { t } = useI18n();
  const id = useId();
  const [text, setText] = useState(initial);
  const [q, setQ] = useState(initial.trim());
  useEffect(() => {
    const timer = window.setTimeout(() => setQ(text.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [text]);
  const found = useFoodSearch(q);
  return (
    <div className="stack">
      <div className="field">
        <label htmlFor={id}>{t("food.search")}</label>
        <input id={id} className="input" type="search" maxLength={100} autoComplete="off" placeholder={t("food.searchHint")}
               value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      <div aria-live="polite">
        {q && found.isError && <ErrorState error={found.error} onRetry={() => void found.refetch()} />}
        {q && found.data?.length === 0 && <p className="soft">{t("food.noResults")}</p>}
      </div>
      {q && found.data && found.data.length > 0 && (
        <ul className="list">
          {found.data.map((f) => (
            <li key={f.id}>
              <button type="button" className="list-btn" onClick={() => { onPick(f); setText(""); setQ(""); }}>
                <span>{f.name}</span><Plus size={20} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
