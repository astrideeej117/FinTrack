"""PostgreSQL storage, with transaction-scoped schema selection for pooled Neon.

Only server-generated account IDs are used as identifiers. All user values remain
bound parameters. SQLite stays the default for local development and tests.
"""
import os
import re
import ssl
from contextlib import contextmanager
from pathlib import Path

AUTH_SCHEMA = 'fintrack_auth'
SCHEMA_DIR = Path(__file__).resolve().parent / 'database'


def enabled():
    mode = os.environ.get('FINTRACK_DB', 'sqlite')
    if mode not in ('sqlite', 'postgres'):
        raise RuntimeError('FINTRACK_DB must be sqlite or postgres')
    return mode == 'postgres'


def user_schema(user_id):
    if not re.fullmatch(r'[0-9a-f]{32}', user_id):
        raise RuntimeError('Invalid internal account ID')
    return 'fintrack_u_' + user_id


class Connection:
    """Adapt the existing fixed SQLite-style parameterized queries to Psycopg."""
    def __init__(self, raw):
        self.raw = raw

    def execute(self, query, params=()):
        return self.raw.execute(query.replace('?', '%s'), params)

    def select_schema(self, schema):
        from psycopg import sql
        # SET LOCAL is reset at transaction end, including with transaction pooling.
        # No public-schema fallback, and identifiers are quoted by Psycopg.
        self.raw.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog, pg_temp').format(sql.Identifier(schema)))

    def create_schema(self, schema):
        from psycopg import sql
        self.raw.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(schema)))

    def lock(self, name):
        self.raw.execute('SELECT pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(%s, 0))', (name,))


@contextmanager
def connect():
    import psycopg
    from psycopg.rows import dict_row

    url = os.environ.get('DATABASE_URL', '')
    if not url.startswith(('postgresql://', 'postgres://')):
        raise RuntimeError('Set DATABASE_URL to a PostgreSQL connection string')
    options = dict(row_factory=dict_row, connect_timeout=15, prepare_threshold=None)
    production = (os.environ.get('FINTRACK_PRODUCTION') == '1'
                  or os.environ.get('RENDER', '').lower() == 'true')
    if production:
        # Verify the server certificate rather than merely encrypt the connection.
        cafile = ssl.get_default_verify_paths().cafile
        if not cafile:
            raise RuntimeError('System CA certificates are required for PostgreSQL TLS')
        options.update(sslmode='verify-full', sslrootcert=cafile)
    with psycopg.connect(url, **options) as raw:
        yield Connection(raw)


@contextmanager
def accounts():
    with connect() as con:
        con.select_schema(AUTH_SCHEMA)
        yield con


def initialize_accounts():
    with connect() as con:
        con.lock('fintrack-auth')
        con.create_schema(AUTH_SCHEMA)
        con.select_schema(AUTH_SCHEMA)
        for statement in (SCHEMA_DIR / 'postgres_accounts.sql').read_text().split(';'):
            if statement.strip():
                con.execute(statement)


def create_user_tables(con, user_id):
    schema = user_schema(user_id)
    con.create_schema(schema)
    con.select_schema(schema)
    for statement in (SCHEMA_DIR / 'postgres_finance.sql').read_text().split(';'):
        if statement.strip():
            con.execute(statement)
    con.execute((SCHEMA_DIR / 'seed.sql').read_text())
    con.select_schema(AUTH_SCHEMA)


@contextmanager
def financial(user_id):
    schema = user_schema(user_id)
    with connect() as con:
        # Serialize mutations for the same account, matching SQLite's write model.
        con.lock(schema)
        con.select_schema(schema)
        yield con
