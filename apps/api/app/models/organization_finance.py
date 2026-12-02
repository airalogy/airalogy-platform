"""Organization finance. Amounts are CNY fen, including payment allocations."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, JSON, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class FinanceSettings(Base):
    __tablename__ = "finance_settings"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    enabled: Mapped[bool]
    roles: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[int]


class FinanceOverviewGrant(Base):
    __tablename__ = "finance_overview_grants"
    membership_id: Mapped[int] = mapped_column(
        ForeignKey("lab_users.id", ondelete="CASCADE"), primary_key=True
    )


class FinanceBankBalance(Base):
    __tablename__ = "finance_bank_balances"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    revision: Mapped[int]


class Fund(Base):
    __tablename__ = "finance_funds"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), index=True)
    name: Mapped[str]
    budget: Mapped[int] = mapped_column(BigInteger)
    manager_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    deadline: Mapped[date | None]


class FundReceipt(Base):
    __tablename__ = "finance_receipts"
    __table_args__ = (UniqueConstraint("org_id", "reference"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), index=True)
    fund_id: Mapped[UUID] = mapped_column(ForeignKey("finance_funds.id"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    day: Mapped[date]
    reference: Mapped[str]


class ExpenseClaim(Base):
    __tablename__ = "finance_claims"
    __table_args__ = (UniqueConstraint("org_id", "number"),)
    number: Mapped[int]
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), index=True)
    applicant: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str]
    supplier: Mapped[str | None]
    status: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    voucher: Mapped[str | None]
    booked_on: Mapped[date | None]


class ExpenseLine(Base):
    __tablename__ = "finance_expense_lines"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(ForeignKey("finance_claims.id"), index=True)
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id"), index=True
    )
    fund_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("finance_funds.id"), index=True
    )
    day: Mapped[date]
    title: Mapped[str]
    category: Mapped[str]
    requested: Mapped[int] = mapped_column(BigInteger)
    approved: Mapped[int | None] = mapped_column(BigInteger)
    invoice: Mapped[str]


class ExpenseFile(Base):
    __tablename__ = "finance_files"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    claim_id: Mapped[UUID] = mapped_column(ForeignKey("finance_claims.id"), index=True)
    name: Mapped[str]
    checksum: Mapped[str] = mapped_column(index=True)
    content: Mapped[bytes] = mapped_column(deferred=True)


class Payment(Base):
    __tablename__ = "finance_payments"
    __table_args__ = (
        UniqueConstraint("org_id", "reference"),
        UniqueConstraint("org_id", "number"),
    )
    number: Mapped[int]
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), index=True)
    status: Mapped[str]
    day: Mapped[date | None]
    reference: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PaymentAllocation(Base):
    __tablename__ = "finance_allocations"
    payment_id: Mapped[UUID] = mapped_column(
        ForeignKey("finance_payments.id"), primary_key=True
    )
    line_id: Mapped[UUID] = mapped_column(
        ForeignKey("finance_expense_lines.id"), primary_key=True, index=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)


class FinanceEvent(Base):
    """Request receipt and audit event are committed with the business transaction."""

    __tablename__ = "finance_events"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    subject: Mapped[UUID] = mapped_column(index=True)
    action: Mapped[str]
    reason: Mapped[str]
    digest: Mapped[str]
