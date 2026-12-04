import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { fmtDate, fmtMoney, fmtNum, fmtPct, isoDaysAgo } from '../components/format';
import { Empty, ErrorBox, Field, Loading, Pagination, RiskBadge, ScoreChip, StatusBadge, errorText, useFetch, useToast } from '../components/ui';
import { useI18n } from '../i18n';
import { api, download } from '../services/api';

export const ForbiddenPage = () => { const { t } = useI18n(); return <Empty title={t('error.forbidden_title')} hint={t('error.forbidden')} action={<Link className="btn" to="/">{t('nav.dashboard')}</Link>} />; };
export const NotFoundPage = () => { const { t } = useI18n(); return <Empty title={t('error.not_found_title')} hint={t('error.not_found')} action={<Link className="btn" to="/">{t('nav.dashboard')}</Link>} />; };

export function InvestigationsPage() {
  const { t, locale } = useI18n();
  const nav = useNavigate();
  const [tab, setTab] = useState<'progress' | 'done'>('progress');
  const [page, setPage] = useState(1);
  const [concl, setConcl] = useState('');
  const prog = useFetch<any>(() => (tab === 'progress' ? api('/alerts', { params: { status: ['assigned', 'in_progress', 'pending'], sort: 'due_at', order: 'asc', page, page_size: 20 } }) : Promise.resolve(null)), [tab, page]);
  const done = useFetch<any>(() => (tab === 'done' ? api('/investigations', { params: { conclusion: concl, page, page_size: 20 } }) : Promise.resolve(null)), [tab, page, concl]);
  const cur = tab === 'progress' ? prog : done;
  return (
    <>
      <div className="page-head"><div><h1>{t('inv.title')}</h1><p className="muted">{t('inv.subtitle')}</p></div></div>
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === 'progress'} className={tab === 'progress' ? 'on' : ''} onClick={() => { setTab('progress'); setPage(1); }}>{t('inv.in_progress')}</button>
        <button role="tab" aria-selected={tab === 'done'} className={tab === 'done' ? 'on' : ''} onClick={() => { setTab('done'); setPage(1); }}>{t('inv.concluded')}</button>
      </div>
      {tab === 'done' && <div className="filters"><Field label={t('alert.conclusion')}><select value={concl} onChange={(e) => { setConcl(e.target.value); setPage(1); }}><option value="">{t('common.all')}</option><option value="confirmed">{t('conclusion.confirmed')}</option><option value="not_confirmed">{t('conclusion.not_confirmed')}</option></select></Field></div>}
      {cur.loading && !cur.data ? <Loading /> : cur.error ? <ErrorBox error={cur.error} onRetry={cur.reload} /> : !cur.data || cur.data.items.length === 0 ? <Empty title={t('inv.empty')} /> : (
        <>
          <div className="table-wrap"><table>
            {tab === 'progress' ? (
              <><thead><tr><th>{t('alert.score')}</th><th>{t('tx.id')}</th><th>{t('tx.status')}</th><th>{t('alerts.assignee')}</th><th>{t('alerts.due')}</th></tr></thead>
                <tbody>{cur.data.items.map((a: any) => <tr key={a.id} className="click" onClick={() => nav(`/alerts/${a.id}`)}><td><ScoreChip score={a.score} level={a.risk_level} /></td><td className="mono">{a.transaction.external_id}</td><td><StatusBadge status={a.status} /></td><td>{a.assigned_to?.name ?? '—'}</td><td className={a.is_overdue ? 'overdue' : ''}>{fmtDate(a.due_at, locale)}</td></tr>)}</tbody></>
            ) : (
              <><thead><tr><th>{t('tx.date')}</th><th>{t('tx.id')}</th><th>{t('alert.conclusion')}</th><th>{t('alert.reason')}</th><th>{t('inv.author')}</th><th>{t('inv.validated')}</th></tr></thead>
                <tbody>{cur.data.items.map((i: any) => <tr key={i.id} className="click" onClick={() => nav(`/alerts/${i.alert_id}`)}><td>{fmtDate(i.created_at, locale)}</td><td className="mono">{i.transaction_external_id}</td><td><span className={`badge st-${i.conclusion}`}>{t(`conclusion.${i.conclusion}`)}</span></td><td style={{ whiteSpace: 'normal', maxWidth: 360 }}>{i.closure_reason}</td><td>{i.author?.name}</td><td>{i.validated_at ? fmtDate(i.validated_at, locale) : '—'}</td></tr>)}</tbody></>
            )}
          </table></div>
          <Pagination page={cur.data.page} pages={cur.data.pages} total={cur.data.total} onPage={setPage} />
        </>
      )}
    </>
  );
}

