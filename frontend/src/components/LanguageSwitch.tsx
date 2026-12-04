import { useAuth } from '../auth/AuthContext';
import { LANGS, useI18n } from '../i18n';
import { api } from '../services/api';

/** Bascule FR / EN : mémorisée sur l'appareil et, si connecté, sur le compte. */
export function LanguageSwitch() {
  const { lang, setLang, t } = useI18n();
  const { user } = useAuth();
  const choose = (l: 'fr' | 'en') => {
    setLang(l);
    if (user) api('/auth/me', { method: 'PATCH', body: { language: l } }).catch(() => undefined);
  };
  return (
    <div className="lang" role="group" aria-label={t('common.language')}>
      {LANGS.map((l) => (
        <button key={l} className={lang === l ? 'on' : ''} aria-pressed={lang === l} onClick={() => choose(l)} lang={l} title={t(`lang.${l}`)}>{l.toUpperCase()}</button>
      ))}
    </div>
  );
}
