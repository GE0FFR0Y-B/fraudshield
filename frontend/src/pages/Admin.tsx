import { FormEvent, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { fmtDate, fmtPct } from '../components/format';
import { ErrorBox, Field, Loading, Modal, Pagination, errorText, useFetch, useToast } from '../components/ui';
import { useI18n } from '../i18n';
import { api } from '../services/api';

const ROLES = ['admin', 'analyst', 'supervisor', 'auditor'];

function UsersTab() {
  const { t, locale } = useI18n();
  const { user: me, can } = useAuth();
  const { toast, node } = useToast();
  const [page, setPage] = useState(1);
  const [q, setQ] = useState('');
  const { data, error, loading, reload } = useFetch<any>(() => api('/users', { params: { q, page, page_size: 15 } }), [q, page]);
  const [edit, setEdit] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const blank = { name: '', email: '', username: '', password: '', roles: ['analyst'], language: 'fr' };
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    try {
      if (edit.id) await api(`/users/${edit.id}`, { method: 'PATCH', body: { name: edit.name, email: edit.email, roles: edit.roles, language: edit.language, is_active: edit.is_active } });
      else await api('/users', { method: 'POST', body: { ...edit, username: edit.username || null } });
      setEdit(null); toast(t('common.saved')); reload();
    } catch (x) { setErr(errorText(t, x)); }
  };
  const toggle = async (u: any) => { try { await api(`/users/${u.id}`, { method: 'PATCH', body: { is_active: !u.is_active } }); reload(); } catch (x) { toast(errorText(t, x)); } };
  const reset = async (u: any) => {
    const pw = window.prompt(t('users.reset_prompt', { name: u.name }));
    if (!pw) return;
    try { await api(`/users/${u.id}/reset-password`, { method: 'POST', body: { new_password: pw } }); toast(t('users.reset_done')); } catch (x) { toast(errorText(t, x)); }
  };
  const toggleRole = (r: string) => setEdit({ ...edit, roles: edit.roles.includes(r) ? edit.roles.filter((x: string) => x !== r) : [...edit.roles, r] });
  return (
    <>
      <div className="filters"><Field label={t('tx.search')}><input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} /></Field>
        {can('users:write') && <button className="btn primary" onClick={() => { setErr(null); setEdit({ ...blank }); }}>{t('users.new')}</button>}</div>
      {loading && !data ? <Loading /> : error ? <ErrorBox error={error} onRetry={reload} /> : (
        <>
          <div className="table-wrap"><table>
            <thead><tr><th>{t('users.name')}</th><th>{t('login.email')}</th><th>{t('users.roles')}</th><th>{t('common.language')}</th><th>{t('users.last_login')}</th><th>{t('tx.status')}</th><th /></tr></thead>
            <tbody>{data.items.map((u: any) => (
              <tr key={u.id}><td>{u.name}</td><td>{u.email}</td><td>{u.roles.map((r: string) => t(`role.${r}`)).join(', ')}</td><td>{u.language.toUpperCase()}</td><td>{fmtDate(u.last_login_at, locale)}</td>
                <td><span className={`badge ${u.is_active ? 'lvl-low' : 'st-closed'}`}>{u.is_active ? t('users.active') : t('users.inactive')}</span></td>
                <td><div className="row-actions">{can('users:write') && <><button className="btn sm" onClick={() => { setErr(null); setEdit({ ...u }); }}>{t('common.edit')}</button>
                  <button className="btn sm" disabled={u.id === me?.id} onClick={() => toggle(u)}>{u.is_active ? t('users.deactivate') : t('users.activate')}</button>
                  <button className="btn sm" onClick={() => reset(u)}>{t('users.reset_pw')}</button></>}</div></td></tr>))}
            </tbody></table></div>
          <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />
        </>
      )}
      {edit && (
        <Modal title={edit.id ? t('users.edit') : t('users.new')} onClose={() => setEdit(null)}>
          <form className="form" onSubmit={save}>
            {err && <div className="banner err" role="alert">{err}</div>}
            <Field label={t('users.name')}><input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required /></Field>
            <Field label={t('login.email')}><input type="email" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} required /></Field>
            {!edit.id && <Field label={t('users.username')}><input value={edit.username ?? ''} onChange={(e) => setEdit({ ...edit, username: e.target.value })} pattern="[A-Za-z0-9._-]{3,64}" /></Field>}
            {!edit.id && <Field label={t('login.password')} hint={t('password.rules')}><input type="password" autoComplete="new-password" value={edit.password} onChange={(e) => setEdit({ ...edit, password: e.target.value })} required /></Field>}
            <fieldset style={{ border: '1px solid var(--line)', borderRadius: 6 }}><legend>{t('users.roles')}</legend>
              {ROLES.map((r) => <label key={r} style={{ display: 'block' }}><input type="checkbox" checked={edit.roles.includes(r)} onChange={() => toggleRole(r)} /> {t(`role.${r}`)}</label>)}</fieldset>
            <Field label={t('common.language')}><select value={edit.language} onChange={(e) => setEdit({ ...edit, language: e.target.value })}><option value="fr">{t('lang.fr')}</option><option value="en">{t('lang.en')}</option></select></Field>
            <div className="actions"><button type="button" className="btn" onClick={() => setEdit(null)}>{t('common.cancel')}</button><button className="btn primary" disabled={edit.roles.length === 0}>{t('common.save')}</button></div>
          </form>
        </Modal>
      )}
      {node}
    </>
  );
}

