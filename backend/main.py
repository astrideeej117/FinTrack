import sqlite3

from fastapi.staticfiles import StaticFiles
from pathlib import Path
from contextlib import contextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated


app = FastAPI(
    title= "FinTrack API",
    description= "API for tracking financial transactions and generating reports.",
    version= "0.1.0",
)

@app.get("/api/health")

def health_check():
    return {"status": "healthy",
            "message": "FinTrack API is running smoothly."}


# Database configuration

BASE_DIR = Path(__file__).resolve().parent

DATABASE_PATH = BASE_DIR / "database" / "fintrack.db"

#GetDB
@contextmanager
def get_db():

    connection = sqlite3.connect(
        DATABASE_PATH.as_uri() + "?mode=rw",
        uri=True
    )

    try:
        connection.row_factory = sqlite3.Row

        connection.execute("PRAGMA foreign_keys = ON")

        with connection:
            yield connection

    finally:
        connection.close()


# GET all categories

@app.get("/api/categories")
def get_categories():

    with get_db() as connection:

        categories = connection.execute("""
            SELECT category_id, name, type
            FROM categories
            ORDER BY category_id
        """).fetchall()

        return [dict(category) for category in categories]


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


# GET all transactions

@app.get("/api/transactions")
def get_transactions():

    with get_db() as connection:

        transactions = connection.execute(
            TRANSACTION_SELECT + """
                ORDER BY
                    t.transaction_date DESC,
                    t.transaction_id DESC
            """
        ).fetchall()

        return [dict(transaction) for transaction in transactions]


# Find a transaction by ID

def find_transaction(connection, transaction_id):

    transaction = connection.execute(
        TRANSACTION_SELECT + """
            WHERE t.transaction_id = ?
        """,
        (transaction_id,)
    ).fetchone()

    if transaction is None:

        raise HTTPException(
            status_code=404,
            detail="Transaction not found"
        )

    return dict(transaction)


# GET a single transaction

@app.get("/api/transactions/{transaction_id}")
def get_transaction(transaction_id: int):

    with get_db() as connection:

        return find_transaction(
            connection,
            transaction_id
        )



# Transaction validation model

class TransactionInput(BaseModel):

    category_id: int = Field(
        strict=True,
        gt=0
    )

    description: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=150
        )
    ]

    amount_cents: int = Field(
        strict=True,
        gt=0,
        le=999999999
    )

    transaction_date: date

def validate_category(connection, category_id):

    category = connection.execute(
        """
        SELECT category_id
        FROM categories
        WHERE category_id = ?
        """,
        (category_id,)
    ).fetchone()

    if category is None:

        raise HTTPException(
            status_code=400,
            detail="Invalid category ID"
        )

    
# POST a new transaction

@app.post("/api/transactions", status_code=201)
def create_transaction(transaction: TransactionInput):

    with get_db() as connection:

        validate_category(
            connection,
            transaction.category_id
        )

        cursor = connection.execute(
            """
            INSERT INTO transactions (
                category_id,
                description,
                amount_cents,
                transaction_date
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                transaction.category_id,
                transaction.description,
                transaction.amount_cents,
                transaction.transaction_date.isoformat()
            )
        )

        return find_transaction(
            connection,
            cursor.lastrowid
        )


# PUT an existing transaction

@app.put("/api/transactions/{transaction_id}")
def update_transaction(
    transaction_id: int,
    transaction: TransactionInput
):

    with get_db() as connection:

        validate_category(
            connection,
            transaction.category_id
        )

        cursor = connection.execute(
            """
            UPDATE transactions

            SET
                category_id = ?,
                description = ?,
                amount_cents = ?,
                transaction_date = ?

            WHERE transaction_id = ?
            """,
            (
                transaction.category_id,
                transaction.description,
                transaction.amount_cents,
                transaction.transaction_date.isoformat(),
                transaction_id
            )
        )

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Transaction not found"
            )

        return find_transaction(
            connection,
            transaction_id
        )



# DELETE a transaction

@app.delete(
    "/api/transactions/{transaction_id}",
    status_code=204
)
def delete_transaction(transaction_id: int):

    with get_db() as connection:

        cursor = connection.execute(
            """
            DELETE FROM transactions
            WHERE transaction_id = ?
            """,
            (transaction_id,)
        )

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Transaction not found"
            )

    return Response(status_code=204)

# Serve the frontend

FRONTEND_DIR = BASE_DIR.parent / "frontend"

app.mount(
    "/",
    StaticFiles(
        directory=str(FRONTEND_DIR),
        html=True
    ),
    name="frontend"
)