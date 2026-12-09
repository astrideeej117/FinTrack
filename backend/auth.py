"""Authentication and per-account SQLite or PostgreSQL isolation."""
import os
import hashlib
import hmac
import secrets
import sqlite3
import time
import threading
import re
import sys
from email_validator import validate_email, EmailNotValidError
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from backend import postgres
from backend.security_mail import send_token, check_mail_config, dev_mail_enabled
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

BASE = Path(__file__).resolve().parent
SCHEMA = BASE / 'database'
PRIVATE = BASE / 'private'
ACCOUNTS = PRIVATE / 'accounts.db'
USERS = PRIVATE / 'users'
COOKIE = 'fintrack_session'
TTL = 12 * 60 * 60
ORIGINS = {'http://127.0.0.1:8001', 'http://localhost:8001'}
HOSTS = {'127.0.0.1:8001', 'localhost:8001'}
# FinTrack production configuration
PRODUCTION = (os.environ.get('FINTRACK_PRODUCTION') == '1'
              or os.environ.get('RENDER', '').lower() == 'true')


def configure_production():
    if not PRODUCTION:
        return
    if dev_mail_enabled():
        raise RuntimeError('Development email is forbidden in production')
    host = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip().lower()
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.onrender\.com', host):
        raise RuntimeError('Set a valid Render external hostname')
    if not postgres.enabled() or not os.environ.get('DATABASE_URL'):
        raise RuntimeError('Production requires FINTRACK_DB=postgres and DATABASE_URL')
    if not os.environ.get('BREVO_API_KEY') or not os.environ.get('FINTRACK_MAIL_FROM'):
        raise RuntimeError('Production requires BREVO_API_KEY and FINTRACK_MAIL_FROM')
    HOSTS.clear()
    HOSTS.add(host)
    ORIGINS.clear()
    ORIGINS.add('https://' + host)


SCRIPTS = ('schema.sql', 'seed.sql', 'budgets.sql', 'savings.sql')
_active_user = ContextVar('fintrack_user', default=None)
_attempts = {}
_lock = threading.Lock()
router = APIRouter(prefix='/api/auth', tags=['Authentication'])

