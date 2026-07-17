from __future__ import annotations

import hashlib
import json
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import DocumentNode, DocumentVersion
from app.schemas.document import Section


def _node_payload(section: Section) -> tuple[str, list, str]:
    paragraphs: list[str] = []
    tables: list[dict] = []
    for block in section.content:
        if block.type == "paragraph" and block.text:
            paragraphs.append(block.text)
        elif block.type == "list" and block.items:
            paragraphs.append("\n".join(block.items))
        elif block.type == "table" and block.table:
            tables.append(block.table.model_dump())
    content = "\n\n".join(paragraphs)
    canonical = json.dumps(
        {"number": section.number, "title": section.title, "content": content, "tables": tables},
        sort_keys=True,
        ensure_ascii=False,
    )
    return content, tables, hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _flatten(sections: list[Section], parent_key: str | None = None):
    for position, section in enumerate(sections):
        key = f"{parent_key or 'root'}/{section.number or section.title}"
        yield section, parent_key, position, key
        yield from _flatten(section.children, key)


def ingest_version(
    db: Session,
    *,
    source_name: str,
    version_label: str,
    document_hash: str,
    page_count: int,
    structure: list[Section],
) -> tuple[DocumentVersion, int]:
    """Persist an immutable version and retain logical IDs only for unchanged nodes."""
    existing = db.scalar(select(DocumentVersion).where(DocumentVersion.document_hash == document_hash))
    if existing:
        return existing, 0

    previous = db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.source_name == source_name)
        .order_by(DocumentVersion.id.desc())
    )
    previous_nodes = [] if previous is None else list(
        db.scalars(select(DocumentNode).where(DocumentNode.version_id == previous.id))
    )
    by_identity = {(node.section_number, node.title): node for node in previous_nodes}
    old_logical_ids = {node.logical_id for node in previous_nodes}
    version = DocumentVersion(
        source_name=source_name,
        version_label=version_label,
        page_count=page_count,
        document_hash=document_hash,
        previous_version_id=previous.id if previous else None,
        diff_summary={},
    )
    db.add(version)
    db.flush()

    key_to_logical: dict[str, str] = {}
    changes = {"added": [], "modified": [], "unchanged": [], "removed": []}
    for section, parent_key, position, key in _flatten(structure):
        content, tables, content_hash = _node_payload(section)
        old = by_identity.get((section.number, section.title))
        unchanged = old is not None and old.content_hash == content_hash
        # A logical ID represents the same numbered section through versions;
        # its content hash tells consumers whether the current revision changed.
        logical_id = old.logical_id if old is not None else str(uuid4())
        key_to_logical[key] = logical_id
        change_kind = "unchanged" if unchanged else ("modified" if old else "added")
        changes[change_kind].append({"title": section.title, "logical_id": logical_id})
        db.add(DocumentNode(
            logical_id=logical_id,
            version_id=version.id,
            parent_logical_id=key_to_logical.get(parent_key) if parent_key else None,
            section_number=section.number,
            title=section.title,
            level=section.level,
            position=position,
            content=content,
            tables=tables,
            content_hash=content_hash,
        ))

    current_old_ids = {by_identity[(section.number, section.title)].logical_id for section, _, _, _ in _flatten(structure) if (section.number, section.title) in by_identity}
    for old_id in old_logical_ids - current_old_ids:
        changes["removed"].append({"logical_id": old_id})
    version.diff_summary = {key: len(value) for key, value in changes.items()} | {"details": changes}
    db.commit()
    db.refresh(version)
    return version, sum(version.diff_summary[key] for key in ("added", "modified", "unchanged"))
