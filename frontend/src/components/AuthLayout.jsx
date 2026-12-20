import { Link } from 'react-router-dom';

export default function AuthLayout({ eyebrow, title, description, children, wide = false, compact = false }) {
  return (
    <section className={`auth-screen${wide ? ' auth-screen-wide' : ''}${compact ? ' auth-screen-compact' : ''}`}>
      {/* Decorative background nodes */}
      <div className="auth-bg-decorations" aria-hidden="true">
        <div className="decor-blob decor-blob-pink"></div>
        <div className="decor-blob decor-blob-blue"></div>
        <div className="decor-blob decor-blob-teal"></div>
      </div>

      <div className={`auth-layout page-container${wide ? ' auth-layout-wide' : ''}`}>
        <div className="auth-intro">
          <div className="auth-intro-inner">
            <Link className="auth-brand" to="/" aria-label="Go to homepage">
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

            <span className="eyebrow eyebrow-teal">{eyebrow}</span>
            <h1>{title}</h1>
            <p className="auth-description">{description}</p>
            
            <div className="auth-highlights">
              <div className="auth-highlight-item">
                <span className="highlight-dot highlight-dot-blue"></span>
                <span>AI-Assisted Item &amp; Category Recognition</span>
              </div>
              <div className="auth-highlight-item">
                <span className="highlight-dot highlight-dot-pink"></span>
                <span>100% Administrator-Verified Community Partners</span>
              </div>
              <div className="auth-highlight-item">
                <span className="highlight-dot highlight-dot-amber"></span>
                <span>Direct Doorstep Pickup &amp; Route Logistics</span>
              </div>
            </div>

            <div className="auth-quote-card">
              <p>“Transforming surplus into life-changing support with complete transparency and verified handovers.”</p>
              <span>Community Impact Guarantee</span>
            </div>
          </div>
        </div>

        <div className="auth-panel-wrapper">
          <div className="auth-panel">
            {children}
          </div>
        </div>
      </div>
    </section>
  );
}
