"""Transactions API endpoints and their local helpers."""
from fastapi import APIRouter, HTTPException, Response

from backend.db import get_db, TRANSACTION_SELECT
from backend.models import TransactionInput


router = APIRouter()


@router.get("/api/transactions")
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


@router.get("/api/transactions/{transaction_id}")
def get_transaction(transaction_id: int):

    with get_db() as connection:

        return find_transaction(
            connection,
            transaction_id
        )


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


@router.post("/api/transactions", status_code=201)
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
            RETURNING transaction_id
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
            cursor.fetchone()["transaction_id"]
        )


@router.put("/api/transactions/{transaction_id}")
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


@router.delete(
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
