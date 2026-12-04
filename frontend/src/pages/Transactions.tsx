import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { Explanation } from '../components/Explanation';
import { fmtDate, fmtMoney, fmtNum } from '../components/format';
import { Empty, ErrorBox, Field, Loading, Pagination, RiskBadge, ScoreChip, errorText, useFetch, useToast } from '../components/ui';
import { useI18n } from '../i18n';
import { api } from '../services/api';

const CHANNELS = ['web', 'mobile', 'pos', 'atm', 'transfer', 'api'];

export function TransactionsPage() {
  const { t, locale } = useI18n();
  const nav = useNavigate();
  const [f, setF] = useState<any>({ q: '', channel: '', risk_level: '', status: '', date_from: '', date_to: '', min_amount: '', max_amount: '' });
  const [applied, setApplied] = useState(f);
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState({ by: 'occurred_at', order: 'desc' });
  const { data, error, loading, reload } = useFetch<any>(() => api('/transactions', {
    params: { ...applied, date_from: applied.date_from ? new Date(applied.date_from).toISOString() : '', date_to: applied.date_to ? new Date(applied.date_to + 'T23:59:59').toISOString() : '', sort: sort.by, order: sort.order, page, page_size: 20 },
  }), [applied, page, sort]);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const th = (key: string, label: string, num = false) => (
    <th className={num ? 'num' : ''} aria-sort={sort.by === key ? (sort.order === 'asc' ? 'ascending' : 'descending') : 'none'}>
      <button onClick={() => setSort({ by: key, order: sort.by === key && sort.order === 'desc' ? 'asc' : 'desc' })}>{label}{sort.by === key ? (sort.order === 'asc' ? ' ▲' : ' ▼') : ''}</button>
    </th>
  );
  return (
    <>
      <div className="page-head"><div><h1>{t('tx.title')}</h1><p className="muted">{t('tx.subtitle')}</p></div></div>
      <form className="filters card" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied(f); }}>
        <Field label={t('tx.search')}><input value={f.q} onChange={set('q')} placeholder={t('tx.search_ph')} /></Field>
        <Field label={t('tx.channel')}><select value={f.channel} onChange={set('channel')}><option value="">{t('common.all')}</option>{CHANNELS.map((c) => <option key={c} value={c}>{t(`channel.${c}`)}</option>)}</select></Field>
        <Field label={t('tx.risk')}><select value={f.risk_level} onChange={set('risk_level')}><option value="">{t('common.all')}</option>{['low', 'moderate', 'high', 'critical'].map((c) => <option key={c} value={c}>{t(`level.${c}`)}</option>)}</select></Field>
        <Field label={t('tx.status')}><select value={f.status} onChange={set('status')}><option value="">{t('common.all')}</option>{['unscored', 'scored', 'alerted'].map((c) => <option key={c} value={c}>{t(`txstatus.${c}`)}</option>)}</select></Field>
        <Field label={t('common.from')}><input type="date" value={f.date_from} onChange={set('date_from')} /></Field>
        <Field label={t('common.to')}><input type="date" value={f.date_to} onChange={set('date_to')} /></Field>
        <Field label={t('tx.min_amount')}><input type="number" min="0" value={f.min_amount} onChange={set('min_amount')} /></Field>
        <Field label={t('tx.max_amount')}><input type="number" min="0" value={f.max_amount} onChange={set('max_amount')} /></Field>
        <button className="btn primary">{t('common.apply')}</button>
        <button type="button" className="btn" onClick={() => { const z = { q: '', channel: '', risk_level: '', status: '', date_from: '', date_to: '', min_amount: '', max_amount: '' }; setF(z); setApplied(z); setPage(1); }}>{t('common.reset')}</button>
      </form>
      {loading && !data ? <Loading /> : error ? <ErrorBox error={error} onRetry={reload} /> : data.items.length === 0 ? <Empty title={t('tx.empty')} hint={t('tx.empty_hint')} /> : (
        <>
          <div className="table-wrap"><table>
            <thead><tr>{th('occurred_at', t('tx.date'))}<th>{t('tx.id')}</th><th>{t('tx.account')}</th>{th('amount', t('tx.amount'), true)}<th>{t('tx.channel')}</th>{th('score', t('tx.score'))}<th>{t('tx.risk')}</th><th>{t('tx.status')}</th></tr></thead>
            <tbody>
              {data.items.map((x: any) => (
                <tr key={x.id} className="click" tabIndex={0} onClick={() => nav(`/transactions/${x.id}`)} onKeyDown={(e) => e.key === 'Enter' && nav(`/transactions/${x.id}`)}>
                  <td>{fmtDate(x.occurred_at, locale)}</td><td className="mono">{x.external_id}</td><td className="mono">{x.account_ref ?? '—'}</td>
                  <td className="num">{fmtMoney(x.amount, x.currency, locale)}</td><td>{t(`channel.${x.channel}`)}</td>
                  <td><ScoreChip score={x.score} level={x.risk_level} /></td><td><RiskBadge level={x.risk_level} /></td><td>{t(`txstatus.${x.status}`)}</td>
                </tr>))}
            </tbody>
          </table></div>
          <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />
        </>
      )}
    </>
  );
}

