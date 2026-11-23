from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .activity_time import ActivityCreationTime
from .base import Base


class Record(ActivityCreationTime, Base):
    __tablename__ = "records"

    id: Mapped[UUID] = mapped_column(
        nullable=False,
        primary_key=True,
        index=True,
        server_default=func.uuid_generate_v7(),
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1, primary_key=True)
    protocol_id: Mapped[UUID] = mapped_column(
        ForeignKey("protocols.id"), nullable=False, index=True
    )
    protocol_version: Mapped[str] = mapped_column(nullable=False)
    user_id: Mapped[UUID] = mapped_column(nullable=False, index=True)
    data: Mapped[dict] = mapped_column(JSON)
    report: Mapped[str] = mapped_column(Text, default="", nullable=False)
    number: Mapped[int] = mapped_column(nullable=False, default=1)
    hash: Mapped[str] = mapped_column(nullable=False)
    deleted_at: Mapped[datetime] = mapped_column(nullable=True)
    revision_kind: Mapped[str] = mapped_column(
        String(32), nullable=False, default="initial", server_default="initial"
    )
    revision_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_protocol_version: Mapped[str | None] = mapped_column(String(64))
    # The FK is installed by revision 0007. Keeping the model column free of
    # the future-table dependency lets the frozen 0001 schema bootstrap cleanly.
    migration_run_id: Mapped[UUID | None] = mapped_column(nullable=True)

    json_include_fields = ["airalogy_id"]

    @property
    def airalogy_id(self):
        return f"airalogy.id.record.{self.id}.v.{self.version}"


class RecordImportReceipt(Base):
    __tablename__ = "record_import_receipts"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    protocol_id: Mapped[UUID] = mapped_column(
        ForeignKey("protocols.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    file_sha256: Mapped[str] = mapped_column(String(64))
    record_ids: Mapped[list[str]] = mapped_column(JSON)
