import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { Explanation } from '../components/Explanation';
import { fmtDate, fmtMoney } from '../components/format';
import { Empty, ErrorBox, Field, Loading, Modal, Pagination, RiskBadge, ScoreChip, ScoreDial, StatusBadge, errorText, useFetch, useToast } from '../components/ui';
import { useI18n } from '../i18n';
import { api } from '../services/api';

const STATUSES = ['new', 'assigned', 'in_progress', 'pending', 'confirmed', 'not_confirmed', 'closed'];
const OPEN = ['new', 'assigned', 'in_progress', 'pending'];

export function AlertsPage() {
  const { t, locale } = useI18n();
  const { can } = useAuth();
  const nav = useNavigate();
  const { toast, node } = useToast();
  const [f, setF] = useState<any>({ view: 'open', priority: '', assigned: '', q: '', overdue: false });
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState({ by: 'score', order: 'desc' });
  const statuses = f.view === 'open' ? OPEN : f.view === 'concluded' ? ['confirmed', 'not_confirmed'] : f.view === 'closed' ? ['closed'] : undefined;
  const { data, error, loading, reload } = useFetch<any>(() => api('/alerts', {
    params: { status: statuses, priority: f.priority, assigned: f.assigned, q: f.q, overdue: f.overdue || undefined, sort: sort.by, order: sort.order, page, page_size: 20 },
  }), [f, page, sort]);
  const upd = (k: string, v: any) => { setPage(1); setF({ ...f, [k]: v }); };
  const take = async (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    try { await api(`/alerts/${id}`, { method: 'PATCH', body: { status: 'in_progress' } }); toast(t('alert.taken')); reload(); } catch (x) { toast(errorText(t, x)); }
  };
  const th = (key: string, label: string) => (
    <th aria-sort={sort.by === key ? (sort.order === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button onClick={() => setSort({ by: key, order: sort.by === key && sort.order === 'desc' ? 'asc' : 'desc' })}>{label}{sort.by === key ? (sort.order === 'asc' ? ' ▲' : ' ▼') : ''}</button>
    </th>
  );
  return (
    <>
      <div className="page-head"><div><h1>{t('alerts.title')}</h1><p className="muted">{t('alerts.subtitle')}</p></div></div>
      <div className="tabs" role="tablist">
        {['open', 'concluded', 'closed', 'all'].map((v) => <button key={v} role="tab" aria-selected={f.view === v} className={f.view === v ? 'on' : ''} onClick={() => upd('view', v)}>{t(`alerts.view_${v}`)}</button>)}
      </div>
      <div className="filters">
        <Field label={t('alerts.search')}><input value={f.q} onChange={(e) => upd('q', e.target.value)} placeholder={t('alerts.search_ph')} /></Field>
        <Field label={t('alerts.priority')}><select value={f.priority} onChange={(e) => upd('priority', e.target.value)}><option value="">{t('common.all')}</option><option value="critical">{t('level.critical')}</option><option value="high">{t('level.high')}</option></select></Field>
        <Field label={t('alerts.assignee')}><select value={f.assigned} onChange={(e) => upd('assigned', e.target.value)}><option value="">{t('common.all')}</option><option value="me">{t('alerts.mine')}</option><option value="unassigned">{t('alerts.unassigned')}</option></select></Field>
        <label className="field" style={{ minWidth: 0 }}><span>{t('alerts.overdue_only')}</span><input type="checkbox" checked={f.overdue} onChange={(e) => upd('overdue', e.target.checked)} /></label>
      </div>
      {loading && !data ? <Loading /> : error ? <ErrorBox error={error} onRetry={reload} /> : data.items.length === 0 ? <Empty title={t('alerts.empty')} hint={t('alerts.empty_hint')} /> : (
        <>
          <div className="table-wrap"><table>
            <thead><tr>{th('score', t('alert.score'))}<th>{t('alerts.priority')}</th><th>{t('tx.id')}</th><th>{t('tx.amount')}</th><th>{t('tx.channel')}</th><th>{t('tx.status')}</th><th>{t('alerts.assignee')}</th>{th('due_at', t('alerts.due'))}<th /></tr></thead>
            <tbody>{data.items.map((a: any) => (
              <tr key={a.id} className="click" tabIndex={0} onClick={() => nav(`/alerts/${a.id}`)} onKeyDown={(e) => e.key === 'Enter' && nav(`/alerts/${a.id}`)}>
                <td><ScoreChip score={a.score} level={a.risk_level} /></td><td><RiskBadge level={a.priority} /></td>
                <td className="mono">{a.transaction.external_id}</td><td>{fmtMoney(a.transaction.amount, a.transaction.currency, locale)}</td>
                <td>{t(`channel.${a.transaction.channel}`)}</td><td><StatusBadge status={a.status} /></td><td>{a.assigned_to?.name ?? <span className="muted">{t('alerts.unassigned')}</span>}</td>
                <td className={a.is_overdue ? 'overdue' : ''}>{a.is_overdue && '⚠ '}{OPEN.includes(a.status) ? fmtDate(a.due_at, locale) : '—'}</td>
                <td>{can('alerts:work') && a.status === 'new' && <button className="btn sm primary" onClick={(e) => take(e, a.id)}>{t('alert.take')}</button>}</td>
              </tr>))}
            </tbody>
          </table></div>
          <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />
        </>
      )}
      {node}
    </>
  );
}

export function AlertDetail() {
  const { id } = useParams();
  const { t, locale } = useI18n();
  const { can, user } = useAuth();
  const { toast, node } = useToast();
  const { data: a, error, loading, reload } = useFetch<any>(() => api(`/alerts/${id}`), [id]);
  const people = useFetch<any[]>(() => api('/users/assignable'), []);
  const [comment, setComment] = useState('');
  const [concl, setConcl] = useState({ conclusion: 'confirmed', closure_reason: '', notes: '' });
  const [reopen, setReopen] = useState(false);
  const [reason, setReason] = useState('');
  const [formErr, setFormErr] = useState<string | null>(null);
  if (loading && !a) return <Loading />;
  if (error || !a) return <ErrorBox error={error} onRetry={reload} />;
  const name = (uid: any) => people.data?.find((p) => String(p.id) === String(uid))?.name ?? (uid ? `#${uid}` : '—');
  const run = async (fn: () => Promise<any>, ok: string) => {
    setFormErr(null);
    try { await fn(); toast(ok); reload(); } catch (e) { setFormErr(errorText(t, e)); }
  };
  const patch = (body: any, ok: string) => run(() => api(`/alerts/${id}`, { method: 'PATCH', body }), ok);
  const work = can('alerts:work');
  const supervisor = can('alerts:assign_others');
  const isOpen = ['new', 'assigned', 'in_progress', 'pending'].includes(a.status);
  const mine = a.assigned_to?.id === user?.id;
  const evText = (e: any) => {
    if (e.type === 'status_changed') return `${t('event.status_changed')}: ${t(`status.${e.old}`)} → ${t(`status.${e.new}`)}`;
    if (e.type === 'assigned') return `${t('event.assigned')}: ${name(e.old)} → ${name(e.new)}`;
    if (e.type === 'concluded') return `${t('event.concluded')}: ${t(`conclusion.${e.new}`)} — ${e.data?.reason ?? ''}`;
    if (e.type === 'reopened') return `${t('event.reopened')} — ${e.data?.reason ?? ''}`;
    if (e.type === 'created') return `${t('event.created')} (${e.new})`;
    return t(`event.${e.type}`);
  };
  return (
    <>
      <div className="page-head"><div><p><Link to="/alerts">← {t('alerts.title')}</Link></p><h1>{t('alert.title', { id: a.id })} <span className="mono muted" style={{ fontSize: '1rem' }}>{a.transaction.external_id}</span></h1></div>
        <Link className="btn" to={`/transactions/${a.transaction.id}`}>{t('alert.view_tx')}</Link></div>
      {formErr && <div className="banner err" role="alert">{formErr}</div>}
      <div className="grid g-main">
        <div>
          <section className="card alert-head">
            <ScoreDial score={a.score} level={a.risk_level} />
            <div style={{ flex: 1, minWidth: 220 }}>
              <dl className="kv">
                <dt>{t('tx.status')}</dt><dd><StatusBadge status={a.status} /> {a.escalated_at && <span className="badge lvl-critical">{t('alert.escalated')}</span>}</dd>
                <dt>{t('alerts.priority')}</dt><dd><RiskBadge level={a.priority} /></dd>
                <dt>{t('tx.amount')}</dt><dd>{fmtMoney(a.transaction.amount, a.transaction.currency, locale)}</dd>
                <dt>{t('tx.channel')}</dt><dd>{t(`channel.${a.transaction.channel}`)}</dd>
                <dt>{t('tx.account')}</dt><dd className="mono">{a.transaction.account_ref ?? '—'}</dd>
                <dt>{t('tx.date')}</dt><dd>{fmtDate(a.transaction.occurred_at, locale)}</dd>
                <dt>{t('alerts.assignee')}</dt><dd>{a.assigned_to?.name ?? t('alerts.unassigned')}</dd>
                <dt>{t('alerts.due')}</dt><dd className={a.is_overdue ? 'overdue' : ''}>{fmtDate(a.due_at, locale)}{a.is_overdue && ` — ${t('alerts.overdue')}`}</dd>
                {a.conclusion && <><dt>{t('alert.conclusion')}</dt><dd>{t(`conclusion.${a.conclusion}`)} — {a.closure_reason}</dd></>}
              </dl>
            </div>
          </section>
          <section className="card"><h2>{t('alert.why')}</h2><Explanation score={a.score_detail} /></section>
          <section className="card">
            <h2>{t('alert.comments')}</h2>
            {a.comments.length === 0 && <p className="muted">{t('alert.no_comments')}</p>}
            {a.comments.map((c: any) => <div className="comment" key={c.id}><small className="muted">{c.author?.name} · {fmtDate(c.created_at, locale)}</small><div>{c.content}</div></div>)}
            {work && a.status !== 'closed' && (
              <form onSubmit={(e) => { e.preventDefault(); run(() => api(`/alerts/${id}/comments`, { method: 'POST', body: { content: comment } }), t('alert.comment_added')).then(() => setComment('')); }} className="form">
                <Field label={t('alert.add_comment')}><textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={4000} required /></Field>
                <div><button className="btn primary" disabled={!comment.trim()}>{t('alert.send')}</button></div>
              </form>
            )}
          </section>
        </div>
        <div>
          {work && (
            <section className="card">
              <h2>{t('alert.actions')}</h2>
              {isOpen && (
                <div className="form">
                  <div className="row-actions">
                    {a.status === 'new' && <button className="btn primary" onClick={() => patch({ status: 'in_progress' }, t('alert.taken'))}>{t('alert.take')}</button>}
                    {a.status === 'assigned' && <button className="btn primary" onClick={() => patch({ status: 'in_progress' }, t('alert.started'))}>{t('alert.start')}</button>}
                    {a.status === 'in_progress' && <button className="btn" onClick={() => patch({ status: 'pending' }, t('alert.paused'))}>{t('alert.hold')}</button>}
                    {a.status === 'pending' && <button className="btn" onClick={() => patch({ status: 'in_progress' }, t('alert.started'))}>{t('alert.resume')}</button>}
                    {a.assigned_to && (mine || supervisor) && <button className="btn" onClick={() => patch({ assigned_to: null }, t('alert.released'))}>{t('alert.release')}</button>}
                  </div>
                  {supervisor && (
                    <Field label={t('alert.assign_to')}>
                      <select value={a.assigned_to?.id ?? ''} onChange={(e) => e.target.value && patch({ assigned_to: +e.target.value }, t('alert.assigned_ok'))}>
                        <option value="">—</option>{people.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                      </select>
                    </Field>
                  )}
                </div>
              )}
              {isOpen && a.status !== 'new' && (
                <form className="form" style={{ marginTop: '1rem', borderTop: '1px solid var(--line)', paddingTop: '1rem' }}
                  onSubmit={(e) => { e.preventDefault(); run(() => api(`/alerts/${id}/conclude`, { method: 'POST', body: concl }), t('alert.concluded_ok')); }}>
                  <h3>{t('alert.conclude')}</h3>
                  <Field label={t('alert.conclusion')}>
                    <select value={concl.conclusion} onChange={(e) => setConcl({ ...concl, conclusion: e.target.value })}>
                      <option value="confirmed">{t('conclusion.confirmed')}</option><option value="not_confirmed">{t('conclusion.not_confirmed')}</option>
                    </select>
                  </Field>
                  <Field label={t('alert.reason')} hint={t('alert.reason_hint')}><textarea value={concl.closure_reason} onChange={(e) => setConcl({ ...concl, closure_reason: e.target.value })} required minLength={3} /></Field>
                  <Field label={t('alert.notes')}><textarea value={concl.notes} onChange={(e) => setConcl({ ...concl, notes: e.target.value })} /></Field>
                  <div><button className="btn primary">{t('alert.record_conclusion')}</button></div>
                </form>
              )}
              {['confirmed', 'not_confirmed'].includes(a.status) && (
                <div className="form">
                  <p className="muted">{a.status === 'confirmed' && !can('alerts:close_confirmed') ? t('alert.needs_supervisor') : t('alert.ready_to_close')}</p>
                  <div><button className="btn primary" disabled={a.status === 'confirmed' && !can('alerts:close_confirmed')} onClick={() => run(() => api(`/alerts/${id}/close`, { method: 'POST' }), t('alert.closed_ok'))}>{t('alert.close')}</button></div>
                </div>
              )}
              {['confirmed', 'not_confirmed', 'closed'].includes(a.status) && can('alerts:reopen') && <div style={{ marginTop: '.75rem' }}><button className="btn" onClick={() => setReopen(true)}>{t('alert.reopen')}</button></div>}
            </section>
          )}
          <section className="card">
            <h2>{t('alert.history')}</h2>
            <ul className="timeline">{[...a.events].reverse().map((e: any) => <li key={e.id}><div>{evText(e)}</div><small className="muted">{e.actor?.name ?? t('alert.system')} · {fmtDate(e.created_at, locale)}</small></li>)}</ul>
          </section>
          {a.investigations.length > 0 && (
            <section className="card"><h2>{t('alert.investigations')}</h2>
              {a.investigations.map((i: any) => <div className="comment" key={i.id}><b>{t(`conclusion.${i.conclusion}`)}</b> — {i.closure_reason}<br /><small className="muted">{i.author?.name} · {fmtDate(i.created_at, locale)}</small></div>)}
            </section>
          )}
        </div>
      </div>
      {reopen && (
        <Modal title={t('alert.reopen')} onClose={() => setReopen(false)}>
          <form className="form" onSubmit={(e) => { e.preventDefault(); run(() => api(`/alerts/${id}/reopen`, { method: 'POST', body: { reason } }), t('alert.reopened_ok')).then(() => { setReopen(false); setReason(''); }); }}>
            <Field label={t('alert.reopen_reason')}><textarea value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} /></Field>
            <div className="actions"><button type="button" className="btn" onClick={() => setReopen(false)}>{t('common.cancel')}</button><button className="btn primary">{t('alert.reopen')}</button></div>
          </form>
        </Modal>
      )}
      {node}
    </>
  );
}
