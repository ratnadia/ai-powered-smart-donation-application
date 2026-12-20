import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  apiRequest,
  adminUserAction,
  getAdminOverview,
  getAdminUsers,
  getPortalNotifications,
  getPortalUnreadCount,
  markPortalNotificationRead,
  markAllPortalNotificationsRead,
} from '../api/auth.js';
import { useAuth } from '../components/AuthProvider.jsx';
import FormMessage from '../components/FormMessage.jsx';
import ImageAnalysisPanel from '../components/ImageAnalysisPanel.jsx';
import SpeechTextField from '../components/SpeechTextField.jsx';
import './portal.css';

const MapLocationPicker = lazy(() => import('../components/MapLocationPicker.jsx'));

const links = {
  DONOR: [
    ['dashboard', 'Overview', '/donor/dashboard'],
    ['donations', 'My donations', '/donor/donations'],
    ['create-donation', 'Post a donation', '/donor/create-donation'],
    ['find-ngos', 'Find NGOs', '/donor/find-ngos'],
    ['matches', 'Matches & pickups', '/donor/matches'],
    ['notifications', 'Notifications', '/donor/notifications'],
    ['settings', 'Profile settings', '/donor/settings'],
  ],
  NGO: [
    ['dashboard', 'Overview', '/ngo/dashboard'],
    ['requests', 'My requests', '/ngo/requests'],
    ['post-request', 'Post a Request', '/ngo/post-request'],
    ['matches', 'Discover & matches', '/ngo/matches'],
    ['notifications', 'Notifications', '/ngo/notifications'],
    ['settings', 'Profile settings', '/ngo/settings'],
  ],
  ADMIN: [
    ['dashboard', 'Overview', '/admin/dashboard'],
    ['users', 'Users & approvals', '/admin/users'],
    ['notifications', 'Notifications', '/admin/notifications'],
  ],
};

const navigationIcons = {
  dashboard: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  donations: <><path d="m3 7 9-4 9 4v10l-9 4-9-4z" /><path d="m3 7 9 4 9-4M12 11v10" /></>,
  'create-donation': <><path d="M12 5v14M5 12h14" /><circle cx="12" cy="12" r="9" /></>,
  'find-ngos': <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 4.5 4.5M8 10.8h5.6M10.8 8v5.6" /></>,
  matches: <><path d="M7 7h12l-3-3M17 17H5l3 3" /><path d="M19 7a7 7 0 0 1 0 10M5 17A7 7 0 0 1 5 7" /></>,
  notifications: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.6a8 8 0 0 1-1.5.9l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.5-.9l-1.7.6-1.4-2.4 1.4-1.1a7 7 0 0 1 0-1.8l-1.4-1.1 1.4-2.4 1.7.6a8 8 0 0 1 1.5-.9l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.5.9l1.7-.6 1.4 2.4-1.4 1.1a7 7 0 0 1 0 1.7Z" transform="translate(-1 -1) scale(1.08)" /></>,
  requests: <><rect x="5" y="4" width="14" height="17" rx="2" /><path d="M9 4V3h6v1M9 10h6M9 14h6M9 18h3" /></>,
  'post-request': <><path d="M12 5v14M5 12h14" /><circle cx="12" cy="12" r="9" /></>,
  users: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20v-1.5A4.5 4.5 0 0 1 7 14h4a4.5 4.5 0 0 1 4.5 4.5V20M16 5a3.5 3.5 0 0 1 0 6.8M18 14.5a4.5 4.5 0 0 1 3.5 4.4V20" /></>,
};

const quantityUnits = [
  ['items', 'Items'],
  ['pieces', 'Pieces'],
  ['kg', 'Kilograms (kg)'],
  ['g', 'Grams (g)'],
  ['L', 'Litres (L)'],
  ['mL', 'Millilitres (mL)'],
  ['boxes', 'Boxes'],
  ['packs', 'Packs'],
  ['pairs', 'Pairs'],
  ['sets', 'Sets'],
  ['other', 'Other'],
];

const detailedAddressFields = [
  ['house_number', 'Address / House Number', 80, false],
  ['building', 'Flat / Apartment / Building Name', 120, false],
  ['street_address', 'Street / Road Name', 180, true],
  ['area', 'Area / Locality', 120, false],
  ['landmark', 'Landmark (Optional)', 120, false],
  ['city', 'City', 80, true],
  ['district', 'District', 80, false],
  ['state', 'State', 80, true],
  ['pin_code', 'PIN Code', 6, true],
];

function emptyDetailedAddress() {
  return Object.fromEntries(detailedAddressFields.map(([name]) => [name, '']));
}

function fullAddressText(address) {
  return detailedAddressFields
    .map(([name]) => address?.[name]?.trim())
    .filter(Boolean)
    .join(', ');
}

function hasCompleteDetailedAddress(address) {
  return detailedAddressFields
    .filter(([, , , required]) => required)
    .every(([name]) => Boolean(address?.[name]?.trim()));
}

function detailedAddressFromMapLocation(location, existing = emptyDetailedAddress()) {
  if (!location) return existing;
  const cleanPin = (val) => {
    if (val === null || val === undefined) return '';
    const cleaned = String(val).trim().replace(/\s+/g, '');
    return /^[1-9]\d{5}$/.test(cleaned) ? cleaned : (cleaned.length === 6 && /^\d{6}$/.test(cleaned) ? cleaned : '');
  };

  const mapValues = {
    house_number: location.house_number || location.housenumber || location.houseNumber || location.street_number || location.streetNumber || '',
    building: location.building || (location.name && location.name !== location.street && location.name !== location.city && location.name !== location.area ? location.name : ''),
    street_address: location.street_address || location.streetAddress || location.street || location.road || location.name || '',
    area: location.area || location.locality || location.suburb || location.neighbourhood || location.subdistrict || '',
    landmark: location.landmark || '',
    city: location.city || location.town || location.village || location.municipality || location.county || '',
    district: location.district || location.county || location.administrative_area_level_2 || location.state_district || location.city_district || '',
    state: location.state || location.province || location.administrative_area_level_1 || '',
    pin_code: cleanPin(location.pin_code || location.postal_code || location.postalCode || location.postcode) || cleanPin(existing?.pin_code) || '',
  };

  const result = Object.fromEntries(detailedAddressFields.map(([name]) => [
    name,
    typeof mapValues[name] === 'string' && mapValues[name].trim()
      ? mapValues[name].trim()
      : (typeof existing?.[name] === 'string' ? existing[name].trim() : ''),
  ]));

  if (location.latitude != null && location.latitude !== '') {
    result.latitude = String(location.latitude);
  } else if (existing?.latitude != null && existing.latitude !== '') {
    result.latitude = String(existing.latitude);
  }

  if (location.longitude != null && location.longitude !== '') {
    result.longitude = String(location.longitude);
  } else if (existing?.longitude != null && existing.longitude !== '') {
    result.longitude = String(existing.longitude);
  }

  result.country = location.country || existing?.country || 'India';

  return result;
}

function DetailedAddressFields({ value, onChange, disabled = false, showSpeechControls = true }) {
  return <div className="portal-address-fields field-full">
    {detailedAddressFields.map(([name, label, maxLength, required]) => (
      <SpeechTextField
        key={name}
        label={label}
        inputType="text"
        value={value[name] || ''}
        onChange={(fieldValue) => onChange((current) => ({ ...current, [name]: fieldValue }))}
        disabled={disabled}
        maxLength={maxLength}
        required={required}
        inputMode={name === 'pin_code' ? 'numeric' : undefined}
        pattern={name === 'pin_code' ? '[1-9][0-9]{5}' : undefined}
        placeholder={name === 'pin_code' ? '6-digit PIN code' : undefined}
        pinCode={name === 'pin_code'}
        showSpeechControls={showSpeechControls}
      />
    ))}
  </div>;
}

function rows(payload) {
  return Array.isArray(payload) ? payload : payload?.results || [];
}

function announceNotificationsChanged() {
  window.dispatchEvent(new Event('donatebridge:notifications-updated'));
}

function usePageData(loader, dependencies = []) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const requestIdRef = useRef(0);
  const refresh = useCallback(async () => {
    const requestId = ++requestIdRef.current;
    setLoading(true);
    setError('');
    try {
      const result = await loader();
      if (requestId !== requestIdRef.current) return false;
      setData(result);
      return true;
    } catch (loadError) {
      if (requestId === requestIdRef.current) setError(loadError.message);
      return false;
    } finally {
      if (requestId === requestIdRef.current) setLoading(false);
    }
  // Loader identity is intentionally stabilized by callers or scoped to this screen.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencies);

  useEffect(() => {
    refresh();
    return () => { requestIdRef.current += 1; };
  }, [refresh]);
  return { data, error, loading, refresh, setData };
}

function PortalFrame({ page, role, children }) {
  const { user, signOut, isLoading, error: authError } = useAuth();
  const [unreadCount, setUnreadCount] = useState(0);
  const [notificationError, setNotificationError] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return window.localStorage.getItem('donatebridge:sidebar-collapsed') === 'true';
    } catch {
      return false;
    }
  });
  const menuToggleRef = useRef(null);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [previewNotifications, setPreviewNotifications] = useState([]);
  const [previewLoading, setPreviewLoading] = useState(false);
  const linksForRole = links[role] || [];
  const roleTitle = role === 'NGO' ? 'Organization portal' : role === 'ADMIN' ? 'Administration' : 'Donor portal';
  useEffect(() => {
    if (!sidebarOpen) return undefined;
    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setSidebarOpen(false);
        menuToggleRef.current?.focus();
      }
    }
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [sidebarOpen]);
  useEffect(() => {
    try {
      window.localStorage.setItem('donatebridge:sidebar-collapsed', String(sidebarCollapsed));
    } catch {
      // A blocked storage preference must not affect portal navigation.
    }
  }, [sidebarCollapsed]);
  useEffect(() => {
    if (!sidebarOpen || !window.matchMedia('(max-width: 960px)').matches) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previousOverflow; };
  }, [sidebarOpen]);
  useEffect(() => {
    let active = true;
    const refreshCount = () => getPortalUnreadCount(role)
      .then((result) => {
        if (!active) return;
        setUnreadCount(result.unread_count);
        setNotificationError('');
      })
      .catch((requestError) => { if (active) setNotificationError(requestError.message); });
    refreshCount();
    const intervalId = window.setInterval(refreshCount, 30000);
    window.addEventListener('donatebridge:notifications-updated', refreshCount);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener('donatebridge:notifications-updated', refreshCount);
    };
  }, [role]);
  async function toggleNotifications() {
    if (notificationOpen) {
      setNotificationOpen(false);
      return;
    }
    setNotificationOpen(true);
    setPreviewLoading(true);
    setNotificationError('');
    try {
      setPreviewNotifications(rows(await getPortalNotifications(role)).slice(0, 5));
    } catch (requestError) {
      setNotificationError(requestError.message);
    } finally {
      setPreviewLoading(false);
    }
  }
  return (
    <div className={`portal-shell portal-shell-${role.toLowerCase()} portal-page-${page}${sidebarCollapsed ? ' sidebar-collapsed' : ''}`}>
      <div
        className={`portal-sidebar-backdrop ${sidebarOpen ? 'active' : ''}`}
        onClick={() => setSidebarOpen(false)}
        aria-hidden="true"
      />
      <aside id="portal-sidebar" className={`portal-sidebar ${sidebarOpen ? 'open' : ''}`}>
        <Link className="portal-brand" to="/" onClick={() => setSidebarOpen(false)} aria-label="AI-Powered Smart Donation Application home" title="AI-Powered Smart Donation Application">
          <div className="portal-brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z" fill="currentColor" fillOpacity="0.2" />
            </svg>
          </div>
          <div className="portal-brand-text">
            <strong>AI-Powered Smart Donation Application</strong>
            <span>Giving coordination platform</span>
          </div>
        </Link>
        <div className="portal-role-badge">
          <span className="role-dot" aria-hidden="true"></span>
          <span>{roleTitle}</span>
        </div>
        <button
          className="portal-sidebar-collapse-toggle"
          type="button"
          onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
          aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!sidebarCollapsed}
          title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m14 6-6 6 6 6" />
            <path d="M20 6v12" />
          </svg>
          <span>{sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}</span>
        </button>
        <nav aria-label={`${roleTitle} navigation`}>
          {linksForRole.map(([key, label, path]) => (
            <NavLink
              key={key}
              to={path}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) => `portal-nav-link${isActive ? ' active' : ''}`}
              data-tooltip={label}
              aria-label={sidebarCollapsed ? label : undefined}
            >
              <span className="portal-nav-label">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  {navigationIcons[key]}
                </svg>
                {label}
              </span>
              {key === 'notifications' && unreadCount > 0 && (
                <span className="portal-unread-badge">{unreadCount}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="portal-account">
          <div className="portal-user-meta">
            <div className="portal-avatar">
              {(user?.name || user?.email || 'U').charAt(0).toUpperCase()}
            </div>
            <span className="portal-user-name">{user?.name || user?.email}</span>
          </div>
          <button className="portal-sign-out-btn" type="button" onClick={signOut} disabled={isLoading}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 17l5-5-5-5" /><path d="M15 12H3" /><path d="M21 19V5a2 2 0 0 0-2-2h-6" /></svg>
            <span className="portal-sign-out-label">{isLoading ? 'Signing out…' : 'Sign out'}</span>
          </button>
        </div>
      </aside>
      <section className="portal-main">
        <header className="portal-header">
          <div className="portal-header-left">
            <button
              ref={menuToggleRef}
              className="portal-mobile-toggle"
              type="button"
              onClick={() => setSidebarOpen((open) => !open)}
              aria-label="Toggle navigation drawer"
              aria-expanded={sidebarOpen}
              aria-controls="portal-sidebar"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="3" y1="12" x2="21" y2="12"></line>
                <line x1="3" y1="6" x2="21" y2="6"></line>
                <line x1="3" y1="18" x2="21" y2="18"></line>
              </svg>
            </button>
            <div>
              <p className="eyebrow eyebrow-teal">{roleTitle}</p>
              <h1>{pageTitle(role, page)}</h1>
              {page !== 'dashboard' && <p className="portal-page-description">{pageDescription(role, page)}</p>}
            </div>
          </div>
          <div className="portal-header-actions">
            <div className="portal-notification-menu">
              <button
                type="button"
                className="portal-notification-trigger"
                aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread` : ''}`}
                aria-expanded={notificationOpen}
                aria-controls="portal-notification-popover"
                onClick={toggleNotifications}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />
                  <path d="M10 21h4" />
                </svg>
                {unreadCount > 0 && <span className="portal-notification-badge">{unreadCount > 99 ? '99+' : unreadCount}</span>}
              </button>
              {notificationOpen && <div className="portal-notification-popover" id="portal-notification-popover">
                <div className="portal-notification-popover-heading">
                  <strong>Notifications</strong>
                  <Link to={`/${role.toLowerCase()}/notifications`} onClick={() => setNotificationOpen(false)}>View all</Link>
                </div>
                {previewLoading ? <p className="portal-notice" role="status">Loading notifications…</p>
                  : previewNotifications.length ? previewNotifications.map((notification) => (
                    <Link
                      className={`portal-notification-preview${notification.is_read ? '' : ' unread'}`}
                      key={notification.id}
                      to={`/${role.toLowerCase()}/notifications`}
                      onClick={() => setNotificationOpen(false)}
                    >
                      <strong>{notification.notification_type.replaceAll('_', ' ')}</strong>
                      <span>{notification.message}</span>
                      <small>{new Date(notification.created_at).toLocaleString()}</small>
                    </Link>
                  )) : <p className="portal-notice">You’re all caught up.</p>}
              </div>}
            </div>
            {user?.name && (
              <div className="portal-user-chip">
                <span className="portal-user-chip-avatar" aria-hidden="true">{user.name.charAt(0).toUpperCase()}</span>
                <span>{user.name}</span>
              </div>
            )}
          </div>
        </header>
        <div className={`portal-route-content${page === 'dashboard' ? ' portal-dashboard-content' : ''}`}>
          {page === 'dashboard' && <PortalWelcome role={role} userName={user?.name} />}
          {authError && <p className="portal-error" role="alert">{authError}</p>}
          {notificationError && <p className="portal-error" role="alert">{notificationError}</p>}
          <div className="portal-page-content">{children}</div>
        </div>
      </section>
    </div>
  );
}

function pageTitle(role, page) {
  if (page === 'match-detail') return 'Match details';
  if (role === 'NGO' && page === 'matches') return 'Donations & matches';
  if (page !== 'dashboard') {
    const match = (links[role] || []).find(([key]) => key === page);
    return match?.[1] || 'Portal';
  }
  return role === 'ADMIN' ? 'Platform overview' : 'Dashboard';
}

function pageDescription(role, page) {
  const descriptions = {
    'DONOR:donations': 'Manage published donations, available quantities, and allocation progress.',
    'DONOR:create-donation': 'Publish a donation with photo upload, camera capture, AI assistance, and speech-to-text.',
    'DONOR:find-ngos': 'Explore verified organizations and find community needs that match your donations.',
    'DONOR:matches': 'Track donor requests, confirmed matches, pickup schedules, and completed handovers.',
    'DONOR:notifications': 'Stay up to date on donation requests, pickups, and account activity.',
    'DONOR:settings': 'Keep your personal details and account security up to date.',
    'NGO:requests': 'Review and manage community requirements, track committed and received quantities, and manage delivery addresses.',
    'NGO:post-request': 'Publish a new community donation requirement with AI item suggestions, voice input, and location selection.',
    'NGO:matches': 'Discover compatible donations, request available quantities, and coordinate collection.',
    'NGO:notifications': 'Review updates about donor responses, pickups, and delivery confirmations.',
    'NGO:settings': 'Manage organization details, contact information, delivery locations, and security.',
    'ADMIN:users': 'Review applications and manage donor and organization access.',
    'ADMIN:notifications': 'Review platform-wide alerts and account activity.',
    'DONOR:match-detail': 'Review match participants, quantities, pickup details, and delivery evidence.',
    'NGO:match-detail': 'Review match participants, quantities, pickup details, and delivery evidence.',
  };
  return descriptions[`${role}:${page}`] || 'Review your AI-Powered Smart Donation Application workspace and recent activity.';
}

