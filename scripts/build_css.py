"""Rebuild frontend/style.css from ordered source modules.

Run from any directory with: python scripts/build_css.py (from project root).
No external dependencies. Keep the order to preserve the CSS cascade.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
MODULES = (
    "base.css",
    "transactions.css",
    "analytics.css",
    "budgets.css",
    "settings.css",
    "wealth-planning.css",
    "themes.css",
    "account.css",
    "mobile.css",
)


def build():
    chunks = []
    for name in MODULES:
        content = (FRONTEND / "css" / name).read_text(encoding="utf-8")
        # Match the original inter-section spacing without blank lines at EOF.
        separator = "" if name == MODULES[-1] else ("\n" if name == "themes.css" else "\n\n")
        chunks.append(content.rstrip("\n") + "\n" + separator)
    content = "".join(chunks)
    (FRONTEND / "style.css").write_text(content, encoding="utf-8")
    print(f"Built frontend/style.css from {len(MODULES)} modules")


if __name__ == "__main__":
    build()
