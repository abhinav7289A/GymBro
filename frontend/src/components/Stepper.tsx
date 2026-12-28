import { Minus, Plus } from "lucide-react";
import { useI18n } from "../i18n";

interface Props { label: string; value: number; step: number; min: number; max: number; onChange: (n: number) => void }

export function Stepper({ label, value, step, min, max, onChange }: Props) {
  const { t, num } = useI18n();
  const set = (n: number) => onChange(Math.min(max, Math.max(min, Math.round(n * 100) / 100)));
  return (
    <div className="stepper" role="group" aria-label={label}>
      <span className="small soft">{label}</span>
      <div className="stepper-row">
        <button type="button" className="icon-btn icon-btn--big" aria-label={t("workout.less", { name: label })}
                disabled={value <= min} onClick={() => set(value - step)}><Minus size={24} aria-hidden="true" /></button>
        <output className="num stepper-value" aria-live="polite">{num(value, 2)}</output>
        <button type="button" className="icon-btn icon-btn--big" aria-label={t("workout.more", { name: label })}
                disabled={value >= max} onClick={() => set(value + step)}><Plus size={24} aria-hidden="true" /></button>
      </div>
    </div>
  );
}
