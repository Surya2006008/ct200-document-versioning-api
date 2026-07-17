import difflib
import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.mongodb import mongo
from app.db.session import get_db
from app.models.document import DocumentNode, DocumentVersion, Selection
from app.schemas.document import (IngestionRead, NodeChangeRead, NodeDetail, NodeRead,
                                  SelectionCreate, SelectionRead, VersionRead)
from app.services.ingestion import ingest_version
from app.services.pdf_parser import parse_pdf

router = APIRouter()


@router.post("/documents/parse", response_model=IngestionRead, status_code=status.HTTP_201_CREATED)
async def parse_document(
    pdf: UploadFile = File(...), version_label: str = Query(..., min_length=1), db: Session = Depends(get_db)
) -> IngestionRead:
    if Path(pdf.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(status_code=415, detail="Only PDF files are supported")
    file_data = await pdf.read()
    try:
        page_count, structure = parse_pdf(file_data)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="The file could not be parsed as a PDF") from exc
    source_name = (pdf.filename or "uploaded.pdf").replace("_v2", "")
    version, nodes_created = ingest_version(
        db, source_name=source_name, version_label=version_label,
        document_hash=hashlib.sha256(file_data).hexdigest(), page_count=page_count, structure=structure,
    )
    persistence = "sqlite"
    database = mongo.database()
    if database is not None:
        await database.parsed_documents.update_one(
            {"version_id": version.id},
            {"$set": {"version_id": version.id, "source_name": source_name, "structure": [node.model_dump() for node in structure]}},
            upsert=True,
        )
        persistence = "mongodb"
    return IngestionRead(version=VersionRead.model_validate(version), nodes_created=nodes_created, persistence=persistence)


@router.get("/documents", response_model=list[NodeRead])
def list_documents(version_id: int | None = None, db: Session = Depends(get_db)):
    """List root sections for a requested version, or the latest version by default."""
    version = db.get(DocumentVersion, version_id) if version_id else db.scalar(
        select(DocumentVersion).order_by(DocumentVersion.id.desc())
    )
    if version is None:
        raise HTTPException(status_code=404, detail="No document version has been ingested")
    return list(db.scalars(
        select(DocumentNode).where(DocumentNode.version_id == version.id, DocumentNode.parent_logical_id.is_(None))
        .order_by(DocumentNode.position)
    ))


@router.get("/versions", response_model=list[VersionRead])
def list_versions(db: Session = Depends(get_db)):
    return list(db.scalars(select(DocumentVersion).order_by(DocumentVersion.id.desc())))


@router.get("/node/{node_id}", response_model=NodeDetail)
def get_node(node_id: int, db: Session = Depends(get_db)):
    node = db.get(DocumentNode, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found")
    children = list(db.scalars(
        select(DocumentNode).where(
            DocumentNode.version_id == node.version_id,
            DocumentNode.parent_logical_id == node.logical_id,
        ).order_by(DocumentNode.position)
    ))
    return NodeDetail(**NodeRead.model_validate(node).model_dump(), children=children)


@router.get("/node/{node_id}/changes", response_model=NodeChangeRead)
def node_changes(node_id: int, db: Session = Depends(get_db)):
    node = db.get(DocumentNode, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found")
    version = db.get(DocumentVersion, node.version_id)
    if version is None or version.previous_version_id is None:
        return NodeChangeRead(node_id=node.id, logical_id=node.logical_id, changed=False,
                              previous_version_id=None, summary="No earlier version is available.")
    old = db.scalar(select(DocumentNode).where(
        DocumentNode.version_id == version.previous_version_id,
        DocumentNode.logical_id == node.logical_id,
    ))
    if old is None:
        return NodeChangeRead(node_id=node.id, logical_id=node.logical_id, changed=True,
                              previous_version_id=version.previous_version_id, summary="Node was added in this version.")
    if old.content_hash == node.content_hash:
        return NodeChangeRead(node_id=node.id, logical_id=node.logical_id, changed=False,
                              previous_version_id=version.previous_version_id, summary="Node content is unchanged.")
    preview = list(difflib.unified_diff(old.content.splitlines(), node.content.splitlines(),
                                        fromfile="previous", tofile="current", lineterm=""))[:20]
    return NodeChangeRead(node_id=node.id, logical_id=node.logical_id, changed=True,
                          previous_version_id=version.previous_version_id,
                          summary="Node body text or table content changed.", diff_preview=preview)


@router.get("/search", response_model=list[NodeRead])
def search_nodes(q: str = Query(min_length=1), version_id: int | None = None, db: Session = Depends(get_db)):
    statement = select(DocumentNode).where(or_(DocumentNode.title.ilike(f"%{q}%"), DocumentNode.content.ilike(f"%{q}%")))
    if version_id:
        statement = statement.where(DocumentNode.version_id == version_id)
    return list(db.scalars(statement.order_by(DocumentNode.id)))


@router.get("/changes", response_model=dict)
def get_changes(to_version: int, from_version: int | None = None, db: Session = Depends(get_db)):
    version = db.get(DocumentVersion, to_version)
    if version is None:
        raise HTTPException(status_code=404, detail="Document version not found")
    if from_version is not None and version.previous_version_id != from_version:
        raise HTTPException(status_code=400, detail="Requested versions are not direct sequential versions")
    return version.diff_summary


@router.post("/selection", response_model=SelectionRead, status_code=status.HTTP_201_CREATED)
def create_selection(payload: SelectionCreate, db: Session = Depends(get_db)):
    if db.get(DocumentVersion, payload.version_id) is None:
        raise HTTPException(status_code=404, detail="Document version not found")
    valid_ids = set(db.scalars(select(DocumentNode.id).where(DocumentNode.version_id == payload.version_id, DocumentNode.id.in_(payload.node_ids))))
    if valid_ids != set(payload.node_ids):
        raise HTTPException(status_code=400, detail="Every node must belong to the selected version")
    selection = Selection(**payload.model_dump())
    db.add(selection)
    db.commit()
    db.refresh(selection)
    return selection
