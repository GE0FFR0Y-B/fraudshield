import { ReactNode, useEffect, useRef, useState } from 'react';
import { ApiError } from '../services/api';
import { useI18n } from '../i18n';

export const LEVEL_ICON: Record<string, string> = { low: '●', moderate: '▲', high: '◆', critical: '⬣' };

export function RiskBadge({ level }: { level?: string | null }) {
  const { t } = useI18n();
  if (!level) return <span className="muted">—</span>;
  return <span className={`badge lvl-${level}`}><span aria-hidden="true">{LEVEL_ICON[level]}</span> {t(`level.${level}`)}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  return <span className={`badge st-${status}`}>{t(`status.${status}`)}</span>;
}

export function ScoreChip({ score, level }: { score?: number | null; level?: string | null }) {
  if (score === null || score === undefined) return <span className="muted">—</span>;
  return <span className={`score-chip lvl-${level}`}>{Math.round(score)}</span>;
}

export function errorText(t: (k: string, p?: any) => string, e: unknown): string {
  if (e instanceof ApiError) {
    const key = `error.${e.code}`;
    const base = t(key, e.params);
    if (base === key) return t('error.generic') + (e.code ? ` (${e.code})` : '');
    if (e.code === 'password_policy' && Array.isArray(e.params?.rules)) return `${base} ${e.params.rules.map((r: string) => t(`error.${r}`)).join(' ')}`;
    if (e.code === 'missing_columns' && e.params?.columns) return `${base} ${e.params.columns.join(', ')}`;
    return base;
  }
  return t('error.generic');
}

export function Loading() {
  const { t } = useI18n();
  return <div className="state" role="status"><span className="spinner" aria-hidden="true" /> {t('common.loading')}</div>;
}
export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n();
  return (
    <div className="state state-error" role="alert">
      <strong>{errorText(t, error)}</strong>
      {onRetry && <button className="btn" onClick={onRetry}>{t('common.retry')}</button>}
    </div>
  );
}
export function Empty({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return <div className="state"><strong>{title}</strong>{hint && <span className="muted">{hint}</span>}{action}</div>;
}

export function Pagination({ page, pages, total, onPage }: { page: number; pages: number; total: number; onPage: (p: number) => void }) {
  const { t, locale } = useI18n();
  return (
    <nav className="pager" aria-label="pagination">
      <span className="muted">{t('common.total', { n: new Intl.NumberFormat(locale).format(total) })}</span>
      <div>
        <button className="btn" disabled={page <= 1} onClick={() => onPage(page - 1)}>{t('common.prev')}</button>
        <span className="pager-info">{t('common.page_of', { page, pages })}</span>
        <button className="btn" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t('common.next')}</button>
      </div>
    </nav>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return <label className="field"><span>{label}</span>{children}{hint && <small className="muted">{hint}</small>}</label>;
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const { t } = useI18n();
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>('input,select,textarea,button')?.focus();
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', esc);
    return () => { window.removeEventListener('keydown', esc); prev?.focus(); };
  }, [onClose]);
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <header><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label={t('common.close')}>×</button></header>
        {children}
      </div>
    </div>
  );
}

export function useToast() {
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => { if (msg) { const id = setTimeout(() => setMsg(null), 4000); return () => clearTimeout(id); } }, [msg]);
  const node = msg ? <div className="toast" role="status">{msg}</div> : null;
  return { toast: setMsg, node };
}

/** Récupération de données avec états chargement / erreur et rechargement. */
export function useFetch<T>(fn: () => Promise<T>, deps: any[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn().then((d) => { if (alive) { setData(d); setError(null); } })
      .catch((e) => alive && setError(e))
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: () => setTick((x) => x + 1) };
}

export function ScoreDial({ score, level, thresholds = { moderate: 30, high: 60, critical: 80 } }: { score: number; level: string; thresholds?: Record<string, number> }) {
  const { t } = useI18n();
  const R = 54, C = 2 * Math.PI * R, arc = 0.75; // cadran de 270°
  const pos = (v: number) => (v / 100) * arc * C;
  const ticks = [thresholds.moderate, thresholds.high, thresholds.critical];
  const pt = (v: number, r: number) => {
    const a = (135 + 270 * (v / 100)) * (Math.PI / 180);
    return [70 + r * Math.cos(a), 70 + r * Math.sin(a)];
  };
  return (
    <figure className="dial" aria-label={`${t('alert.score')}: ${Math.round(score)} / 100 — ${t(`level.${level}`)}`}>
      <svg viewBox="0 0 140 140" role="img" aria-hidden="true">
        <circle cx="70" cy="70" r={R} className="dial-track" strokeDasharray={`${arc * C} ${C}`} transform="rotate(135 70 70)" />
        <circle cx="70" cy="70" r={R} className={`dial-val lvl-stroke-${level}`} strokeDasharray={`${pos(score)} ${C}`} transform="rotate(135 70 70)" />
        {ticks.map((v) => { const [x1, y1] = pt(v, R - 9), [x2, y2] = pt(v, R + 9); return <line key={v} x1={x1} y1={y1} x2={x2} y2={y2} className="dial-tick" />; })}
        <text x="70" y="72" textAnchor="middle" className="dial-num">{Math.round(score)}</text>
        <text x="70" y="92" textAnchor="middle" className="dial-sub">/ 100</text>
      </svg>
      <figcaption><RiskBadge level={level} /></figcaption>
    </figure>
  );
}
