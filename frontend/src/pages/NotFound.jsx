import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <section className="not-found page-container">
      <div className="not-found-card">
        <div className="not-found-badge">
          <span className="eyebrow eyebrow-pink">404 Error</span>
        </div>
        <div className="not-found-illustration" aria-hidden="true">
          <div className="illustration-bubble bubble-1">4</div>
          <div className="illustration-bubble bubble-2">0</div>
          <div className="illustration-bubble bubble-3">4</div>
        </div>
        <h1>Let’s find our way back.</h1>
        <p>The page you are looking for may have moved, expired, or may not exist in this portal.</p>
        <div className="not-found-actions">
          <Link className="button button-primary button-lg" to="/">
            <span>Return to Home</span>
            <span aria-hidden="true">→</span>
          </Link>
          <Link className="button button-secondary button-lg" to="/donor/login">
            <span>Donor Sign In</span>
          </Link>
        </div>
      </div>
    </section>
  );
}
