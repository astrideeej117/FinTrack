import sqlite3

from backend.routers.exports import router as exports_router
from backend.db import get_db, TRANSACTION_SELECT
from backend.auth import install_auth, financial_db_path
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from typing import Literal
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

# Budget validation model

class BudgetInput(BaseModel):

    limit_cents: int = Field(
        strict=True,
        gt=0,
        le=999999999
    )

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


@app.get("/api/budgets")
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


@app.put("/api/budgets/{month}/{category_id}")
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


@app.delete(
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


# ============================================
# SAVINGS GOALS
# ============================================


class SavingsGoalInput(BaseModel):

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=100
        )
    ]

    target_cents: int = Field(
        strict=True,
        gt=0,
        le=999999999
    )

    deadline: date


class ContributionInput(BaseModel):

    amount_cents: int = Field(
        strict=True,
        gt=0,
        le=999999999
    )

    contribution_date: date


# Verify that a goal exists

def validate_goal(connection, goal_id):

    goal = connection.execute(
        """
        SELECT goal_id
        FROM savings_goals
        WHERE goal_id = ?
        """,
        (goal_id,)
    ).fetchone()

    if goal is None:
        raise HTTPException(
            status_code=404,
            detail="Savings goal not found"
        )


# GET all savings goals and contributions

@app.get("/api/goals")
def get_goals():

    with get_db() as connection:

        rows = connection.execute("""
            SELECT
                g.goal_id,
                g.name,
                g.target_cents,
                g.deadline,
                c.contribution_id,
                c.amount_cents,
                c.contribution_date

            FROM savings_goals AS g

            LEFT JOIN savings_contributions AS c
                ON g.goal_id = c.goal_id

            ORDER BY
                g.goal_id,
                c.contribution_date DESC,
                c.contribution_id DESC
        """).fetchall()

        goals = {}

        for row in rows:

            goal_id = row["goal_id"]

            if goal_id not in goals:

                goals[goal_id] = {
                    "goal_id": goal_id,
                    "name": row["name"],
                    "target_cents": row["target_cents"],
                    "deadline": row["deadline"],
                    "saved_cents": 0,
                    "contributions": []
                }

            if row["contribution_id"] is not None:

                goals[goal_id]["saved_cents"] += (
                    row["amount_cents"]
                )

                goals[goal_id]["contributions"].append({
                    "contribution_id": row["contribution_id"],
                    "amount_cents": row["amount_cents"],
                    "contribution_date": row["contribution_date"]
                })

        return list(goals.values())


# POST a new savings goal

@app.post("/api/goals", status_code=201)
def create_goal(goal: SavingsGoalInput):

    with get_db() as connection:

        cursor = connection.execute(
            """
            INSERT INTO savings_goals (
                name,
                target_cents,
                deadline
            )
            VALUES (?, ?, ?)
            """,
            (
                goal.name,
                goal.target_cents,
                goal.deadline.isoformat()
            )
        )

        return {"goal_id": cursor.lastrowid}


# PUT an existing savings goal

@app.put("/api/goals/{goal_id}")
def update_goal(goal_id: int, goal: SavingsGoalInput):

    with get_db() as connection:

        cursor = connection.execute(
            """
            UPDATE savings_goals

            SET
                name = ?,
                target_cents = ?,
                deadline = ?

            WHERE goal_id = ?
            """,
            (
                goal.name,
                goal.target_cents,
                goal.deadline.isoformat(),
                goal_id
            )
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Savings goal not found"
            )

        return {"goal_id": goal_id}


# DELETE a savings goal

@app.delete("/api/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: int):

    with get_db() as connection:

        cursor = connection.execute(
            """
            DELETE FROM savings_goals
            WHERE goal_id = ?
            """,
            (goal_id,)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Savings goal not found"
            )

    return Response(status_code=204)


# POST a contribution

@app.post(
    "/api/goals/{goal_id}/contributions",
    status_code=201
)
def add_contribution(
    goal_id: int,
    contribution: ContributionInput
):

    with get_db() as connection:

        validate_goal(connection, goal_id)

        cursor = connection.execute(
            """
            INSERT INTO savings_contributions (
                goal_id,
                amount_cents,
                contribution_date
            )
            VALUES (?, ?, ?)
            """,
            (
                goal_id,
                contribution.amount_cents,
                contribution.contribution_date.isoformat()
            )
        )

        return {
            "contribution_id": cursor.lastrowid
        }


# DELETE an incorrect contribution

@app.delete(
    "/api/goals/{goal_id}/contributions/{contribution_id}",
    status_code=204
)
def delete_contribution(
    goal_id: int,
    contribution_id: int
):

    with get_db() as connection:

        cursor = connection.execute(
            """
            DELETE FROM savings_contributions

            WHERE contribution_id = ?
            AND goal_id = ?
            """,
            (contribution_id, goal_id)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Contribution not found"
            )

    return Response(status_code=204)


# ============================================
# CUSTOM CATEGORIES
# ============================================

class CategoryInput(BaseModel):

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=50
        )
    ]

    type: Literal["income", "expense"]


@app.post("/api/categories", status_code=201)
def create_category(category: CategoryInput):

    if not all(
        char.isalnum() or char in " -_"
        for char in category.name
    ):
        raise HTTPException(
            status_code=400,
            detail="Use letters, numbers, spaces, hyphens or underscores."
        )

    with get_db() as connection:

        existing = connection.execute(
            """
            SELECT category_id
            FROM categories
            WHERE LOWER(name) = LOWER(?)
            AND type = ?
            """,
            (category.name, category.type)
        ).fetchone()

        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="This category already exists"
            )

        cursor = connection.execute(
            """
            INSERT INTO categories (name, type)
            VALUES (?, ?)
            ON CONFLICT(name, type) DO NOTHING
            """,
            (category.name, category.type)
        )

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=409,
                detail="This category already exists"
            )

        return {
            "category_id": cursor.lastrowid,
            "name": category.name,
            "type": category.type
        }


app.include_router(exports_router)
install_auth(app)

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