@contextmanager
def account_db():
    if postgres.enabled():
        with postgres.accounts() as con:
            yield con
        return
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    con = sqlite3.connect(ACCOUNTS, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    try:
        with con:
            yield con
    finally:
        con.close()


def lock_auth(con):
    if postgres.enabled():
        con.lock('fintrack-auth')
    else:
        con.execute('BEGIN IMMEDIATE')


def initialize_auth():
    if postgres.enabled():
        postgres.initialize_accounts()
        return
    USERS.mkdir(mode=0o700, parents=True, exist_ok=True)
    with account_db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            expires_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
        ''')
        columns = {row['name'] for row in con.execute('PRAGMA table_info(users)')}
        if 'email_verified' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0')
        con.execute('DELETE FROM sessions WHERE user_id IN (SELECT user_id FROM users WHERE email_verified = 0)')
        con.execute('''CREATE TABLE IF NOT EXISTS account_tokens (
            user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            purpose TEXT NOT NULL CHECK(purpose IN ('verify', 'reset')),
            token_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            issued_at INTEGER NOT NULL,
            PRIMARY KEY(user_id, purpose)
        )''')
    ACCOUNTS.chmod(0o600)


def user_path(user_id):
    if not re.fullmatch(r'[0-9a-f]{32}', user_id):
        raise RuntimeError('Invalid internal account ID')
    return USERS / (user_id + '.db')


def active_user_id():
    user = _active_user.get()
    if user is None:
        raise HTTPException(status_code=401, detail='Login required')
    return user['user_id']


def financial_db_path():
    """SQLite path for the authenticated account."""
    path = user_path(active_user_id())
    if not path.is_file():
        raise HTTPException(status_code=500, detail='Account database unavailable')
    return path


def create_financial_db(user_id, account_connection=None):
    if postgres.enabled():
        postgres.create_user_tables(account_connection, user_id)
        return
    path = user_path(user_id)
    try:
        with sqlite3.connect(path) as con:
            con.execute('PRAGMA foreign_keys = ON')
            for script in SCRIPTS:
                con.executescript((SCHEMA / script).read_text(encoding='utf-8'))
        path.chmod(0o600)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        if 'con' in locals():
            con.close()


def hash_password(password, salt):
    # OWASP scrypt alternative: N=2^15, r=8, p=3.
    return hashlib.scrypt(password.encode('utf-8'), salt=bytes.fromhex(salt),
                          n=2**15, r=8, p=3, maxmem=64*1024*1024).hex()


def token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def rate_limit(request):
    # Local, single-process development limiter; not production-ready.
    key = request.client.host if request.client else 'unknown'
    now = time.monotonic()
    with _lock:
        for old in list(_attempts):
            if not _attempts[old] or now - _attempts[old][-1] > 300:
                del _attempts[old]
        q = _attempts.setdefault(key, deque())
        while q and now - q[0] > 300:
            q.popleft()
        if len(q) >= 12:
            raise HTTPException(status_code=429, detail='Too many attempts. Try again in five minutes.')
        q.append(now)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RegistrationInput(Credentials):
    password_confirmation: str = Field(min_length=1, max_length=128)


class EmailInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class VerifyInput(Credentials):
    token: str = Field(min_length=43, max_length=43)


class NewPassword(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    password_confirmation: str = Field(min_length=1, max_length=128)


class ResetInput(NewPassword):
    email: str = Field(min_length=3, max_length=254)
    token: str = Field(min_length=43, max_length=43)


class ChangeInput(NewPassword):
    current_password: str = Field(min_length=1, max_length=128)


def normalize_email(email):
    try:
        result = validate_email(email.strip(), check_deliverability=False,
                                allow_smtputf8=False, test_environment=dev_mail_enabled())
    except EmailNotValidError:
        raise HTTPException(status_code=400, detail='Enter a valid email address')
    return result.normalized.lower()


def validate_new_password(data):
    if data.password != data.password_confirmation:
        raise HTTPException(status_code=400, detail='Passwords do not match')
    if len(data.password) < 15:
        raise HTTPException(status_code=400, detail='Use at least 15 characters for your password')


def find_user(email):
    with account_db() as con:
        return con.execute('SELECT * FROM users WHERE email = ?', (email.strip().lower(),)).fetchone()


def authenticate(data):
    row = find_user(data.email)
    salt = row['salt'] if row else '00' * 16
    digest = hash_password(data.password, salt)
    if not row or not hmac.compare_digest(digest, row['password_hash']):
        raise HTTPException(status_code=401, detail='Invalid email or password')
    return row


def unchanged_user(con, row):
    fresh = con.execute('SELECT * FROM users WHERE user_id = ?', (row['user_id'],)).fetchone()
    if not fresh or fresh['password_hash'] != row['password_hash']:
        raise HTTPException(status_code=401, detail='Please log in again')
    return fresh


def issue_token(con, user_id, email, purpose, tasks):
    now = int(time.time())
    previous = con.execute('SELECT issued_at FROM account_tokens WHERE user_id = ? AND purpose = ?',
                           (user_id, purpose)).fetchone()
    if previous and previous['issued_at'] > now - 60:
        return  # Do not replace a recently issued token.
    token = secrets.token_urlsafe(32)
    duration = 30 * 60 if purpose == 'verify' else 15 * 60
    con.execute('''INSERT INTO account_tokens VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(user_id, purpose) DO UPDATE SET token_hash=excluded.token_hash,
        expires_at=excluded.expires_at, issued_at=excluded.issued_at''',
        (user_id, purpose, token_hash(token), now + duration, now))
    tasks.add_task(send_token, email, purpose, token, duration // 60)


def consume_token(con, user_id, purpose, token):
    result = con.execute('''DELETE FROM account_tokens WHERE user_id=? AND purpose=?
        AND token_hash=? AND expires_at>?''',
        (user_id, purpose, token_hash(token), int(time.time())))
    if result.rowcount != 1:
        raise HTTPException(status_code=400, detail='Invalid or expired token')


def clear_session_cookie(response):
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict', secure=PRODUCTION)


def start_session(con, user_id, request, response):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    con.execute('DELETE FROM sessions WHERE expires_at <= ?', (now,))
    old = request.cookies.get(COOKIE)
    if old:
        con.execute('DELETE FROM sessions WHERE token_hash = ?', (token_hash(old),))
    con.execute('INSERT INTO sessions VALUES (?, ?, ?)', (token_hash(token), user_id, now + TTL))
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True,
                        samesite='strict', secure=PRODUCTION, path='/')


def lookup_user(token):
    if not token or len(token) > 128:
        return None
    with account_db() as con:
        row = con.execute('''SELECT u.user_id, u.email FROM users u
            JOIN sessions s ON s.user_id = u.user_id
            WHERE s.token_hash = ? AND s.expires_at > ? AND u.email_verified = 1''',
            (token_hash(token), int(time.time()))).fetchone()
        return dict(row) if row else None


@router.post('/register', status_code=201)
def register(data: RegistrationInput, request: Request, tasks: BackgroundTasks):
    rate_limit(request)
    validate_new_password(data)
    email = normalize_email(data.email)
    salt = secrets.token_hex(16)
    digest = hash_password(data.password, salt)
    user_id = uuid4().hex
    try:
        with account_db() as con:
            lock_auth(con)
            if not con.execute('SELECT 1 FROM users WHERE email = ?', (email,)).fetchone():
                con.execute('INSERT INTO users (user_id,email,salt,password_hash,email_verified) VALUES (?,?,?,?,0)',
                            (user_id, email, salt, digest))
                create_financial_db(user_id, con)
                issue_token(con, user_id, email, 'verify', tasks)
    except Exception:
        if not postgres.enabled():
            user_path(user_id).unlink(missing_ok=True)
        raise
    # Same response for duplicate email; no automatic session.
    return {'verification_required': True}


@router.post('/login')
def login(data: Credentials, request: Request, response: Response, tasks: BackgroundTasks):
    rate_limit(request)
    row = authenticate(data)
    with account_db() as con:
        lock_auth(con)
        fresh = unchanged_user(con, row)
        if not fresh['email_verified']:
            issue_token(con, fresh['user_id'], fresh['email'], 'verify', tasks)
            return {'verification_required': True}
        start_session(con, fresh['user_id'], request, response)
    return {'email': row['email']}


@router.post('/verify')
def verify(data: VerifyInput, request: Request):
    rate_limit(request)
    row = authenticate(data)
    with account_db() as con:
        lock_auth(con)
        fresh = unchanged_user(con, row)
        consume_token(con, fresh['user_id'], 'verify', data.token)
        con.execute('UPDATE users SET email_verified=1 WHERE user_id=?', (fresh['user_id'],))
    return {'message': 'Email verified. Please log in.'}


@router.post('/forgot-password')
def forgot_password(data: EmailInput, request: Request, tasks: BackgroundTasks):
    rate_limit(request)
    # Do not disclose whether an address is registered. Mail is delivered after response.
    with account_db() as con:
        lock_auth(con)
        row = con.execute('SELECT * FROM users WHERE email=?', (data.email.strip().lower(),)).fetchone()
        if row:
            issue_token(con, row['user_id'], row['email'], 'reset', tasks)
    return {'message': 'If an account exists, a recovery token has been requested.'}


def replace_password(con, user_id, password):
    salt = secrets.token_hex(16)
    digest = hash_password(password, salt)
    con.execute('UPDATE users SET salt=?, password_hash=?, email_verified=1 WHERE user_id=?',
                (salt, digest, user_id))
    con.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
    con.execute('DELETE FROM account_tokens WHERE user_id=?', (user_id,))


@router.post('/reset-password')
def reset_password(data: ResetInput, request: Request, response: Response):
    rate_limit(request)
    validate_new_password(data)
    with account_db() as con:
        lock_auth(con)
        row = con.execute('SELECT * FROM users WHERE email=?', (data.email.strip().lower(),)).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail='Invalid or expired token')
        consume_token(con, row['user_id'], 'reset', data.token)
        # A valid email recovery token also proves email ownership.
        replace_password(con, row['user_id'], data.password)
    clear_session_cookie(response)
    return {'message': 'Password reset. Log in with your new password.'}


@router.post('/change-password')
def change_password(data: ChangeInput, request: Request, response: Response):
    rate_limit(request)
    validate_new_password(data)
    user = _active_user.get()
    if not user:
        raise HTTPException(status_code=401, detail='Login required')
    row = authenticate(Credentials(email=user['email'], password=data.current_password))
    with account_db() as con:
        lock_auth(con)
        fresh = unchanged_user(con, row)
        session = con.execute('SELECT 1 FROM sessions WHERE user_id=? AND token_hash=? AND expires_at>?',
            (fresh['user_id'], token_hash(request.cookies.get(COOKIE, '')), int(time.time()))).fetchone()
        if not session:
            raise HTTPException(status_code=401, detail='Please log in again')
        replace_password(con, fresh['user_id'], data.password)
    clear_session_cookie(response)
    return {'message': 'Password changed. Please log in again.'}


@router.get('/me')
def me():
    user = _active_user.get()
    if not user:
        raise HTTPException(status_code=401, detail='Login required')
    return {'email': user['email']}


@router.post('/logout')
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        with account_db() as con:
            lock_auth(con)
            con.execute('DELETE FROM sessions WHERE token_hash = ?', (token_hash(token),))
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict', secure=PRODUCTION)
    return {'message': 'Logged out'}


def install_auth(app):
    """Call once, above app.mount('/'...). Local loopback only."""
    configure_production()
    check_mail_config()
    try:
        initialize_auth()
    except Exception:
        if postgres.enabled():
            raise RuntimeError('PostgreSQL initialization failed; check DATABASE_URL, TLS and database permissions') from None
        raise
    app.include_router(router)

    @app.middleware('http')
    async def authentication(request: Request, call_next):
        if request.headers.get('host') not in HOSTS:
            return JSONResponse({'detail': 'Invalid host'}, status_code=400)
        # Reject cross-origin state-changing requests, including login/register.
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            origin = request.headers.get('origin')
            if origin not in ORIGINS or (not PRODUCTION and origin != str(request.base_url).rstrip('/')):
                return JSONResponse({'detail': 'Invalid request origin'}, status_code=403)
        path = request.url.path
        public = ((request.method in ('GET', 'HEAD') and path in
                   ('/api/health', '/login.html', '/login.js', '/style.css', '/theme.js', '/favicon.ico',
                    '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png', '/icons/icon-maskable.png', '/icons/apple-touch-icon.png'))
                  or (request.method == 'POST' and path in
                      ('/api/auth/login', '/api/auth/register', '/api/auth/verify',
                       '/api/auth/forgot-password', '/api/auth/reset-password')))
        user = await run_in_threadpool(lookup_user, request.cookies.get(COOKIE))
        if not user and not public:
            if path.startswith('/api/') or path == '/openapi.json':
                return JSONResponse({'detail': 'Login required'}, status_code=401,
                                    headers={'Cache-Control': 'no-store'})
            return RedirectResponse('/login.html', status_code=303,
                                    headers={'Cache-Control': 'no-store'})
        context = _active_user.set(user)
        try:
            response = await call_next(request)
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['X-Frame-Options'] = 'DENY'
            response.headers['Referrer-Policy'] = 'no-referrer'
            if PRODUCTION:
                response.headers['Strict-Transport-Security'] = 'max-age=31536000'
            return response
        finally:
            _active_user.reset(context)


def import_legacy(email):
    """Explicit one-time import into an unused account. Stop Uvicorn first."""
    if postgres.enabled():
        raise SystemExit('Legacy import is SQLite-only; use FINTRACK_DB=sqlite.')
    initialize_auth()
    with account_db() as con:
        row = con.execute('SELECT user_id FROM users WHERE email = ?', (email.strip().lower(),)).fetchone()
    if not row:
        raise SystemExit('Register this account first.')
    source = SCHEMA / 'fintrack.db'
    dest = user_path(row['user_id'])
    if not source.is_file() or not dest.is_file():
        raise SystemExit('Source or destination database missing.')
    with sqlite3.connect(dest) as con:
        for table in ('transactions', 'budgets', 'savings_goals', 'savings_contributions'):
            if con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:
                raise SystemExit('Account already contains financial records; import cancelled.')
    con.close()
    backup = dest.with_suffix('.before-import.db')
    if backup.exists():
        raise SystemExit('An import backup already exists; import cancelled.')
    temporary = dest.with_suffix('.importing.db')
    if temporary.exists():
        raise SystemExit('An unfinished import exists; import cancelled.')
    try:
        with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(temporary) as dst:
            required = {'categories', 'transactions', 'budgets', 'savings_goals', 'savings_contributions'}
            found = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not required <= found:
                raise SystemExit('Legacy database lacks required tables; import cancelled.')
            if src.execute('PRAGMA foreign_key_check').fetchone():
                raise SystemExit('Legacy database has invalid foreign keys; import cancelled.')
            src.backup(dst)
        src.close(); dst.close()
        temporary.chmod(0o600)
        with sqlite3.connect(dest) as original, sqlite3.connect(backup) as copy:
            original.backup(copy)
        original.close(); copy.close()
        backup.chmod(0o600)
        temporary.replace(dest)
        print('Imported legacy records. Original database and account backup retained.')
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'import-legacy':
        import_legacy(sys.argv[2])
    else:
        raise SystemExit('Usage: python -m backend.auth import-legacy EMAIL')
