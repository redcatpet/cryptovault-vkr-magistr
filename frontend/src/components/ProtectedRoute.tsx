import { ReactElement } from 'react';
import { Navigate } from 'react-router-dom';
import { useAuthStore } from '@/store/auth';

export default function ProtectedRoute({ children }: { children: ReactElement }) {
  // Derive boolean directly so the component re-renders only when the token
  // value changes, not on every unrelated state update.
  const authed = useAuthStore((s) => !!s.accessToken);
  if (!authed) return <Navigate to="/login" replace />;
  return children;
}