function Notice({ error, loading, empty, children }) {
  if (loading) return <div className="portal-state portal-state-loading" role="status" aria-live="polite"><span className="portal-spinner" aria-hidden="true" />Loading your data…</div>;
  if (error) return <div className="portal-state portal-state-error" role="alert"><span className="portal-state-icon" aria-hidden="true">!</span><span>{error}</span></div>;
  if (empty) return <div className="portal-state portal-state-empty"><span className="portal-state-icon" aria-hidden="true">⌁</span><span>{empty}</span></div>;
  return children;
}

function StatIcon({ title }) {
  const normalizedTitle = title.toLowerCase();
  const icon = /pending|rejected|approval|unread|sign-in/.test(normalizedTitle)
    ? <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></>
    : /pickup|received|matched|committed/.test(normalizedTitle)
      ? <><path d="M4 8h11" /><path d="m11 4 4 4-4 4" /><path d="M20 16H9" /><path d="m13 12-4 4 4 4" /></>
      : /request|donation|item|quantity|active/.test(normalizedTitle)
        ? <><path d="m4 8 8-4 8 4v9l-8 4-8-4z" /><path d="m4 8 8 4 8-4M12 12v9" /></>
        : <><circle cx="9" cy="8" r="3" /><path d="M3.5 20v-1.5A4.5 4.5 0 0 1 8 14h2a4.5 4.5 0 0 1 4.5 4.5V20" /><path d="M16 5.5a3 3 0 0 1 0 5.8M17 14h.5a3.5 3.5 0 0 1 3.5 3.5V20" /></>;
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{icon}</svg>;
}

function StatCard({ title, value }) {
  return (
    <article className="portal-stat">
      <div className="portal-stat-top"><span>{title}</span><span className="portal-stat-icon"><StatIcon title={title} /></span></div>
      <strong>{value ?? 0}</strong>
    </article>
  );
}

