// Loading, empty, error and offline states. Calm placeholders, never a page-blocking spinner.

import { useEffect, useState } from "react";
import { WifiOff } from "lucide-react";
import { canRetry } from "../api/client";
import { useI18n } from "../i18n";

export function Placeholder({ height = 96 }: { height?: number }) {
  return <div className="placeholder" style={{ height }} aria-hidden="true" />;
}

export function PageLoading() {
  const { t } = useI18n();
  return (
    <div className="stack-lg" aria-busy="true">
      <span className="visually-hidden" role="status">{t("common.loading")}</span>
      <Placeholder height={40} />
      <Placeholder height={140} />
      <Placeholder height={100} />
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t, errorText } = useI18n();
  return (
    <div className="notice notice--error" role="alert">
      <div className="stack">
        <p>{errorText(error)}</p>
        {onRetry && canRetry(error) && (
          <button className="btn" type="button" onClick={onRetry}>{t("common.tryAgain")}</button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({ text }: { text: string }) {
  return <div className="notice"><p className="soft">{text}</p></div>;
}

export function useOnline(): boolean {
  const [online, setOnline] = useState(() => (typeof navigator === "undefined" ? true : navigator.onLine));
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  return online;
}

export function OfflineBanner() {
  const online = useOnline();
  const { t } = useI18n();
  return (
    <div aria-live="polite">
      {!online && (
        <div className="notice" style={{ margin: "var(--space-3) var(--page-pad) 0" }}>
          <WifiOff size={20} aria-hidden="true" />
          <p>{t("states.offline")}</p>
        </div>
      )}
    </div>
  );
}

export function SampleDataTag() {
  const { t } = useI18n();
  return <span className="tag">{t("app.sampleData")}</span>;
}
