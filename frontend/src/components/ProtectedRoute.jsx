import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from './AuthProvider.jsx';

const homeByRole = {
  DONOR: '/donor/dashboard',
  NGO: '/ngo/dashboard',
  ADMIN: '/admin/dashboard',
};

export default function ProtectedRoute({ role, children }) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <main className="portal-message" role="status">Restoring your secure session…</main>;
  }
  if (!user) {
    const loginPath = role === 'ADMIN' ? '/admin/login' : `/${role.toLowerCase()}/login`;
    return <Navigate to={loginPath} replace state={{ from: location.pathname }} />;
  }
  if (user.role !== role) {
    return <Navigate to={homeByRole[user.role] || '/'} replace />;
  }

  return children;
}
