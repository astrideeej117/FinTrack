"""Local-development authentication and per-account SQLite isolation."""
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

from fastapi import APIRouter, HTTPException, Request, Response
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
SCRIPTS = ('schema.sql', 'seed.sql', 'budgets.sql', 'savings.sql')
_active_user = ContextVar('fintrack_user', default=None)
_attempts = {}
_lock = threading.Lock()
router = APIRouter(prefix='/api/auth', tags=['Authentication'])

@contextmanager
def account_db():
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    con = sqlite3.connect(ACCOUNTS, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    try:
        with con:
            yield con
    finally:
        con.close()


def initialize_auth():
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


def user_path(user_id):
    if not re.fullmatch(r'[0-9a-f]{32}', user_id):
        raise RuntimeError('Invalid internal account ID')
    return USERS / (user_id + '.db')


def financial_db_path():
    """Use this path in the existing financial get_db() helper."""
    user = _active_user.get()
    if user is None:
        raise HTTPException(status_code=401, detail='Login required')
    path = user_path(user['user_id'])
    if not path.is_file():
        raise HTTPException(status_code=500, detail='Account database unavailable')
    return path


def create_financial_db(user_id):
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

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RegistrationInput(Credentials):
    password_confirmation: str = Field(
        min_length=1,
        max_length=128
    )

def normalize_email(email):
    email = email.strip().lower()
    try:
        result = validate_email(
            email,
            check_deliverability=True,
            timeout=5
        )

    except EmailNotValidError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    if not getattr(result, "mx", None):
        raise HTTPException(
            status_code=503,
            detail="Unable to verify the email domain. Try again."
        )
    return email


def start_session(user_id, request, response):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with account_db() as con:
        con.execute('DELETE FROM sessions WHERE expires_at <= ?', (now,))
        old = request.cookies.get(COOKIE)
        if old:
            con.execute('DELETE FROM sessions WHERE token_hash = ?', (token_hash(old),))
        con.execute('INSERT INTO sessions VALUES (?, ?, ?)', (token_hash(token), user_id, now + TTL))
    # HTTP loopback only. Production requires HTTPS and Secure=True.
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True,
                        samesite='strict', secure=False, path='/')


def lookup_user(token):
    if not token or len(token) > 128:
        return None
    with account_db() as con:
        row = con.execute('''SELECT u.user_id, u.email FROM users u
            JOIN sessions s ON s.user_id = u.user_id
            WHERE s.token_hash = ? AND s.expires_at > ?''',
            (token_hash(token), int(time.time()))).fetchone()
        return dict(row) if row else None


@router.post('/register', status_code=201)
def register(
    data: RegistrationInput,
    request: Request,
    response: Response
):

    rate_limit(request)

    if data.password != data.password_confirmation:

        raise HTTPException(
            status_code=400,
            detail="Passwords do not match"
        )

    if len(data.password) < 15:

        raise HTTPException(
            status_code=400,
            detail="Use at least 15 characters for your password"
        )

    email = normalize_email(data.email)
    salt = secrets.token_hex(16)
    digest = hash_password(data.password, salt)
    user_id = uuid4().hex
    try:
        with account_db() as con:
            con.execute('INSERT INTO users VALUES (?, ?, ?, ?)', (user_id, email, salt, digest))
            create_financial_db(user_id)
    except sqlite3.IntegrityError:
        user_path(user_id).unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail='Unable to register with this email')
    except Exception:
        user_path(user_id).unlink(missing_ok=True)
        raise
    start_session(user_id, request, response)
    return {'email': email}


@router.post('/login')
def login(data: Credentials, request: Request, response: Response):
    rate_limit(request)
    email = data.email.strip().lower()
    with account_db() as con:
        row = con.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
    # Perform password hashing even for nonexistent users.
    salt = row['salt'] if row else '00' * 16
    digest = hash_password(data.password, salt)
    if not row or not hmac.compare_digest(digest, row['password_hash']):
        raise HTTPException(status_code=401, detail='Invalid email or password')
    start_session(row['user_id'], request, response)
    return {'email': email}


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
            con.execute('DELETE FROM sessions WHERE token_hash = ?', (token_hash(token),))
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict')
    return {'message': 'Logged out'}


def install_auth(app):
    """Call once, above app.mount('/'...). Local loopback only."""
    initialize_auth()
    app.include_router(router)

    @app.middleware('http')
    async def authentication(request: Request, call_next):
        if request.headers.get('host') not in HOSTS:
            return JSONResponse({'detail': 'Invalid host'}, status_code=400)
        # Reject cross-origin state-changing requests, including login/register.
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            origin = request.headers.get('origin')
            if origin != str(request.base_url).rstrip('/') or origin not in ORIGINS:
                return JSONResponse({'detail': 'Invalid request origin'}, status_code=403)
        path = request.url.path
        public = ((request.method in ('GET', 'HEAD') and path in
                   ('/login.html', '/login.js', '/style.css', '/theme.js', '/favicon.ico'))
                  or (request.method == 'POST' and path in
                      ('/api/auth/login', '/api/auth/register')))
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
            return response
        finally:
            _active_user.reset(context)


def import_legacy(email):
    """Explicit one-time import into an unused account. Stop Uvicorn first."""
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
