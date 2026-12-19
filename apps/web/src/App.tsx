import { lazy, Suspense } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { ConnectionBanner } from './components/ConnectionBanner';
import { Navbar } from './components/Navbar';
import { AppProvider } from './context/AppContext';
import { LoginPage, RegisterPage } from './pages/AuthPages';
import LandingPage from './pages/LandingPage';
import NotFoundPage from './pages/NotFoundPage';
import ProfilePage from './pages/ProfilePage';
import ReportsPage from './pages/ReportsPage';

// Lazy-load heavy map, Recharts, and admin chunks for fast initial paint
const MapDashboardPage = lazy(() => import('./pages/MapDashboardPage'));
const RoutePlannerPage = lazy(() => import('./pages/RoutePlannerPage'));
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage'));
const AdminDashboardPage = lazy(() => import('./pages/AdminDashboardPage'));

function RouteLoader() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center text-sm font-medium text-[#102F36]/70">
      Loading SafeRoute AI module...
    </div>
  );
}

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <div className="flex min-h-screen flex-col bg-[#F4F3E9] text-[#102F36]">
          <Navbar />
          <ConnectionBanner />
          <main className="flex-1">
            <Suspense fallback={<RouteLoader />}>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/register" element={<RegisterPage />} />
                <Route path="/dashboard" element={<MapDashboardPage />} />
                <Route path="/routes" element={<RoutePlannerPage />} />
                <Route path="/segments/:segmentId" element={<MapDashboardPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/analytics" element={<AnalyticsPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="/admin" element={<AdminDashboardPage />} />
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
            </Suspense>
          </main>
        </div>
      </BrowserRouter>
    </AppProvider>
  );
}
