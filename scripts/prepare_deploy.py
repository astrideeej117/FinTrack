"""Prepare FinTrack for an HTTPS Render deployment without replacing local data."""
from pathlib import Path
import tempfile
import shutil

ROOT = Path(__file__).resolve().parents[1]
AUTH = ROOT / 'backend/auth.py'
MARKER = '# FinTrack production configuration'
CONFIG = '''# FinTrack production configuration
PRODUCTION = (os.environ.get('FINTRACK_PRODUCTION') == '1'
              or os.environ.get('RENDER', '').lower() == 'true')


def configure_production():
    if not PRODUCTION:
        return
    if dev_mail_enabled():
        raise RuntimeError('Development email is forbidden in production')
    host = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip().lower()
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\\.onrender\\.com', host):
        raise RuntimeError('Set a valid Render external hostname')
    if not PRIVATE.is_dir():
        raise RuntimeError('Attach the persistent disk at backend/private before starting')
    HOSTS.clear()
    HOSTS.add(host)
    ORIGINS.clear()
    ORIGINS.add('https://' + host)
'''


def patch_auth(text):
    if MARKER in text:
        return text
    replacements = [
        ('import hashlib\n', 'import os\nimport hashlib\n'),
        ("SCRIPTS = ('schema.sql', 'seed.sql', 'budgets.sql', 'savings.sql')", CONFIG + "\n\nSCRIPTS = ('schema.sql', 'seed.sql', 'budgets.sql', 'savings.sql')"),
        ("samesite='strict', secure=False, path='/'", "samesite='strict', secure=PRODUCTION, path='/'"),
        ("response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict')", "response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict', secure=PRODUCTION)"),
        ('    check_mail_config()\n    initialize_auth()', '    configure_production()\n    check_mail_config()\n    initialize_auth()'),
        ("if origin != str(request.base_url).rstrip('/') or origin not in ORIGINS:", "if origin not in ORIGINS or (not PRODUCTION and origin != str(request.base_url).rstrip('/')):"),
        ("            response.headers['Referrer-Policy'] = 'no-referrer'", "            response.headers['Referrer-Policy'] = 'no-referrer'\n            if PRODUCTION:\n                response.headers['Strict-Transport-Security'] = 'max-age=31536000'"),
    ]
    for old, new in replacements:
        if text.count(old) < 1:
            raise RuntimeError('Unexpected auth.py version; no files changed. Missing: ' + old)
        text = text.replace(old, new)
    compile(text, str(AUTH), 'exec')
    return text


def main():
    original = AUTH.read_text(encoding='utf-8')
    updated = patch_auth(original)
    if updated == original:
        print('Production patch already installed.')
        return
    backup = Path(tempfile.mkdtemp(prefix='fintrack-deploy-backup-', dir=Path.home()))
    shutil.copy2(AUTH, backup / 'auth.py')
    AUTH.write_text(updated, encoding='utf-8')
    print('Updated backend/auth.py; backup:', backup)


if __name__ == '__main__':
    main()
