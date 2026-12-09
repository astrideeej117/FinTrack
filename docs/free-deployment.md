# FinTrack free-tier deployment (Render + Neon + Brevo)

## Install

Extract the upgrade at the repository root, not inside `backend/`. Stop the
local server first. Keep your local `backend/private/` directory and SQLite files.

Local development remains SQLite by default. Set `FINTRACK_DB=sqlite` when
running the existing tests, even if a Neon URL has been exported in the shell.
Use `FINTRACK_DEV_MAIL=1` only locally. SQLite must be at least 3.35 for INSERT
RETURNING (check `python -c 'import sqlite3; print(sqlite3.sqlite_version)'`).

```sh
FINTRACK_DB=sqlite python -m pytest -q
FINTRACK_DB=sqlite python -m scripts.check_storage
```

The additional GitHub Actions workflow uses a disposable local PostgreSQL 16
service. It does not access Neon, Brevo, or any real user records. Wait for
both the existing CI and PostgreSQL integration workflow to pass before hosting.

## Render setup

Create a single **Free** Docker web service in the Hobby workspace. Choose the
repository's main branch, leave Root Directory empty, set the Dockerfile path to
`./Dockerfile` and select Virginia if available. Do not attach a disk or add any
paid service. Do not enter a payment method if your goal is no charges. If Render
requires payment verification, stop rather than proceed. Free-tier quotas and
cold starts apply. `render.yaml` has been updated to remove the old paid plan;
manual service creation is also supported. Only create one service.

Set these environment variables in Render's dashboard (not source code):

| Name | Value |
| --- | --- |
| FINTRACK_PRODUCTION | 1 |
| FINTRACK_DB | postgres |
| FINTRACK_DEV_MAIL | 0 |
| DATABASE_URL | full Neon pooled PostgreSQL URL, including real password |
| BREVO_API_KEY | your generated Brevo API key |
| FINTRACK_MAIL_FROM | verified sender email |

Keep `sslmode=require` and `channel_binding=require` in the Neon URL if present.
The production connection additionally verifies the server certificate. The
Docker command binds to Render's PORT, or 8001 for local Docker Compose. In
Advanced settings, set Health Check Path to `/api/health`. Render supplies
`RENDER_EXTERNAL_HOSTNAME`; don't set it manually unless troubleshooting.

## Database model

The hosted app creates `fintrack_auth` for accounts, hashed sessions and
verification/recovery tokens. New accounts get a server-generated schema named
`fintrack_u_<account-id>`, with their own categories, transactions, budgets and
savings tables. PostgreSQL transactions use a transaction-local search path with
no public-schema fallback, so pooled connections do not retain another user's
schema. The authentication account and its schema are created atomically.
All SQL inputs remain parameterized. Existing SQLite records are not migrated or
uploaded; the cloud starts fresh. This is application-level schema isolation
using one database role, not independent database roles or row-level security.

## Beta acceptance checks

- Check the free plan and GitHub test results.
- Deploy, open the actual HTTPS address, register a fictional test account using
  an address you control. Check inbox and spam, and Brevo transactional logs.
- Verify the account, log in, create a fictional transaction, budget, and goal.
- Test Excel export, logout, password reset, and a separate second account.
- Redeploy the same service, then sign in and check that data is retained.
- Check the manifest and install on iPhone/Android.

Do not enable development mail on the public server. Gmail sender-domain warnings
may affect Brevo delivery, and account activation or sender changes may be needed.
This upgrade does not certify production security: review rate limiting, backups,
credential rotation, data deletion/privacy, and authorization before real financial
information is accepted. The in-memory authentication rate limiter is unchanged.
