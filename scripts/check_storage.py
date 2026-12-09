"""Integration checks for SQLite or a disposable local PostgreSQL CI database.
Run from the repo root: python -m scripts.check_storage
Never point this test at Neon or a real account database.
"""
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from io import BytesIO


def main():
    mode = os.environ.get('FINTRACK_DB', 'sqlite')
    if os.environ.get('FINTRACK_PRODUCTION') == '1' or os.environ.get('RENDER', '').lower() == 'true':
        raise SystemExit('Do not run this test in production.')
    if mode == 'postgres':
        url = urlsplit(os.environ.get('DATABASE_URL', ''))
        if url.hostname not in ('localhost', '127.0.0.1', '::1') or url.path != '/fintrack_ci':
            raise SystemExit('Only the disposable local fintrack_ci database is allowed.')
    os.environ['FINTRACK_DEV_MAIL'] = '1'
    from backend import auth, security_mail
    with TemporaryDirectory() as directory:
        private = Path(directory)
        auth.PRIVATE = private
        auth.ACCOUNTS = private / 'accounts.db'
        auth.USERS = private / 'users'
        security_mail.OUTBOX = private / 'outbox'
        from backend.main import app
        base = 'http://127.0.0.1:8001'
        password = 'Test-password-long-enough!'
        suffix = uuid4().hex[:12]
        first, second = (f'{name}-{suffix}@example.test' for name in ('first', 'second'))

        def token(email, purpose):
            for path in security_mail.OUTBOX.glob(f'{purpose}-*.txt'):
                content = path.read_text()
                if content.startswith(f'To: {email}\n'):
                    return re.search(r'Your FinTrack token:\n(\S+)', content).group(1)
            raise AssertionError('Missing development email')

        def req(client, method, path, status=200, **kwargs):
            response = client.request(method, path, **kwargs)
            assert response.status_code == status, (method, path, response.status_code, response.text[:300])
            return response

        def register(client, email):
            auth._attempts.clear()
            data = {'email': email, 'password': password}
            req(client, 'POST', '/api/auth/register', 201, json={**data, 'password_confirmation': password})
            assert req(client, 'POST', '/api/auth/login', json=data).json()['verification_required']
            req(client, 'GET', '/api/transactions', 401)
            verify = {**data, 'token': token(email, 'verify')}
            req(client, 'POST', '/api/auth/verify', json=verify)
            req(client, 'POST', '/api/auth/verify', 400, json=verify)
            req(client, 'POST', '/api/auth/login', json=data)

        with TestClient(app, base_url=base, headers={'Origin': base}) as a, TestClient(app, base_url=base, headers={'Origin': base}) as b:
            req(a, 'GET', '/api/health')
            req(a, 'GET', '/api/transactions', 401)
            req(a, 'POST', '/api/auth/register', 403, headers={'Origin': 'https://other.example'}, json={})
            register(a, first)
            register(b, second)
            category = req(a, 'POST', '/api/categories', 201, json={'name': 'Private category', 'type': 'expense'}).json()['category_id']
            req(a, 'POST', '/api/categories', 409, json={'name': 'private category', 'type': 'expense'})
            data = {'category_id': category, 'description': 'Private test', 'amount_cents': 1200, 'transaction_date': '2026-12-09'}
            tx = req(a, 'POST', '/api/transactions', 201, json=data).json()['transaction_id']
            req(a, 'PUT', f'/api/transactions/{tx}', json={**data, 'amount_cents': 1600})
            assert req(a, 'GET', f'/api/transactions/{tx}').json()['amount_cents'] == 1600
            req(a, 'PUT', f'/api/budgets/2026-12/{category}', json={'limit_cents': 2000})
            goal = req(a, 'POST', '/api/goals', 201, json={'name': 'Private goal', 'target_cents': 10000, 'deadline': '2027-01-01'}).json()['goal_id']
            contribution = req(a, 'POST', f'/api/goals/{goal}/contributions', 201, json={'amount_cents': 2000, 'contribution_date': '2026-12-09'}).json()['contribution_id']
            assert req(a, 'GET', '/api/goals').json()[0]['saved_cents'] == 2000
            for path in ('/api/transactions', '/api/goals', '/api/budgets?month=2026-12'):
                assert req(b, 'GET', path).json() == [], path
            req(b, 'GET', f'/api/transactions/{tx}', 404)
            req(b, 'DELETE', f'/api/transactions/{tx}', 404)
            req(b, 'DELETE', f'/api/goals/{goal}', 404)
            assert not any(c['name'] == 'Private category' for c in req(b, 'GET', '/api/categories').json())
            for client, expected_rows in ((a, 2), (b, 1)):
                book = load_workbook(BytesIO(req(client, 'GET', '/api/export/excel').content))
                assert book.active.max_row == expected_rows
                book.close()
            # Verify persistence across separate HTTP clients and DB connections.
            req(a, 'POST', '/api/auth/logout')
            req(a, 'GET', '/api/transactions', 401)
            req(a, 'POST', '/api/auth/login', json={'email': first, 'password': password})
            assert req(a, 'GET', f'/api/transactions/{tx}').json()['amount_cents'] == 1600
            # Recovery revokes all sessions, and tokens cannot be replayed.
            auth._attempts.clear()
            req(a, 'POST', '/api/auth/forgot-password', json={'email': first})
            new = 'New-long-test-password!'
            reset = {'email': first, 'token': token(first, 'reset'), 'password': new, 'password_confirmation': new}
            req(a, 'POST', '/api/auth/reset-password', json=reset)
            req(a, 'GET', '/api/auth/me', 401)
            req(a, 'POST', '/api/auth/reset-password', 400, json=reset)
            req(a, 'POST', '/api/auth/login', 401, json={'email': first, 'password': password})
            req(a, 'POST', '/api/auth/login', json={'email': first, 'password': new})
            req(a, 'DELETE', f'/api/goals/{goal}/contributions/{contribution}', 204)
            req(a, 'DELETE', f'/api/goals/{goal}', 204)
            req(a, 'DELETE', f'/api/budgets/2026-12/{category}', 204)
            req(a, 'DELETE', f'/api/transactions/{tx}', 204)
            assert req(a, 'GET', '/api/transactions').json() == []
    print(f'{mode}: storage, authentication, isolation, export and recovery checks passed.')


if __name__ == '__main__':
    main()