export function ReportsPage() {
  const { t, lang, locale } = useI18n();
  const { can } = useAuth();
  const { toast, node } = useToast();
  const [days, setDays] = useState(30);
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const from = isoDaysAgo(days);
  const { data, error, loading, reload } = useFetch<any>(() => api('/dashboard/summary', { params: { date_from: from } }), [days]);
  const dl = async (path: string, params: any, file: string) => { try { await download(path, params, file); toast(t('rep.downloaded')); } catch (e) { toast(errorText(t, e)); } };
  const day = new Date().toISOString().slice(0, 10);
  return (
    <>
      <div className="page-head"><div><h1>{t('rep.title')}</h1><p className="muted">{t('rep.subtitle')}</p></div></div>
      <div className="filters card">
        <Field label={t('common.period')}><select value={days} onChange={(e) => setDays(+e.target.value)}>{[7, 30, 90, 365].map((d) => <option key={d} value={d}>{t('common.last_days', { n: d })}</option>)}</select></Field>
        <Field label={t('tx.status')}><select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">{t('common.all')}</option>{['new', 'assigned', 'in_progress', 'pending', 'confirmed', 'not_confirmed', 'closed'].map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}</select></Field>
        <Field label={t('alerts.priority')}><select value={priority} onChange={(e) => setPriority(e.target.value)}><option value="">{t('common.all')}</option><option value="high">{t('level.high')}</option><option value="critical">{t('level.critical')}</option></select></Field>
      </div>
      <div className="row-actions" style={{ marginBottom: '1rem' }}>
        <button className="btn primary" onClick={() => dl('/reports/summary.pdf', { lang, date_from: from }, `fraudshield_report_${day}.pdf`)}>{t('rep.pdf')}</button>
        <button className="btn" onClick={() => dl('/reports/alerts.csv', { date_from: from, status: status || undefined, priority }, `fraudshield_alerts_${day}.csv`)}>{t('rep.csv_alerts')}</button>
        {can('audit:read') && <button className="btn" onClick={() => dl('/reports/audit.csv', {}, `fraudshield_audit_${day}.csv`)}>{t('rep.csv_audit')}</button>}
      </div>
      <p className="muted"><small>{t('rep.filters_hint')}</small></p>
      {loading && !data ? <Loading /> : error ? <ErrorBox error={error} onRetry={reload} /> : (
        <section className="card"><h2>{t('rep.preview')}</h2>
          <dl className="kv">
            <dt>{t('dash.tx')}</dt><dd>{fmtNum(data.kpis.transactions, locale)}</dd><dt>{t('dash.alerts')}</dt><dd>{fmtNum(data.kpis.alerts, locale)}</dd>
            <dt>{t('dash.treatment')}</dt><dd>{fmtPct(data.kpis.treatment_rate, locale, 0)}</dd><dt>{t('dash.fpr')}</dt><dd>{fmtPct(data.decisions.false_positive_rate, locale, 0)}</dd>
          </dl>
        </section>
      )}
      {node}
    </>
  );
}

export function ProfilePage() {
  const { t } = useI18n();
  const { user, refreshUser } = useAuth();
  const { toast, node } = useToast();
  const [name, setName] = useState(user?.name ?? '');
  const [cur, setCur] = useState('');
  const [pw, setPw] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const saveName = async (e: FormEvent) => { e.preventDefault(); try { await api('/auth/me', { method: 'PATCH', body: { name } }); await refreshUser(); toast(t('common.saved')); } catch (x) { setErr(errorText(t, x)); } };
  const savePw = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    try { await api('/auth/change-password', { method: 'POST', body: { current_password: cur, new_password: pw } }); setCur(''); setPw(''); toast(t('profile.pw_changed')); } catch (x) { setErr(errorText(t, x)); }
  };
  return (
    <>
      <div className="page-head"><div><h1>{t('profile.title')}</h1><p className="muted">{user?.email} · {user?.roles.map((r) => t(`role.${r}`)).join(', ')}</p></div></div>
      {err && <div className="banner err" role="alert">{err}</div>}
      <div className="grid g2">
        <form className="card form" onSubmit={saveName}><h2>{t('profile.identity')}</h2>
          <Field label={t('users.name')}><input value={name} onChange={(e) => setName(e.target.value)} required /></Field>
          <p className="muted">{t('profile.lang_hint')}</p><div><button className="btn primary">{t('common.save')}</button></div></form>
        <form className="card form" onSubmit={savePw}><h2>{t('profile.password')}</h2>
          <Field label={t('profile.current_password')}><input type="password" autoComplete="current-password" value={cur} onChange={(e) => setCur(e.target.value)} required /></Field>
          <Field label={t('profile.new_password')} hint={t('password.rules')}><input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} required /></Field>
          <div><button className="btn primary">{t('profile.change')}</button></div></form>
      </div>
      <section className="card"><h2>{t('profile.permissions')}</h2><p className="mono muted">{user?.permissions.join(' · ')}</p></section>
      {node}
    </>
  );
}
