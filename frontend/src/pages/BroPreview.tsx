// Development only (/dev/bro): every Bro state at every size, to review the character.
// Not included in production builds.

import { Bro, type BroState } from "../components/Bro";
import { useI18n } from "../i18n";

const STATES: BroState[] = ["idle", "listening", "thinking", "talking", "celebrating", "concerned"];

export default function BroPreview() {
  const { t } = useI18n();
  return (
    <main className="page" style={{ maxWidth: 1000 }}>
      <h1>{t("dev.broStates")}</h1>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 16 }}>
        {STATES.map((s) => (
          <section key={s} className="card">
            <h2 className="num" style={{ fontSize: 20 }}>{s}</h2>
            <div className="row" style={{ alignItems: "flex-end" }}>
              <Bro state={s} size={200} />
            </div>
            <div className="row" style={{ alignItems: "flex-end" }}>
              <Bro state={s} size={96} />
              <Bro state={s} size={48} />
            </div>
          </section>
        ))}
      </div>
    </main>
  );
}
