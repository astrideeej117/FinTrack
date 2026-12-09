"""Integrate PWA assets into the refactored FinTrack project. Safe to rerun."""
import re
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / 'frontend'
PAGES = ('index.html', 'budgets.html', 'wealth.html', 'settings.html', 'login.html')
ASSETS = ('/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png',
          '/icons/icon-maskable.png', '/icons/apple-touch-icon.png')


def prepare():
    edits = {}
    for url in ASSETS:
        if not (FRONTEND / url.lstrip('/')).is_file():
            raise RuntimeError(f'Missing asset: {url}')
    for name in PAGES:
        path = FRONTEND / name
        text = path.read_text(encoding='utf-8')
        head = re.search(r'</head\s*>', text, re.I)
        if not head:
            raise RuntimeError(f'No closing head in {name}')
        additions = []
        for attribute, tag in (
            (r'name\s*=\s*[\"\']viewport[\"\']', '<meta name="viewport" content="width=device-width, initial-scale=1">'),
            (r'rel\s*=\s*[\"\']manifest[\"\']', '<link rel="manifest" href="/manifest.webmanifest">'),
            (r'name\s*=\s*[\"\']theme-color[\"\']', '<meta name="theme-color" content="#171536">'),
            (r'rel\s*=\s*[\"\']apple-touch-icon[\"\']', '<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">'),
        ):
            if not re.search(attribute, text[:head.start()], re.I):
                additions.append(tag)
        if name == 'login.html' and '/* FinTrack mobile login */' not in text:
            additions.append('''<style>
/* FinTrack mobile login */
@media (max-width: 750px) {
    body { padding: 16px; min-height: 100dvh; }
    .login-card { padding: 24px; }
    input { font-size: 16px; }
    button { min-height: 44px; }
}
</style>''')
        if additions:
            edits[path] = text[:head.start()] + '\n'.join(additions) + '\n' + text[head.start():]
    auth = ROOT / 'backend/auth.py'
    text = auth.read_text(encoding='utf-8')
    anchor = "'/theme.js', '/favicon.ico'"
    expanded = anchor + ',\n                    ' + ', '.join(repr(url) for url in ASSETS)
    if expanded not in text:
        if text.count(anchor) != 1 or not all(x in text for x in ('public =', "request.method in ('GET', 'HEAD')")):
            raise RuntimeError('Authentication allowlist changed; no files edited. Review auth.py manually.')
        edits[auth] = text.replace(anchor, expanded, 1)
        compile(edits[auth], str(auth), 'exec')
    build = ROOT / 'scripts/build_css.py'
    text = build.read_text(encoding='utf-8')
    if '"mobile.css",' not in text:
        anchor = '    "account.css",'
        if text.count(anchor) != 1:
            raise RuntimeError('CSS module list changed; no files edited.')
        edits[build] = text.replace(anchor, anchor + '\n    "mobile.css",', 1)
        compile(edits[build], str(build), 'exec')
    return edits


def main():
    edits = prepare()
    if not edits:
        print('PWA integration already applied.')
        return
    backup = Path(tempfile.mkdtemp(prefix='fintrack-pwa-backup-', dir=Path.home()))
    for path in edits:
        target = backup / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    for path, text in edits.items():
        path.write_text(text, encoding='utf-8')
        print('Updated', path.relative_to(ROOT))
    print('Original files backed up to', backup)
    print('Next: python scripts/build_css.py')


if __name__ == '__main__':
    main()