function QuantityUnitFields({ unit, setUnit, customUnit, setCustomUnit, disabled = false }) {
  return <>
    <label>Unit<select required value={unit} onChange={(event) => setUnit(event.target.value)} disabled={disabled}>
      <option value="">Choose a unit</option>
      {quantityUnits.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
    </select></label>
    {unit === 'other' && <SpeechTextField label="Custom unit" inputType="text" value={customUnit} onChange={setCustomUnit} disabled={disabled} maxLength={24} placeholder="e.g. sacks" showSpeechControls={false} />}
  </>;
}

function CataloguePicker({
  catalog, category, setCategory, item, setItem, customItemName,
  setCustomItemName, setUnit, disabled = false,
}) {
  const [itemSearch, setItemSearch] = useState('');
  const categories = [...new Map(catalog.map((entry) => [
    String(entry.category), { id: String(entry.category), name: entry.category_name },
  ])).values()];
  const categoryItems = catalog.filter((entry) => String(entry.category) === category);
  const visibleItems = categoryItems.filter((entry) => (
    entry.name.toLocaleLowerCase().includes(itemSearch.trim().toLocaleLowerCase())
  ));
  const selectedItem = catalog.find((entry) => String(entry.id) === item);
  function chooseSpokenItem(transcript) {
    if (!category) return;
    const spoken = normalizeVoiceWords(transcript);
    const matches = categoryItems.filter((entry) => {
      const name = normalizeVoiceWords(entry.name);
      return name === spoken || spoken.includes(name) || name.includes(spoken);
    });
    const bestMatch = matches.sort((a, b) => b.name.length - a.name.length)[0];
    if (bestMatch) selectItem(String(bestMatch.id));
  }
  function selectItem(value) {
    setItem(value);
    setCustomItemName('');
    const sourceUnit = catalog.find((entry) => String(entry.id) === value)?.unit;
    const unitAliases = {
      item: 'items', items: 'items', piece: 'pieces', pieces: 'pieces',
      kilogram: 'kg', kilograms: 'kg', kg: 'kg', L: 'L', litre: 'L',
      liter: 'L', mL: 'mL', millilitre: 'mL', milliliter: 'mL',
      box: 'boxes', boxes: 'boxes', pack: 'packs', packs: 'packs',
      pair: 'pairs', pairs: 'pairs', set: 'sets', sets: 'sets',
    };
    setUnit(unitAliases[sourceUnit] || 'items');
  }
  return <>
    <label>Category<select required value={category} onChange={(event) => {
      setCategory(event.target.value);
      setItem('');
      setCustomItemName('');
      setUnit('');
      setItemSearch('');
    }} disabled={disabled}>
      <option value="">Choose a category</option>
      {categories.map((entry) => <option value={entry.id} key={entry.id}>{entry.name}</option>)}
    </select></label>
    <SpeechTextField label="Search catalogue" inputType="search" value={itemSearch} onChange={setItemSearch} disabled={disabled || !category} placeholder="Filter available items" showSpeechControls={false} />
    <label>Catalogue item<select required value={item} onChange={(event) => selectItem(event.target.value)} disabled={disabled || !category}>
      <option value="">Choose an item</option>
      {visibleItems.map((entry) => <option value={entry.id} key={entry.id}>{entry.name}</option>)}
    </select></label>
    {selectedItem?.name.toLocaleLowerCase() === 'other' && <SpeechTextField label="Custom item name" inputType="text" replace value={customItemName} onChange={setCustomItemName} disabled={disabled} maxLength={120} placeholder="Name the item (no medicines or expired goods)" showSpeechControls={false} />}
  </>;
}

function ItemInformationFields({
  voiceLabel, voiceValue, onVoiceChange, onFormFields, voicePlaceholder,
  catalog, category, setCategory, item, setItem, customItemName, setCustomItemName,
  setUnit, quantity, setQuantity, unit, customUnit, setCustomUnit,
  notes, setNotes, notesLabel, notesPlaceholder, notesMaxLength, disabled = false,
}) {
  return <div className="portal-composer-grid portal-item-information-grid">
    <SpeechTextField label={voiceLabel} value={voiceValue} onChange={onVoiceChange} onFormFields={onFormFields} mode="form" disabled={disabled} placeholder={voicePlaceholder} />
    <CataloguePicker catalog={catalog} category={category} setCategory={setCategory} item={item} setItem={setItem} customItemName={customItemName} setCustomItemName={setCustomItemName} setUnit={setUnit} disabled={disabled} />
    <SpeechTextField label="Quantity" inputType="number" replace value={quantity} onChange={setQuantity} disabled={disabled} showSpeechControls={false} />
    <QuantityUnitFields unit={unit} setUnit={setUnit} customUnit={customUnit} setCustomUnit={setCustomUnit} disabled={disabled} />
    <SpeechTextField label={notesLabel} maxLength={notesMaxLength} value={notes} onChange={setNotes} disabled={disabled} placeholder={notesPlaceholder} showSpeechControls={false} />
  </div>;
}

function LocationBook({ role }) {
  const isNgo = role === 'NGO';
  const endpoint = isNgo ? '/api/ngo/addresses/' : '/api/donor/addresses/';
  const initialForm = isNgo ? {
    label: '', location_type: 'BRANCH_OFFICE', contact_name: '', phone: '',
    house_number: '', building: '', street_address: '', area: '', landmark: '',
    city: '', district: '', state: '', pin_code: '',
    country: 'India', instructions: '', latitude: '', longitude: '', is_primary: false,
  } : {
    label: 'Home', contact_name: '', phone: '', building: '', street_address: '',
    house_number: '', area: '', landmark: '', city: '', district: '', state: '',
    pin_code: '', country: 'India',
    instructions: '', latitude: '', longitude: '', is_default: false,
  };
  const [addresses, setAddresses] = useState([]);
  const [form, setForm] = useState(initialForm);
  const [editingId, setEditingId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const defaultField = isNgo ? 'is_primary' : 'is_default';
  const refresh = useCallback(async () => {
    try {
      setAddresses(rows(await apiRequest(endpoint)));
      setError('');
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, [endpoint]);
  useEffect(() => { refresh(); }, [refresh]);
  function clearForm() {
    setEditingId(null);
    setForm({ ...initialForm, [defaultField]: addresses.length === 0 });
  }
  function editAddress(address) {
    setEditingId(address.id);
    setForm({ ...initialForm, ...address });
    setMessage('');
    setError('');
  }
  async function saveAddress(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    setMessage('');
    const payload = {
      ...form,
      latitude: form.latitude === '' ? null : form.latitude,
      longitude: form.longitude === '' ? null : form.longitude,
    };
    try {
      await apiRequest(editingId ? `${endpoint}${editingId}/` : endpoint, {
        method: editingId ? 'PATCH' : 'POST',
        data: payload,
      });
      setMessage(editingId ? 'Location updated.' : 'Location added.');
      clearForm();
      await refresh();
    } catch (saveError) {
      setError(saveError.message);
    } finally {
      setSaving(false);
    }
  }
  async function setDefault(address) {
    setError('');
    setMessage('');
    try {
      await apiRequest(`${endpoint}${address.id}/`, {
        method: 'PATCH',
        data: { [defaultField]: true },
      });
      setMessage('Default location updated.');
      await refresh();
    } catch (saveError) {
      setError(saveError.message);
    }
  }
  async function removeAddress(address) {
    const name = address.label || 'this location';
    if (!window.confirm(`Remove ${name}? A location used by an active pickup or requirement may need to be resolved first.`)) return;
    setError('');
    setMessage('');
    try {
      await apiRequest(`${endpoint}${address.id}/`, { method: 'DELETE' });
      if (String(editingId) === String(address.id)) clearForm();
      setMessage('Location removed.');
      await refresh();
    } catch (removeError) {
      setError(removeError.message);
    }
  }
  const locationTypes = [
    ['HEAD_OFFICE', 'Head Office'], ['BRANCH_OFFICE', 'Branch Office'],
    ['WAREHOUSE', 'Warehouse'], ['COLLECTION_CENTRE', 'Collection Centre'],
    ['DISTRIBUTION_CENTRE', 'Distribution Centre'], ['OTHER', 'Other'],
  ];
  return <section className="portal-card">
    <div className="portal-section-heading"><h2>{isNgo ? 'Organization locations' : 'Saved addresses'}</h2></div>
    <p>{isNgo ? 'Manage branches, warehouses, collection points, and receiving centres for this verified organization.' : 'Save pickup addresses for donations. Updating your profile address will not change a scheduled pickup.'}</p>
    {error && <p className="portal-error" role="alert">{error}</p>}
    {message && <p className="portal-success" role="status">{message}</p>}
    {loading ? <p>Loading saved locations…</p> : addresses.length ? <div className="portal-address-grid">
      {addresses.map((address) => <article className="portal-address-card" key={address.id}>
        <div className="portal-section-heading"><h3>{address.label}</h3>
          {(address[defaultField]) && <span className="status-pill approved">Default</span>}
        </div>
        {isNgo && <p>{locationTypes.find(([value]) => value === address.location_type)?.[1] || address.location_type}</p>}
        <p>{address.full_address}</p>
        {address.contact_name && <p>{address.contact_name}{address.phone ? ` · ${address.phone}` : ''}</p>}
        {address.instructions && <small>{address.instructions}</small>}
        <div className="portal-card-actions">
          {!address[defaultField] && <button type="button" className="button-subtle" onClick={() => setDefault(address)}>Make default</button>}
          <button type="button" className="button-subtle" onClick={() => editAddress(address)}>Edit</button>
          <button type="button" className="button-subtle" onClick={() => removeAddress(address)}>Remove</button>
        </div>
      </article>)}
    </div> : <p className="portal-empty-inline">No saved locations yet.</p>}
    <form className="portal-form portal-address-form" onSubmit={saveAddress}>
      <h3>{editingId ? 'Edit location' : isNgo ? 'Add organization location' : 'Add address'}</h3>
      {isNgo ? <>
        <label>Branch/location name<input required maxLength="80" value={form.label} onChange={(event) => setForm((current) => ({ ...current, label: event.target.value }))} /></label>
        <label>Location type<select value={form.location_type} onChange={(event) => setForm((current) => ({ ...current, location_type: event.target.value }))}>{locationTypes.map(([value, name]) => <option value={value} key={value}>{name}</option>)}</select></label>
      </> : <>
        <label>Address label<select value={form.label} onChange={(event) => setForm((current) => ({ ...current, label: event.target.value }))}><option>Home</option><option>Office</option><option>Warehouse</option><option>Other</option></select></label>
      </>}
      <label>Contact person's name<input required maxLength="160" value={form.contact_name} onChange={(event) => setForm((current) => ({ ...current, contact_name: event.target.value }))} /></label>
      <label>Contact phone<input required type="tel" maxLength="32" pattern="(\\+91\\s?)?[6-9][0-9]{9}" value={form.phone} onChange={(event) => setForm((current) => ({ ...current, phone: event.target.value }))} placeholder="10-digit Indian mobile number" /></label>
      <DetailedAddressFields value={form} onChange={setForm} disabled={saving} />
      <label>Country<input required maxLength="80" value={form.country} onChange={(event) => setForm((current) => ({ ...current, country: event.target.value }))} /></label>
      <label>Additional instructions<input maxLength="500" value={form.instructions} onChange={(event) => setForm((current) => ({ ...current, instructions: event.target.value }))} /></label>
      <label>Latitude (optional)<input type="number" step="0.000001" min="-90" max="90" value={form.latitude ?? ''} onChange={(event) => setForm((current) => ({ ...current, latitude: event.target.value }))} /></label>
      <label>Longitude (optional)<input type="number" step="0.000001" min="-180" max="180" value={form.longitude ?? ''} onChange={(event) => setForm((current) => ({ ...current, longitude: event.target.value }))} /></label>
      <label className="portal-checkbox"><input type="checkbox" checked={Boolean(form[defaultField])} onChange={(event) => setForm((current) => ({ ...current, [defaultField]: event.target.checked }))} />Set as default {isNgo ? 'location' : 'address'}</label>
      <div className="portal-card-actions"><button type="submit" disabled={saving}>{saving ? 'Saving…' : editingId ? 'Save location' : 'Add location'}</button>{editingId && <button type="button" className="button-subtle" onClick={clearForm} disabled={saving}>Cancel edit</button>}</div>
    </form>
  </section>;
}

function quantityText(quantity, unit) {
  const singular = { items: 'item', pieces: 'piece', boxes: 'box', packs: 'pack', sets: 'set' };
  const label = Number(quantity) === 1 ? singular[unit] || unit : unit;
  return `${quantity} ${label || 'units'}`;
}

function MatchDetails({ role, matchId }) {
  const { data, error, loading } = usePageData(() => apiRequest(`/api/matches/${matchId}/`), [matchId]);
  const pickup = data?.pickup;
  const donorLocation = pickup?.donor_location_snapshot || data?.donation_location_details;
  const ngoLocation = pickup?.ngo_location_snapshot || data?.request_location_details;
  return <Notice loading={loading} error={error}>
    {data && <section className="portal-card portal-match-details-page">
      <div className="portal-section-heading"><h2>{data.item} match</h2><span className={`status-pill ${data.status.toLowerCase()}`}>{data.status.replaceAll('_', ' ')}</span></div>
      <dl>
        <div><dt>Match reference</dt><dd>#{data.id}</dd></div>
        <div><dt>Quantity</dt><dd>{quantityText(data.quantity, data.unit)}</dd></div>
        <div><dt>Donor</dt><dd>{data.donor_name}</dd></div>
        <div><dt>NGO</dt><dd>{data.organization_name}</dd></div>
        <div><dt>NGO contact phone</dt><dd>{data.ngo_contact_phone || 'Not provided'}</dd></div>
        <div><dt>Donor pickup location</dt><dd>{donorLocation?.full_address || data.donation_location || 'Not provided'}{donorLocation?.contact_name && <small>{donorLocation.contact_name} · {donorLocation.phone || 'No contact phone'}</small>}</dd></div>
        <div><dt>NGO receiving location</dt><dd>{ngoLocation?.full_address || data.request_location || 'Not provided'}{ngoLocation?.contact_name && <small>{ngoLocation.contact_name} · {ngoLocation.phone || 'No contact phone'}</small>}</dd></div>
        <div><dt>Matched on</dt><dd>{new Date(data.created_at).toLocaleString()}</dd></div>
        {pickup && <>
          <div><dt>Pickup time</dt><dd>{new Date(pickup.scheduled_for).toLocaleString()}</dd></div>
          <div><dt>Confirmed donor pickup address</dt><dd>{pickup.donor_location_snapshot?.full_address || [pickup.street_address, pickup.city, pickup.state, pickup.pin_code].filter(Boolean).join(', ') || pickup.location}{pickup.donor_location_snapshot?.contact_name && <small>{pickup.donor_location_snapshot.contact_name} · {pickup.donor_location_snapshot.phone || 'No contact phone'}</small>}</dd></div>
          {(pickup.pickup_latitude ?? pickup.donor_location_snapshot?.latitude) != null && (pickup.pickup_longitude ?? pickup.donor_location_snapshot?.longitude) != null && <div><dt>Pickup coordinates</dt><dd>{Number(pickup.pickup_latitude ?? pickup.donor_location_snapshot.latitude).toFixed(6)}, {Number(pickup.pickup_longitude ?? pickup.donor_location_snapshot.longitude).toFixed(6)}</dd></div>}
          <div><dt>Confirmed NGO receiving address</dt><dd>{pickup.ngo_location_snapshot?.full_address || data.request_location}{pickup.ngo_location_snapshot?.contact_name && <small>{pickup.ngo_location_snapshot.contact_name} · {pickup.ngo_location_snapshot.phone || 'No contact phone'}</small>}</dd></div>
          <div><dt>Pickup status</dt><dd>{pickup.status}</dd></div>
          {pickup.notes && <div><dt>Pickup notes</dt><dd>{pickup.notes}</dd></div>}
          {pickup.proof_submitted_at && <div><dt>Proof submitted</dt><dd>{new Date(pickup.proof_submitted_at).toLocaleString()}</dd></div>}
          {pickup.delivery_confirmed_at && <div><dt>Delivery confirmed</dt><dd>{new Date(pickup.delivery_confirmed_at).toLocaleString()}</dd></div>}
          {pickup.has_delivery_proof && <div><dt>Delivery proof</dt><dd><a href={`/api/pickups/${pickup.id}/delivery-proof/`} target="_blank" rel="noreferrer">View protected proof image</a></dd></div>}
        </>}
      </dl>
      <Link to={`/${role.toLowerCase()}/matches`}>Back to matches and pickups</Link>
    </section>}
  </Notice>;
}

function unitsMatch(first, second) {
  if (first.unit !== second.unit) return false;
  const quantityUnitMatches = first.unit !== 'other'
    || (first.custom_unit || '').trim().toLocaleLowerCase() === (second.custom_unit || '').trim().toLocaleLowerCase();
  const customItemMatches = Number(first.catalog_item) !== Number(second.catalog_item)
    || (first.custom_item_name || '').trim().toLocaleLowerCase() === (second.custom_item_name || '').trim().toLocaleLowerCase();
  return quantityUnitMatches && customItemMatches;
}

function PortalWelcome({ role, userName }) {
  const content = {
    DONOR: {
      eyebrow: 'Your giving workspace',
      title: 'Welcome back',
      description: 'Manage the items you have offered, find community requests that match, and coordinate upcoming pickups.',
      action: 'Manage donations',
      href: '/donor/donations',
      steps: ['List an item', 'Find a matching need', 'Coordinate pickup'],
    },
    NGO: {
      eyebrow: 'Your organization workspace',
      title: 'Welcome back',
      description: 'Share what your community needs, follow donor commitments, and coordinate collection with your team.',
      action: 'Manage requests',
      href: '/ngo/requests',
      steps: ['Publish a request', 'Review commitments', 'Coordinate pickup'],
    },
    ADMIN: {
      eyebrow: 'Platform operations',
      title: 'Welcome to administration',
      description: 'Review account applications, monitor platform activity, and keep approvals and notifications organized.',
      action: 'Review accounts',
      href: '/admin/users',
      steps: ['Review applications', 'Manage accounts', 'Monitor activity'],
    },
  }[role];

  return (
    <section className="portal-welcome" aria-label={`${content.eyebrow} overview`}>
      <div className="portal-welcome-copy">
        <p className="portal-welcome-eyebrow">{content.eyebrow}</p>
        <h2>{content.title}{userName ? `, ${userName.split(' ')[0]}` : ''}</h2>
        <p>{content.description}</p>
        <Link className="portal-welcome-action" to={content.href}>{content.action}<span aria-hidden="true">↗</span></Link>
      </div>
      <ol className="portal-flow" aria-label={`${content.eyebrow} workflow`}>
        {content.steps.map((step, index) => (
          <li key={step}><span>{`0${index + 1}`}</span><strong>{step}</strong></li>
        ))}
      </ol>
    </section>
  );
}

function AdminDashboard() {
  const { data, error, loading } = usePageData(getAdminOverview);
  return (
    <Notice loading={loading} error={error}>
      <div className="portal-stat-grid">
        <StatCard title="Donors" value={data?.donors?.total} />
        <StatCard title="NGOs" value={data?.ngos?.total} />
        <StatCard title="Pending donor approvals" value={data?.donors?.pending} />
        <StatCard title="Pending NGO approvals" value={data?.ngos?.pending} />
        <StatCard title="Approved accounts" value={(data?.donors?.approved || 0) + (data?.ngos?.approved || 0)} />
        <StatCard title="Rejected accounts" value={data?.rejected_accounts} />
        <StatCard title="Donations" value={data?.total_donations} />
        <StatCard title="Active NGO requests" value={data?.active_ngo_requests} />
        <StatCard title="Active matches" value={data?.active_matches} />
        <StatCard title="Deactivated accounts" value={data?.deactivated_accounts} />
      </div>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Recent registrations</h2><Link to="/admin/users">Review accounts</Link></div>
        {data?.recent_registrations?.length ? (
          <div className="portal-table-wrap" role="region" aria-label="Recent registrations table" tabIndex={0}><table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Registered</th></tr></thead>
            <tbody>{data.recent_registrations.map((account) => <tr key={account.id}><td>{account.name}</td><td>{account.email}</td><td>{account.role}</td><td><span className={`status-pill ${account.approval_status.toLowerCase()}`}>{account.approval_status}</span></td><td>{new Date(account.date_joined).toLocaleDateString()}</td></tr>)}</tbody>
          </table></div>
        ) : <p>No registrations yet.</p>}
      </section>
      <section className="portal-card">
        <h2>Recent sign-in events</h2>
        {data?.recent_sign_in_events?.length ? data.recent_sign_in_events.map((event) => (
          <p className="portal-list-row" key={event.id}><span>{event.user_email || 'Unrecognized account'} · {event.role}</span><span>{event.outcome} · {new Date(event.created_at).toLocaleString()}</span></p>
        )) : <p>No sign-in events have been recorded.</p>}
      </section>
      <section className="portal-card">
        <h2>Recent platform activity</h2>
        {data?.recent_activity?.length ? data.recent_activity.map((event) => (
          <p className="portal-list-row" key={event.id}><span>{event.message}</span><span>{new Date(event.created_at).toLocaleString()}</span></p>
        )) : <p>No platform activity has been recorded.</p>}
      </section>
    </Notice>
  );
}

function AdminUsers() {
  const [statusFilter, setStatusFilter] = useState('PENDING');
  const [roleFilter, setRoleFilter] = useState('');
  const [activeFilter, setActiveFilter] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const loader = useCallback(() => getAdminUsers({ status: statusFilter, role: roleFilter, active: activeFilter, search, page: String(page) }), [statusFilter, roleFilter, activeFilter, search, page]);
  const { data, error, loading, refresh } = usePageData(loader, [loader]);
  const [actionError, setActionError] = useState('');
  const [actionSuccess, setActionSuccess] = useState('');
  const [busyId, setBusyId] = useState(null);
  const [reviewingAccount, setReviewingAccount] = useState(null);
  const [reviewAction, setReviewAction] = useState('');
  const [reviewReason, setReviewReason] = useState('');
  const reviewDialog = useRef(null);
  useEffect(() => {
    if (reviewingAccount && reviewDialog.current && !reviewDialog.current.open) {
      reviewDialog.current.showModal();
    }
  }, [reviewingAccount]);
  async function runAction(account, action, payload = {}) {
    setActionError('');
    setActionSuccess('');
    setBusyId(account.id);
    try {
      await adminUserAction(account.id, action, payload);
      await refresh();
      setActionSuccess(action === 'approve' ? 'Account approved.' : action === 'reject' ? 'Application rejected.' : 'Account status updated.');
      window.dispatchEvent(new Event('donatebridge:notifications-updated'));
      if (action === 'approve' || action === 'reject') {
        reviewDialog.current?.close();
        setReviewingAccount(null);
        setReviewAction('');
        setReviewReason('');
      }
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  function openReviewForm(account, action) {
    setActionError('');
    setActionSuccess('');
    setReviewingAccount(account);
    setReviewAction(action);
    setReviewReason('');
  }
  function confirmDecision(event) {
    event.preventDefault();
    if (!reviewingAccount || !reviewReason.trim()) {
      setActionError(`Enter a reason before confirming ${reviewAction}.`);
      return;
    }
    runAction(reviewingAccount, reviewAction, { reason: reviewReason.trim() });
  }

  return (
    <>
      <section className="portal-card portal-filters">
        <label>Status<select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}><option value="">All</option><option value="PENDING">Pending</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option></select></label>
        <label>Role<select value={roleFilter} onChange={(event) => { setRoleFilter(event.target.value); setPage(1); }}><option value="">All roles</option><option value="DONOR">Donor</option><option value="NGO">NGO</option></select></label>
        <label>Active status<select value={activeFilter} onChange={(event) => { setActiveFilter(event.target.value); setPage(1); }}><option value="">All</option><option value="true">Active</option><option value="false">Inactive</option></select></label>
        <label>Search<input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Name, email, organization" /></label>
      </section>
      <FormMessage>{actionSuccess}</FormMessage>
      <FormMessage variant="error">{actionError}</FormMessage>
      <Notice loading={loading} error={error} empty={data && !rows(data).length ? 'No accounts match these filters.' : ''}>
        <section className="portal-card portal-table-card"><div className="portal-table-wrap portal-admin-users-table-wrap" role="region" aria-label="User accounts table" tabIndex={0}><table className="portal-admin-users-table"><thead><tr><th>Account</th><th>Role</th><th>Details</th><th>Registered</th><th>Approval</th><th>Active</th><th>Actions</th></tr></thead>
          <tbody>{rows(data).map((account) => (
            <tr key={account.id}>
              <td data-label="Account">{account.name}<small>{account.email}</small></td>
              <td data-label="Role">{account.role}</td><td data-label="Details">{account.organization_name || account.city || '—'}</td>
              <td data-label="Registered">{new Date(account.date_joined).toLocaleDateString()}</td>
              <td data-label="Approval"><span className={`status-pill ${account.approval_status.toLowerCase()}`}>{account.approval_status}</span></td>
              <td data-label="Active"><span className={`status-pill ${account.is_active ? 'available' : 'cancelled'}`}>{account.is_active ? 'Active' : 'Inactive'}</span></td>
              <td className="portal-actions" data-label="Actions">
                {account.approval_status === 'PENDING' && <><button type="button" onClick={() => openReviewForm(account, 'approve')} disabled={busyId === account.id}>Approve</button><button type="button" className="button-subtle" onClick={() => openReviewForm(account, 'reject')} disabled={busyId === account.id}>Reject</button></>}
                {account.approval_status !== 'PENDING' && account.is_active && <button type="button" className="button-subtle" onClick={() => runAction(account, 'deactivate')} disabled={busyId === account.id}>Deactivate</button>}
                {account.approval_status !== 'PENDING' && !account.is_active && <button type="button" onClick={() => runAction(account, 'reactivate')} disabled={busyId === account.id}>Reactivate</button>}
              </td>
            </tr>
          ))}</tbody>
        </table></div></section>
      </Notice>
      {data && <div className="portal-pagination"><span>{data.count} account(s)</span><div><button type="button" disabled={!data.previous || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button><span>Page {page}</span><button type="button" disabled={!data.next || loading} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>}
      {reviewingAccount && <dialog ref={reviewDialog} className="portal-dialog" aria-labelledby="review-title" aria-describedby="review-description" onCancel={(event) => { event.preventDefault(); setReviewingAccount(null); setReviewAction(''); setActionError(''); }}>
        <form className="portal-dialog-content" onSubmit={confirmDecision}>
          <h2 id="review-title">{reviewAction === 'approve' ? 'Approve' : 'Reject'} {reviewingAccount.role === 'NGO' ? 'NGO application' : 'account'}</h2>
          <p id="review-description">{reviewingAccount.name} · {reviewingAccount.email} · {reviewingAccount.role}</p>
          <label htmlFor="review-reason">Reason for {reviewAction === 'approve' ? 'approval' : 'rejection'} (required)</label>
          <textarea id="review-reason" maxLength="500" required value={reviewReason} onChange={(event) => setReviewReason(event.target.value)} />
          <FormMessage variant="error">{actionError}</FormMessage>
          <div className="portal-actions">
            <button type="button" className="button-subtle" onClick={() => { reviewDialog.current?.close(); setReviewingAccount(null); setReviewAction(''); setActionError(''); }}>Cancel</button>
            <button type="submit" disabled={busyId === reviewingAccount.id || !reviewReason.trim()}>{busyId === reviewingAccount.id ? 'Saving…' : `Confirm ${reviewAction}`}</button>
          </div>
        </form>
      </dialog>}
    </>
  );
}

function PortalNotifications({ role }) {
  const [page, setPage] = useState(1);
  const loader = useCallback(() => {
    const path = role === 'ADMIN' ? '/api/admin/notifications/' : '/api/notifications/';
    return apiRequest(`${path}?page=${page}`);
  }, [role, page]);
  const { data, error, loading, refresh } = usePageData(loader, [loader]);
  const notifications = rows(data);
  const [actionError, setActionError] = useState('');
  const [actionSuccess, setActionSuccess] = useState('');
  const [busyId, setBusyId] = useState(null);
  async function markRead(id) {
    setActionError('');
    setActionSuccess('');
    setBusyId(id);
    try {
      await markPortalNotificationRead(role, id);
      announceNotificationsChanged();
      await refresh();
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  async function markAllRead() {
    setActionError('');
    setActionSuccess('');
    setBusyId('all');
    try {
      const result = await markAllPortalNotificationsRead(role);
      setActionSuccess(`${result.updated} notification(s) marked as read.`);
      announceNotificationsChanged();
      await refresh();
    } catch (requestError) {
      setActionError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  const matchHref = `/${role.toLowerCase()}/matches`;
  return <>
      <div className="portal-notification-actions">
        <p>Recent activity and updates for your account.</p>
        <button type="button" className="button-subtle" onClick={markAllRead} disabled={busyId !== null}>
          {busyId === 'all' ? 'Updating…' : 'Mark all as read'}
        </button>
      </div>
      <FormMessage>{actionSuccess}</FormMessage>
      <FormMessage variant="error">{actionError}</FormMessage>
      <Notice loading={loading} error={error} empty={data && !notifications.length ? 'You have no notifications yet.' : ''}>
        <section className="portal-card portal-notifications">
          {notifications.map((notification) => (
            <article className={notification.is_read ? '' : 'unread'} key={notification.id}>
              <div>
                <strong>{notification.notification_type.replaceAll('_', ' ')}</strong>
                <p>{notification.message}</p>
                <small>{new Date(notification.created_at).toLocaleString()}</small>
                {notification.related_user_email && <small>{notification.related_user_name} · {notification.related_user_email}</small>}
                {notification.related_type && notification.related_id && (
                  <Link to={notification.related_type === 'donation'
                    ? '/donor/donations'
                    : notification.related_type === 'match'
                      ? `${matchHref}/${notification.related_id}`
                      : matchHref}>
                    {notification.related_type === 'donation' ? 'View donation' : `View ${notification.related_type} #${notification.related_id}`}
                  </Link>
                )}
              </div>
              {!notification.is_read && <button type="button" onClick={() => markRead(notification.id)} disabled={busyId !== null}>{busyId === notification.id ? 'Saving…' : 'Mark read'}</button>}
            </article>
          ))}
        </section>
      </Notice>
      {data && <div className="portal-pagination"><span>{data.count} notification(s)</span><div><button type="button" disabled={!data.previous || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button><span>Page {page}</span><button type="button" disabled={!data.next || loading} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>}
  </>;
}

function DonorDashboard() {
  const loader = useCallback(async () => {
    const [overview, donationsPayload, matchesPayload, matchSummary] = await Promise.all([
      apiRequest('/api/donor/dashboard/'),
      apiRequest('/api/donations/'),
      apiRequest('/api/matches/'),
      apiRequest('/api/matches/summary/'),
    ]);
    return {
      ...overview,
      recent_donations: rows(donationsPayload).slice(0, 4),
      recent_matches: rows(matchesPayload).slice(0, 4),
      completed_handovers: matchSummary.completed,
    };
  }, []);
  const { data, error, loading } = usePageData(loader, [loader]);
  return <Notice loading={loading} error={error}>
    <div className="portal-stat-grid">
      <StatCard title="All donations" value={data?.donation_count} />
      <StatCard title="Available donations" value={data?.active_donation_count} />
      <StatCard title="Pending requests" value={data?.pending_match_count} />
      <StatCard title="Active pickups" value={data?.upcoming_pickups?.length} />
      <StatCard title="Completed handovers" value={data?.completed_handovers} />
    </div>
    <div className="portal-dashboard-grid">
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Recent donations</h2><Link to="/donor/donations">View all</Link></div>
        {data?.recent_donations?.length ? <div className="portal-activity-list">{data.recent_donations.map((donation) => (
          <Link className="portal-activity-row" to="/donor/donations" key={donation.id}>
            <span className="portal-activity-icon donation" aria-hidden="true"><PortalActivityIcon type="donation" /></span>
            <span className="portal-activity-copy"><strong>{donation.catalog_item_name}</strong><small>{quantityText(donation.quantity, donation.unit_label)} · {donation.location}</small></span>
            <span className={`status-pill ${donation.allocation_status.toLowerCase()}`}>{donation.allocation_status.replaceAll('_', ' ')}</span>
          </Link>
        ))}</div> : <p className="portal-empty-inline">Your recent donations will appear here.</p>}
      </section>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Recent matching activity</h2><Link to="/donor/matches">View matches</Link></div>
        {data?.recent_matches?.length ? <div className="portal-activity-list">{data.recent_matches.map((match) => (
          <Link className="portal-activity-row" to={`/donor/matches/${match.id}`} key={match.id}>
            <span className="portal-activity-icon match" aria-hidden="true"><PortalActivityIcon type="match" /></span>
            <span className="portal-activity-copy"><strong>{match.item} · {quantityText(match.quantity, match.unit)}</strong><small>{match.organization_name} · {new Date(match.created_at).toLocaleDateString()}</small></span>
            <span className={`status-pill ${match.status.toLowerCase()}`}>{match.status.replaceAll('_', ' ')}</span>
          </Link>
        ))}</div> : <p className="portal-empty-inline">Matching requests and handovers will appear here.</p>}
      </section>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Donation quantities by unit</h2><Link to="/donor/donations">Manage donations</Link></div>
        {data?.quantity_by_unit?.length ? <div className="portal-table-wrap" role="region" aria-label="Donation quantities by unit table" tabIndex={0}><table><thead><tr><th>Unit</th><th>Offered</th><th>Matched</th><th>Available</th></tr></thead><tbody>
          {data.quantity_by_unit.map((entry) => <tr key={entry.unit}><td>{entry.unit}</td><td>{quantityText(entry.total, entry.unit)}</td><td>{quantityText(entry.matched, entry.unit)}</td><td>{quantityText(entry.available, entry.unit)}</td></tr>)}
        </tbody></table></div> : <p className="portal-empty-inline">No active donation quantities yet.</p>}
      </section>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Upcoming pickups</h2><Link to="/donor/matches">Manage pickups</Link></div>
        {data?.upcoming_pickups?.length ? <div className="portal-activity-list">{data.upcoming_pickups.map((pickup) => (
          <Link className="portal-activity-row" to={`/donor/matches/${pickup.match}`} key={pickup.id}>
            <span className="portal-activity-icon pickup" aria-hidden="true"><PortalActivityIcon type="pickup" /></span>
            <span className="portal-activity-copy"><strong>{new Date(pickup.scheduled_for).toLocaleString()}</strong><small>{pickup.location} · NGO phone: {pickup.ngo_contact_phone || 'Not provided'}</small></span>
            <span className={`status-pill ${pickup.status.toLowerCase()}`}>{pickup.status.replaceAll('_', ' ')}</span>
          </Link>
        ))}</div> : <p className="portal-empty-inline">No upcoming pickups.</p>}
      </section>
    </div>
  </Notice>;
}

function PortalActivityIcon({ type }) {
  const shapes = {
    donation: <><path d="m3 7 9-4 9 4v10l-9 4-9-4z" /><path d="m3 7 9 4 9-4M12 11v10" /></>,
    match: <><path d="M7 7h12l-3-3M17 17H5l3 3" /><path d="M19 7a7 7 0 0 1 0 10M5 17A7 7 0 0 1 5 7" /></>,
    pickup: <><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></>,
  };
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{shapes[type]}</svg>;
}

function DonationThumbnail({ src, alt }) {
  const [failed, setFailed] = useState(false);
  if (!src || failed) {
    return <span className="portal-donation-placeholder" aria-hidden="true"><PortalActivityIcon type="donation" /></span>;
  }
  return <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} />;
}

function DonationInventory() {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const [editingId, setEditingId] = useState(null);
  const [editQuantity, setEditQuantity] = useState('');
  const [inventoryError, setInventoryError] = useState('');
  const loader = useCallback(() => {
    const query = new URLSearchParams({ search, status: statusFilter, page: String(page) });
    return apiRequest(`/api/donations/?${query}`);
  }, [search, statusFilter, page]);
  const { data, error, loading, refresh } = usePageData(loader, [loader]);

  async function saveDonation(donation) {
    setInventoryError('');
    try {
      await apiRequest(`/api/donations/${donation.id}/`, {
        method: 'PATCH',
        data: { quantity: Number(editQuantity) },
      });
      setEditingId(null);
      await refresh();
    } catch (requestError) {
      setInventoryError(requestError.message);
    }
  }

  async function cancelDonation(donation) {
    setInventoryError('');
    try {
      await apiRequest(`/api/donations/${donation.id}/`, { method: 'DELETE' });
      await refresh();
    } catch (requestError) {
      setInventoryError(requestError.message);
    }
  }

  return <>
    <div className="portal-page-action-bar">
      <div>
        <p className="portal-subtle-hint">View availability, update quantities, and follow the progress of every published donation.</p>
      </div>
      <Link to="/donor/create-donation" className="portal-action-link-btn">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <line x1="12" y1="5" x2="12" y2="19" />
          <line x1="5" y1="12" x2="19" y2="12" />
        </svg>
        Post a donation
      </Link>
    </div>
    <section className="portal-card portal-filters">
      <label>Search item<input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Search by item name..." /></label>
      <label>Status<select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}><option value="">All statuses</option><option value="AVAILABLE">Available</option><option value="CANCELLED">Cancelled</option></select></label>
    </section>
    <FormMessage variant="error">{inventoryError}</FormMessage>
    <Notice
      loading={loading}
      error={error}
      empty={data && !rows(data).length
        ? search.trim() || statusFilter
          ? 'No donations match your search or status filters.'
          : 'You have not published any donations yet.'
        : ''}
    >
      <section className="portal-donation-list" aria-label="My donations">
  <div className="portal-section-heading">
    <h2>My donations</h2>
    <span className="portal-section-meta">{data?.count || rows(data).length} total donations</span>
  </div>
  <div className="portal-donation-records">
    {rows(data).map((donation) => <article className="portal-donation-record" key={donation.id}>
      <div className="portal-donation-record-main">
        <div className="portal-donation-record-title">
          <DonationThumbnail key={donation.image || 'no-image'} src={donation.image} alt={donation.catalog_item_name} />
          <div><p className="portal-record-kicker">Donation</p><h3>{donation.catalog_item_name}</h3><span>{donation.category_name}</span></div>
        </div>
        <dl className="portal-record-metrics">
          <div><dt>Quantity</dt><dd>{editingId === donation.id ? <div className="pickup-control"><input aria-label="New donation quantity" type="number" min={donation.matched_quantity || 1} value={editQuantity} onChange={(event) => setEditQuantity(event.target.value)} /><button type="button" onClick={() => saveDonation(donation)}>Save</button></div> : quantityText(donation.quantity, donation.unit_label)}</dd></div>
          <div><dt>Matched</dt><dd>{quantityText(donation.matched_quantity, donation.unit_label)}</dd></div>
          <div><dt>Available</dt><dd>{quantityText(donation.available_quantity, donation.unit_label)}</dd></div>
          <div><dt>Date listed</dt><dd>{new Date(donation.created_at).toLocaleDateString()}</dd></div>
        </dl>
        <div className="portal-record-address"><span>Donation address</span><p title={donation.location}>{donation.location || 'Location not provided'}</p></div>
      </div>
      <aside className="portal-donation-record-side">
        <div><p className="portal-record-kicker">Availability</p><span className={`status-pill ${donation.allocation_status.toLowerCase()}`}>{donation.allocation_status.replaceAll('_', ' ')}</span></div>
        <div className="portal-record-allocation"><span>Allocation progress</span><strong>{quantityText(donation.matched_quantity, donation.unit_label)} matched</strong><small>{quantityText(donation.available_quantity, donation.unit_label)} remains available</small></div>
        {donation.status === 'AVAILABLE' && <div className="portal-actions">
          <button type="button" className="button-subtle" onClick={() => { setEditingId(donation.id); setEditQuantity(String(donation.quantity)); }}>Edit</button>
          <button type="button" className="button-danger" onClick={() => cancelDonation(donation)}>Cancel</button>
        </div>}
      </aside>
    </article>)}
  </div>
</section>
    </Notice>
    {data?.count > 20 && <div className="portal-pagination"><span>{data.count} donation(s)</span><div><button type="button" disabled={!data.previous || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button><span>Page {page}</span><button type="button" disabled={!data.next || loading} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>}
  </>;
}

function PostDonation() {
  const navigate = useNavigate();
  const submittingRef = useRef(false);
  const [catalog, setCatalog] = useState([]);
  const [catalogError, setCatalogError] = useState('');
  const [donorAddresses, setDonorAddresses] = useState([]);
  const [addressError, setAddressError] = useState('');
  const [donorAddressId, setDonorAddressId] = useState('');
  const [locationDetails, setLocationDetails] = useState(emptyDetailedAddress);
  const [category, setCategory] = useState('');
  const [item, setItem] = useState('');
  const [customItemName, setCustomItemName] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [unit, setUnit] = useState('');
  const [customUnit, setCustomUnit] = useState('');
  const [location, setLocation] = useState('');
  const [notes, setNotes] = useState('');
  const [image, setImage] = useState(null);
  const [voiceTranscript, setVoiceTranscript] = useState('');
  const [formMessage, setFormMessage] = useState('');
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [locationPickerOpen, setLocationPickerOpen] = useState(false);
  const [mapLocation, setMapLocation] = useState(null);

  useEffect(() => {
    apiRequest('/api/catalog/').then((payload) => setCatalog(payload.items || [])).catch((loadError) => setCatalogError(loadError.message));
  }, []);

  useEffect(() => {
    apiRequest('/api/donor/addresses/')
      .then((payload) => {
        const addresses = rows(payload);
        setDonorAddresses(addresses);
        const preferred = addresses.find((address) => address.is_default);
        if (preferred) {
          setDonorAddressId(String(preferred.id));
          setLocation(preferred.full_address);
        }
      })
      .catch((loadError) => setAddressError(loadError.message));
  }, []);

  function applyImageSuggestions(suggestions) {
    const suggestion = suggestions[0];
    if (!suggestion) return;
    setCategory(String(suggestion.category));
    setItem(String(suggestion.catalog_item));
    setCustomItemName(suggestion.custom_item_name);
    if (suggestion.quantity !== null) setQuantity(String(suggestion.quantity));
    if (suggestion.unit) setUnit(suggestion.unit);
    const generatedNotes = [
      suggestion.description,
      suggestion.condition !== 'Not assessed' ? `Condition (AI suggestion; please verify): ${suggestion.condition}` : '',
    ].filter(Boolean).join('. ');
    if (generatedNotes) {
      setNotes((current) => [current.trim(), generatedNotes].filter(Boolean).join(' — ').slice(0, 500));
    }
  }

  function applyDonorVoiceForm(fields) {
    if (fields.category) setCategory(String(fields.category));
    if (fields.catalog_item) setItem(String(fields.catalog_item));
    if (fields.custom_item_name) setCustomItemName(fields.custom_item_name);
    if (fields.quantity !== null && fields.quantity !== undefined) setQuantity(String(fields.quantity));
    if (fields.unit && quantityUnits.some(([value]) => value === fields.unit)) setUnit(fields.unit);
    if (fields.details) setNotes((current) => [current.trim(), fields.details].filter(Boolean).join(' — ').slice(0, 500));
    if (fields.location) {
      setDonorAddressId('');
      setMapLocation(null);
      setLocation(fields.location);
      setLocationDetails({ ...emptyDetailedAddress(), street_address: fields.location });
    }
    setFormMessage('Voice suggestions are in the fields above. Review and edit them before saving.');
  }

  async function submit(event) {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setFormMessage('');
    setFormError('');
    setSubmitting(true);
    try {
      const resolvedDetails = donorAddressId ? null : {
        house_number: locationDetails.house_number || '',
        building: locationDetails.building || '',
        street_address: locationDetails.street_address || '',
        area: locationDetails.area || '',
        landmark: locationDetails.landmark || '',
        city: locationDetails.city || '',
        district: locationDetails.district || '',
        state: locationDetails.state || '',
        pin_code: locationDetails.pin_code || '',
        country: locationDetails.country || 'India',
        latitude: mapLocation?.latitude != null && mapLocation.latitude !== ''
          ? Number(mapLocation.latitude)
          : (locationDetails.latitude != null && locationDetails.latitude !== '' ? Number(locationDetails.latitude) : null),
        longitude: mapLocation?.longitude != null && mapLocation.longitude !== ''
          ? Number(mapLocation.longitude)
          : (locationDetails.longitude != null && locationDetails.longitude !== '' ? Number(locationDetails.longitude) : null),
      };

      const values = {
        catalog_item: Number(item),
        custom_item_name: customItemName.trim(),
        quantity: Number(quantity),
        unit,
        custom_unit: unit === 'other' ? customUnit.trim() : '',
        location: location.trim() || (resolvedDetails ? fullAddressText(resolvedDetails) : ''),
        location_details: resolvedDetails,
        donor_address: donorAddressId ? Number(donorAddressId) : null,
        notes: notes.trim(),
      };
      let payload = values;
      if (image) {
        payload = new FormData();
        Object.entries(values).forEach(([key, value]) => {
          if (value === null || value === undefined) return;
          if (key === 'location_details') {
            payload.append(key, JSON.stringify(value));
          } else {
            payload.append(key, value);
          }
        });
        payload.append('image', image);
      }
      await apiRequest('/api/donations/', { method: 'POST', data: payload });
      setFormMessage('Donation posted successfully. It is now available for matching.');
      setCategory('');
      setItem('');
      setCustomItemName('');
      setQuantity('1');
      setUnit('');
      setCustomUnit('');
      setLocation('');
      setLocationDetails(emptyDetailedAddress());
      setDonorAddressId('');
      setMapLocation(null);
      setNotes('');
      setImage(null);
      setVoiceTranscript('');
      announceNotificationsChanged();
    } catch (submitError) {
      const fieldNames = {
        catalog_item: 'Catalog item',
        custom_item_name: 'Custom item name',
        quantity: 'Quantity',
        unit: 'Unit',
        custom_unit: 'Custom unit',
        location: 'Donation pickup location',
        location_details: 'Address details',
        'location_details.pin_code': 'PIN code',
        'location_details.street_address': 'Street address',
        'location_details.city': 'City',
        'location_details.state': 'State',
        'location_details.house_number': 'House number',
        'location_details.building': 'Building',
        'location_details.area': 'Area',
        'location_details.district': 'District',
        'location_details.latitude': 'Latitude',
        'location_details.longitude': 'Longitude',
        donor_address: 'Saved address',
        image: 'Donation image',
        notes: 'Notes',
        detail: 'Donation',
      };
      const fieldMessages = Object.entries(submitError.fieldErrors || {})
        .map(([field, msg]) => `${fieldNames[field] || field}: ${msg}`)
        .join(' ');
      setFormError(fieldMessages || submitError.message);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  return <>
    <div className="portal-back-nav">
      <Link to="/donor/donations" className="portal-back-link">← Back to My donations</Link>
    </div>
    <section className="portal-card portal-form-card portal-composer-card">
      {catalogError && <p className="portal-error" role="alert">{catalogError}</p>}
      {addressError && <p className="portal-error" role="alert">{addressError}</p>}
      <form className="portal-form portal-composer" onSubmit={submit}>
        <section className="portal-composer-section portal-composer-media field-full">
          <div className="portal-composer-heading"><span>01</span><div><h3>Photo & AI assistance</h3><p>Add a photo for optional AI suggestions, then review every editable detail.</p></div></div>
          <ImageAnalysisPanel role="DONOR" onImageChange={setImage} onSuggestions={applyImageSuggestions} />
        </section>
        <section className="portal-composer-section portal-composer-details field-full">
          <div className="portal-composer-heading"><span>02</span><div><h3>Item information</h3><p>Describe the donation or use voice input to populate fields faster.</p></div></div>
          <ItemInformationFields voiceLabel="Fill form by voice — describe the item and any details" voiceValue={voiceTranscript} onVoiceChange={setVoiceTranscript} onFormFields={applyDonorVoiceForm} voicePlaceholder="For example: I want to donate two school bags in good condition." catalog={catalog} category={category} setCategory={setCategory} item={item} setItem={setItem} customItemName={customItemName} setCustomItemName={setCustomItemName} setUnit={setUnit} quantity={quantity} setQuantity={setQuantity} unit={unit} customUnit={customUnit} setCustomUnit={setCustomUnit} notes={notes} setNotes={setNotes} notesLabel="Description, condition, or pickup instructions" notesPlaceholder="Describe the item's condition or pickup details" notesMaxLength={500} disabled={submitting} />
        </section>
        <section className="portal-composer-section portal-composer-location field-full">
          <div className="portal-composer-heading"><span>03</span><div><h3>Pickup information</h3><p>Choose a saved address or add a precise collection location.</p></div></div>
          <div className="portal-composer-grid">
        <div className="portal-location-choice">
        <label>Donor pickup address<select value={donorAddressId} onChange={(event) => {
          const addressId = event.target.value;
          const address = donorAddresses.find((entry) => String(entry.id) === addressId);
          setDonorAddressId(addressId);
          setMapLocation(null);
          setLocation(address?.full_address || '');
          setLocationDetails(emptyDetailedAddress());
        }} disabled={submitting}>
          <option value="">Enter another donation location</option>
          {donorAddresses.map((address) => <option value={address.id} key={address.id}>{address.label}{address.is_default ? ' · Default' : ''} — {address.full_address}</option>)}
        </select></label>
        <button type="button" className="button-subtle portal-map-picker-trigger" onClick={() => setLocationPickerOpen(true)} disabled={submitting}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></svg>
          <span>Choose location on map</span>
        </button>
        </div>
        {mapLocation && <small className="portal-map-location-preview">
          Map selection: {mapLocation.full_address || 'Address unavailable; review the address fields below.'} ({Number(mapLocation.latitude).toFixed(6)}, {Number(mapLocation.longitude).toFixed(6)})
        </small>}
        {donorAddressId
          ? <p className="portal-address-preview">{donorAddresses.find((address) => String(address.id) === donorAddressId)?.contact_name} · {donorAddresses.find((address) => String(address.id) === donorAddressId)?.phone} · {location}</p>
          : <DetailedAddressFields
            value={locationDetails}
            onChange={(update) => {
              setDonorAddressId('');
              setLocationDetails((current) => {
                const next = typeof update === 'function' ? update(current) : { ...current, ...update };
                setLocation(fullAddressText(next));
                return next;
              });
            }}
            disabled={submitting}
            showSpeechControls
          />}
        <Link className="portal-manage-location-link" to="/donor/settings">Add or manage saved addresses</Link>
          </div>
        </section>
        <section className="portal-composer-section portal-composer-submit field-full">
          <div className="portal-composer-heading"><span>04</span><div><h3>Review & publish</h3><p>Your donation is only submitted when you select Publish donation.</p></div></div>
          <div className="portal-form-submit-row">
          <button type="submit" disabled={!catalog.length || submitting || !item || (catalog.find((entry) => String(entry.id) === item)?.name === 'Other' && !customItemName.trim()) || !unit || (unit === 'other' && !customUnit.trim()) || !(donorAddressId ? location.trim() : hasCompleteDetailedAddress(locationDetails)) || !Number.isInteger(Number(quantity)) || Number(quantity) < 1}>
            {submitting ? 'Publishing…' : 'Publish donation'}
          </button>
          <Link to="/donor/donations" className="button-subtle">View My donations</Link>
          </div>
        </section>
      </form>
      <FormMessage>{formMessage}</FormMessage><FormMessage variant="error">{formError}</FormMessage>
    </section>
    {locationPickerOpen && <Suspense fallback={<div className="portal-message" role="status">Opening map…</div>}>
      <MapLocationPicker
        initialLocation={mapLocation || {
          full_address: location,
          house_number: locationDetails.house_number,
          building: locationDetails.building,
          street_address: locationDetails.street_address,
          area: locationDetails.area,
          landmark: locationDetails.landmark,
          city: locationDetails.city,
          district: locationDetails.district,
          state: locationDetails.state,
          postal_code: locationDetails.pin_code,
        }}
        onClose={() => setLocationPickerOpen(false)}
        onConfirm={(selectedLocation) => {
          setDonorAddressId('');
          setLocationDetails((current) => {
            const details = detailedAddressFromMapLocation(selectedLocation, current);
            setLocation(fullAddressText(details) || selectedLocation.full_address || '');
            return details;
          });
          setMapLocation(selectedLocation);
        }}
      />
    </Suspense>}
  </>;
}

function FindNgos() {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [priority, setPriority] = useState('');
  const [page, setPage] = useState(1);
  const [message, setMessage] = useState('');
  const [errorAction, setErrorAction] = useState('');
  const [donations, setDonations] = useState([]);
  const [selectedDonations, setSelectedDonations] = useState({});
  const [selectedQuantities, setSelectedQuantities] = useState({});
  const [matching, setMatching] = useState(false);
  const [idempotencyKeys, setIdempotencyKeys] = useState({});
  const matchingRef = useRef(false);
  const loader = useCallback(() => {
    const query = new URLSearchParams({ search, category, urgency: priority, page: String(page) });
    return apiRequest(`/api/ngos/discovery/?${query}`);
  }, [search, category, priority, page]);
  const { data, error, loading, refresh } = usePageData(loader, [loader]);
  const refreshDonations = useCallback(async () => {
    try {
      setDonations(rows(await apiRequest('/api/donations/')));
    } catch (loadError) {
      setErrorAction(loadError.message);
    }
  }, []);
  useEffect(() => { refreshDonations(); }, [refreshDonations]);
  async function match(request, donation) {
    if (matchingRef.current) return;
    const quantity = Number(selectedQuantities[request.id] || 1);
    const maximum = Math.min(donation.available_quantity, request.available_to_match);
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > maximum) {
      setErrorAction('Choose a positive quantity no greater than the donation available and the request remaining.');
      return;
    }
    const operationKey = `${request.id}:${donation.id}:${quantity}`;
    let key = idempotencyKeys[operationKey];
    if (!key) {
      try {
        key = crypto.randomUUID();
      } catch {
        setErrorAction('This browser cannot securely submit a donation. Use an up-to-date browser and try again.');
        return;
      }
      setIdempotencyKeys((current) => ({ ...current, [operationKey]: key }));
    }
    matchingRef.current = true;
    setMatching(true);
    setErrorAction('');
    setMessage('');
    try {
      await apiRequest(`/api/donations/${donation.id}/match/`, {
        method: 'POST',
        data: { request_id: request.id, quantity },
        headers: { 'Idempotency-Key': key },
      });
      setMessage(`Committed ${quantityText(quantity, donation.unit_label)} to ${request.organization_name}.`);
      announceNotificationsChanged();
      setIdempotencyKeys((current) => {
        const next = { ...current };
        delete next[operationKey];
        return next;
      });
      await refresh();
      await refreshDonations();
      setSelectedDonations((current) => ({ ...current, [request.id]: '' }));
      setSelectedQuantities((current) => ({ ...current, [request.id]: '1' }));
    } catch (actionError) {
      setErrorAction(actionError.message);
    } finally {
      matchingRef.current = false;
      setMatching(false);
    }
  }
  const eligibleDonations = donations.filter((donation) => donation.available_quantity > 0 && donation.status === 'AVAILABLE');
  return <>
    <FormMessage>{message}</FormMessage><FormMessage variant="error">{errorAction}</FormMessage>
    <div className="portal-stat-grid">
      <StatCard title="Active needs" value={data?.summary?.active_needs} />
      <StatCard title="Verified NGOs" value={data?.summary?.verified_ngos} />
      <StatCard title="High priority" value={data?.summary?.high_priority} />
    </div>
    <section className="portal-card portal-filters">
      <label>Search item, category, or NGO<input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
      <label>Category<select value={category} onChange={(event) => { setCategory(event.target.value); setPage(1); }}><option value="">All categories</option>{(data?.categories || []).map((name) => <option value={name} key={name}>{name}</option>)}</select></label>
      <label>Priority<select value={priority} onChange={(event) => { setPriority(event.target.value); setPage(1); }}><option value="">All priorities</option><option value="HIGH">High</option><option value="URGENT">Urgent</option><option value="NORMAL">Medium</option><option value="LOW">Low</option></select></label>
    </section>
    <p className="portal-results-count" aria-live="polite">{data ? `${data.request_count} active need(s)` : ''}</p>
    <Notice loading={loading} error={error} empty={data && !data.requests?.length ? 'No active NGO requests match these filters.' : ''}>
      <div className="portal-request-grid">{(data?.requests || []).map((request) => (
        <article className="portal-card" key={request.id}>
          <span className={`status-pill ${['HIGH', 'URGENT'].includes(request.urgency) ? 'rejected' : ''}`}>{request.urgency}</span><h2>{request.item}</h2><p>{request.organization_name}</p>
          <span className="status-pill approved">Verified organization</span>
          <p>{request.category} · {request.description}</p>
          <p>{request.delivery_address_details?.full_address || request.location}</p>
          <p>Required: {quantityText(request.quantity, request.unit_label)} · Committed: {quantityText(request.allocated_quantity, request.unit_label)}</p>
          <p>Received: {quantityText(request.received_quantity, request.unit_label)} · Remaining: {quantityText(request.remaining_quantity, request.unit_label)}</p>
          <div className="portal-progress" role="progressbar" aria-label={`${request.item} fulfilment`} aria-valuenow={request.quantity ? Math.min(100, Math.round((request.received_quantity / request.quantity) * 100)) : 0} aria-valuemin="0" aria-valuemax="100">
            <span style={{ width: `${request.quantity ? Math.min(100, (request.received_quantity / request.quantity) * 100) : 0}%` }} />
          </div>
          {request.needed_by && <p>Needed by {new Date(`${request.needed_by}T00:00:00`).toLocaleDateString()}</p>}
          {eligibleDonations.filter((donation) => donation.catalog_item === request.catalog_item && unitsMatch(donation, request)).length > 0 ? (
            <>
              <label>Use a published donation<select value={selectedDonations[request.id] || ''} onChange={(event) => {
                const value = event.target.value;
                setSelectedDonations((current) => ({ ...current, [request.id]: value }));
                setSelectedQuantities((current) => ({ ...current, [request.id]: '1' }));
              }}><option value="">Choose a donation</option>{eligibleDonations.filter((donation) => donation.catalog_item === request.catalog_item && unitsMatch(donation, request)).map((donation) => <option key={donation.id} value={donation.id}>Available: {quantityText(donation.available_quantity, donation.unit_label)}</option>)}</select></label>
              {(() => {
                const donation = eligibleDonations.find((entry) => String(entry.id) === String(selectedDonations[request.id]) && unitsMatch(entry, request));
                const maximum = donation ? Math.min(donation.available_quantity, request.available_to_match) : 0;
                const amount = Number(selectedQuantities[request.id] || 1);
                return donation ? <div className="portal-donate-control">
                  <label>Quantity to commit<input aria-label={`Quantity to commit for ${request.item}`} type="number" min="1" max={maximum} value={selectedQuantities[request.id] || '1'} onChange={(event) => setSelectedQuantities((current) => ({ ...current, [request.id]: event.target.value }))} /></label>
                  <button type="button" disabled={matching || !Number.isInteger(amount) || amount < 1 || amount > maximum} onClick={() => match(request, donation)}>{matching ? 'Submitting…' : 'Donate'}</button>
                </div> : null;
              })()}
            </>
          ) : <p>Add an available matching item in My donations to contribute.</p>}
        </article>
      ))}</div>
    </Notice>
    {data?.request_count > 20 && <div className="portal-pagination"><span>{data.request_count} active request(s)</span><div><button type="button" disabled={!data.request_previous || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button><span>Page {page}</span><button type="button" disabled={!data.request_next || loading} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>}
  </>;
}

function NgoDashboard() {
  const loader = useCallback(async () => {
    const [overview, requestsPayload, matchesPayload, matchSummary] = await Promise.all([
      apiRequest('/api/ngo/dashboard/'),
      apiRequest('/api/ngo/requests/'),
      apiRequest('/api/matches/'),
      apiRequest('/api/matches/summary/'),
    ]);
    return {
      ...overview,
      recent_requests: rows(requestsPayload).slice(0, 4),
      recent_matches: rows(matchesPayload).slice(0, 4),
      total_matches: matchSummary.total,
      completed_matches: matchSummary.completed,
    };
  }, []);
  const { data, error, loading } = usePageData(loader, [loader]);
  return <Notice loading={loading} error={error}>
    <div className="portal-stat-grid">
      <StatCard title="All requests" value={data?.total_requests} />
      <StatCard title="Open requests" value={data?.pending_requests} />
      <StatCard title="Active requests" value={data?.active_requests} />
      <StatCard title="Matched donations" value={data?.matched_donations} />
      <StatCard title="Pending matches" value={data?.pending_matches} />
      <StatCard title="Active pickups" value={data?.upcoming_pickups?.length} />
      <StatCard title="Completed handovers" value={data?.completed_matches} />
    </div>
    <div className="portal-dashboard-grid">
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Recent requirements</h2><Link to="/ngo/requests">Manage requirements</Link></div>
        {data?.recent_requests?.length ? <div className="portal-activity-list">{data.recent_requests.map((request) => (
          <div className="portal-activity-row" key={request.id}>
            <span className="portal-activity-icon request" aria-hidden="true"><PortalActivityIcon type="donation" /></span>
            <span className="portal-activity-copy"><strong>{request.catalog_item_name}</strong><small>{quantityText(request.quantity, request.unit_label)} · {request.delivery_address_details?.full_address || request.location}</small></span>
            <span className={`status-pill ${request.status.toLowerCase()}`}>{request.status.replaceAll('_', ' ')}</span>
          </div>
        ))}</div> : <p className="portal-empty-inline">Your active requirements will appear here.</p>}
      </section>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Recent matching activity</h2><Link to="/ngo/matches">Discover donations</Link></div>
        {data?.recent_matches?.length ? <div className="portal-activity-list">{data.recent_matches.map((match) => (
          <Link className="portal-activity-row" to={`/ngo/matches/${match.id}`} key={match.id}>
            <span className="portal-activity-icon match" aria-hidden="true"><PortalActivityIcon type="match" /></span>
            <span className="portal-activity-copy"><strong>{match.item} · {quantityText(match.quantity, match.unit)}</strong><small>{match.donor_name} · {new Date(match.created_at).toLocaleDateString()}</small></span>
            <span className={`status-pill ${match.status.toLowerCase()}`}>{match.status.replaceAll('_', ' ')}</span>
          </Link>
        ))}</div> : <p className="portal-empty-inline">Donation requests and handovers will appear here.</p>}
      </section>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Received quantities by unit</h2><span className="portal-section-meta">{data?.completed_donations || 0} completed</span></div>
        {data?.received_by_unit?.length ? <div className="portal-quantity-list">{data.received_by_unit.map((entry) => <div className="portal-quantity-row" key={entry.unit}><span>{entry.unit}</span><strong>{quantityText(entry.quantity, entry.unit)}</strong></div>)}</div> : <p className="portal-empty-inline">No donations received yet.</p>}
      </section>
      <section className="portal-card">
        <div className="portal-section-heading"><h2>Upcoming pickups</h2><Link to="/ngo/matches">Manage pickups</Link></div>
        {data?.upcoming_pickups?.length ? <div className="portal-activity-list">{data.upcoming_pickups.map((pickup) => (
          <Link className="portal-activity-row" to={`/ngo/matches/${pickup.match}`} key={pickup.id}>
            <span className="portal-activity-icon pickup" aria-hidden="true"><PortalActivityIcon type="pickup" /></span>
            <span className="portal-activity-copy"><strong>{new Date(pickup.scheduled_for).toLocaleString()}</strong><small>{pickup.location}</small></span>
            <span className={`status-pill ${pickup.status.toLowerCase()}`}>{pickup.status.replaceAll('_', ' ')}</span>
          </Link>
        ))}</div> : <p className="portal-empty-inline">No pickups scheduled.</p>}
      </section>
    </div>
  </Notice>;
}

function NgoRequests() {
  const submittingRef = useRef(false);
  const [catalog, setCatalog] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [formError, setFormError] = useState('');
  const [success, setSuccess] = useState('');
  const [category, setCategory] = useState('');
  const [item, setItem] = useState('');
  const [customItemName, setCustomItemName] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [unit, setUnit] = useState('');
  const [customUnit, setCustomUnit] = useState('');
  const [urgency, setUrgency] = useState('NORMAL');
  const [location, setLocation] = useState('');
  const [locationDetails, setLocationDetails] = useState(emptyDetailedAddress);
  const [deliveryAddressId, setDeliveryAddressId] = useState('');
  const [addresses, setAddresses] = useState([]);
  const [neededBy, setNeededBy] = useState('');
  const [notes, setNotes] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const [editingId, setEditingId] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [busyRequestId, setBusyRequestId] = useState(null);

  const loader = useCallback(() => {
    const query = new URLSearchParams({ search, status: statusFilter, page: String(page) });
    return apiRequest(`/api/ngo/requests/?${query}`);
  }, [search, statusFilter, page]);
  const { data, error, loading, refresh } = usePageData(loader, [loader]);

  const refreshAddresses = useCallback(async () => {
    try {
      const payload = await apiRequest('/api/ngo/addresses/');
      const saved = rows(payload);
      setAddresses(saved);
      setDeliveryAddressId((current) => current || String(saved.find((address) => address.is_primary)?.id || ''));
    } catch (loadError) {
      setFormError(loadError.message);
    }
  }, []);

  useEffect(() => {
    apiRequest('/api/catalog/')
      .then((payload) => setCatalog(payload.items || []))
      .catch((loadError) => setFormError(loadError.message))
      .finally(() => setCatalogLoading(false));
  }, []);

  useEffect(() => { refreshAddresses(); }, [refreshAddresses]);

  function resetForm() {
    setEditingId(null);
    setCategory('');
    setItem('');
    setCustomItemName('');
    setQuantity('1');
    setUnit('');
    setCustomUnit('');
    setUrgency('NORMAL');
    setLocation('');
    setLocationDetails(emptyDetailedAddress());
    setDeliveryAddressId('');
    setNeededBy('');
    setNotes('');
  }

  function editRequest(entry) {
    setFormError('');
    setSuccess('');
    setEditingId(entry.id);
    const catalogueItem = catalog.find((catalogEntry) => String(catalogEntry.id) === String(entry.catalog_item));
    setCategory(catalogueItem ? String(catalogueItem.category) : '');
    setItem(String(entry.catalog_item));
    setCustomItemName(entry.custom_item_name || '');
    setQuantity(String(entry.quantity));
    setUnit(entry.unit);
    setCustomUnit(entry.custom_unit || '');
    setUrgency(entry.urgency);
    setLocation(entry.location);
    const savedLocationDetails = entry.location_details || {};
    setLocationDetails(Object.keys(savedLocationDetails).length
      ? savedLocationDetails
      : {
        ...emptyDetailedAddress(),
        street_address: entry.delivery_address ? '' : entry.location || '',
      });
    setDeliveryAddressId(entry.delivery_address ? String(entry.delivery_address) : '');
    setNeededBy(entry.needed_by || '');
    setNotes(entry.notes || '');
  }

  async function saveRequest(event) {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setFormError('');
    setSuccess('');
    setSubmitting(true);
    try {
      const payloadData = {
        catalog_item: Number(item),
        custom_item_name: customItemName.trim(),
        quantity: Number(quantity),
        unit,
        custom_unit: unit === 'other' ? customUnit.trim() : '',
        urgency,
        location: location.trim(),
        location_details: deliveryAddressId ? null : locationDetails,
        delivery_address: deliveryAddressId ? Number(deliveryAddressId) : null,
        needed_by: neededBy || null,
        notes: notes.trim(),
      };
      await apiRequest(`/api/ngo/requests/${editingId}/`, { method: 'PATCH', data: payloadData });
      resetForm();
      setSuccess('Request updated successfully.');
      await refresh();
    } catch (requestError) {
      const fieldNames = {
        catalog_item: 'Catalog item',
        custom_item_name: 'Custom item name',
        quantity: 'Quantity',
        unit: 'Unit',
        custom_unit: 'Custom unit',
        urgency: 'Priority',
        needed_by: 'Needed-by date',
        location: 'Pickup / delivery location',
        notes: 'Details',
        detail: 'Request',
      };
      const fieldMessages = Object.entries(requestError.fieldErrors || {})
        .map(([field, message]) => `${fieldNames[field] || field}: ${message}`)
        .join(' ');
      setFormError(fieldMessages || requestError.message);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  async function cancelRequest(entry) {
    if (entry.allocated_quantity > 0) return;
    if (!window.confirm(`Cancel the request for ${entry.catalog_item_name}? This cannot be undone.`)) return;
    setBusyRequestId(entry.id);
    setFormError('');
    setSuccess('');
    try {
      await apiRequest(`/api/ngo/requests/${entry.id}/cancel/`, { method: 'POST', data: {} });
      setSuccess('Request cancelled.');
      await refresh();
    } catch (requestError) {
      setFormError(requestError.message);
    } finally {
      setBusyRequestId(null);
    }
  }

  return <>
    <div className="portal-page-action-bar">
      <div>
        <p className="portal-subtle-hint">Manage all requirements your organization has published, track received quantities, and update details.</p>
      </div>
      <Link to="/ngo/post-request" className="portal-action-link-btn">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <line x1="12" y1="5" x2="12" y2="19" />
          <line x1="5" y1="12" x2="19" y2="12" />
        </svg>
        Post a Request
      </Link>
    </div>

    {editingId && (
      <section className="portal-card portal-edit-inline-card">
        <div className="portal-card-header-group">
          <h2>Edit Request #{editingId}</h2>
          <p>Update required quantity, priority, needed-by date, or delivery location.</p>
        </div>
        <form className="portal-form" onSubmit={saveRequest}>
          <CataloguePicker catalog={catalog} category={category} setCategory={setCategory} item={item} setItem={setItem} customItemName={customItemName} setCustomItemName={setCustomItemName} setUnit={setUnit} disabled={catalogLoading || submitting} />
          <SpeechTextField label="Quantity" inputType="number" replace value={quantity} onChange={setQuantity} disabled={submitting} />
          <QuantityUnitFields unit={unit} setUnit={setUnit} customUnit={customUnit} setCustomUnit={setCustomUnit} disabled={submitting} />
          <label>Priority<select value={urgency} onChange={(event) => setUrgency(event.target.value)} disabled={submitting}><option value="LOW">Low</option><option value="NORMAL">Medium</option><option value="HIGH">High</option><option value="URGENT">Urgent</option></select></label>
          <label>Needed by<input type="date" value={neededBy} onChange={(event) => setNeededBy(event.target.value)} disabled={submitting} /></label>
          <label>NGO receiving location<select value={deliveryAddressId} onChange={(event) => {
            const value = event.target.value;
            const selected = addresses.find((address) => String(address.id) === value);
            setDeliveryAddressId(value);
            setLocation(selected?.full_address || '');
            setLocationDetails(emptyDetailedAddress());
          }} disabled={submitting}><option value="">Enter another receiving location</option>{addresses.map((address) => <option value={address.id} key={address.id}>{address.label}{address.is_primary ? ' · Default' : ''} — {address.full_address}</option>)}</select></label>
          {deliveryAddressId && <p className="portal-address-preview">{addresses.find((address) => String(address.id) === deliveryAddressId)?.contact_name} · {addresses.find((address) => String(address.id) === deliveryAddressId)?.phone} · {location}</p>}
          {!deliveryAddressId && <DetailedAddressFields
            value={locationDetails}
            onChange={(update) => {
              const next = update(locationDetails);
              setDeliveryAddressId('');
              setLocationDetails(next);
              setLocation(fullAddressText(next));
            }}
            disabled={submitting}
          />}
          <SpeechTextField label="Description or additional details" maxLength={1000} value={notes} onChange={setNotes} disabled={submitting} />
          <div className="portal-actions">
            <button type="submit" disabled={catalogLoading || !catalog.length || submitting || !item || !unit || (unit === 'other' && !customUnit.trim()) || !(deliveryAddressId ? location.trim() : hasCompleteDetailedAddress(locationDetails)) || !Number.isInteger(Number(quantity)) || Number(quantity) < 1}>
              {submitting ? 'Saving changes…' : 'Save changes'}
            </button>
            <button type="button" className="button-subtle" onClick={resetForm} disabled={submitting}>Cancel editing</button>
          </div>
        </form>
        <FormMessage>{success}</FormMessage>
        <FormMessage variant="error">{formError}</FormMessage>
      </section>
    )}

    <section className="portal-card portal-filters">
      <label>Search item<input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Search requests..." /></label>
      <label>Status<select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}><option value="">All statuses</option><option value="OPEN">Open</option><option value="PARTIALLY_FULFILLED">Partially fulfilled</option><option value="FULFILLED">Fulfilled</option><option value="CANCELLED">Cancelled</option></select></label>
    </section>
    <Notice loading={loading} error={error} empty={data && !rows(data).length ? 'You have not created any requests yet.' : ''}>
      <section className="portal-card portal-table-card">
        <div className="portal-section-heading">
          <h2>My Requests</h2>
          <span className="portal-section-meta">{data?.count || rows(data).length} total requests</span>
        </div>
        <div className="portal-table-wrap portal-requests-table-wrap" role="region" aria-label="My requirements table" tabIndex={0}>
          <table className="portal-ngo-requests-table">
            <thead>
              <tr>
                <th>Item</th>
                <th>Required</th>
                <th>Committed</th>
                <th>Received</th>
                <th>Remaining</th>
                <th>Priority</th>
                <th>Needed by</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows(data).map((entry) => <tr key={entry.id}>
                <td data-label="Item">
                  <strong>{entry.catalog_item_name}</strong>
                  <small>{entry.category_name} · {entry.delivery_address_details?.full_address || entry.location}</small>
                </td>
                <td data-label="Required">{quantityText(entry.quantity, entry.unit_label)}</td>
                <td data-label="Committed">{quantityText(entry.allocated_quantity, entry.unit_label)}</td>
                <td data-label="Received">{quantityText(entry.received_quantity, entry.unit_label)}</td>
                <td data-label="Remaining">{quantityText(entry.remaining_quantity, entry.unit_label)}</td>
                <td data-label="Priority"><span className={`status-pill ${entry.urgency.toLowerCase()}`}>{entry.urgency}</span></td>
                <td data-label="Needed by">{entry.needed_by ? new Date(`${entry.needed_by}T00:00:00`).toLocaleDateString() : '—'}</td>
                <td data-label="Status"><span className={`status-pill ${entry.status.toLowerCase()}`}>{entry.status.replaceAll('_', ' ')}</span></td>
                <td className="portal-actions-cell" data-label="Actions">
                  <div className="portal-actions">
                    {['OPEN', 'PARTIALLY_FULFILLED'].includes(entry.status) && <>
                      <button type="button" className="button-subtle" onClick={() => editRequest(entry)} disabled={busyRequestId === entry.id || submitting}>Edit</button>
                      <button type="button" className="button-subtle" onClick={() => cancelRequest(entry)} disabled={busyRequestId === entry.id || entry.allocated_quantity > 0} title={entry.allocated_quantity > 0 ? 'Resolve donor commitments before cancelling.' : 'Cancel this request'}>{busyRequestId === entry.id ? 'Cancelling…' : 'Cancel'}</button>
                    </>}
                  </div>
                </td>
              </tr>)}
            </tbody>
          </table>
        </div>
      </section>
    </Notice>
    {data?.count > 20 && <div className="portal-pagination"><span>{data.count} request(s)</span><div><button type="button" disabled={!data.previous || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button><span>Page {page}</span><button type="button" disabled={!data.next || loading} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>}
  </>;
}

function PostNgoRequest() {
  const submittingRef = useRef(false);
  const [catalog, setCatalog] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [formError, setFormError] = useState('');
  const [success, setSuccess] = useState('');
  const [category, setCategory] = useState('');
  const [item, setItem] = useState('');
  const [customItemName, setCustomItemName] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [unit, setUnit] = useState('');
  const [customUnit, setCustomUnit] = useState('');
  const [urgency, setUrgency] = useState('NORMAL');
  const [location, setLocation] = useState('');
  const [locationDetails, setLocationDetails] = useState(emptyDetailedAddress);
  const [deliveryAddressId, setDeliveryAddressId] = useState('');
  const [addresses, setAddresses] = useState([]);
  const [neededBy, setNeededBy] = useState('');
  const [notes, setNotes] = useState('');
  const [voiceTranscript, setVoiceTranscript] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [locationPickerOpen, setLocationPickerOpen] = useState(false);
  const [mapLocation, setMapLocation] = useState(null);

  const refreshAddresses = useCallback(async () => {
    try {
      const payload = await apiRequest('/api/ngo/addresses/');
      const saved = rows(payload);
      setAddresses(saved);
      setDeliveryAddressId((current) => current || String(saved.find((address) => address.is_primary)?.id || ''));
    } catch (loadError) {
      setFormError(loadError.message);
    }
  }, []);

  useEffect(() => {
    apiRequest('/api/catalog/')
      .then((payload) => setCatalog(payload.items || []))
      .catch((loadError) => setFormError(loadError.message))
      .finally(() => setCatalogLoading(false));
  }, []);

  useEffect(() => { refreshAddresses(); }, [refreshAddresses]);

  function resetForm() {
    setCategory('');
    setItem('');
    setCustomItemName('');
    setQuantity('1');
    setUnit('');
    setCustomUnit('');
    setUrgency('NORMAL');
    setLocation('');
    setLocationDetails(emptyDetailedAddress());
    setDeliveryAddressId('');
    setMapLocation(null);
    setNeededBy('');
    setNotes('');
    setVoiceTranscript('');
  }

  async function saveRequest(event) {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true;
    setFormError('');
    setSuccess('');
    setSubmitting(true);
    try {
      const resolvedDetails = deliveryAddressId ? null : {
        house_number: locationDetails.house_number || '',
        building: locationDetails.building || '',
        street_address: locationDetails.street_address || '',
        area: locationDetails.area || '',
        landmark: locationDetails.landmark || '',
        city: locationDetails.city || '',
        district: locationDetails.district || '',
        state: locationDetails.state || '',
        pin_code: locationDetails.pin_code || '',
        country: locationDetails.country || 'India',
        latitude: mapLocation?.latitude != null && mapLocation.latitude !== ''
          ? Number(mapLocation.latitude)
          : (locationDetails.latitude != null && locationDetails.latitude !== '' ? Number(locationDetails.latitude) : null),
        longitude: mapLocation?.longitude != null && mapLocation.longitude !== ''
          ? Number(mapLocation.longitude)
          : (locationDetails.longitude != null && locationDetails.longitude !== '' ? Number(locationDetails.longitude) : null),
      };

      const payloadData = {
        catalog_item: Number(item),
        custom_item_name: customItemName.trim(),
        quantity: Number(quantity),
        unit,
        custom_unit: unit === 'other' ? customUnit.trim() : '',
        urgency,
        location: location.trim() || (resolvedDetails ? fullAddressText(resolvedDetails) : ''),
        location_details: resolvedDetails,
        delivery_address: deliveryAddressId ? Number(deliveryAddressId) : null,
        needed_by: neededBy || null,
        notes: notes.trim(),
      };
      const created = await apiRequest('/api/ngo/requests/', { method: 'POST', data: payloadData });
      resetForm();
      setSuccess(`Request published successfully${created?.id ? ` (request #${created.id})` : ''}.`);
      announceNotificationsChanged();
    } catch (requestError) {
      const fieldNames = {
        catalog_item: 'Catalog item',
        custom_item_name: 'Custom item name',
        quantity: 'Quantity',
        unit: 'Unit',
        custom_unit: 'Custom unit',
        urgency: 'Priority',
        needed_by: 'Needed-by date',
        location: 'Pickup / delivery location',
        location_details: 'Address details',
        'location_details.pin_code': 'PIN code',
        'location_details.street_address': 'Street address',
        'location_details.city': 'City',
        'location_details.state': 'State',
        'location_details.house_number': 'House number',
        'location_details.building': 'Building',
        'location_details.area': 'Area',
        'location_details.district': 'District',
        'location_details.latitude': 'Latitude',
        'location_details.longitude': 'Longitude',
        delivery_address: 'Receiving location',
        notes: 'Details',
        detail: 'Request',
      };
      const fieldMessages = Object.entries(requestError.fieldErrors || {})
        .map(([field, message]) => `${fieldNames[field] || field}: ${message}`)
        .join(' ');
      setFormError(fieldMessages || requestError.message);
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  }

  function applyRequestVoiceForm(fields) {
    if (fields.category) setCategory(String(fields.category));
    if (fields.catalog_item) setItem(String(fields.catalog_item));
    if (fields.custom_item_name) setCustomItemName(fields.custom_item_name);
    if (fields.quantity !== null && fields.quantity !== undefined) setQuantity(String(fields.quantity));
    if (fields.unit && quantityUnits.some(([value]) => value === fields.unit)) setUnit(fields.unit);
    if (fields.details) setNotes((current) => [current.trim(), fields.details].filter(Boolean).join(' — ').slice(0, 1000));
    if (fields.location) {
      setDeliveryAddressId('');
      setMapLocation(null);
      setLocation(fields.location);
      setLocationDetails({ ...emptyDetailedAddress(), street_address: fields.location });
    }
    setFormError('');
    setSuccess('Voice suggestions are in the fields above. Review and edit them before publishing.');
  }

  return <>
    <div className="portal-back-nav">
      <Link to="/ngo/requests" className="portal-back-link">← Back to My Requests</Link>
    </div>
    <section className="portal-card portal-form-card portal-composer-card">
      <form className="portal-form portal-composer" onSubmit={saveRequest}>
        <section className="portal-composer-section portal-composer-media field-full">
          <div className="portal-composer-heading"><span>01</span><div><h3>Reference photo & AI assistance</h3><p>Add an optional image to receive editable item suggestions.</p></div></div>
          <ImageAnalysisPanel
          role="NGO"
          onSuggestions={(suggestions) => {
            const suggestion = suggestions[0];
            if (!suggestion) return;
            setCategory(String(suggestion.category));
            setItem(String(suggestion.catalog_item));
            setCustomItemName(suggestion.custom_item_name || '');
            if (suggestion.quantity !== null) setQuantity(String(suggestion.quantity));
            if (suggestion.unit) setUnit(suggestion.unit);
            const generatedNotes = [
              suggestion.description,
              suggestion.condition !== 'Not assessed' ? `Condition (AI suggestion; please verify): ${suggestion.condition}` : '',
            ].filter(Boolean).join('. ');
            if (generatedNotes) setNotes((current) => [current.trim(), generatedNotes].filter(Boolean).join(' — ').slice(0, 1000));
          }}
        />
        </section>
        <section className="portal-composer-section portal-composer-details field-full">
          <div className="portal-composer-heading"><span>02</span><div><h3>Request information</h3><p>Describe what is needed, or use voice input to start with a structured suggestion.</p></div></div>
          <ItemInformationFields voiceLabel="Fill form by voice — describe the item and need" voiceValue={voiceTranscript} onVoiceChange={setVoiceTranscript} onFormFields={applyRequestVoiceForm} voicePlaceholder="For example: We need twenty school bags for students." catalog={catalog} category={category} setCategory={setCategory} item={item} setItem={setItem} customItemName={customItemName} setCustomItemName={setCustomItemName} setUnit={setUnit} quantity={quantity} setQuantity={setQuantity} unit={unit} customUnit={customUnit} setCustomUnit={setCustomUnit} notes={notes} setNotes={setNotes} notesLabel="Description or additional details" notesMaxLength={1000} disabled={catalogLoading || submitting} />
        </section>
        <section className="portal-composer-section portal-composer-timeline field-full">
          <div className="portal-composer-heading"><span>03</span><div><h3>Priority & timeline</h3><p>Help donors understand the urgency and timing of this request.</p></div></div>
          <div className="portal-composer-grid portal-composer-grid-compact">
            <label>Priority<select value={urgency} onChange={(event) => setUrgency(event.target.value)} disabled={submitting}><option value="LOW">Low</option><option value="NORMAL">Medium</option><option value="HIGH">High</option><option value="URGENT">Urgent</option></select></label>
            <label>Needed by<input type="date" value={neededBy} onChange={(event) => setNeededBy(event.target.value)} disabled={submitting} /></label>
          </div>
        </section>
        <section className="portal-composer-section portal-composer-location field-full">
          <div className="portal-composer-heading"><span>04</span><div><h3>Receiving location</h3><p>Choose a saved address or enter a precise delivery location.</p></div></div>
          <div className="portal-composer-grid">
        <div className="portal-location-choice">
        <label>NGO receiving location<select value={deliveryAddressId} onChange={(event) => {
          const value = event.target.value;
          const selected = addresses.find((address) => String(address.id) === value);
          setDeliveryAddressId(value);
          setMapLocation(null);
          setLocation(selected?.full_address || '');
          setLocationDetails(emptyDetailedAddress());
        }} disabled={submitting}><option value="">Enter another receiving location</option>{addresses.map((address) => <option value={address.id} key={address.id}>{address.label}{address.is_primary ? ' · Default' : ''} — {address.full_address}</option>)}</select></label>
        <button type="button" className="button-subtle portal-map-picker-trigger" onClick={() => setLocationPickerOpen(true)} disabled={submitting}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></svg>
          <span>Choose location on map</span>
        </button>
        </div>
        {mapLocation && <small className="portal-map-location-preview">
          Map selection: {mapLocation.full_address || 'Address unavailable; review the address fields below.'} ({Number(mapLocation.latitude).toFixed(6)}, {Number(mapLocation.longitude).toFixed(6)})
        </small>}
        {deliveryAddressId && <p className="portal-address-preview">{addresses.find((address) => String(address.id) === deliveryAddressId)?.contact_name} · {addresses.find((address) => String(address.id) === deliveryAddressId)?.phone} · {location}</p>}
        {!deliveryAddressId && <DetailedAddressFields
          value={locationDetails}
          onChange={(update) => {
            setDeliveryAddressId('');
            setLocationDetails((current) => {
              const next = typeof update === 'function' ? update(current) : { ...current, ...update };
              setLocation(fullAddressText(next));
              return next;
            });
          }}
          disabled={submitting}
          showSpeechControls
        />}
        <Link className="portal-manage-location-link" to="/ngo/settings">Add or manage organization locations</Link>
          </div>
        </section>
        <section className="portal-composer-section portal-composer-submit field-full">
          <div className="portal-composer-heading"><span>05</span><div><h3>Review & publish</h3><p>The reference photo is not stored with the request. Publish when the details are ready.</p></div></div>
          <div className="portal-form-submit-row">
          <button type="submit" disabled={catalogLoading || !catalog.length || submitting || !item || !unit || (unit === 'other' && !customUnit.trim()) || !(deliveryAddressId ? location.trim() : hasCompleteDetailedAddress(locationDetails)) || !Number.isInteger(Number(quantity)) || Number(quantity) < 1}>
            {submitting ? 'Publishing…' : 'Publish Request'}
          </button>
          <Link to="/ngo/requests" className="button-subtle">View My Requests</Link>
          </div>
        </section>
      </form>
      {!catalogLoading && !catalog.length && !formError && <FormMessage variant="error">No active catalog items are available. Please contact a platform administrator.</FormMessage>}
      <FormMessage>{success}</FormMessage><FormMessage variant="error">{formError}</FormMessage>
    </section>
    {locationPickerOpen && <Suspense fallback={<div className="portal-message" role="status">Opening map…</div>}>
      <MapLocationPicker
        initialLocation={mapLocation || {
          full_address: location,
          house_number: locationDetails.house_number,
          building: locationDetails.building,
          street_address: locationDetails.street_address,
          area: locationDetails.area,
          landmark: locationDetails.landmark,
          city: locationDetails.city,
          district: locationDetails.district,
          state: locationDetails.state,
          postal_code: locationDetails.pin_code,
        }}
        onClose={() => setLocationPickerOpen(false)}
        onConfirm={(selectedLocation) => {
          setDeliveryAddressId('');
          setLocationDetails((current) => {
            const details = detailedAddressFromMapLocation(selectedLocation, current);
            setLocation(fullAddressText(details) || selectedLocation.full_address || '');
            return details;
          });
          setMapLocation(selectedLocation);
        }}
      />
    </Suspense>}
  </>;
}

function NgoMatches({ role }) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [candidateSearch, setCandidateSearch] = useState('');
  const [candidateCategory, setCandidateCategory] = useState('');
  const [page, setPage] = useState(1);
  const [candidateQuantities, setCandidateQuantities] = useState({});
  const [schedule, setSchedule] = useState({});
  const [locationPickerMatchId, setLocationPickerMatchId] = useState(null);
  const [proofFiles, setProofFiles] = useState({});
  const [proofPreviews, setProofPreviews] = useState({});
  const [busyId, setBusyId] = useState(null);
  const [message, setMessage] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [summary, setSummary] = useState(null);
  const [summaryError, setSummaryError] = useState('');
  const loader = useCallback(() => {
    const query = new URLSearchParams({ search, status: statusFilter, page: String(page) });
    return apiRequest(`/api/matches/?${query}`);
  }, [search, statusFilter, page]);
  const { data, error, loading, refresh } = usePageData(loader, [loader]);
  const candidateLoader = useCallback(
    () => role === 'NGO' ? apiRequest('/api/ngo/available-donations/') : Promise.resolve({ results: [] }),
    [role],
  );
  const {
    data: candidateData,
    error: candidateError,
    loading: candidateLoading,
    refresh: refreshCandidates,
  } = usePageData(candidateLoader, [candidateLoader]);
  const matches = rows(data);
  const candidates = rows(candidateData);
  const categories = [...new Set(candidates.map((candidate) => candidate.donation.category))].sort();
  const visibleCandidates = candidates.filter((candidate) => {
    const query = candidateSearch.trim().toLocaleLowerCase();
    const matchesSearch = !query || [
      candidate.donation.item,
      candidate.donation.category,
      candidate.donation.location,
      candidate.request.location,
    ].some((value) => value?.toLocaleLowerCase().includes(query));
    return matchesSearch && (!candidateCategory || candidate.donation.category === candidateCategory);
  });
  const refreshSummary = useCallback(async () => {
    try {
      setSummary(await apiRequest('/api/matches/summary/'));
      setSummaryError('');
    } catch (requestError) {
      setSummaryError(requestError.message);
    }
  }, []);
  useEffect(() => {
    refreshSummary();
  }, [matches.length, refreshSummary]);
  useEffect(() => () => {
    Object.values(proofPreviews).forEach((preview) => URL.revokeObjectURL(preview));
  }, [proofPreviews]);
  function setScheduleField(matchId, field, value) {
    setSchedule((current) => ({
      ...current,
      [matchId]: {
        ...(current[matchId] || {}),
        [field]: value,
        // A manually changed address no longer describes the pinned point.
        ...(['street_address', 'city', 'state', 'pin_code'].includes(field) ? {
          pickup_latitude: '',
          pickup_longitude: '',
          location_full_address: '',
          location_selected: false,
        } : {}),
      },
    }));
  }
  async function requestDonation(candidate) {
    const requestId = candidate.request.id;
    const donationId = candidate.donation.id;
    const candidateKey = `${requestId}:${donationId}`;
    const quantity = Number(candidateQuantities[candidateKey] || 1);
    const maximum = Math.min(candidate.request.available_to_match, candidate.donation.available_quantity);
    const candidateBusyId = `candidate-${requestId}-${donationId}`;
    setSubmitError('');
    setMessage('');
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > maximum) {
      setSubmitError('Choose a positive quantity within both the available donation and requirement amounts.');
      return;
    }
    setBusyId(candidateBusyId);
    try {
      await apiRequest('/api/matches/request/', {
        method: 'POST',
        data: { request_id: requestId, donation_id: donationId, quantity },
      });
      setMessage('Donation requested. The donor will be notified to accept or decline.');
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshCandidates(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  async function respondToRequest(match, decision) {
    setSubmitError('');
    setMessage('');
    if (decision === 'decline' && !window.confirm('Decline this donation request and release its reserved quantity?')) return;
    setBusyId(match.id);
    try {
      await apiRequest(`/api/matches/${match.id}/respond/`, {
        method: 'POST',
        data: { decision },
      });
      setMessage(decision === 'accept' ? 'Donation request accepted.' : 'Donation request declined.');
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  function editPickup(match) {
    const pickup = match.pickup || {};
    const scheduledDate = pickup.scheduled_for
      ? new Date(pickup.scheduled_for)
      : new Date(Date.now() + 60 * 60 * 1000);
    scheduledDate.setMinutes(scheduledDate.getMinutes() - scheduledDate.getTimezoneOffset());
    const donorAddress = pickup.donor_location_snapshot || match.donation_location_details || {};
    setSchedule((current) => ({
      ...current,
      [match.id]: {
        scheduled_for: scheduledDate.toISOString().slice(0, 16),
        street_address: pickup.street_address || [
          donorAddress.building, donorAddress.street_address, donorAddress.area,
        ].filter(Boolean).join(', '),
        city: pickup.city || donorAddress.city || '',
        state: pickup.state || donorAddress.state || '',
        pin_code: pickup.pin_code || donorAddress.pin_code || '',
        pickup_latitude: pickup.pickup_latitude ?? '',
        pickup_longitude: pickup.pickup_longitude ?? '',
        location_full_address: pickup.pickup_latitude != null ? donorAddress.full_address || '' : '',
        location_selected: pickup.pickup_latitude != null,
        notes: pickup.notes || '',
      },
    }));
  }
  async function savePickup(match) {
    const values = schedule[match.id] || {};
    setSubmitError('');
    setMessage('');
    setBusyId(match.id);
    try {
      if (!values.scheduled_for) throw new Error('Choose a pickup date and time.');
      const payload = {
        scheduled_for: new Date(values.scheduled_for).toISOString(),
        street_address: values.street_address?.trim(),
        city: values.city?.trim(),
        state: values.state?.trim(),
        pin_code: values.pin_code?.trim(),
        notes: values.notes?.trim() || '',
      };
      if (values.location_selected && values.location_full_address) {
        payload.location = values.location_full_address;
      }
      if (values.pickup_latitude !== '' && values.pickup_longitude !== '') {
        payload.pickup_latitude = values.pickup_latitude;
        payload.pickup_longitude = values.pickup_longitude;
      }
      if (!match.pickup) payload.match = match.id;
      const path = match.pickup ? `/api/pickups/${match.pickup.id}/` : '/api/pickups/';
      await apiRequest(path, { method: match.pickup ? 'PATCH' : 'POST', data: payload });
      setMessage(match.pickup ? 'Pickup rescheduled.' : 'Pickup scheduled.');
      setSchedule((current) => ({ ...current, [match.id]: null }));
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  async function changePickup(id, nextStatus) {
    setSubmitError('');
    setMessage('');
    setBusyId(id);
    try {
      await apiRequest(`/api/pickups/${id}/`, { method: 'PATCH', data: { status: nextStatus } });
      setMessage(nextStatus === 'CONFIRMED' ? 'Pickup confirmed.' : 'Pickup updated.');
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  async function submitProof(match) {
    const image = proofFiles[match.id];
    if (!image) {
      setSubmitError('Choose an image as delivery proof.');
      return;
    }
    setSubmitError('');
    setMessage('');
    setBusyId(match.pickup.id);
    try {
      const formData = new FormData();
      formData.append('image', image);
      await apiRequest(`/api/pickups/${match.pickup.id}/delivery-proof/`, { method: 'POST', data: formData });
      setProofFiles((current) => ({ ...current, [match.id]: null }));
      setProofPreviews((current) => ({ ...current, [match.id]: '' }));
      setMessage('Delivery proof submitted. The donor will be asked to confirm receipt.');
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  async function confirmDelivery(match) {
    setSubmitError('');
    setMessage('');
    setBusyId(match.pickup.id);
    try {
      await apiRequest(`/api/pickups/${match.pickup.id}/confirm-delivery/`, { method: 'POST', data: {} });
      setMessage('Delivery confirmed.');
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  async function cancelMatch(id) {
    setSubmitError('');
    if (!window.confirm('Cancel this donation match? The allocated quantity will be released.')) return;
    setBusyId(id);
    try {
      await apiRequest(`/api/matches/${id}/cancel/`, { method: 'POST', data: {} });
      setMessage('Match cancelled.');
      announceNotificationsChanged();
      await Promise.all([refresh(), refreshSummary()]);
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setBusyId(null);
    }
  }
  function addressText(pickup) {
    return [pickup.street_address, pickup.city, pickup.state, pickup.pin_code].filter(Boolean).join(', ') || pickup.location;
  }
  const minimumPickupDate = new Date();
  minimumPickupDate.setMinutes(minimumPickupDate.getMinutes() - minimumPickupDate.getTimezoneOffset());
  return <>
    {role === 'NGO' && <section className="portal-card">
      <div className="portal-section-heading">
        <h2>Published donations matching your needs</h2>
        <button type="button" className="button-subtle" onClick={refreshCandidates} disabled={candidateLoading}>
          {candidateLoading ? 'Refreshing…' : 'Refresh opportunities'}
        </button>
      </div>
      {candidateLoading && <p>Finding eligible donations…</p>}
      {candidateError && <p className="portal-error" role="alert">{candidateError}</p>}
      {!candidateLoading && !candidateError && !candidates.length && <p>No available donations currently match your active requirements.</p>}
      {candidates.length > 0 && <>
        <div className="portal-filters portal-discovery-filters">
          <label className="filter-search">Search item or location<input value={candidateSearch} onChange={(event) => setCandidateSearch(event.target.value)} placeholder="Search matching donations" /></label>
          <label>Category<select value={candidateCategory} onChange={(event) => setCandidateCategory(event.target.value)}><option value="">All categories</option>{categories.map((entry) => <option value={entry} key={entry}>{entry}</option>)}</select></label>
        </div>
        <p className="portal-results-count">{visibleCandidates.length} matching donation{visibleCandidates.length === 1 ? '' : 's'}</p>
        {!visibleCandidates.length && <p className="portal-empty-inline">No matching donations meet these filters.</p>}
        <div className="portal-request-list">
        {visibleCandidates.map((candidate) => {
          const candidateKey = `${candidate.request.id}:${candidate.donation.id}`;
          const maximum = Math.min(candidate.request.available_to_match, candidate.donation.available_quantity);
          const quantity = Number(candidateQuantities[candidateKey] || 1);
          const candidateBusyId = `candidate-${candidate.request.id}-${candidate.donation.id}`;
          return <article className="portal-address-card portal-available-donation-card" key={`${candidate.request.id}-${candidate.donation.id}`}>
            <div className="portal-section-heading">
              <h3>{candidate.donation.item}</h3>
              <span className={`status-pill ${candidate.request.urgency.toLowerCase()}`}>{candidate.request.urgency} priority</span>
            </div>
            <p className="portal-candidate-category">{candidate.donation.category}</p>
            <div className="portal-candidate-quantities">
              <span><small>Available donation</small><strong>{quantityText(candidate.donation.available_quantity, candidate.donation.unit_label)}</strong></span>
              <span><small>Your remaining need</small><strong>{quantityText(candidate.request.available_to_match, candidate.request.unit_label)}</strong></span>
            </div>
            <p className="portal-candidate-location"><strong>Donor pickup</strong>{candidate.donation.location}</p>
            <p className="portal-candidate-location"><strong>NGO receiving</strong>{candidate.request.delivery_address_details?.full_address || candidate.request.location}</p>
            <div className="portal-donate-control">
              <label>Quantity to request<input
                type="number"
                min="1"
                max={maximum}
                value={candidateQuantities[candidateKey] || '1'}
                onChange={(event) => setCandidateQuantities((current) => ({
                  ...current,
                  [candidateKey]: event.target.value,
                }))}
              /></label>
              <button
                type="button"
                disabled={busyId !== null || !Number.isInteger(quantity) || quantity < 1 || quantity > maximum}
                onClick={() => requestDonation(candidate)}
              >
                {busyId === candidateBusyId ? 'Sending request…' : 'Request donation'}
              </button>
            </div>
          </article>;
        })}
        </div>
      </>}
    </section>}
    <div className="portal-stat-grid">
      <StatCard title="Total matches" value={summary?.total} />
      <StatCard title="Completed matches" value={summary?.completed} />
      <StatCard title="Pending matches" value={summary?.pending} />
    </div>
    {summaryError && <p className="portal-error" role="alert">{summaryError}</p>}
    <section className="portal-card portal-filters">
      <label>Search donor, NGO, or item<input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
      <label>Status<select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}><option value="">All statuses</option><option value="REQUESTED">Awaiting donor response</option><option value="MATCHED">Matched</option><option value="PICKUP_SCHEDULED">Pickup scheduled</option><option value="COMPLETED">Completed</option><option value="CANCELLED">Cancelled</option></select></label>
    </section>
    <FormMessage>{message}</FormMessage><FormMessage variant="error">{submitError}</FormMessage>
    <Notice loading={loading} error={error} empty={!loading && !error && !matches.length ? 'No donation matches match these filters.' : ''}>
      <section className="portal-card portal-table-card"><div className="portal-table-wrap portal-matches-table-wrap" role="region" aria-label="Matches and pickups table" tabIndex={0}><table className="portal-matches-table"><thead><tr><th>Item</th><th>{role === 'NGO' ? 'Donor' : 'NGO'}</th><th>Quantity</th><th>Location</th><th>Status</th><th>Pickup and delivery</th><th>Details</th></tr></thead><tbody>
        {matches.map((match) => {
          const pickup = match.pickup;
          const form = schedule[match.id] || {};
          const showScheduleForm = ['MATCHED', 'PICKUP_SCHEDULED'].includes(match.status)
            && (!pickup || (pickup.status === 'SCHEDULED' && form.scheduled_for));
          const preview = proofPreviews[match.id];
          const scheduleValid = Boolean(
            form.scheduled_for
            && form.street_address?.trim()
            && form.city?.trim()
            && form.state?.trim()
            && /^[1-9]\d{5}$/.test(form.pin_code || ''),
          );
          return <tr key={match.id}>
            <td className="portal-match-item" data-label="Item"><strong>{match.item}</strong><small>Match #{match.id}</small></td>
            <td className="portal-match-partner" data-label={role === 'NGO' ? 'Donor' : 'NGO'}>{role === 'NGO' ? match.donor_name : match.organization_name}</td>
            <td className="portal-match-quantity" data-label="Quantity">{quantityText(match.quantity, match.unit)}</td>
            <td className="portal-match-location" data-label="Location"><strong>NGO receiving</strong><span>{match.request_location_details?.full_address || match.request_location}</span><small>Donor pickup: {match.donation_location_details?.full_address || match.donation_location || 'Location not provided'}</small></td>
            <td className="portal-match-status" data-label="Status"><span className={`status-pill ${match.status.toLowerCase()}`}>{match.status.replaceAll('_', ' ')}</span></td>
            <td className="portal-match-pickup" data-label="Pickup and delivery"><div className="portal-match-details">
              {pickup ? <>
                <strong className="portal-pickup-time">{new Date(pickup.scheduled_for).toLocaleString()}</strong>
                <span className="portal-match-address"><b>Donor pickup</b><span>{pickup.donor_location_snapshot?.full_address || addressText(pickup)}</span></span>
                <small className="portal-match-contact">{pickup.donor_location_snapshot?.contact_name || match.donor_name} · {pickup.donor_location_snapshot?.phone || 'No donor phone'}</small>
                {(pickup.pickup_latitude ?? pickup.donor_location_snapshot?.latitude) != null && (pickup.pickup_longitude ?? pickup.donor_location_snapshot?.longitude) != null && <small className="portal-match-coordinates">Map pin: {Number(pickup.pickup_latitude ?? pickup.donor_location_snapshot.latitude).toFixed(6)}, {Number(pickup.pickup_longitude ?? pickup.donor_location_snapshot.longitude).toFixed(6)}</small>}
                <span className="portal-match-address"><b>NGO receiving</b><span>{pickup.ngo_location_snapshot?.full_address || match.request_location}</span></span>
                <small className="portal-match-contact">{pickup.ngo_location_snapshot?.contact_name || match.organization_name} · {pickup.ngo_location_snapshot?.phone || match.ngo_contact_phone || 'No NGO phone'}</small>
                <small className="portal-match-pickup-status">Pickup status: {pickup.status}</small>
                {pickup.has_delivery_proof && <>
                  <a href={`/api/pickups/${pickup.id}/delivery-proof/`} target="_blank" rel="noreferrer">View delivery proof</a>
                  {pickup.proof_submitted_at && <small>Proof submitted {new Date(pickup.proof_submitted_at).toLocaleString()}</small>}
                </>}
                {pickup.status === 'COMPLETED' && <small>Delivery confirmed {pickup.delivery_confirmed_at ? new Date(pickup.delivery_confirmed_at).toLocaleString() : ''}</small>}
              </> : <>
                <strong>{match.status === 'REQUESTED' ? 'Awaiting donor response' : 'Pickup not scheduled'}</strong>
                {['MATCHED', 'PICKUP_SCHEDULED'].includes(match.status) && <button type="button" className="button-subtle" onClick={() => editPickup(match)} disabled={busyId !== null}>Schedule pickup</button>}
              </>}
              {showScheduleForm && <div className="portal-schedule-form">
                <strong>{pickup ? 'Reschedule pickup' : 'Schedule pickup'}</strong>
                <p><b>Pickup address:</b> {form.location_selected
                  ? form.location_full_address || 'Map point selected; review the address fields below.'
                  : match.donation_location_details?.full_address || match.donation_location || 'Enter the pickup address below.'}</p>
                <p><b>Receiving address:</b> {match.request_location_details?.full_address || match.request_location}</p>
                <label>Pickup date and time<input type="datetime-local" min={minimumPickupDate.toISOString().slice(0, 16)} value={form.scheduled_for || ''} onChange={(event) => setScheduleField(match.id, 'scheduled_for', event.target.value)} /></label>
                <SpeechTextField label="Donor pickup street address" inputType="text" required maxLength={180} value={form.street_address || ''} onChange={(value) => setScheduleField(match.id, 'street_address', value)} disabled={busyId === match.id} />
                <button type="button" className="button-subtle portal-map-picker-trigger" onClick={() => setLocationPickerMatchId(match.id)} disabled={busyId === match.id}>
                  Select Location on Map
                </button>
                {form.location_selected && <small className="portal-map-location-preview">
                  Map selection: {form.location_full_address || 'Address unavailable; review the pickup address fields.'}
                  {form.pickup_latitude != null && form.pickup_longitude != null && ` (${Number(form.pickup_latitude).toFixed(6)}, ${Number(form.pickup_longitude).toFixed(6)})`}
                </small>}
                <SpeechTextField label="City" inputType="text" required maxLength={80} value={form.city || ''} onChange={(value) => setScheduleField(match.id, 'city', value)} disabled={busyId === match.id} />
                <SpeechTextField label="State" inputType="text" required maxLength={80} value={form.state || ''} onChange={(value) => setScheduleField(match.id, 'state', value)} disabled={busyId === match.id} />
                <SpeechTextField label="PIN code" inputType="text" required inputMode="numeric" pattern="[1-9][0-9]{5}" maxLength={6} pinCode value={form.pin_code || ''} onChange={(value) => setScheduleField(match.id, 'pin_code', value.replace(/\D/g, '').slice(0, 6))} disabled={busyId === match.id} />
                <label>Pickup notes<input maxLength="500" value={form.notes || ''} onChange={(event) => setScheduleField(match.id, 'notes', event.target.value)} /></label>
                <button type="button" onClick={() => savePickup(match)} disabled={busyId === match.id || !scheduleValid}>{busyId === match.id ? 'Saving…' : pickup ? 'Save reschedule' : 'Save pickup schedule'}</button>
              </div>}
              {pickup?.status === 'SCHEDULED' && !form.scheduled_for && <div className="portal-actions">
                <button type="button" onClick={() => changePickup(pickup.id, 'CONFIRMED')} disabled={busyId !== null}>Confirm pickup</button>
                <button type="button" className="button-subtle" onClick={() => editPickup(match)} disabled={busyId !== null}>Reschedule</button>
              </div>}
              {pickup?.status === 'CONFIRMED' && role === 'NGO' && !pickup.has_delivery_proof && <div className="portal-proof-control">
                <label>Delivery image proof (JPEG, PNG, or WebP; max 5 MB)<input type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => {
                  const file = event.target.files?.[0] || null;
                  setProofFiles((current) => ({ ...current, [match.id]: file }));
                  setProofPreviews((current) => ({ ...current, [match.id]: file ? URL.createObjectURL(file) : '' }));
                }} /></label>
                {preview && <img className="portal-proof-preview" src={preview} alt="Selected delivery proof preview" />}
                <button type="button" onClick={() => submitProof(match)} disabled={busyId !== null || !proofFiles[match.id]}>{busyId === pickup.id ? 'Uploading…' : 'Submit delivery proof'}</button>
              </div>}
              {pickup?.status === 'CONFIRMED' && role === 'DONOR' && pickup.has_delivery_proof && <button type="button" onClick={() => confirmDelivery(match)} disabled={busyId !== null}>{busyId === pickup.id ? 'Confirming…' : 'Confirm delivery received'}</button>}
              {pickup?.status === 'CONFIRMED' && role === 'NGO' && pickup.has_delivery_proof && <small>Waiting for the donor to confirm receipt.</small>}
              {['MATCHED', 'PICKUP_SCHEDULED'].includes(match.status) && (!pickup || pickup.status === 'SCHEDULED') && <button type="button" className="button-subtle" onClick={() => cancelMatch(match.id)} disabled={busyId !== null}>Cancel match</button>}
            </div></td>
            <td className="portal-actions-cell portal-match-actions" data-label="Actions">
              <div className="portal-actions">
                <Link to={`/${role.toLowerCase()}/matches/${match.id}`}>View details</Link>
                {role === 'DONOR' && match.status === 'REQUESTED' && <>
                  <button type="button" onClick={() => respondToRequest(match, 'accept')} disabled={busyId !== null}>
                    {busyId === match.id ? 'Saving…' : 'Accept request'}
                  </button>
                  <button type="button" className="button-subtle" onClick={() => respondToRequest(match, 'decline')} disabled={busyId !== null}>Decline</button>
                </>}
              </div>
            </td>
          </tr>;
        })}
      </tbody></table></div></section>
    </Notice>
    {locationPickerMatchId !== null && (() => {
      const match = matches.find((entry) => entry.id === locationPickerMatchId);
      if (!match) return null;
      const pickup = match.pickup || {};
      const form = schedule[match.id] || {};
      const address = pickup.donor_location_snapshot || match.donation_location_details || {};
      const fullAddress = form.location_full_address
        || address.full_address
        || [form.street_address || pickup.street_address, form.city || pickup.city, form.state || pickup.state, form.pin_code || pickup.pin_code].filter(Boolean).join(', ');
      const latitude = form.pickup_latitude !== '' && form.pickup_latitude != null
        ? form.pickup_latitude
        : pickup.pickup_latitude ?? address.latitude;
      const longitude = form.pickup_longitude !== '' && form.pickup_longitude != null
        ? form.pickup_longitude
        : pickup.pickup_longitude ?? address.longitude;
      return <Suspense fallback={<div className="portal-message" role="status">Opening map…</div>}>
        <MapLocationPicker
        initialLocation={{
          latitude,
          longitude,
          full_address: fullAddress,
          street_address: form.street_address || pickup.street_address || [address.building, address.street_address, address.area].filter(Boolean).join(', '),
          city: form.city || pickup.city || address.city,
          state: form.state || pickup.state || address.state,
          postal_code: form.pin_code || pickup.pin_code || address.pin_code,
          district: address.district,
          country: address.country,
        }}
        onClose={() => setLocationPickerMatchId(null)}
        onConfirm={(location) => {
          setSchedule((current) => {
            const existing = current[match.id] || {};
            const nextStreetAddress = location.street_address && location.street_address.length <= 180
              ? location.street_address
              : existing.street_address || '';
            const nextCity = location.city || existing.city || '';
            const nextState = location.state || existing.state || '';
            const nextPinCode = location.pin_code || location.postal_code || location.postalCode || existing.pin_code || '';
            return {
              ...current,
              [match.id]: {
                ...existing,
                street_address: nextStreetAddress,
                city: nextCity,
                state: nextState,
                pin_code: nextPinCode,
                pickup_latitude: location.latitude,
                pickup_longitude: location.longitude,
                location_full_address: location.full_address || [nextStreetAddress, nextCity, nextState, nextPinCode].filter(Boolean).join(', '),
                location_selected: true,
              },
            };
          });
        }}
        />
      </Suspense>;
    })()}
    {data?.count > 20 && <div className="portal-pagination"><span>{data.count} match(es)</span><div><button type="button" disabled={!data.previous || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button><span>Page {page}</span><button type="button" disabled={!data.next || loading} onClick={() => setPage((current) => current + 1)}>Next</button></div></div>}
  </>;
}

function ProfileSettings({ role }) {
  const { data, error, loading } = usePageData(() => apiRequest('/api/profile/'));
  const [profile, setProfile] = useState({});
  const [profileSaving, setProfileSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [saveMessage, setSaveMessage] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [passwordError, setPasswordError] = useState('');
  const [passwordMessage, setPasswordMessage] = useState('');
  useEffect(() => {
    if (data) setProfile(data);
  }, [data]);
  function change(event) {
    setProfile((current) => ({ ...current, [event.target.name]: event.target.value }));
  }
  async function saveProfile(event, editable) {
    event.preventDefault();
    setSaveError('');
    setSaveMessage('');
    setProfileSaving(true);
    try {
      const updatedProfile = await apiRequest('/api/profile/', {
        method: 'PATCH',
        data: Object.fromEntries(editable.map((key) => [key, profile[key] || ''])),
      });
      setProfile(updatedProfile);
      setSaveMessage('Profile updated.');
    } catch (requestError) {
      setSaveError(requestError.message);
    } finally {
      setProfileSaving(false);
    }
  }
  function profileForm(fields, showEmail = true) {
    return <form className="portal-form" onSubmit={(event) => saveProfile(event, fields)}>
      {fields.includes('organization_name') && <label>Organization name<input name="organization_name" maxLength="160" value={profile.organization_name || ''} onChange={change} required disabled={profileSaving} /></label>}
      {fields.includes('contact_person_name') && <label>Contact person's name<input name="contact_person_name" maxLength="160" value={profile.contact_person_name || ''} onChange={change} required disabled={profileSaving} /></label>}
      {fields.includes('name') && <label>Name<input name="name" maxLength="160" value={profile.name || ''} onChange={change} required disabled={profileSaving} /></label>}
      {showEmail && <label>Email<input value={profile.email || ''} readOnly /></label>}
      {fields.includes('phone') && <label>Phone<input name="phone" maxLength="32" value={profile.phone || ''} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('language') && <label>Language<input name="language" maxLength="10" value={profile.language || 'en'} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('address') && <label>Street address<input name="address" maxLength="180" value={profile.address || ''} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('city') && <label>City<input name="city" maxLength="80" value={profile.city || ''} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('state') && <label>State<input name="state" maxLength="80" value={profile.state || ''} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('pin_code') && <label>PIN code<input name="pin_code" maxLength="6" pattern="[1-9][0-9]{5}" value={profile.pin_code || ''} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('website') && <label>Website<input name="website" type="url" maxLength="2048" value={profile.website || ''} onChange={change} disabled={profileSaving} /></label>}
      {fields.includes('description') && <label>Organization description<textarea name="description" maxLength="600" value={profile.description || ''} onChange={change} disabled={profileSaving} /></label>}
      <button type="submit" disabled={profileSaving}>{profileSaving ? 'Saving…' : 'Save changes'}</button>
    </form>;
  }
  async function updatePassword(event) {
    event.preventDefault();
    setPasswordError('');
    setPasswordMessage('');
    try {
      const response = await apiRequest('/api/profile/password/', {
        method: 'POST',
        data: { current_password: currentPassword, new_password: newPassword },
      });
      setPasswordMessage(response.detail);
      setCurrentPassword('');
      setNewPassword('');
    } catch (requestError) {
      setPasswordError(requestError.message);
    }
  }
  return <Notice loading={loading} error={error}>
    {role !== 'ADMIN' && <section className="portal-card">
      <h2>{role === 'NGO' ? 'Organization verification' : 'Account approval'}</h2>
      <p>Current status: <span className={`status-pill ${(profile.approval_status || '').toLowerCase()}`}>{profile.approval_status || 'Unknown'}</span></p>
      {(profile.decision_reason || profile.rejection_reason) && <p>Administrator decision reason: {profile.decision_reason || profile.rejection_reason}</p>}
    </section>}
    {role === 'NGO' ? <>
      <section className="portal-card"><h2>Organization information</h2>
        {profileForm(['organization_name', 'description', 'website'])}
      </section>
      <section className="portal-card"><h2>Contact information</h2>
        {profileForm(['contact_person_name', 'phone'], false)}
      </section>
      <section className="portal-card"><h2>Legacy organization profile address</h2>
        <p>This existing profile address is preserved for compatibility. Select an organization location when publishing a requirement.</p>
        {profileForm(['address', 'city', 'state', 'pin_code'], false)}
      </section>
      <LocationBook role={role} />
    </> : <section className="portal-card"><h2>Profile information</h2>
      {profileForm(['name', 'phone', 'language', 'address', 'city', 'state', 'pin_code'])}
    </section>}
    {role === 'DONOR' && <LocationBook role={role} />}
    <FormMessage>{saveMessage}</FormMessage><FormMessage variant="error">{saveError}</FormMessage>
    <section className="portal-card"><h2>Change password</h2>
      <form className="portal-form password-form" onSubmit={updatePassword}>
        <label>Current password<input type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required /></label>
        <label>New password<input type="password" autoComplete="new-password" minLength="8" maxLength="128" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required /></label>
        <button type="submit">Update password</button>
      </form>
      <FormMessage>{passwordMessage}</FormMessage><FormMessage variant="error">{passwordError}</FormMessage>
    </section>
  </Notice>;
}

export default function Portal({ role, page, matchId }) {
  let content;
  if (role === 'ADMIN') {
    content = page === 'users' ? <AdminUsers /> : page === 'notifications' ? <PortalNotifications role={role} /> : <AdminDashboard />;
  } else if (role === 'DONOR') {
    content = page === 'donations' ? <DonationInventory />
      : page === 'create-donation' ? <PostDonation />
      : page === 'find-ngos' ? <FindNgos />
      : page === 'matches' ? <NgoMatches role={role} />
      : page === 'match-detail' ? <MatchDetails role={role} matchId={matchId} />
      : page === 'notifications' ? <PortalNotifications role={role} />
      : page === 'settings' ? <ProfileSettings role={role} />
      : <DonorDashboard />;
  } else {
    content = page === 'requests' ? <NgoRequests />
      : page === 'post-request' ? <PostNgoRequest />
      : page === 'matches' ? <NgoMatches role={role} />
      : page === 'match-detail' ? <MatchDetails role={role} matchId={matchId} />
      : page === 'notifications' ? <PortalNotifications role={role} />
      : page === 'settings' ? <ProfileSettings role={role} />
      : <NgoDashboard />;
  }
  return <PortalFrame page={page} role={role}>{content}</PortalFrame>;
}
