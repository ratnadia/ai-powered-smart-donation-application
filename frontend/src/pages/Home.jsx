import { Link } from 'react-router-dom';
import heroImage from '../assets/hero.jpg';
import foodImage from '../assets/food.jpg';
import communityImage from '../assets/donatebridge-hero-C4mmdhSF.jpg';
import './home-hero.css';

const journey = [
  {
    number: '01',
    title: 'List Available Items',
    text: 'Donors post items, quantities, and optional photos. Built-in AI helps identify items and categories instantly.',
  },
  {
    number: '02',
    title: 'See Verified Needs',
    text: 'Approved NGOs publish specific community requirements so resources always move where they are truly needed.',
  },
  {
    number: '03',
    title: 'Smart Matching & Logistics',
    text: 'Both parties agree on pickup schedules, exact map coordinates, and contact details with zero confusion.',
  },
  {
    number: '04',
    title: 'Verified Handover',
    text: 'Delivery proofs and digital receipt confirmations ensure 100% transparency from donor to recipient.',
  },
];

const categories = [
  {
    title: 'Food & Essentials',
    text: 'Staples, packaged goods, and daily hygiene supplies delivered to families and food pantries.',
    image: '/images/home/food.jpg',
  },
  {
    title: 'Clothing & Care',
    text: 'Give clean, wearable clothing and seasonal gear a meaningful second life in community shelters.',
    image: '/images/home/clothing.jpg',
  },
  {
    title: 'Books & Learning',
    text: 'Pass along textbooks, storybooks, and school supplies to empower youth and community libraries.',
    image: '/images/home/books.jpg',
  },
];

const Arrow = () => <span className="home-arrow" aria-hidden="true">→</span>;

