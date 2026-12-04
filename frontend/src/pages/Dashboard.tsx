import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { fmtDate, fmtMoney, fmtNum, fmtPct, isoDaysAgo } from '../components/format';
import { ErrorBox, Loading, RiskBadge, ScoreChip, StatusBadge, useFetch } from '../components/ui';
import { useI18n } from '../i18n';
import { api } from '../services/api';

const COLORS: Record<string, string> = { low: '#2f7d5b', moderate: '#9a7200', high: '#c4521a', critical: '#a8173f' };

export function DashboardPage() {
  const { t, locale } = useI18n();
  const [days, setDays] = useState(30);
  const { data, error, loading, reload } = useFetch<any>(() => api('/dashboard/summary', { params: { date_from: isoDaysAgo(days) } }), [days]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!data) return null;
  const k = data.kpis, live = data.model_performance.live, am = data.model_performance.active_model;
  const levelData = Object.entries(data.levels).map(([l, n]) => ({ name: t(`level.${l}`), key: l, n }));
  const statusData = Object.entries(data.alerts_by_status).filter(([, n]: any) => n > 0);
  const maxStatus = Math.max(1, ...statusData.map(([, n]: any) => n));
  const channels = Object.entries(data.alerts_by_channel);
  const maxCh = Math.max(1, ...channels.map(([, n]: any) => n));
  return (
    <>
      <div className="page-head">
        <div><h1>{t('dash.title')}</h1><p className="muted">{t('dash.subtitle')}</p></div>
        <label className="field"><span>{t('common.period')}</span>
          <select value={days} onChange={(e) => setDays(+e.target.value)}>
            {[7, 30, 90].map((d) => <option key={d} value={d}>{t('common.last_days', { n: d })}</option>)}
          </select>
        </label>
      </div>
      <div className="kpis" aria-label={t('dash.kpis')}>
        <div className="kpi"><b>{fmtNum(k.transactions, locale)}</b><span>{t('dash.tx')}</span></div>
        <div className="kpi"><b>{fmtNum(k.alerts, locale)}</b><span>{t('dash.alerts')}</span></div>
        <div className="kpi"><b>{fmtPct(k.alert_rate, locale, 2)}</b><span>{t('dash.alert_rate')}</span></div>
        <div className="kpi"><b>{fmtNum(k.open_alerts, locale)}</b><span>{t('dash.open')}</span></div>
        <div className={`kpi ${k.overdue_alerts ? 'warn' : ''}`}><b>{fmtNum(k.overdue_alerts, locale)}</b><span>{t('dash.overdue')}</span></div>
        <div className="kpi"><b>{fmtPct(k.treatment_rate, locale, 0)}</b><span>{t('dash.treatment')}</span></div>
        <div className="kpi"><b>{k.avg_takeover_hours ?? '—'}{k.avg_takeover_hours != null && ' h'}</b><span>{t('dash.takeover')}</span></div>
        <div className="kpi"><b>{k.avg_closure_hours ?? '—'}{k.avg_closure_hours != null && ' h'}</b><span>{t('dash.closure')}</span></div>
      </div>

      <div className="grid g-main">
        <section className="card">
          <h2>{t('dash.trend')}</h2>
          <div className="chart-box" role="img" aria-label={t('dash.trend')}>
            <ResponsiveContainer>
              <ComposedChart data={data.timeline.map((d: any) => ({ ...d, label: d.date.slice(5) }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e9ec" />
                <XAxis dataKey="label" fontSize={11} /><YAxis yAxisId="a" fontSize={11} allowDecimals={false} /><YAxis yAxisId="t" orientation="right" fontSize={11} />
                <Tooltip /><Legend />
                <Bar yAxisId="a" dataKey="alerts" name={t('dash.alerts')} fill="#c4521a" />
                <Bar yAxisId="a" dataKey="closed" name={t('dash.closed')} fill="#2f7d5b" />
                <Line yAxisId="t" dataKey="transactions" name={t('dash.tx')} stroke="#0e5a6b" dot={false} strokeWidth={2} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </section>
        <section className="card">
          <h2>{t('dash.levels')}</h2>
          <div className="chart-box">
            <ResponsiveContainer>
              <BarChart data={levelData} layout="vertical" margin={{ left: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e9ec" horizontal={false} />
                <XAxis type="number" fontSize={11} scale="sqrt" /><YAxis dataKey="name" type="category" fontSize={12} width={70} /><Tooltip />
                <Bar dataKey="n" name={t('common.count')}>{levelData.map((d) => <Cell key={d.key} fill={COLORS[d.key]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <small className="muted">{t('dash.levels_hint')}</small>
        </section>
      </div>

      <div className="grid g3">
        <section className="card bars">
          <h2>{t('dash.by_status')}</h2>
          {statusData.length === 0 && <span className="muted">{t('common.none')}</span>}
          {statusData.map(([s, n]: any) => (
            <div className="row" key={s}><StatusBadge status={s} /><div className="bar"><i style={{ width: `${(n / maxStatus) * 100}%` }} /></div><b>{n}</b></div>
          ))}
        </section>
        <section className="card bars">
          <h2>{t('dash.by_channel')}</h2>
          {channels.length === 0 && <span className="muted">{t('common.none')}</span>}
          {channels.map(([c, n]: any) => (
            <div className="row" key={c}><span>{t(`channel.${c}`)}</span><div className="bar"><i style={{ width: `${(n / maxCh) * 100}%` }} /></div><b>{n}</b></div>
          ))}
        </section>
        <section className="card">
          <h2>{t('dash.decisions')}</h2>
          <dl className="kv">
            <dt>{t('conclusion.confirmed')}</dt><dd>{data.decisions.confirmed}</dd>
            <dt>{t('conclusion.not_confirmed')}</dt><dd>{data.decisions.not_confirmed}</dd>
            <dt>{t('dash.fpr')}</dt><dd>{fmtPct(data.decisions.false_positive_rate, locale, 0)}</dd>
          </dl>
          <small className="muted">{t('dash.fpr_hint')}</small>
        </section>
      </div>

      <div className="grid g2">
        <section className="card">
          <h2>{t('dash.model')}{am && <small className="muted"> — {am.version} ({am.selected_model})</small>}</h2>
          {!live ? <span className="muted">{t('dash.no_labels')}</span> : (
            <>
              <dl className="kv">
                <dt>{t('ml.precision')}</dt><dd>{fmtPct(live.precision, locale)}</dd>
                <dt>{t('ml.recall')}</dt><dd>{fmtPct(live.recall, locale)}</dd>
                <dt>F1</dt><dd>{fmtPct(live.f1, locale)}</dd>
                <dt>PR-AUC</dt><dd>{live.pr_auc ?? '—'}</dd>
                <dt>{t('ml.confusion')}</dt><dd className="mono">TP {live.confusion_matrix.tp} · FP {live.confusion_matrix.fp} · FN {live.confusion_matrix.fn} · TN {live.confusion_matrix.tn}</dd>
              </dl>
              <small className="muted">{t('dash.model_hint', { n: live.labeled, thr: live.threshold })}</small>
            </>
          )}
        </section>
        <section className="card">
          <h2>{t('dash.priority')}</h2>
          {data.top_alerts.length === 0 ? <span className="muted">{t('dash.no_open')}</span> : (
            <div className="table-wrap"><table><tbody>
              {data.top_alerts.map((a: any) => (
                <tr key={a.id}>
                  <td><ScoreChip score={a.score} level={a.score >= 80 ? 'critical' : 'high'} /></td>
                  <td><Link to={`/alerts/${a.id}`} className="mono">{a.external_id}</Link></td>
                  <td className="num">{fmtMoney(a.amount, a.currency, locale)}</td><td><StatusBadge status={a.status} /></td>
                </tr>))}
            </tbody></table></div>
          )}
        </section>
      </div>

      {data.recent_activity && (
        <section className="card">
          <h2>{t('dash.activity')}</h2>
          <ul className="timeline">
            {data.recent_activity.map((r: any) => <li key={r.id}><b>{t(`action.${r.action}`)}</b> — <span className="muted">{r.actor} · {fmtDate(r.created_at, locale)}</span></li>)}
          </ul>
        </section>
      )}
      <p className="muted"><small>{t('app.disclaimer')}</small></p>
    </>
  );
}
