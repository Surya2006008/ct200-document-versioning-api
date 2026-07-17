from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.mongodb import mongo
from app.db.session import get_db
from app.models.document import DocumentNode, DocumentVersion, Selection
from app.schemas.generation import GenerationCreate, GenerationRead, StalenessRead
from app.services.gemini import generate_qa_cases

router = APIRouter()


async def _record_status(record: dict, version_id: int, db: Session) -> tuple[str, dict[str, int]]:
    logical_ids = [item["logical_id"] for item in record["node_snapshots"]]
    current = {node.logical_id: node for node in db.scalars(select(DocumentNode).where(
        DocumentNode.version_id == version_id, DocumentNode.logical_id.in_(logical_ids)
    ))}
    counts = {"current": 0, "modified": 0, "outdated": 0}
    for snapshot in record["node_snapshots"]:
        node = current.get(snapshot["logical_id"])
        if node is None:
            counts["outdated"] += 1
        elif node.content_hash != snapshot["content_hash"]:
            counts["modified"] += 1
        else:
            counts["current"] += 1
    overall = "outdated" if counts["outdated"] else ("modified" if counts["modified"] else "current")
    return overall, counts


async def _read_generation(record: dict, db: Session) -> GenerationRead:
    source_version = db.get(DocumentVersion, record["version_id"])
    latest_id = record["version_id"] if source_version is None else db.scalar(
        select(DocumentVersion.id).where(DocumentVersion.source_name == source_version.source_name)
        .order_by(DocumentVersion.id.desc())
    )
    status_value, _ = await _record_status(record, latest_id, db)
    return GenerationRead(id=str(record["_id"]), selection_id=record["selection_id"],
                          version_id=record["version_id"], status=status_value,
                          test_cases=record["test_cases"])


@router.post("/generations", response_model=GenerationRead, status_code=status.HTTP_201_CREATED)
async def create_generation(payload: GenerationCreate, db: Session = Depends(get_db)):
    database = mongo.database()
    if database is None:
        raise HTTPException(status_code=503, detail="MongoDB is required to save generations")
    selection = db.get(Selection, payload.selection_id)
    if selection is None:
        raise HTTPException(status_code=404, detail="Selection not found")
    nodes = list(db.scalars(select(DocumentNode).where(DocumentNode.id.in_(selection.node_ids))))
    if len(nodes) != len(selection.node_ids):
        raise HTTPException(status_code=409, detail="Selection contains missing nodes")
    payload_nodes = [{"id": node.id, "title": node.title, "content": node.content} for node in nodes]
    try:
        test_cases = generate_qa_cases(payload_nodes)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    record = {
        "selection_id": selection.id,
        "version_id": selection.version_id,
        "status": "current",
        "test_cases": test_cases.model_dump(),
        "node_snapshots": [{"id": node.id, "logical_id": node.logical_id, "content_hash": node.content_hash} for node in nodes],
    }
    result = await database.qa_generations.insert_one(record)
    return GenerationRead(id=str(result.inserted_id), **{key: record[key] for key in ("selection_id", "version_id", "status", "test_cases")})


@router.get("/generations", response_model=list[GenerationRead])
async def list_generations(selection_id: int | None = None, db: Session = Depends(get_db)):
    database = mongo.database()
    if database is None:
        raise HTTPException(status_code=503, detail="MongoDB is required to read generations")
    query = {"selection_id": selection_id} if selection_id is not None else {}
    return [await _read_generation(record, db) async for record in database.qa_generations.find(query)]


@router.get("/node/{node_id}/generations", response_model=list[GenerationRead])
async def generations_for_node(node_id: int, db: Session = Depends(get_db)):
    database = mongo.database()
    if database is None:
        raise HTTPException(status_code=503, detail="MongoDB is required to read generations")
    records = database.qa_generations.find({"node_snapshots.id": node_id})
    return [await _read_generation(record, db) async for record in records]


@router.get("/generations/{generation_id}/staleness", response_model=StalenessRead)
async def generation_staleness(generation_id: str, version_id: int, db: Session = Depends(get_db)):
    database = mongo.database()
    if database is None:
        raise HTTPException(status_code=503, detail="MongoDB is required to read generations")
    try:
        record = await database.qa_generations.find_one({"_id": ObjectId(generation_id)})
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Generation not found") from exc
    if record is None:
        raise HTTPException(status_code=404, detail="Generation not found")
    overall, counts = await _record_status(record, version_id, db)
    return StalenessRead(generation_id=generation_id, status=overall, summary=counts)
