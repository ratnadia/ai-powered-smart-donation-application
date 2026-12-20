# AI-Powered Smart Donation Application — Backend API

This is the Django REST Framework backend for the existing React/Vite app. PostgreSQL is the normal development and deployment database. The backend uses Django session authentication and CSRF protection; it does not issue browser tokens.

## Local setup

Requirements: Python 3.12–3.14 and a running PostgreSQL server.

1. Create a PostgreSQL role and database once, using a local administrator account:

   ```sql
   CREATE ROLE donatebridge LOGIN PASSWORD 'choose-a-local-password';
   CREATE DATABASE donatebridge OWNER donatebridge;
   ```

2. From this directory, create the environment file and install dependencies:

   ```powershell
   Copy-Item .env.example ..\..\.env
   py -3.14 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

   Edit the repository-root `.env` with the local role password and replace `DJANGO_SECRET_KEY` with a long random value. Django loads this file; it is ignored by Git. `.env.example` contains placeholders only.

3. Create the schema (including the expanded donation catalogue), an administrator, and any missing catalog entries:

   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py seed_catalog
   python manage.py runserver 127.0.0.1:8000
   ```

   The first administrator is provisioned only through `createsuperuser` or Django admin. Public registration cannot assign the administrator role.

4. In a second terminal, start the existing frontend:

   ```powershell
   Set-Location ..\frontend
   npm ci
   npm run dev
   ```

   Open the Vite URL shown in the terminal. Its `/api` proxy keeps browser requests same-origin. In debug mode, Django trusts the Vite development origins on ports 5173 and 5174 for both `localhost` and `127.0.0.1`; Vite can select 5174 when its default port is busy. Session and CSRF cookies are `SameSite=Lax`; secure cookies and HTTPS redirect are enabled when `DJANGO_DEBUG=false`.

## Environment configuration

`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` configure PostgreSQL. `DJANGO_SECRET_KEY` is mandatory when debug is disabled. Configure `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_DEBUG`, and (when terminating TLS elsewhere) `DJANGO_SECURE_SSL_REDIRECT` per deployment. Never expose `.env` or a production database credential.

Image analysis and both voice workflows use the shared Gemini model ID `gemini-3.1-flash-lite`, configured in `config/settings.py`. Set `GEMINI_API_KEY` only in the project-root `.env`; it is never sent to the browser. `POST /api/donations/analyze-image/` accepts authenticated donor uploads and NGO reference images as validated JPG/PNG files up to 5 MB and does not store them. Suggestions are validated against the active catalogue; uncertain quantity and condition remain unset. The donor or NGO reviews and edits suggestions before using the existing submit button.

`POST /api/voice/transcribe/` accepts an authenticated, multipart audio recording (WebM, Ogg, MP4, WAV, MP3, or AAC; at most 8 MB and 45 seconds). It checks the submitted duration, MIME type, and container signature, processes the recording in memory, and returns only the transcript. `POST /api/voice/extract-form/` accepts the transcript and returns catalog-backed suggestions for the authenticated donor or NGO form. Both routes use the same model and are rate-limited to 10 requests per user per hour. Neither route saves recordings or submits a donation/request.

The local YOLO26 implementation and weights remain in the repository as inactive rollback material; neither active image analysis nor speech silently falls back to YOLO, another model, or browser speech recognition. No database migration is required.

## Main API routes

All unsafe browser requests require a CSRF token. The frontend obtains it from `GET /api/auth/csrf/` and sends it in `X-CSRFToken`.

| Area | Route |
| --- | --- |
| Register | `POST /api/auth/donors/register/`, `POST /api/auth/ngos/register/` |
| Session/login | `POST /api/auth/{donors,ngos,admin}/login/`, `GET /api/auth/session/`, `POST /api/auth/logout/` |
| User settings | `GET/PATCH /api/profile/`, `POST /api/profile/password/` |
| Admin | `GET /api/admin/overview/`, `/api/admin/users/`, `/api/admin/notifications/` |
| Approval | `POST /api/admin/users/{id}/approve/`, `/reject/`, `/deactivate/`, `/reactivate/` |
| Catalog/discovery | `GET /api/catalog/`, `GET /api/ngos/discovery/`, NGO-only `GET /api/ngo/available-donations/` |
| Donor | `/api/donor/dashboard/`, `/api/donor/addresses/` (private address CRUD/default selection), `/api/donations/`, donor/NGO `POST /api/donations/analyze-image/`, `POST /api/voice/transcribe/`, `POST /api/voice/extract-form/`, `POST /api/donations/{id}/match/` |
| NGO | `/api/ngo/dashboard/`, `/api/ngo/requests/` (create/list/edit/cancel), `/api/ngo/requests/{id}/matches/`, `/api/ngo/addresses/` (branch/location CRUD/default selection) |
| Matches/pickups | `/api/matches/`, `/api/matches/summary/`, NGO `POST /api/matches/request/`, donor `POST /api/matches/{id}/respond/` (`accept`/`decline`), `/api/matches/{id}/cancel/`, `/api/pickups/` |
| Delivery evidence | `POST /api/pickups/{id}/delivery-proof/`, authorized `GET` of the same path, `POST /api/pickups/{id}/confirm-delivery/` |
| Notifications | `/api/notifications/` and `/api/admin/notifications/` (list, unread count, individual read, and read-all actions) |

