"""Budgets API endpoints and their local helpers."""
from datetime import date

from fastapi import APIRouter, HTTPException, Response

from backend.db import get_db
from backend.models import BudgetInput


router = APIRouter()


def validate_month(month: str):

    try:
        parsed = date.fromisoformat(month + "-01")

        if parsed.isoformat()[:7] != month:
            raise ValueError()

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Month must be in YYYY-MM format"
        )


BUDGET_SELECT = """
    SELECT
        b.budget_id,
        b.category_id,
        c.name AS category,
        b.budget_month,
        b.limit_cents

    FROM budgets AS b

    JOIN categories AS c
    ON b.category_id = c.category_id
"""


@router.get("/api/budgets")
def get_budgets(month: str):

    validate_month(month)

    with get_db() as connection:

        budgets = connection.execute(
            BUDGET_SELECT + """
                WHERE b.budget_month = ?
                ORDER BY c.name
            """,
            (month,)
        ).fetchall()

        return [dict(budget) for budget in budgets]


@router.put("/api/budgets/{month}/{category_id}")
def save_budget(
    month: str,
    category_id: int,
    budget: BudgetInput
):

    validate_month(month)

    with get_db() as connection:

        category = connection.execute(
            """
            SELECT category_id, type
            FROM categories
            WHERE category_id = ?
            """,
            (category_id,)
        ).fetchone()

        if category is None or category["type"] != "expense":

            raise HTTPException(
                status_code=400,
                detail="Select a valid expense category"
            )

        connection.execute(
            """
            INSERT INTO budgets (
                category_id,
                budget_month,
                limit_cents
            )
            VALUES (?, ?, ?)

            ON CONFLICT(category_id, budget_month)
            DO UPDATE SET
                limit_cents = excluded.limit_cents
            """,
            (
                category_id,
                month,
                budget.limit_cents
            )
        )

        result = connection.execute(
            BUDGET_SELECT + """
                WHERE b.category_id = ?
                AND b.budget_month = ?
            """,
            (category_id, month)
        ).fetchone()

        return dict(result)


@router.delete(
    "/api/budgets/{month}/{category_id}",
    status_code=204
)
def delete_budget(month: str, category_id: int):

    validate_month(month)

    with get_db() as connection:

        cursor = connection.execute(
            """
            DELETE FROM budgets

            WHERE category_id = ?
            AND budget_month = ?
            """,
            (category_id, month)
        )

        if cursor.rowcount == 0:

            raise HTTPException(
                status_code=404,
                detail="Budget not found"
            )

    return Response(status_code=204)
