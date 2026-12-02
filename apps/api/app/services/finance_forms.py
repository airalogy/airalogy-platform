from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.services.operations_contracts import Form, Money, Note, PositiveMoney, Title


class Command(Form):
    request_id: UUID


class Configure(Command):
    revision: int = Field(ge=0)
    enabled: bool
    roles: dict[UUID, Literal["approver", "finance", "both"]]
    overview_viewers: list[UUID] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class BankBalance(Command):
    day: date
    amount: int = Field(strict=True, ge=-999_999_999_999, le=999_999_999_999)
    revision: int = Field(ge=0)


class Expense(Form):
    title: Title
    day: date
    category: Literal["material", "travel", "subcontract", "labor", "cloud", "other"]
    amount: PositiveMoney
    project_id: UUID | None = None
    fund_id: UUID | None = None
    invoice: str = Field(default="", max_length=120)


class Submit(Command):
    title: Title
    supplier: Title | None = None
    lines: Annotated[list[Expense], Field(min_length=1, max_length=100)]


class Decision(Command):
    action: Literal["approve", "verify", "reject", "withdraw"]
    reason: Note = ""
    amounts: dict[UUID, Money] | None = None

    @model_validator(mode="after")
    def amounts_only_at_verification(self):
        if self.action != "verify" and self.amounts is not None:
            raise ValueError("Only finance verification sets the approved amounts")
        return self


class Prepare(Command):
    amounts: Annotated[dict[UUID, PositiveMoney], Field(min_length=1, max_length=250)]


class PaymentResult(Command):
    status: Literal["paid", "failed"]
    day: date
    reference: Title


class Booking(Command):
    day: date
    voucher: Title


class FundDetails(Command):
    name: Title
    budget: Money
    manager_id: UUID | None = None
    deadline: date | None = None


class Receipt(Command):
    amount: PositiveMoney
    day: date
    reference: Title
