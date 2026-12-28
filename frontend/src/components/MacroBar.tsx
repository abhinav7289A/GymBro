import type { Nutrition } from "../api/types";
import { useI18n } from "../i18n";

type Key = keyof Nutrition;
const KEYS: Key[] = ["kcal", "protein", "carbs", "fat", "fibre"];

function MacroBar({ name, value, target }: { name: Key; value: number; target: number | null }) {
  const { t, num } = useI18n();
  const unit = name === "kcal" ? t("macros.unitKcal") : t("macros.unitG");
  const v = num(value);
  return (
    <div className={`macro macro--${name}`}>
      <div className="macro-line">
        <span className="macro-name"><span className="dot" aria-hidden="true" />{t(`macros.${name}`)}</span>
        <span className="num">{target === null ? v : t("macros.of", { value: v, target: num(target) })} {unit}</span>
      </div>
      {target !== null && (
        <div className="bar" aria-hidden="true">
          <span style={{ width: `${target > 0 ? Math.min(100, (value / target) * 100) : 0}%` }} />
        </div>
      )}
    </div>
  );
}

export function Macros({ values, targets }: { values: Nutrition; targets: Nutrition | null }) {
  return (
    <div className="stack">
      {KEYS.map((k) => <MacroBar key={k} name={k} value={values[k]} target={targets ? targets[k] : null} />)}
    </div>
  );
}

/** One short line, for a single food. */
export function MacroLine({ n }: { n: Nutrition }) {
  const { t, num } = useI18n();
  return (
    <span className="small soft">
      {num(n.kcal)} {t("macros.unitKcal")} · {t("macros.protein")} {num(n.protein, 1)} {t("macros.unitG")}
    </span>
  );
}
