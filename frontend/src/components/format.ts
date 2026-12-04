export const fmtDate = (iso?: string | null, locale = 'fr-FR', withTime = true) =>
  iso ? new Intl.DateTimeFormat(locale, { dateStyle: 'medium', ...(withTime ? { timeStyle: 'short' } : {}) }).format(new Date(iso)) : '—';

export const fmtNum = (n?: number | null, locale = 'fr-FR', digits = 0) =>
  n === null || n === undefined ? '—' : new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(n);

export const fmtMoney = (n: number, cur: string, locale = 'fr-FR') => {
  try {
    return new Intl.NumberFormat(locale, { style: 'currency', currency: cur, maximumFractionDigits: 2 }).format(n);
  } catch {
    return `${fmtNum(n, locale, 2)} ${cur}`;
  }
};

export const fmtPct = (v?: number | null, locale = 'fr-FR', digits = 1) =>
  v === null || v === undefined ? '—' : new Intl.NumberFormat(locale, { style: 'percent', maximumFractionDigits: digits }).format(v);

export const isoDaysAgo = (d: number) => new Date(Date.now() - d * 86400000).toISOString();
