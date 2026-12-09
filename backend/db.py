import sqlite3
from contextlib import contextmanager
from backend.auth import financial_db_path, active_user_id
from backend import postgres

# Reusable transaction query

TRANSACTION_SELECT = """
    SELECT
        t.transaction_id,
        t.category_id,
        COALESCE(t.description, '') AS description,
        c.name AS category,
        c.type,
        t.amount_cents,
        t.transaction_date

    FROM transactions AS t

    JOIN categories AS c
    ON t.category_id = c.category_id
"""

@contextmanager
def get_db():
    if postgres.enabled():
        with postgres.financial(active_user_id()) as connection:
            yield connection
        return

    path = financial_db_path()

    connection = sqlite3.connect(
        path.as_uri() + "?mode=rw",
        uri=True
    )

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    try:
        with connection:
            yield connection
    finally:
        connection.close()
