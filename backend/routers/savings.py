"""Savings API endpoints and their local helpers."""
from fastapi import APIRouter, HTTPException, Response

from backend.db import get_db
from backend.models import SavingsGoalInput, ContributionInput


router = APIRouter()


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


@router.get("/api/goals")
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


@router.post("/api/goals", status_code=201)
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
            RETURNING goal_id
            """,
            (
                goal.name,
                goal.target_cents,
                goal.deadline.isoformat()
            )
        )

        return {"goal_id": cursor.fetchone()["goal_id"]}


@router.put("/api/goals/{goal_id}")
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


@router.delete("/api/goals/{goal_id}", status_code=204)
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


@router.post(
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
            RETURNING contribution_id
            """,
            (
                goal_id,
                contribution.amount_cents,
                contribution.contribution_date.isoformat()
            )
        )

        return {
            "contribution_id": cursor.fetchone()["contribution_id"]
        }


@router.delete(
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
