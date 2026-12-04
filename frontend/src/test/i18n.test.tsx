import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, beforeEach } from 'vitest';
import { RequirePerm } from '../App';
import { AuthProvider } from '../auth/AuthContext';
import { LanguageSwitch } from '../components/LanguageSwitch';
import { fmtMoney } from '../components/format';
import { en } from '../i18n/en';
import { fr } from '../i18n/fr';
import { I18nProvider, translate, useI18n } from '../i18n';

const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));

describe('dictionnaires', () => {
  it('FR et EN ont exactement les mêmes clés', () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(fr).sort());
  });
  it('aucune valeur vide', () => {
    [...Object.values(fr), ...Object.values(en)].forEach((v) => expect(v.trim().length).toBeGreaterThan(0));
  });
  it('les placeholders {x} sont identiques dans les deux langues', () => {
    const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join();
    (Object.keys(fr) as (keyof typeof fr)[]).forEach((k) => expect(ph(en[k]), k).toBe(ph(fr[k])));
  });
  it('toutes les clés littérales t(\'…\') utilisées dans le code existent', () => {
    const files = walk(join(__dirname, '..')).filter((f) => /\.(tsx|ts)$/.test(f) && !f.includes('/test/') && !f.includes('/i18n/'));
    const missing: string[] = [];
    files.forEach((f) => {
      for (const m of readFileSync(f, 'utf8').matchAll(/\bt\('([a-zA-Z_.]+)'/g)) if (!(m[1] in fr)) missing.push(`${f}: ${m[1]}`);
    });
    expect(missing).toEqual([]);
  });
  it('interpolation et repli sur le français', () => {
    expect(translate('en', 'common.page_of', { page: 2, pages: 5 })).toBe('Page 2 of 5');
    expect(translate('fr', 'common.page_of', { page: 2, pages: 5 })).toBe('Page 2 sur 5'.replace('sur', 'sur'));
    expect(translate('en', 'cle.inconnue')).toBe('cle.inconnue');
  });
});

function Probe() {
  const { t, lang } = useI18n();
  return <div><span data-testid="lang">{lang}</span><h1>{t('dash.title')}</h1><LanguageSwitch /></div>;
}

describe('bascule de langue', () => {
  beforeEach(() => localStorage.clear());
  it('passe de FR à EN et mémorise le choix', async () => {
    render(<I18nProvider initial="fr"><MemoryRouter><AuthProvider><Probe /></AuthProvider></MemoryRouter></I18nProvider>);
    expect(screen.getByRole('heading')).toHaveTextContent('Tableau de bord');
    await userEvent.click(screen.getByRole('button', { name: 'EN' }));
    expect(screen.getByRole('heading')).toHaveTextContent('Dashboard');
    expect(screen.getByTestId('lang')).toHaveTextContent('en');
    expect(localStorage.getItem('fs_lang')).toBe('en');
    expect(document.documentElement.lang).toBe('en');
    await userEvent.click(screen.getByRole('button', { name: 'FR' }));
    expect(screen.getByRole('heading')).toHaveTextContent('Tableau de bord');
  });
});

describe('garde de permissions', () => {
  it('refuse l\'accès sans la permission (interface ; le serveur contrôle aussi)', () => {
    render(<I18nProvider initial="en"><MemoryRouter><AuthProvider><RequirePerm perms={['users:read']}><p>secret</p></RequirePerm></AuthProvider></MemoryRouter></I18nProvider>);
    expect(screen.queryByText('secret')).not.toBeInTheDocument();
    expect(screen.getByText('Access denied')).toBeInTheDocument();
  });
});

describe('formats', () => {
  it('formate les montants en XOF', () => {
    expect(fmtMoney(12500, 'XOF', 'fr-FR')).toMatch(/12\s?500/);
  });
});