export default function Home() {
  return (
    <div className="home-page">
      {/* 1. Hero Section */}
      <section className="hero-section" aria-labelledby="home-heading">
        <div className="hero-container">
          <div className="hero-content">
            <span className="hero-eyebrow">
              <span className="eyebrow-dot" /> AI-Powered Giving Coordination
            </span>
            <h1 id="home-heading" className="hero-title">
              Good things deserve <em>a next chapter.</em>
            </h1>
            <p className="hero-description">
              Intelligently connect useful donations with verified community needs. From surplus items to structured pickup logistics, ensure every act of generosity reaches the right hands.
            </p>
            <div className="hero-actions">
              <Link className="hero-btn hero-btn-primary" to="/donor/signup">
                Donate items <Arrow />
              </Link>
              <Link className="hero-btn hero-btn-secondary" to="/ngo/signup">
                I represent an NGO <Arrow />
              </Link>
            </div>
            <div className="hero-trust-bar">
              <div className="trust-item">
                <span className="trust-check">✓</span>
                <span>Verified Non-Profits</span>
              </div>
              <div className="trust-item">
                <span className="trust-check">✓</span>
                <span>AI-Assisted Matching</span>
              </div>
              <div className="trust-item">
                <span className="trust-check">✓</span>
                <span>Direct Pickup Tracking</span>
              </div>
            </div>
          </div>
          <div className="hero-visual">
            <div className="hero-illustration-frame">
              <img
                src={heroImage}
                alt="Joyful children supported by community donations and learning supplies"
                className="hero-illustration"
                loading="eager"
              />
            </div>
          </div>
        </div>
      </section>

      {/* 2. Participation Section (Donors vs NGOs) */}
      <section className="participation-section" aria-labelledby="participation-heading">
        <div className="section-container">
          <div className="section-header-centered">
            <span className="section-kicker">Two Ways to Participate</span>
            <h2 id="participation-heading" className="section-title">
              Built for Both Sides of Generosity
            </h2>
            <p className="section-subtitle">
              Whether you have resources to share or lead an organization addressing local need, our platform creates a smooth, respectful bridge.
            </p>
          </div>
          <div className="participation-grid">
            {/* Donor Card */}
            <article className="participation-card donor-card">
              <div className="participation-media">
                <img
                  src={foodImage}
                  alt="Volunteers organizing and loading essential supply boxes for community distribution"
                  loading="lazy"
                  className="participation-img"
                />
              </div>
              <div className="participation-body">
                <span className="card-badge badge-coral">For Donors</span>
                <h3 className="card-title">Share Resources with Purpose</h3>
                <p className="card-desc">
                  List spare items in seconds. Upload a quick photo to let AI categorize and verify condition, then connect with community organizations requesting your exact items.
                </p>
                <ul className="card-features">
                  <li>Direct connection with verified local initiatives</li>
                  <li>Convenient doorstep pickup coordination</li>
                  <li>Real-time handover and delivery confirmations</li>
                </ul>
                <Link className="participation-link link-coral" to="/donor/signup">
                  Start donating today <Arrow />
                </Link>
              </div>
            </article>

            {/* NGO Card */}
            <article className="participation-card ngo-card">
              <div className="participation-media">
                <img
                  src={communityImage}
                  alt="Hands joined in unity symbolizing verified NGO partners and community collaboration"
                  loading="lazy"
                  className="participation-img"
                />
              </div>
              <div className="participation-body">
                <span className="card-badge badge-lilac">For NGOs &amp; Charities</span>
                <h3 className="card-title">Empower Your Community Work</h3>
                <p className="card-desc">
                  Publish specific item requests, required quantities, and receiving locations. Review donor offers, coordinate pickup logistics with your team, and receive supplies with confidence.
                </p>
                <ul className="card-features">
                  <li>Targeted requests matched directly to local surplus</li>
                  <li>Integrated map location and route coordination</li>
                  <li>Secure digital proof of delivery and distribution</li>
                </ul>
                <Link className="participation-link link-lilac" to="/ngo/signup">
                  Register your organization <Arrow />
                </Link>
              </div>
            </article>
          </div>
        </div>
      </section>

      {/* 3. How It Works Section */}
      <section className="journey-section" id="how-it-works" aria-labelledby="journey-heading">
        <div className="section-container">
          <div className="section-header-centered">
            <span className="section-kicker">Transparent Workflow</span>
            <h2 id="journey-heading" className="section-title">
              How Smart Donation Works
            </h2>
            <p className="section-subtitle">
              Four structured steps ensure every donation moves from donor to recipient with absolute transparency.
            </p>
          </div>
          <div className="journey-grid">
            {journey.map((item) => (
              <article className="journey-card" key={item.number}>
                <span className="journey-number">{item.number}</span>
                <h3 className="journey-title">{item.title}</h3>
                <p className="journey-text">{item.text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* 4. Donation Categories */}
      <section className="categories-section" aria-labelledby="category-heading">
        <div className="section-container">
          <div className="section-header-split">
            <div>
              <span className="section-kicker">What You Can Give</span>
              <h2 id="category-heading" className="section-title">
                Resources That Shape Everyday Lives
              </h2>
            </div>
            <p className="section-header-intro">
              We focus on practical, high-impact items that local non-profits and community centres can immediately distribute.
            </p>
          </div>
          <div className="category-grid">
            {categories.map((cat) => (
              <article className="category-card" key={cat.title}>
                <div className="category-image-wrap">
                  <img src={cat.image} alt={cat.title} loading="lazy" />
                  <div className="category-overlay" />
                </div>
                <div className="category-copy">
                  <h3 className="category-title">{cat.title}</h3>
                  <p className="category-text">{cat.text}</p>
                  <Link
                    to="/donor/signup"
                    className="category-action"
                    aria-label={`Donate ${cat.title}`}
                  >
                    Donate this category <Arrow />
                  </Link>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* 5. Community & Impact Section */}
      <section className="community-section" aria-labelledby="community-heading">
        <div className="section-container">
          <div className="community-split">
            <div className="community-copy">
              <span className="section-kicker">Accountability &amp; Care</span>
              <h2 id="community-heading" className="section-title">
                Giving works best when everyone can see the journey.
              </h2>
              <p className="community-lede">
                Behind every delivery is a verified network of volunteers, donors, and non-profit leaders making sure nothing is wasted.
              </p>
              <div className="impact-points-list">
                <div className="impact-point">
                  <div className="impact-icon">↗</div>
                  <div>
                    <h4>Direct Logistics</h4>
                    <p>Map-pinned pickup coordinates and flexible time windows minimize missed handovers.</p>
                  </div>
                </div>
                <div className="impact-point">
                  <div className="impact-icon">✓</div>
                  <div>
                    <h4>Vetted Organizations</h4>
                    <p>Every NGO is reviewed by administrators before requesting community resources.</p>
                  </div>
                </div>
                <div className="impact-point">
                  <div className="impact-icon">◎</div>
                  <div>
                    <h4>AI-Assisted Efficiency</h4>
                    <p>Automated object detection and condition checks accelerate listing and matching.</p>
                  </div>
                </div>
              </div>
              <Link className="community-btn" to="/donor/signup">
                Join our giving community <Arrow />
              </Link>
            </div>
            <div className="community-gallery">
              <div className="gallery-card card-main">
                <img
                  src="/images/home/sorting.jpg"
                  alt="Volunteers sorting and packing community donations"
                  loading="lazy"
                />
                <div className="gallery-caption">
                  <strong>Practical care</strong>
                  <span>Every bundle sorted and verified</span>
                </div>
              </div>
              <div className="gallery-card card-sub">
                <img
                  src="/images/home/about.jpg"
                  alt="Volunteers working together outdoors"
                  loading="lazy"
                />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Final Call to Action */}
      <section className="final-cta-section" aria-labelledby="cta-heading">
        <div className="section-container">
          <div className="final-cta-card sky-gradient">
            <div className="final-cta-inner">
              <span className="cta-kicker">Make a Difference, Deliberately</span>
              <h2 id="cta-heading" className="cta-title">
                Put useful things in the hands that need them.
              </h2>
              <p className="cta-text">
                Connect with verified local organizations today. Sign up in minutes and transform surplus into life-changing community support.
              </p>
              <div className="cta-actions">
                <Link className="cta-btn cta-btn-white" to="/donor/signup">
                  Create a Donor Account <Arrow />
                </Link>
                <Link className="cta-btn cta-btn-outline" to="/ngo/login">
                  NGO Sign In <Arrow />
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
