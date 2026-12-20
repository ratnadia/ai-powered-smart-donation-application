import { useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { useAuth } from './AuthProvider.jsx';

export default function Navbar() {
  const { user, isLoading, error, signOut } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();

  const closeMenu = () => setMobileMenuOpen(false);

  const getDashboardPath = () => {
    if (!user) return null;
    if (user.role === 'DONOR') return '/donor/dashboard';
    if (user.role === 'NGO') return '/ngo/dashboard';
    if (user.role === 'ADMIN') return '/admin/dashboard';
    return null;
  };

  const dashboardPath = getDashboardPath();

  return (
    <header className="site-header">
      <div className="nav-wrap">
        <Link className="brand" to="/" onClick={closeMenu} aria-label="AI-Powered Smart Donation Application home" title="AI-Powered Smart Donation Application">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" fill="currentColor" fillOpacity="0.15" />
            </svg>
          </span>
          <div className="brand-text">
            <strong>AI-Powered Smart Donation Application</strong>
            <span>Giving coordination platform</span>
          </div>
        </Link>

        {/* Mobile menu trigger */}
        <button
          className={`nav-toggle-btn ${mobileMenuOpen ? 'active' : ''}`}
          type="button"
          onClick={() => setMobileMenuOpen((open) => !open)}
          aria-expanded={mobileMenuOpen}
          aria-label="Toggle navigation menu"
        >
          <span className="nav-toggle-bar"></span>
          <span className="nav-toggle-bar"></span>
          <span className="nav-toggle-bar"></span>
        </button>

        <nav className={`primary-nav ${mobileMenuOpen ? 'open' : ''}`} aria-label="Main navigation">
          <NavLink to="/" end onClick={closeMenu}>Home</NavLink>
          <NavLink to="/donor/login" onClick={closeMenu}>Donor</NavLink>
          <NavLink to="/ngo/login" onClick={closeMenu}>NGO</NavLink>

          {user && dashboardPath && (
            <Link className="nav-dashboard-link" to={dashboardPath} onClick={closeMenu}>
              <span className="pulse-indicator"></span> Dashboard
            </Link>
          )}

          {user && (
            <div className="nav-session-pill">
              <span className="nav-session">Signed in: <strong>{user.name}</strong></span>
              <button className="nav-sign-out" type="button" onClick={() => { closeMenu(); signOut(); }} disabled={isLoading}>
                {isLoading ? 'Signing out…' : 'Sign out'}
              </button>
            </div>
          )}

          <NavLink className="nav-admin" to="/admin/login" onClick={closeMenu}>
            Staff &amp; Admin <span className="nav-arrow" aria-hidden="true">↗</span>
          </NavLink>
        </nav>
      </div>

      {error && <p className="nav-auth-error" role="alert">{error}</p>}
    </header>
  );
}
