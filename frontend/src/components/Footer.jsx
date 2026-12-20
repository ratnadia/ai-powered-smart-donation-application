import { Link } from 'react-router-dom';

export default function Footer() {
  return (
    <footer className="site-footer">
      <div className="footer-wrap">
        <div className="footer-col-main">
          <Link className="brand footer-brand" to="/">
            <span className="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" fill="currentColor" fillOpacity="0.2" />
              </svg>
            </span>
            <div className="brand-text">
              <strong>AI-Powered Smart Donation Application</strong>
              <span>Giving coordination platform</span>
            </div>
          </Link>
          <p className="footer-tagline">
            Intelligently connecting useful donations with local community requirements. Verified NGOs, transparent tracking, and coordinated handovers.
          </p>
        </div>

        <div className="footer-col-nav">
          <h4>Explore</h4>
          <nav className="footer-links" aria-label="Footer navigation">
            <Link to="/">Home</Link>
            <Link to="/donor/login">Donor Sign In</Link>
            <Link to="/donor/signup">Create Donor Account</Link>
            <Link to="/ngo/login">NGO Sign In</Link>
            <Link to="/ngo/signup">Register Organization</Link>
            <Link to="/admin/login">Staff &amp; Admin Portal</Link>
          </nav>
        </div>

        <div className="footer-col-trust">
          <h4>Platform Trust</h4>
          <ul className="footer-trust-list">
            <li><span className="trust-check">✓</span> Administrator-verified organizations</li>
            <li><span className="trust-check">✓</span> End-to-end donation pickup coordination</li>
            <li><span className="trust-check">✓</span> 100% accountable community giving</li>
          </ul>
        </div>
      </div>

      <div className="footer-bottom">
        <div className="footer-bottom-inner">
          <p>© {new Date().getFullYear()} AI-Powered Smart Donation Application. All rights reserved.</p>
          <span className="footer-note">Empowering communities through smart, sustainable giving.</span>
        </div>
      </div>
    </footer>
  );
}