function RulesTab() {
  const { t, lang } = useI18n();
  const { can } = useAuth();
  const { toast, node } = useToast();
  const { data, error, loading, reload } = useFetch<any>(() => api('/rules'), []);
  const [edit, setEdit] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    try {
      const cfg: any = {};
      Object.entries(edit.condition_config).forEach(([k, v]: any) => { cfg[k] = typeof v === 'number' ? Number(edit.cfgText[k]) : edit.cfgText[k]; });
      await api(`/rules/${edit.id}`, { method: 'PATCH', body: { weight: Number(edit.weight), is_active: edit.is_active, justification: edit.justification, condition_config: cfg } });
      setEdit(null); toast(t('common.saved')); reload();
    } catch (x) { setErr(errorText(t, x)); }
  };
  return (
    <>
      <p className="muted">{t('rules.hint', { v: data.rules_version })}</p>
      <div className="table-wrap"><table>
        <thead><tr><th>{t('rules.code')}</th><th>{t('rules.name')}</th><th className="num">{t('rules.weight')}</th><th>{t('tx.status')}</th><th>v</th><th /></tr></thead>
        <tbody>{data.items.map((r: any) => (
          <tr key={r.id}><td className="mono">{r.code}</td><td style={{ whiteSpace: 'normal', maxWidth: 380 }}><b>{r.name[lang]}</b><br /><small className="muted">{r.description[lang]}</small></td>
            <td className="num">{r.weight}</td><td><span className={`badge ${r.is_active ? 'lvl-low' : 'st-closed'}`}>{r.is_active ? t('rules.on') : t('rules.off')}</span></td><td>{r.version}</td>
            <td>{can('rules:write') && <button className="btn sm" onClick={() => { setErr(null); setEdit({ ...r, cfgText: Object.fromEntries(Object.entries(r.condition_config).map(([k, v]) => [k, String(v)])) }); }}>{t('common.edit')}</button>}</td></tr>))}
        </tbody></table></div>
      {edit && (
        <Modal title={`${edit.code} — ${edit.name[lang]}`} onClose={() => setEdit(null)}>
          <form className="form" onSubmit={save}>
            {err && <div className="banner err" role="alert">{err}</div>}
            <Field label={t('rules.weight')}><input type="number" min={0} max={100} value={edit.weight} onChange={(e) => setEdit({ ...edit, weight: e.target.value })} /></Field>
            <label><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} /> {t('rules.on')}</label>
            {Object.keys(edit.condition_config).map((k) => (
              <Field key={k} label={t(`param.${k}`)}><input value={edit.cfgText[k]} onChange={(e) => setEdit({ ...edit, cfgText: { ...edit.cfgText, [k]: e.target.value } })} /></Field>))}
            <Field label={t('rules.justification')} hint={edit.rule_type === 'new_country' ? t('rules.geo_hint') : undefined}><textarea value={edit.justification} onChange={(e) => setEdit({ ...edit, justification: e.target.value })} /></Field>
            <div className="actions"><button type="button" className="btn" onClick={() => setEdit(null)}>{t('common.cancel')}</button><button className="btn primary">{t('common.save')}</button></div>
          </form>
        </Modal>
      )}
      {node}
    </>
  );
}

