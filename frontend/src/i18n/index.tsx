import { createContext, ReactNode, useCallback, useContext, useMemo, useState } from 'react';
import { en } from './en';
import { fr } from './fr';

export type Lang = 'fr' | 'en';
export const LANGS: Lang[] = ['fr', 'en'];
const DICTS: Record<Lang, Record<string, string>> = { fr, en };
const STORE = 'fs_lang';

export function detectLang(): Lang {
  try {
    const saved = localStorage.getItem(STORE);
    if (saved === 'fr' || saved === 'en') return saved;
  } catch { /* stockage indisponible */ }
  return typeof navigator !== 'undefined' && navigator.language?.toLowerCase().startsWith('en') ? 'en' : 'fr';
}

export function translate(lang: Lang, key: string, params?: Record<string, any>): string {
  let s = DICTS[lang][key] ?? DICTS.fr[key] ?? key;
  if (params) s = s.replace(/\{(\w+)\}/g, (_, k) => (params[k] !== undefined ? String(params[k]) : `{${k}}`));
  return s;
}

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (k: string, p?: Record<string, any>) => string; locale: string };
const I18nContext = createContext<Ctx | null>(null);

export function I18nProvider({ children, initial, onChange }: { children: ReactNode; initial?: Lang; onChange?: (l: Lang) => void }) {
  const [lang, setLangState] = useState<Lang>(initial ?? detectLang());
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    try { localStorage.setItem(STORE, l); } catch { /* ignore */ }
    document.documentElement.lang = l;
    onChange?.(l);
  }, [onChange]);
  const value = useMemo<Ctx>(() => ({ lang, setLang, locale: lang === 'fr' ? 'fr-FR' : 'en-GB', t: (k, p) => translate(lang, k, p) }), [lang, setLang]);
  if (typeof document !== 'undefined') document.documentElement.lang = lang;
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): Ctx {
  const c = useContext(I18nContext);
  if (!c) throw new Error('useI18n must be used inside <I18nProvider>');
  return c;
}

export const hasStoredLang = () => { try { return !!localStorage.getItem(STORE); } catch { return false; } };
