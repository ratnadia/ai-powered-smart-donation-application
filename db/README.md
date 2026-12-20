# AI-Powered Smart Donation Application database

The Django API uses PostgreSQL as its normal database. Configure `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` in the backend environment and apply the checked-in Django migration history with `python manage.py migrate`. See [`../backend/README.md`](../backend/README.md) for local setup and test instructions.

No SQLite database file or legacy database schema was found in the project during the audit. No user data has been transferred, and no existing migration history has been reset. If a separate SQLite database exists outside the project, back it up and inspect its real schema and model relationships before planning an import; keep the source database intact until record counts, account password hashes, profile links, and related records have been verified in PostgreSQL.