List endpoints use Django REST Framework page-number pagination. Every donor inventory and NGO request query is scoped to the authenticated profile; match and pickup endpoints are scoped to their participants. Operational endpoints require an approved, active account.

Pickup records store the map-selected pickup point as nullable `pickup_latitude` and `pickup_longitude` decimal coordinates (six fractional digits). Both must be supplied together and must fall within geographic bounds. Migrations `0010` and `0011` add these fields and database constraints without changing existing pickup or saved-address data. The existing `/api/pickups/` create/reschedule flow remains the persistence path; donor and NGO address snapshots remain independent.

An administrator must provide a nonblank reason for both approvals and rejections (maximum 500 characters). Reasons, the administrator, and decision timestamps are stored in the approval event history. The NGO sees a rejection explanation in the response shown when it next attempts to sign in; a rejected NGO does not receive an authenticated portal session. An authenticated account can see its own status on profile settings, and cannot edit its approval status or rejection explanation.

NGOs can discover currently available donations against their own active, unexpired requirements by exact catalog item and compatible unit (custom units compare case-insensitively). Requesting a donation reserves the requested quantity and notifies the donor; the donor can accept or decline, and a decline releases the reservation. Existing donor-initiated matching remains supported. `remaining_quantity` is required quantity minus completed handovers; `available_to_match` separately subtracts active reservations. A request becomes `FULFILLED` only after all of its quantity is marked received. Fully allocated or expired needs are excluded from discovery. The donor-initiated matching endpoint accepts an `Idempotency-Key` UUID so retries return the existing match rather than allocating the quantity or notifications twice. A request with allocated or completed match history cannot be cancelled; eligible active matches must be cancelled first, while completed history remains protected.

Donation and requirement quantities store a unit independently of the catalog item's suggested unit; matching requires compatible catalogue entries and exact unit agreement. The catalogue contains categorized food, clothing, education, household, hygiene, medical supplies, technology, furniture, children's items, sports, kitchen appliances, and other resources. Selecting an `Other` entry stores a custom name on the donation or requirement, not as a new catalogue row. Prescription medicines and expired medical products are rejected.

Donors can manage multiple private saved addresses at `/api/donor/addresses/`; NGOs can manage multiple branches and receiving locations at `/api/ngo/addresses/`. Donations and requirements retain the selected address relationship while preserving their legacy location text. Existing NGO primary addresses are extended in place, and complete donor profile addresses with valid contact details are copied into the new address book without removing the original profile fields.

When a pickup is scheduled, the backend snapshots the donor pickup location and NGO receiving location, including authorized participant contact details. Those snapshots are returned only to match participants and are not changed by subsequent edits to saved addresses. Addresses used by active pickups and NGO requirements cannot be deleted until the relationship is resolved.

For delivery evidence, the receiving NGO may upload one JPEG, PNG, or WebP image after the pickup is confirmed. The donor reviews the protected proof endpoint and confirms receipt; only then are the pickup and match marked completed. The proof file is stored through Django's media storage with a generated name, is not serialized as a public URL, and is only served to a match participant. `DELIVERY_PROOF_MAX_SIZE_MB` controls the upload limit (default: 5 MB); configure private media storage and retention for production.

## Tests and checks

Fast isolated application tests can run without a local PostgreSQL password against an in-memory test-only SQLite database:

```powershell
$env:DJANGO_SECRET_KEY = "test-only"
$env:DJANGO_DEBUG = "true"
$env:DJANGO_SETTINGS_MODULE = "config.test_settings"
python manage.py test accounts donations
```

This does **not** verify PostgreSQL. To verify migrations and run tests against a separate PostgreSQL test database, configure a test-capable PostgreSQL role/database, unset `DJANGO_SETTINGS_MODULE`, then run:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings"
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --check
python manage.py test accounts donations
```

Django creates a separate `test_...` database for the test run; grant the configured test role permission to create it. Never point tests at production.

## Existing data and AI limitations

No `db.sqlite3`, SQLite schema, or prior Django migrations were present during this implementation, so there was no local account/profile/donation data to transfer and no data import was attempted. Existing files and migration history have not been deleted or reset. If a separate legacy SQLite database is supplied, back it up and map its actual schema and password hashes before importing; do not assume these new models can safely load an unrelated fixture.

The project contains model-weight files outside this application folder but no existing inference script, service wrapper, catalog mapping, or image detection code in this repository. Donation images are validated and stored; the UI explicitly requires manual item selection and does not invent detection results. No voice-input or AI-matching service is claimed. The current matching operation is an exact-catalog-item allocation using database transactions and row locks.

Uploaded media is stored under `backend/media/` for local development and ignored by Git. When `DEBUG=True`, Django serves `MEDIA_URL` from `MEDIA_ROOT`; production deployments must configure a media server or storage backend and retention policy rather than exposing media through Django's development server. Authentication events exclude passwords and tokens; prune records older than 90 days with `python manage.py prune_authentication_events` according to an operations schedule.
