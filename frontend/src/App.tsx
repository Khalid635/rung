import { lazy, Suspense, useEffect } from 'react';
import type { CSSProperties } from 'react';
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { toast, Toaster } from 'sonner';
import { AuthProvider, useAuth } from './hooks/useAuth';
import { useLanguage } from './i18n';
import { useTheme } from './hooks/useTheme';
import { AppShell } from './components/layout';
import { PaletteProvider } from './components/CommandPalette';
import { useSeoHead } from './lib/seo';
import Landing from './pages/Landing';
/* Batch 16, P4: only the landing stays eager — Privacy, Terms, the
   Auth pages and DemoLayout load on demand, so the first paint does
   not carry their code. */
const Privacy = lazy(() => import('./pages/Privacy'));
const Terms = lazy(() => import('./pages/Terms'));
const LoginPage = lazy(() => import('./pages/Auth').then((m) => ({ default: m.LoginPage })));
const RegisterPage = lazy(() => import('./pages/Auth').then((m) => ({ default: m.RegisterPage })));
const ForgotPasswordPage = lazy(() => import('./pages/Auth').then((m) => ({ default: m.ForgotPasswordPage })));
const ResetPasswordPage = lazy(() => import('./pages/Auth').then((m) => ({ default: m.ResetPasswordPage })));
const GoogleCallbackPage = lazy(() => import('./pages/Auth').then((m) => ({ default: m.GoogleCallbackPage })));
const DemoLayout = lazy(() => import('./pages/Demo'));
import NotFound from './pages/NotFound';
import { Skeleton } from './components/ui';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const Practice = lazy(() => import('./pages/Practice'));
const Revision = lazy(() => import('./pages/Revision'));
const Analytics = lazy(() => import('./pages/Analytics'));
const Calendar = lazy(() => import('./pages/Calendar'));
const WeeklyReport = lazy(() => import('./pages/WeeklyReport'));
const Postmortems = lazy(() => import('./pages/Postmortems'));
const Postmortem = lazy(() => import('./pages/Postmortem'));
const ProblemDetail = lazy(() => import('./pages/ProblemDetail'));
const Settings = lazy(() => import('./pages/Settings'));
const PublicProfile = lazy(() => import('./pages/PublicProfile'));
const Compare = lazy(() => import('./pages/Compare'));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function PageLoader() {
  return (
    <div className="flex flex-col gap-4 p-6">
      <Skeleton className="h-[118px] w-full" />
      <Skeleton className="h-[320px] w-full" />
    </div>
  );
}

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <PageLoader />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}

/* Palette comparison (premium-apply batch): ?palette=indigo switches the
   realtimecolors indigo variant (data-palette="indigo"); anything else —
   including no param — is the teal default. Never persisted, never the
   default; it exists so teal vs indigo can be screenshotted side-by-side
   for Khalid to decide with his eyes. */
function usePaletteParam() {
  const location = useLocation();
  useEffect(() => {
    const palette = new URLSearchParams(location.search).get('palette');
    if (palette === 'indigo') {
      document.documentElement.dataset.palette = 'indigo';
    } else {
      delete document.documentElement.dataset.palette;
    }
  }, [location.search]);
}

function AppRoutes() {
  const { theme, toggle: toggleTheme } = useTheme();
  const { t } = useLanguage();
  usePaletteParam();
  useSeoHead();
  /* Batch 5 — PWA update: the worker announces a new version; the user
     reloads when ready (never a forced reload mid-sync). */
  useEffect(() => {
    const onUpdate = () => {
      toast(t.pwaUpdateAvailable, {
        duration: 10_000,
        action: {
          label: t.pwaRefresh,
          onClick: () => window.location.reload(),
        },
      });
    };
    window.addEventListener('sw-update-available', onUpdate);
    return () => window.removeEventListener('sw-update-available', onUpdate);
  }, [t]);
  return (
    <PaletteProvider theme={theme} toggleTheme={toggleTheme}>
      <Toaster
        position="bottom-right"
        theme={theme}
        duration={4000}
        style={
          {
            '--normal-bg': 'var(--surface)',
            '--normal-text': 'var(--text)',
            '--normal-border': 'var(--border)',
            '--success-bg': 'var(--surface)',
            '--success-text': 'var(--text)',
            '--success-border': 'var(--border)',
          } as CSSProperties
        }
      />
      <Suspense fallback={<PageLoader />}>
        <Routes>
        <Route path="/" element={<Landing theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/privacy" element={<Privacy theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/terms" element={<Terms theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/login" element={<LoginPage theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/register" element={<RegisterPage theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/auth/callback" element={<GoogleCallbackPage />} />
        <Route path="/auth/forgot" element={<ForgotPasswordPage theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/auth/reset" element={<ResetPasswordPage theme={theme} toggleTheme={toggleTheme} />} />
        <Route path="/u/:handle" element={<PublicProfile />} />

        {/* Demo — full app on seeded data, no login, read-only */}
        <Route path="/demo" element={<DemoLayout theme={theme} toggleTheme={toggleTheme} />}>
          <Route index element={<Dashboard demo />} />
          <Route path="practice" element={<Practice demo />} />
          <Route path="revision" element={<Revision demo />} />
          <Route path="analytics" element={<Analytics demo />} />
          <Route path="calendar" element={<Calendar demo />} />
          <Route path="reports/weekly" element={<WeeklyReport demo />} />
          <Route path="postmortems" element={<Postmortems demo />} />
          <Route path="postmortems/:contestId" element={<Postmortem demo />} />
          <Route path="problems/:contestId/:index" element={<ProblemDetail demo />} />
          <Route path="settings" element={<Settings demo theme={theme} toggleTheme={toggleTheme} />} />
        </Route>

        {/* Real app — JWT required */}
        <Route
          path="/app"
          element={
            <RequireAuth>
              <AppShell theme={theme} toggleTheme={toggleTheme} base="/app">
                <Outlet />
              </AppShell>
            </RequireAuth>
          }
        >
          <Route index element={<Dashboard />} />
          <Route path="practice" element={<Practice />} />
          <Route path="revision" element={<Revision />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="calendar" element={<Calendar />} />
          <Route path="reports/weekly" element={<WeeklyReport />} />
          <Route path="postmortems" element={<Postmortems />} />
          <Route path="postmortems/:contestId" element={<Postmortem />} />
          <Route path="problems/:contestId/:index" element={<ProblemDetail />} />
          <Route path="compare" element={<Compare />} />
          <Route path="settings" element={<Settings theme={theme} toggleTheme={toggleTheme} />} />
        </Route>

        <Route path="*" element={<NotFound />} />
      </Routes>
      </Suspense>
    </PaletteProvider>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </QueryClientProvider>
  );
}
