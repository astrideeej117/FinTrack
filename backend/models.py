"""Request validation models shared by the financial API routers."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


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


class BudgetInput(BaseModel):

    limit_cents: int = Field(
        strict=True,
        gt=0,
        le=999999999
    )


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
