import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import en from "../locales/en.json";
import ru from "../locales/ru.json";
import uz from "../locales/uz.json";
import { setApiLanguage } from "../services/api";
import { initialLanguage } from "../services/telegram";

const catalogs: Record<string, unknown> = { uz, ru, en };
export const LANGUAGES = [
  { code: "uz", label: "🇺🇿 O‘zbekcha" },
  { code: "ru", label: "🇷🇺 Русский" },
  { code: "en", label: "🇬🇧 English" },
];

function lookup(catalog: unknown, key: string): string | undefined {
  let node: unknown = catalog;
  for (const part of key.split(".")) {
    if (node && typeof node === "object" && part in (node as Record<string, unknown>)) node = (node as Record<string, unknown>)[part];
    else return undefined;
  }
  return typeof node === "string" ? node : undefined;
}

type T = (key: string, vars?: Record<string, string | number>) => string;
interface I18n { lang: string; setLang: (l: string) => void; t: T }

const Ctx = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState(() => {
    const l = initialLanguage();
    setApiLanguage(l);
    return l;
  });
  const setLang = useCallback((l: string) => {
    setApiLanguage(l);
    setLangState(l);
    document.documentElement.lang = l;
  }, []);
  const t = useCallback<T>(
    (key, vars) => {
      let text = lookup(catalogs[lang], key) ?? lookup(catalogs.en, key) ?? key;
      if (vars) for (const [k, v] of Object.entries(vars)) text = text.split(`{${k}}`).join(String(v));
      return text;
    },
    [lang],
  );
  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n(): I18n {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("I18nProvider missing");
  return ctx;
}
