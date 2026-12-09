# FinTrack modularization

Apply this archive to the existing project, not a new project. It replaces only
`backend/main.py` and `frontend/style.css` and adds the financial routers,
validation models, CSS source modules and build script. Keep existing auth.py,
security_mail.py, db.py, routers/exports.py, routers/__init__.py, database schemas,
private account records, HTML, JavaScript, and tests unchanged.

## Verification

From the project root, in the existing conda environment:

```sh
python scripts/build_css.py
python -m compileall -q backend scripts
python -m pytest tests/test_api.py -v
```

Restart Uvicorn with local-only mail simulation when testing:

```sh
FINTRACK_DEV_MAIL=1 python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8001
```

## CSS workflow

Edit the files under `frontend/css/`, then run `python scripts/build_css.py`.
Commit the source modules and the generated `frontend/style.css` together.
The HTML references remain unchanged; bundling also avoids modifying the
existing authentication middleware's public asset allowlist. The source modules
retain their original cascade order. `budgets.css` includes the original
late shared API states/layout adjustments; `wealth-planning.css` keeps the
original savings and financial planning rules together. No visual redesign.

## Backend workflow

New financial routes belong in their corresponding `backend/routers/` module.
Request models live in `backend/models.py`. Database connections remain in
`backend/db.py` and use the existing account-aware connection helper.
`backend/main.py` registers routers and authentication before the static mount.

No production deployment settings or schema migrations are part of this patch.
