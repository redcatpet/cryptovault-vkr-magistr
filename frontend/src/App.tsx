import { useEffect } from 'react';
import { Navigate, Route, Routes, useNavigate } from 'react-router-dom';
import { setNavigate } from '@/api/client';
import Layout from '@/components/Layout';
import ProtectedRoute from '@/components/ProtectedRoute';
import Login from '@/pages/Login';
import Register from '@/pages/Register';
import ForgotPassword from '@/pages/ForgotPassword';
import ResetPassword from '@/pages/ResetPassword';
import VerifyEmail from '@/pages/VerifyEmail';
import Dashboard from '@/pages/Dashboard';
import Portfolios from '@/pages/Portfolios';
import PortfolioDetail from '@/pages/PortfolioDetail';
import PortfolioRecommendation from '@/pages/PortfolioRecommendation';
import RiskProfile from '@/pages/RiskProfile';
import Analytics from '@/pages/Analytics';
import Market from '@/pages/Market';
import CoinDetail from '@/pages/CoinDetail';
import Alerts from '@/pages/Alerts';
import Watchlist from '@/pages/Watchlist';
import Settings from '@/pages/Settings';

export default function App() {
  const navigate = useNavigate();
  useEffect(() => {
    setNavigate((path, opts) => navigate(path, opts));
    return () => setNavigate(null);
  }, [navigate]);

  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/portfolios" element={<Portfolios />} />
        <Route path="/portfolios/:portfolioId" element={<PortfolioDetail />} />
        <Route
          path="/portfolios/:portfolioId/recommendation"
          element={<PortfolioRecommendation />}
        />
        <Route path="/risk-profile" element={<RiskProfile />} />
        <Route path="/analytics/:portfolioId" element={<Analytics />} />
        <Route path="/market" element={<Market />} />
        <Route path="/coins/:coinId" element={<CoinDetail />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/watchlist" element={<Watchlist />} />
        <Route path="/settings" element={<Settings />} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
