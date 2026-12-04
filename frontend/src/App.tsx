import { ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useAuth } from './auth/AuthContext';
import { Layout } from './components/Layout';
import { Loading } from './components/ui';
import { AdminPage } from './pages/Admin';
import { AlertDetail, AlertsPage } from './pages/Alerts';
import { DashboardPage } from './pages/Dashboard';
import { ForgotPage, LoginPage, ResetPage } from './pages/Login';
import { ForbiddenPage, InvestigationsPage, NotFoundPage, ProfilePage, ReportsPage } from './pages/Misc';
import { ImportPage } from './pages/Import';
import { TransactionDetail, TransactionsPage } from './pages/Transactions';

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <>{children}</>;
}

/** Garde de route : les permissions réelles sont aussi contrôlées côté serveur. */
export function RequirePerm({ perms, any, children }: { perms: string[]; any?: boolean; children: ReactNode }) {
  const { can } = useAuth();
  const ok = any ? perms.some((p) => can(p)) : can(...perms);
  return ok ? <>{children}</> : <ForbiddenPage />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPage />} />
      <Route path="/reset-password" element={<ResetPage />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<DashboardPage />} />
        <Route path="transactions" element={<RequirePerm perms={['transactions:read']}><TransactionsPage /></RequirePerm>} />
        <Route path="transactions/:id" element={<RequirePerm perms={['transactions:read']}><TransactionDetail /></RequirePerm>} />
        <Route path="import" element={<RequirePerm perms={['imports:create']}><ImportPage /></RequirePerm>} />
        <Route path="alerts" element={<RequirePerm perms={['alerts:read']}><AlertsPage /></RequirePerm>} />
        <Route path="alerts/:id" element={<RequirePerm perms={['alerts:read']}><AlertDetail /></RequirePerm>} />
        <Route path="investigations" element={<RequirePerm perms={['alerts:read']}><InvestigationsPage /></RequirePerm>} />
        <Route path="reports" element={<RequirePerm perms={['reports:export']}><ReportsPage /></RequirePerm>} />
        <Route path="admin" element={<RequirePerm any perms={['users:read', 'settings:read', 'models:read', 'audit:read']}><AdminPage /></RequirePerm>} />
        <Route path="profile" element={<ProfilePage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
