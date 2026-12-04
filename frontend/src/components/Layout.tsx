import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { useI18n } from '../i18n';
import { LanguageSwitch } from './LanguageSwitch';

const Logo = () => (
  <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2 4 7v8c0 8 5 13 12 15 7-2 12-7 12-15V7z" fill="#7fd1de" /><path d="M10 16l4 4 8-8" stroke="#0b3f4b" strokeWidth="3" fill="none" /></svg>
);

export function Layout() {
  const { user, can, logout } = useAuth();
  const { t } = useI18n();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const admin = can('users:read') || can('settings:read') || can('models:read') || can('audit:read');
  const items = [
    { to: '/', label: t('nav.dashboard'), show: true, end: true },
    { to: '/transactions', label: t('nav.transactions'), show: can('transactions:read') },
    { to: '/import', label: t('nav.import'), show: can('imports:create') },
    { to: '/alerts', label: t('nav.alerts'), show: can('alerts:read') },
    { to: '/investigations', label: t('nav.investigations'), show: can('alerts:read') },
    { to: '/reports', label: t('nav.reports'), show: can('reports:export') },
    { to: '/admin', label: t('nav.admin'), show: admin },
  ].filter((i) => i.show);
  return (
    <div className="shell">
      <a href="#main" className="skip">{t('common.skip')}</a>
      <aside className={`side ${open ? 'open' : ''}`}>
        <div className="brand"><Logo /><span>FraudShield</span></div>
        <nav aria-label={t('nav.main')}>
          {items.map((i) => <NavLink key={i.to} to={i.to} end={i.end} onClick={() => setOpen(false)}>{i.label}</NavLink>)}
        </nav>
        <div className="side-foot">
          <NavLink to="/profile" onClick={() => setOpen(false)}>{t('nav.profile')}</NavLink>
          <small>{t('app.disclaimer_short')}</small>
        </div>
      </aside>
      <div className="main-col">
        <header className="top">
          <button className="icon-btn menu-btn" onClick={() => setOpen(!open)} aria-label={t('nav.menu')} aria-expanded={open}>☰</button>
          <div className="spacer" />
          <LanguageSwitch />
          <div className="who">
            <strong>{user?.name}</strong>
            <small>{user?.roles.map((r) => t(`role.${r}`)).join(', ')}</small>
          </div>
          <button className="btn" onClick={async () => { await logout(); nav('/login'); }}>{t('nav.logout')}</button>
        </header>
        <main id="main" tabIndex={-1}><Outlet /></main>
      </div>
    </div>
  );
}
