# AI-Powered Smart Donation Application

## Frontend

This existing React/Vite application provides donor, NGO, and administrator entry points with session-based Django authentication.

### Implemented portal surfaces

- Donor/NGO signup and login forms submit to the backend and show validation, pending-approval, and API errors.
- React routes are guarded for session and expected role. The backend independently enforces all protected operations.
- Donor screens cover database-backed dashboard totals, manual catalog donation creation with optional validated image upload, own-inventory listing, approved NGO request discovery, bounded exact-item donations from existing inventory, match/pickup status, and profile/password settings.
- NGO screens cover dashboard totals, request creation, editing and guarded cancellation, committed/received quantity visibility, matched donations, pickup scheduling/confirmation/completion, and profile/password settings.
- Administrator screens cover live dashboard counts, recent registrations and activity, searchable/paginated approval filters, approve/reject/deactivate/reactivate actions, rejection explanations, and persistent notifications.
- Responsive AI-Powered Smart Donation Application styles retain the project’s navy, white/grey, and warm gold identity.

There is no image inference integration, voice-input service, reward system, or payment workflow in the audited source. Images are stored only; a donor selects the catalog mapping manually. Matching is an exact-item transactional allocation, not an AI ranking system.

## Technology and setup

React 18, JavaScript/JSX, Vite, React Router, React Leaflet, Leaflet, and standard CSS are retained.

From this directory, with Node.js 18+ and npm:

```powershell
npm ci
npm run dev
```

Vite proxies `/api` to `http://127.0.0.1:8000`. Start and configure PostgreSQL and Django as described in [`../backend/README.md`](../backend/README.md). Run a production build with `npm run build`; `npm run preview` serves the built output locally.

The Matches & Pickups scheduling form includes an interactive OSM map for selecting the donor pickup point. Photon provides address search and reverse geocoding; its base URL can be changed with `VITE_PHOTON_API_URL` (see `.env.example`). Search is debounced and requests are cancelled when superseded. The public Photon and OpenStreetMap tile endpoints are community services with usage policies and capacity limits; production deployments with sustained traffic should arrange an appropriate hosted geocoding/tile service rather than relying on public demonstration infrastructure.

## Routes

| Route | Page |
| --- | --- |
| `/` | Home |
| `/donor/login`, `/donor/signup` | Donor login and registration |
| `/ngo/login`, `/ngo/signup` | NGO login and registration |
| `/admin/login` | Administrator login |
| `/donor/dashboard` | Donor overview |
| `/donor/donations` | Inventory and donation creation |
| `/donor/find-ngos` | Approved NGO requests and matching |
| `/donor/matches` | Donor matches and pickups |
| `/donor/settings` | Donor profile and password |
| `/ngo/dashboard` | NGO overview |
| `/ngo/requests` | NGO request creation and management |
| `/ngo/matches` | Matched donations and pickup management |
| `/ngo/settings` | NGO profile and password |
| `/admin/dashboard` | Platform overview |
| `/admin/users` | Approval and account status management |
| `/admin/notifications` | Administrator notifications |

## Form and security behavior

Registration validates names, email, password/password confirmation, optional Indian phone and PIN, and optional NGO website. API requests send same-origin session cookies and obtain a CSRF token before unsafe methods. Credentials are not stored in browser storage. New donor and NGO accounts stay pending until approved by an administrator.

Client validation and protected React routes improve the experience only; Django permissions, ownership filters, approval checks, and quantity validation are the security boundary.

NGO rejection reasons appear in the NGO login response without creating a session for rejected accounts. A donor's Donate action allocates quantity from a saved donation; pickup completion, not the button click, records received quantity and can complete a request. Match retries reuse their idempotency key.
