import { Route, Routes, useLocation, useParams } from 'react-router-dom';
import Footer from './components/Footer.jsx';
import Navbar from './components/Navbar.jsx';
import AdminLogin from './pages/AdminLogin.jsx';
import DonorLogin from './pages/DonorLogin.jsx';
import DonorSignup from './pages/DonorSignup.jsx';
import Home from './pages/Home.jsx';
import NgoLogin from './pages/NgoLogin.jsx';
import NgoSignup from './pages/NgoSignup.jsx';
import NotFound from './pages/NotFound.jsx';
import Portal from './pages/Portal.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';

function portal(role, page) {
  return <PortalRoute role={role} page={page} />;
}

function PortalRoute({ role, page }) {
  const { matchId } = useParams();
  return (
    <ProtectedRoute role={role}>
      <Portal role={role} page={page} matchId={matchId} />
    </ProtectedRoute>
  );
}

export default function App() {
  const location = useLocation();
  const isPortal = /^\/(donor|ngo|admin)\/(dashboard|donations|create-donation|find-ngos|matches(?:\/\d+)?|settings|requests|post-request|users|notifications)$/.test(location.pathname);
  return (
    <div className={`app-shell${isPortal ? ' app-shell-portal' : ''}`}>
      {!isPortal && <Navbar />}
      <main id="main-content">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/donor/login" element={<DonorLogin />} />
          <Route path="/donor/signup" element={<DonorSignup />} />
          <Route path="/ngo/login" element={<NgoLogin />} />
          <Route path="/ngo/signup" element={<NgoSignup />} />
          <Route path="/admin/login" element={<AdminLogin />} />
          <Route path="/donor/dashboard" element={portal('DONOR', 'dashboard')} />
          <Route path="/donor/donations" element={portal('DONOR', 'donations')} />
          <Route path="/donor/create-donation" element={portal('DONOR', 'create-donation')} />
          <Route path="/donor/find-ngos" element={portal('DONOR', 'find-ngos')} />
          <Route path="/donor/matches" element={portal('DONOR', 'matches')} />
          <Route path="/donor/matches/:matchId" element={portal('DONOR', 'match-detail')} />
          <Route path="/donor/notifications" element={portal('DONOR', 'notifications')} />
          <Route path="/donor/settings" element={portal('DONOR', 'settings')} />
          <Route path="/ngo/dashboard" element={portal('NGO', 'dashboard')} />
          <Route path="/ngo/requests" element={portal('NGO', 'requests')} />
          <Route path="/ngo/post-request" element={portal('NGO', 'post-request')} />
          <Route path="/ngo/matches" element={portal('NGO', 'matches')} />
          <Route path="/ngo/matches/:matchId" element={portal('NGO', 'match-detail')} />
          <Route path="/ngo/notifications" element={portal('NGO', 'notifications')} />
          <Route path="/ngo/settings" element={portal('NGO', 'settings')} />
          <Route path="/admin/dashboard" element={portal('ADMIN', 'dashboard')} />
          <Route path="/admin/users" element={portal('ADMIN', 'users')} />
          <Route path="/admin/notifications" element={portal('ADMIN', 'notifications')} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      {!isPortal && <Footer />}
    </div>
  );
}
