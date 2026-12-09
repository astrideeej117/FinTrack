# Docker and continuous integration

This package adds four configuration files. It does not change authentication,
SQL schemas or local financial records. The container uses a fresh named volume
for account and user databases. Local SQLite files are not included in the image.

## Local container (optional)

Stop your native Uvicorn server before starting the container on port 8001.

```sh
docker compose up --build -d
docker compose ps
docker compose exec -T fintrack ls backend/private/outbox
# Inspect a specific verification message only in your own local terminal.
docker compose down
```

The development outbox is created when a message is requested. Do not share
its tokens. Never run `docker compose down -v` unless you intend to delete
all container account and financial records. A volume is not a backup.

## CI

The workflow runs existing API tests in Python 3.11, then builds the container
and checks the login page, unauthorized API access and PWA manifest. It does
not deploy the app. No email credentials are needed in CI.

## Before public deployment

The current auth module only allows localhost origins and uses non-Secure
cookies. Do not expose this Compose configuration online. Configure a trusted
HTTPS origin, Secure cookies, real SMTP, production rate limits, durable disk
storage, backups and production security tests before allowing real users.
SQLite is suitable for a single-instance small demo, not multi-instance scaling.
