// The old plan, muted, and the new one, highlighted. The change animates once.

import { ArrowDown } from "lucide-react";
import type { PlanCard as Plan } from "../api/types";
import { useI18n } from "../i18n";

export function PlanChange({ before, after }: { before: Plan | null; after: Plan }) {
  const { t } = useI18n();
  const line = (p: Plan) => t("coach.planLine", { min: p.duration_min, place: t(`common.${p.place}`) });
  return (
    <div className="plan">
      {before && (
        <>
          <div className="plan-old">
            <span className="small">{t("coach.before")}</span>
            <s className="num">{line(before)}</s>
            <span className="small">{before.title}</span>
          </div>
          <ArrowDown className="plan-arrow" size={24} aria-hidden="true" />
        </>
      )}
      <div className="plan-new">
        <span className="small">{t("coach.after")}</span>
        <strong className="num">{line(after)}</strong>
        <span>{after.title}</span>
      </div>
    </div>
  );
}
