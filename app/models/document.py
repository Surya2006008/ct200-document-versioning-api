from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class DocumentVersion(Base):
    """One immutable ingestion of a source PDF (v1, v2, etc.)."""

    __tablename__ = "document_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_name: Mapped[str] = mapped_column(String(255), index=True)
    version_label: Mapped[str] = mapped_column(String(50), index=True)
    page_count: Mapped[int] = mapped_column(Integer)
    document_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    previous_version_id: Mapped[int | None] = mapped_column(ForeignKey("document_versions.id"), nullable=True)
    diff_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DocumentNode(Base):
    """A versioned hierarchy node. ``logical_id`` is retained only when unchanged."""

    __tablename__ = "document_nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    logical_id: Mapped[str] = mapped_column(String(36), index=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), index=True)
    parent_logical_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    section_number: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str] = mapped_column(String(500))
    level: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text, default="")
    tables: Mapped[list] = mapped_column(JSON, default=list)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)


class Selection(Base):
    __tablename__ = "selections"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), index=True)
    node_ids: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