export function TransactionDetail() {
  const { id } = useParams();
  const { t, locale } = useI18n();
  const { can } = useAuth();
  const { toast, node } = useToast();
  const { data, error, loading, reload } = useFetch<any>(() => api(`/transactions/${id}`), [id]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const tx = data.raw, sc = data.score;
  const rescore = async () => { try { await api(`/transactions/${id}/score`, { method: 'POST' }); toast(t('tx.rescored')); reload(); } catch (e) { toast(errorText(t, e)); } };
  const feats = sc?.features ? Object.entries(sc.features) : [];
  return (
    <>
      <div className="page-head">
        <div><p><Link to="/transactions">← {t('tx.title')}</Link></p><h1 className="mono">{tx.external_id}</h1></div>
        <div className="row-actions">
          {data.transaction.alert_id && <Link className="btn primary" to={`/alerts/${data.transaction.alert_id}`}>{t('tx.open_alert')}</Link>}
          {can('transactions:score') && <button className="btn" onClick={rescore}>{t('tx.rescore')}</button>}
        </div>
      </div>
      <div className="grid g2">
        <section className="card">
          <h2>{t('tx.raw')}</h2>
          <dl className="kv">
            <dt>{t('tx.date')}</dt><dd>{fmtDate(tx.occurred_at, locale)}</dd>
            <dt>{t('tx.amount')}</dt><dd>{fmtMoney(tx.amount, tx.currency, locale)}</dd>
            <dt>{t('tx.channel')}</dt><dd>{t(`channel.${tx.channel}`)}</dd>
            <dt>{t('tx.account')}</dt><dd className="mono">{tx.account_ref ?? '—'}</dd>
            <dt>{t('tx.merchant')}</dt><dd>{tx.merchant_category ? t(`merchant.${tx.merchant_category}`) : '—'}</dd>
            <dt>{t('tx.country')}</dt><dd>{tx.country_code ?? '—'}</dd>
            <dt>{t('tx.device')}</dt><dd className="mono">{tx.device_ref ?? '—'}</dd>
            <dt>{t('tx.label')}</dt><dd>{tx.label_fraud === null ? '—' : tx.label_fraud ? t('common.yes') : t('common.no')}</dd>
            <dt>{t('tx.import')}</dt><dd>{tx.import_id ?? '—'}</dd>
          </dl>
        </section>
        <section className="card">
          <h2>{t('tx.model_result')}</h2>
          {!sc ? <Empty title={t('tx.not_scored')} /> : (
            <>
              <dl className="kv">
                <dt>{t('tx.score')}</dt><dd><ScoreChip score={sc.score} level={sc.risk_level} /> <RiskBadge level={sc.risk_level} /></dd>
                <dt>{t('expl.rules_score')}</dt><dd>{sc.rules_score}</dd>
                <dt>{t('expl.ml_score')}</dt><dd>{sc.ml_score ?? t('common.na')}</dd>
                <dt>{t('tx.versions')}</dt><dd className="mono">{sc.model_version ?? t('common.na')} · {sc.rules_version}</dd>
              </dl>
              <Explanation score={sc} />
            </>
          )}
        </section>
      </div>
      <section className="card">
        <h2>{t('tx.features')}</h2>
        <p className="muted">{t('tx.features_hint')}</p>
        {feats.length === 0 ? <span className="muted">{t('tx.not_scored')}</span> : (
          <div className="table-wrap"><table><tbody>
            {feats.filter(([k, v]: any) => !(k.startsWith('channel_') || k.startsWith('merchant_')) || v === 1).map(([k, v]: any) => (
              <tr key={k}><td>{t(`feature.${k}`)}</td><td className="mono num">{fmtNum(v, locale, 2)}</td></tr>))}
          </tbody></table></div>
        )}
      </section>
      {data.score_history.length > 1 && (
        <section className="card"><h2>{t('tx.history')}</h2>
          <div className="table-wrap"><table><tbody>
            {data.score_history.map((h: any) => <tr key={h.id}><td>{fmtDate(h.scored_at, locale)}</td><td><ScoreChip score={h.score} level={h.risk_level} /></td><td className="mono">{h.model_version ?? t('common.na')} · {h.rules_version}</td></tr>)}
          </tbody></table></div>
        </section>
      )}
      {node}
    </>
  );
}
