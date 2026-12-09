"""Categories API endpoints and their local helpers."""
from fastapi import APIRouter, HTTPException

from backend.db import get_db
from backend.models import CategoryInput


router = APIRouter()


@router.get("/api/categories")
def get_categories():

    with get_db() as connection:

        categories = connection.execute("""
            SELECT category_id, name, type
            FROM categories
            ORDER BY category_id
        """).fetchall()

        return [dict(category) for category in categories]


@router.post("/api/categories", status_code=201)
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
            RETURNING category_id
            """,
            (category.name, category.type)
        )

        inserted = cursor.fetchone()
        if inserted is None:
            raise HTTPException(
                status_code=409,
                detail="This category already exists"
            )

        return {
            "category_id": inserted["category_id"],
            "name": category.name,
            "type": category.type
        }
