from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.crud import students as student_crud
from app.db.mongodb import mongo
from app.db.session import get_db
from app.schemas.student import StudentCreate, StudentRead, StudentUpdate

router = APIRouter()


async def record_activity(action: str, student: StudentRead) -> None:
    database = mongo.database()
    if database is not None:
        await database.activity_logs.insert_one({
            "action": action,
            "student_id": student.id,
            "email": student.email,
            "occurred_at": datetime.now(UTC),
        })


@router.get("/", response_model=list[StudentRead])
def read_students(db: Session = Depends(get_db)) -> list[StudentRead]:
    return student_crud.list_students(db)


@router.post("/", response_model=StudentRead, status_code=status.HTTP_201_CREATED)
async def create_student(payload: StudentCreate, db: Session = Depends(get_db)) -> StudentRead:
    if student_crud.get_student_by_email(db, payload.email):
        raise HTTPException(status_code=409, detail="A student with this email already exists")
    student = student_crud.create_student(db, payload)
    result = StudentRead.model_validate(student)
    await record_activity("student_created", result)
    return result


@router.get("/{student_id}", response_model=StudentRead)
def read_student(student_id: int, db: Session = Depends(get_db)) -> StudentRead:
    student = student_crud.get_student(db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


@router.patch("/{student_id}", response_model=StudentRead)
async def update_student(student_id: int, payload: StudentUpdate, db: Session = Depends(get_db)) -> StudentRead:
    student = student_crud.get_student(db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if payload.email and payload.email != student.email and student_crud.get_student_by_email(db, payload.email):
        raise HTTPException(status_code=409, detail="A student with this email already exists")
    result = StudentRead.model_validate(student_crud.update_student(db, student, payload))
    await record_activity("student_updated", result)
    return result


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_student(student_id: int, db: Session = Depends(get_db)) -> Response:
    student = student_crud.get_student(db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    result = StudentRead.model_validate(student)
    student_crud.delete_student(db, student)
    await record_activity("student_deleted", result)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