function SettingsTab() {
  const { t } = useI18n();
  const { can } = useAuth();
  const { toast, node } = useToast();
  const { data, error, loading, reload } = useFetch<any>(() => api('/settings'), []);
  const [s, setS] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const v = s ?? data;
  const ro = !can('settings:write');
  const num = (path: string[], val: string) => { const c = JSON.parse(JSON.stringify(v)); let o = c; path.slice(0, -1).forEach((p) => (o = o[p])); o[path[path.length - 1]] = Number(val); setS(c); };
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    try { const { rules_version, ...body } = v; await api('/settings', { method: 'PUT', body }); setS(null); toast(t('common.saved')); reload(); } catch (x) { setErr(errorText(t, x)); }
  };
  return (
    <form className="card form" onSubmit={save} style={{ maxWidth: 640 }}>
      {err && <div className="banner err" role="alert">{err}</div>}
      <h2>{t('set.thresholds')}</h2><p className="muted">{t('set.thresholds_hint')}</p>
      <div className="grid g3">
        {['moderate', 'high', 'critical'].map((k) => <Field key={k} label={t(`level.${k}`)}><input type="number" min={1} max={100} disabled={ro} value={v.thresholds[k]} onChange={(e) => num(['thresholds', k], e.target.value)} /></Field>)}
      </div>
      <Field label={t('set.alert_min')} hint={t('set.alert_min_hint')}><input type="number" min={1} max={100} disabled={ro} value={v.alert_min_score} onChange={(e) => num(['alert_min_score'], e.target.value)} /></Field>
      <h2>{t('set.sla')}</h2>
      <div className="grid g2">{['critical', 'high'].map((k) => <Field key={k} label={`${t(`level.${k}`)} (h)`}><input type="number" min={1} disabled={ro} value={v.sla_hours[k]} onChange={(e) => num(['sla_hours', k], e.target.value)} /></Field>)}</div>
      <Field label={t('set.session')} hint={t('set.session_hint')}><input type="number" min={5} max={480} disabled={ro} value={v.session_timeout_minutes} onChange={(e) => num(['session_timeout_minutes'], e.target.value)} /></Field>
      <Field label={t('set.retention')}><input type="number" min={30} disabled={ro} value={v.retention_days} onChange={(e) => num(['retention_days'], e.target.value)} /></Field>
      <label><input type="checkbox" disabled={ro} checked={v.ml_enabled} onChange={(e) => setS({ ...v, ml_enabled: e.target.checked })} /> {t('set.ml_enabled')}</label>
      <label><input type="checkbox" disabled={ro} checked={v.allow_negative_amounts} onChange={(e) => setS({ ...v, allow_negative_amounts: e.target.checked })} /> {t('set.negative')}</label>
      {!ro && <div><button className="btn primary">{t('common.save')}</button></div>}
      {node}
    </form>
  );
}

function ModelsTab() {
  const { t, locale } = useI18n();
  const { can } = useAuth();
  const { toast, node } = useToast();
  const { data, error, loading, reload } = useFetch<any[]>(() => api('/models'), []);
  if (loading && !data) return <Loading />;
  if (error || !data) return <ErrorBox error={error} onRetry={reload} />;
  const act = async (path: string, ok: string) => { try { await api(path, { method: 'POST' }); toast(ok); reload(); } catch (x) { toast(errorText(t, x)); } };
  return (
    <>
      <p className="muted">{t('models.hint')}</p>
      {can('models:register') && <p><button className="btn" onClick={() => act('/models/register', t('models.registered'))}>{t('models.register')}</button></p>}
      <div className="table-wrap"><table>
        <thead><tr><th>{t('models.version')}</th><th>{t('models.algo')}</th><th>{t('tx.status')}</th><th>{t('ml.precision')}</th><th>{t('ml.recall')}</th><th>F1</th><th>PR-AUC</th><th>{t('models.trained')}</th><th /></tr></thead>
        <tbody>{data.map((m) => (
          <tr key={m.id}><td className="mono">{m.version}</td><td>{m.metrics.selected_model}</td><td><span className={`badge ${m.status === 'active' ? 'lvl-low' : m.status === 'approved' ? 'st-assigned' : 'st-closed'}`}>{t(`modelstatus.${m.status}`)}</span></td>
            <td>{fmtPct(m.metrics.test?.precision, locale)}</td><td>{fmtPct(m.metrics.test?.recall, locale)}</td><td>{fmtPct(m.metrics.test?.f1, locale)}</td><td>{m.metrics.test?.pr_auc}</td><td>{fmtDate(m.metrics.trained_at, locale)}</td>
            <td><div className="row-actions">
              {m.status === 'candidate' && can('models:approve') && <button className="btn sm" onClick={() => act(`/models/${m.id}/approve`, t('models.approved'))}>{t('models.approve')}</button>}
              {(m.status === 'approved' || m.status === 'archived') && can('models:activate') && <button className="btn sm primary" onClick={() => window.confirm(t('models.confirm')) && act(`/models/${m.id}/activate`, t('models.activated'))}>{m.status === 'archived' ? t('models.rollback') : t('models.activate')}</button>}
            </div></td></tr>))}
        </tbody></table></div>
      <p className="muted"><small>{t('models.synthetic')}</small></p>
      {node}
    </>
  );
}

