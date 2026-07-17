from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StudentBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    program: str = Field(default="CT-200", min_length=1, max_length=100)


class StudentCreate(StudentBase):
    pass


class StudentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    program: str | None = Field(default=None, min_length=1, max_length=100)


class StudentRead(StudentBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
