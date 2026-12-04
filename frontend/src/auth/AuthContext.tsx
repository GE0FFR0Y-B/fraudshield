import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useI18n } from '../i18n';
import { api, getToken, setToken, setUnauthorizedHandler } from '../services/api';

export type User = { id: number; name: string; email: string; username?: string; language: 'fr' | 'en'; roles: string[]; permissions: string[] };
type Ctx = {
  user: User | null; loading: boolean; notice: string | null;
  login: (identifier: string, password: string) => Promise<void>;
  logout: () => Promise<void>; can: (...p: string[]) => boolean; refreshUser: () => Promise<void>; clearNotice: () => void;
};
const AuthContext = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const { lang, setLang } = useI18n();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!!getToken());
  const [notice, setNotice] = useState<string | null>(null);
  const ttl = useRef(1800); // secondes, fourni par le serveur
  const lastActivity = useRef(Date.now());
  const lastRefresh = useRef(Date.now());

  const drop = useCallback((msg?: string) => {
    setToken(null); setUser(null);
    if (msg) setNotice(msg);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler((code) => drop(code === 'session_expired' ? 'session_expired' : undefined));
  }, [drop]);

  useEffect(() => {
    if (!getToken()) return;
    api<User>('/auth/me', { silent401: true })
      .then((u) => setUser(u))
      .catch(() => drop())
      .finally(() => setLoading(false));
  }, [drop]);

  // Expiration sur inactivité + renouvellement du jeton tant que l'utilisateur est actif.
  useEffect(() => {
    if (!user) return;
    const mark = () => { lastActivity.current = Date.now(); };
    const evts = ['mousemove', 'keydown', 'click', 'touchstart'];
    evts.forEach((e) => window.addEventListener(e, mark, { passive: true }));
    const timer = setInterval(async () => {
      const idle = (Date.now() - lastActivity.current) / 1000;
      if (idle > ttl.current) { drop('session_expired'); return; }
      const age = (Date.now() - lastRefresh.current) / 1000;
      if (age > ttl.current / 3 && idle < ttl.current / 3) {
        try {
          const r = await api<any>('/auth/refresh', { method: 'POST' });
          setToken(r.access_token); ttl.current = r.expires_in; lastRefresh.current = Date.now();
        } catch { /* le gestionnaire 401 s'en charge */ }
      }
    }, 15000);
    return () => { evts.forEach((e) => window.removeEventListener(e, mark)); clearInterval(timer); };
  }, [user, drop]);

  const login = async (identifier: string, password: string) => {
    const r = await api<any>('/auth/login', { method: 'POST', body: { identifier, password }, silent401: true });
    setToken(r.access_token);
    ttl.current = r.expires_in; lastRefresh.current = Date.now(); lastActivity.current = Date.now();
    setUser(r.user); setNotice(null);
    // Sans choix explicite de langue sur cet appareil, on applique la préférence du compte.
    try { if (!localStorage.getItem('fs_lang') && r.user.language !== lang) setLang(r.user.language); } catch { /* */ }
  };
  const logout = async () => {
    try { await api('/auth/logout', { method: 'POST' }); } catch { /* jeton déjà invalide */ }
    drop();
  };
  const can = (...p: string[]) => !!user && p.every((x) => user.permissions.includes(x));
  const refreshUser = async () => setUser(await api<User>('/auth/me'));
  return <AuthContext.Provider value={{ user, loading, notice, login, logout, can, refreshUser, clearNotice: () => setNotice(null) }}>{children}</AuthContext.Provider>;
}

export function useAuth(): Ctx {
  const c = useContext(AuthContext);
  if (!c) throw new Error('useAuth must be used inside <AuthProvider>');
  return c;
}
