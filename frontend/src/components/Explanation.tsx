import { useI18n } from '../i18n';
import { fmtNum } from './format';

/** Explication prudente d'un score : règles déclenchées + facteurs du modèle (jamais une preuve). */
export function Explanation({ score }: { score: any }) {
  const { t, lang, locale } = useI18n();
  const ex = score?.explanation;
  if (!ex) return null;
  const agg = ex.aggregation;
  const fv = (f: any) => (typeof f.value === 'string' ? t(`${f.feature === 'channel' ? 'channel' : 'merchant'}.${f.value}`) : fmtNum(f.value, locale, 2));
  const fmtDetail = (d: Record<string, any>) => Object.entries(d).map(([k, v]) => `${t(`detail.${k}`)}: ${typeof v === 'number' ? fmtNum(v, locale, 1) : v}`).join(' · ');
  const maxC = Math.max(0.01, ...(ex.ml?.factors ?? []).map((f: any) => f.contribution));
  return (
    <div>
      <p className="muted" style={{ marginTop: 0 }}>
        {t('expl.aggregation', { rules: agg.rules_score, ml: agg.ml_score ?? t('common.na'), final: Math.round(score.score) })}
        {' '}<small>({t('expl.formula')}: <code>{agg.formula}</code>)</small>
      </p>
      <h3>{t('expl.rules')}</h3>
      {ex.rules.length === 0 && <p className="muted">{t('expl.no_rules')}</p>}
      {ex.rules.map((r: any) => (
        <div className="rule-hit" key={r.code}>
          <b>{r.name?.[lang] ?? r.code}</b> <span className="badge">+{r.weight}</span> <small className="mono muted">{r.code}</small>
          {Object.keys(r.detail || {}).length > 0 && <div className="muted"><small>{fmtDetail(r.detail)}</small></div>}
        </div>
      ))}
      <h3 style={{ marginTop: '1rem' }}>{t('expl.ml')}{ex.ml?.model_version && <small className="muted"> — {ex.ml.model_version}</small>}</h3>
      {ex.ml?.score === null || ex.ml?.score === undefined ? <p className="muted">{t('expl.no_ml')}</p> : (
        <>
          {ex.ml.factors.length === 0 && <p className="muted">{t('expl.no_factors')}</p>}
          {ex.ml.factors.map((f: any) => (
            <div className="factor" key={f.feature}>
              <span>{t(`feature.${f.feature}`)} <small className="muted">({fv(f)})</small></span>
              <div className="bar"><i style={{ width: `${(f.contribution / maxC) * 100}%` }} /></div>
              <span className="mono">+{Math.round(f.contribution * 100)}</span>
            </div>
          ))}
          <small className="muted">{t('expl.ml_hint')}</small>
        </>
      )}
      <p className="banner" style={{ marginTop: '1rem' }}>{t('app.disclaimer')}</p>
    </div>
  );
}
