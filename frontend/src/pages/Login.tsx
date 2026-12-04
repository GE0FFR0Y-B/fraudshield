import { FormEvent, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { Field, errorText } from '../components/ui';
import { LanguageSwitch } from '../components/LanguageSwitch';
import { useI18n } from '../i18n';
import { api } from '../services/api';

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-top">
          <div className="brand" style={{ color: 'var(--petrol-d)', padding: 0 }}>
            <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2 4 7v8c0 8 5 13 12 15 7-2 12-7 12-15V7z" fill="#0e5a6b" /><path d="M10 16l4 4 8-8" stroke="#fff" strokeWidth="3" fill="none" /></svg>
            <span>FraudShield</span>
          </div>
          <LanguageSwitch />
        </div>
        <div><h1>{title}</h1><p className="muted" style={{ margin: 0 }}>{t('app.tagline')}</p></div>
        {children}
      </div>
    </div>
  );
}

export function LoginPage() {
  const { t } = useI18n();
  const { login, user, notice, clearNotice } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as any;
  const [id, setId] = useState('');
  const [pw, setPw] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (user) { setTimeout(() => nav(loc.state?.from ?? '/', { replace: true }), 0); }
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null); clearNotice();
    try { await login(id, pw); } catch (x) { setErr(errorText(t, x)); } finally { setBusy(false); }
  };
  return (
    <Shell title={t('login.title')}>
      {notice && <div className="banner" role="status">{t(`error.${notice}`)}</div>}
      {err && <div className="banner err" role="alert">{err}</div>}
      <form className="form" onSubmit={submit}>
        <Field label={t('login.identifier')}><input autoComplete="username" value={id} onChange={(e) => setId(e.target.value)} required autoFocus /></Field>
        <Field label={t('login.password')}><input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required /></Field>
        <button className="btn primary" disabled={busy}>{busy ? t('common.loading') : t('login.submit')}</button>
      </form>
      <Link to="/forgot-password">{t('login.forgot')}</Link>
      <div className="demo-box">{t('login.demo_hint')}</div>
    </Shell>
  );
}

export function ForgotPage() {
  const { t } = useI18n();
  const [email, setEmail] = useState('');
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    try { await api('/auth/forgot-password', { method: 'POST', body: { email } }); setDone(true); } catch (x) { setErr(errorText(t, x)); }
  };
  return (
    <Shell title={t('forgot.title')}>
      {done ? <div className="banner ok" role="status">{t('forgot.sent')}</div> : (
        <form className="form" onSubmit={submit}>
          {err && <div className="banner err" role="alert">{err}</div>}
          <p className="muted" style={{ margin: 0 }}>{t('forgot.hint')}</p>
          <Field label={t('login.email')}><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>
          <button className="btn primary">{t('forgot.submit')}</button>
        </form>
      )}
      <Link to="/login">{t('common.back_login')}</Link>
    </Shell>
  );
}

export function ResetPage() {
  const { t } = useI18n();
  const [sp] = useSearchParams();
  const [pw, setPw] = useState('');
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(null);
    try { await api('/auth/reset-password', { method: 'POST', body: { token: sp.get('token') ?? '', new_password: pw } }); setDone(true); } catch (x) { setErr(errorText(t, x)); }
  };
  return (
    <Shell title={t('reset.title')}>
      {done ? <div className="banner ok" role="status">{t('reset.done')}</div> : (
        <form className="form" onSubmit={submit}>
          {err && <div className="banner err" role="alert">{err}</div>}
          <Field label={t('profile.new_password')} hint={t('password.rules')}><input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} required /></Field>
          <button className="btn primary">{t('reset.submit')}</button>
        </form>
      )}
      <Link to="/login">{t('common.back_login')}</Link>
    </Shell>
  );
}