function AuditTab() {
  const { t, locale } = useI18n();
  const [page, setPage] = useState(1);
  const [action, setAction] = useState('');
  const [actor, setActor] = useState('');
  const { data, error, loading, reload } = useFetch<any>(() => api('/audit', { params: { action, actor, page, page_size: 25 } }), [action, actor, page]);
  const [chain, setChain] = useState<any>(null);
  return (
    <>
      <div className="filters">
        <Field label={t('audit.action')}><input value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} placeholder="alert." /></Field>
        <Field label={t('audit.actor')}><input value={actor} onChange={(e) => { setActor(e.target.value); setPage(1); }} /></Field>
        <button className="btn" onClick={async () => setChain(await api('/audit/verify'))}>{t('audit.verify')}</button>
      </div>
      {chain && <div className={`banner ${chain.valid ? 'ok' : 'err'}`} role="status">{chain.valid ? t('audit.valid', { n: chain.checked }) : t('audit.invalid', { id: chain.first_invalid_id })}</div>}
      {loading && !data ? <Loading /> : error ? <ErrorBox error={error} onRetry={reload} /> : (
        <>
          <div className="table-wrap"><table>
            <thead><tr><th>#</th><th>{t('tx.date')}</th><th>{t('audit.actor')}</th><th>{t('audit.action')}</th><th>{t('audit.resource')}</th><th>{t('audit.details')}</th><th>IP</th></tr></thead>
            <tbody>{data.items.map((r: any) => <tr key={r.id}><td>{r.id}</td><td>{fmtDate(r.created_at, locale)}</td><td>{r.actor}</td><td>{t(`action.${r.action}`)} <small className="mono muted">{r.action}</small></td><td className="mono">{r.resource_type}{r.resource_id && `#${r.resource_id}`}</td><td className="mono" style={{ maxWidth: 320, overflow: 'hidden', textOverflow: 'ellipsis' }}>{JSON.stringify(r.metadata)}</td><td className="mono">{r.ip ?? ''}</td></tr>)}</tbody>
          </table></div>
          <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />
        </>
      )}
    </>
  );
}

export function AdminPage() {
  const { t } = useI18n();
  const { can } = useAuth();
  const tabs = [
    { id: 'users', show: can('users:read'), el: <UsersTab /> },
    { id: 'rules', show: can('rules:read'), el: <RulesTab /> },
    { id: 'settings', show: can('settings:read'), el: <SettingsTab /> },
    { id: 'models', show: can('models:read'), el: <ModelsTab /> },
    { id: 'audit', show: can('audit:read'), el: <AuditTab /> },
  ].filter((x) => x.show);
  const [tab, setTab] = useState(tabs[0]?.id);
  return (
    <>
      <div className="page-head"><div><h1>{t('admin.title')}</h1><p className="muted">{t('admin.subtitle')}</p></div></div>
      <div className="tabs" role="tablist">{tabs.map((x) => <button key={x.id} role="tab" aria-selected={tab === x.id} className={tab === x.id ? 'on' : ''} onClick={() => setTab(x.id)}>{t(`admin.tab_${x.id}`)}</button>)}</div>
      {tabs.find((x) => x.id === tab)?.el}
    </>
  );
}
