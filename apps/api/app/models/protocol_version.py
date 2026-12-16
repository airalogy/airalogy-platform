import tempfile
from pathlib import Path
from typing import Annotated, ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints
from sqlalchemy import JSON, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.services import protocol_sources

from .activity_time import ActivityCreationTime
from .base import Base


class ProtocolMetadataUser(BaseModel):
    name: str | None = None
    email: str | None = None
    airalogy_user_id: str | None = None


class ProtocolMetadata(BaseModel):
    id: Annotated[
        str,
        StringConstraints(
            pattern=r"^[a-z][a-z0-9_]*$",
            min_length=4,
            strip_whitespace=True,
        ),
    ]
    version: Annotated[
        str,
        StringConstraints(
            pattern=r"^\d{1,3}(\.\d{1,3}){2}$",
            strip_whitespace=True,
        ),
    ] = "0.0.1"
    name: str = ""
    kind: Literal["experiment", "resource_definition"] = "experiment"
    authors: list[ProtocolMetadataUser] | None = None
    maintainers: list[ProtocolMetadataUser] | None = None
    disciplines: list[str] | None = None
    keywords: list[str] | None = None
    description: str | None = None
    readme: str | None = None
    license: str | None = None


class ProtocolVersion(ActivityCreationTime, Base):
    __tablename__ = "protocol_versions"

    id: Mapped[UUID] = mapped_column(
        nullable=False,
        primary_key=True,
        index=True,
        server_default=func.uuid_generate_v7(),
    )
    protocol_id: Mapped[UUID] = mapped_column(
        ForeignKey("protocols.id"), nullable=False, index=True
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    meta_data: Mapped[dict] = mapped_column(JSON, nullable=True, default={})
    json_schema: Mapped[dict] = mapped_column(JSON)
    assigners: Mapped[dict] = mapped_column(JSON)
    fields: Mapped[dict] = mapped_column(JSON)
    aimd: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[str] = mapped_column(nullable=False, default="0.0.1")
    assigner_graph: Mapped[dict] = mapped_column(JSON)
    compatibility_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    migration_manifest: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_manifest: Mapped[dict] = mapped_column(JSONB(none_as_null=True))
    json_exclude_fields: ClassVar[list[str]] = [
        *ActivityCreationTime.json_exclude_fields,
        "source_manifest",
    ]

    protocol: Mapped[any] = relationship("Protocol", overlaps="protocol_versions")

    lab_uid = None
    project_uid = None
    json_include_fields: ClassVar[list[str]] = ["airalogy_id"]

    @property
    def package_name(self):
        return f"protocol_{self.id}"

    @property
    def uid(self):
        return self.meta_data["id"]

    @property
    def airalogy_id(self):
        if self.lab_uid is None or self.project_uid is None:
            raise ValueError("lab_uid and project_uid are required")
        return f"airalogy.id.lab.{self.lab_uid}.project.{self.project_uid}.protocol.{self.uid}.v.{self.version}"

    async def download_package(self, local_file_path: str):
        await protocol_sources.assemble(self.source_manifest, local_file_path)

    async def download_package_with_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.zip"
            await self.download_package(str(path))
            with path.open("rb") as stream:
                while chunk := stream.read(1024 * 256):
                    yield chunk
