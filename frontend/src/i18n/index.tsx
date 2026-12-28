// Language files, translation and formatting. All user-visible text comes from here.

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { storage } from "../api/client";
import type { Lang } from "../api/types";
import { ApiError } from "../api/client";
import en from "./en.json";
import hi from "./hi.json";
import bn from "./bn.json";

type Dict = typeof en;
type Leaves<T, P extends string = ""> = {
  [K in keyof T & string]: T[K] extends string ? `${P}${K}` : Leaves<T[K], `${P}${K}.`>;
}[keyof T & string];
export type MessageKey = Leaves<Dict>;

// Typing hi and bn as Dict makes a missing key a build error.
export const dicts: Record<Lang, Dict> = { en, hi, bn };
export const LANGS: Lang[] = ["en", "hi", "bn"];

export function translate(lang: Lang, key: MessageKey, params?: Record<string, string | number>): string {
  const lookup = (d: Dict) => key.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], d);
  const raw = lookup(dicts[lang]) ?? lookup(en);
  let text = typeof raw === "string" ? raw : key;
  if (params) for (const [k, v] of Object.entries(params)) text = text.split(`{${k}}`).join(String(v));
  return text;
}

const locale = (lang: Lang) => `${lang}-IN`;

export interface I18n {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: MessageKey, params?: Record<string, string | number>) => string;
  /** "2026-12-28" → a short date in the user's language, with Western digits. */
  date: (iso: string, opts?: Intl.DateTimeFormatOptions) => string;
  /** "19:00" → a short time in the user's language. */
  time: (hhmm: string) => string;
  /** A timestamp as a short date and time in India. */
  moment: (iso: string) => string;
  num: (n: number, digits?: number) => string;
  errorText: (e: unknown) => string;
}

const LANG_KEY = "gymbro.lang";
const I18nContext = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = storage.get(LANG_KEY);
    return saved === "hi" || saved === "bn" || saved === "en" ? saved : "en";
  });

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    storage.set(LANG_KEY, next);
    setLangState(next);
  }, []);

  const value = useMemo<I18n>(() => {
    const t: I18n["t"] = (key, params) => translate(lang, key, params);
    return {
      lang,
      setLang,
      t,
      date: (iso, opts = { weekday: "short", day: "numeric", month: "short" }) =>
        new Intl.DateTimeFormat(locale(lang), { ...opts, numberingSystem: "latn", timeZone: "UTC" })
          .format(new Date(`${iso}T00:00:00Z`)),
      time: (hhmm) =>
        new Intl.DateTimeFormat(locale(lang), { hour: "numeric", minute: "2-digit", numberingSystem: "latn", timeZone: "UTC" })
          .format(new Date(`2024-01-01T${hhmm}:00Z`)),
      moment: (iso) =>
        new Intl.DateTimeFormat(locale(lang), {
          day: "numeric", month: "short", hour: "numeric", minute: "2-digit", numberingSystem: "latn", timeZone: "Asia/Kolkata",
        }).format(new Date(iso)),
      num: (n, digits = 0) =>
        new Intl.NumberFormat(locale(lang), { numberingSystem: "latn", maximumFractionDigits: digits }).format(n),
      errorText: (e) => {
        const code = e instanceof ApiError ? e.code : "unknown";
        return code in dicts.en.errors ? t(`errors.${code}` as MessageKey) : t("errors.unknown");
      },
    };
  }, [lang, setLang]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18n {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n outside I18nProvider");
  return ctx;
}
