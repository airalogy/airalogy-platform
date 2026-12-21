from datetime import date
from uuid import UUID

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PurchaseRequest(Base):
    __tablename__ = "purchase_requests"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    org_id: Mapped[UUID] = mapped_column(
        ForeignKey("labs.id", ondelete="CASCADE"), index=True
    )
    responsible_unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("groups.id", ondelete="RESTRICT"), index=True
    )
    applicant: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    handler: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    item: Mapped[str]
    quantity: Mapped[str]
    purpose: Mapped[str]
    needed_on: Mapped[date | None]
    state: Mapped[str]
    revision: Mapped[int]
    history: Mapped[list] = mapped_column(JSON)
