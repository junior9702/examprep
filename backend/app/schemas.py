from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = None
    password: str = Field(min_length=8, max_length=128)
    role: str = "student"

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class SchoolStudentLoginRequest(BaseModel):
    school_name: str = Field(min_length=2, max_length=200)
    admission_number: str = Field(min_length=1, max_length=40)

class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

class UserOut(BaseModel):
    id: int; full_name: str; email: EmailStr; phone: str | None; role: str
    must_change_password: bool = False
    model_config = ConfigDict(from_attributes=True)

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class CourseCreate(BaseModel):
    category: str; subject: str; title: str; description: str = ""; level: str = "General"

class CourseOut(BaseModel):
    id: int; category: str; subject: str; title: str; description: str; level: str; is_published: bool
    model_config = ConfigDict(from_attributes=True)

class LessonCreate(BaseModel):
    title: str; lesson_type: str = "notes"; body: str = ""; media_url: str | None = None; position: int = 0

class LessonOut(BaseModel):
    id: int; course_id: int; title: str; lesson_type: str; body: str; media_url: str | None; position: int
    model_config = ConfigDict(from_attributes=True)

class QuestionCreate(BaseModel):
    prompt: str; option_a: str; option_b: str; option_c: str; option_d: str
    answer: str = Field(pattern="^[ABCD]$"); explanation: str = ""; difficulty: str = "medium"

class QuizAnswer(BaseModel):
    question_id: int
    answer: str = Field(pattern="^[ABCD]$")

class QuizSubmit(BaseModel):
    course_id: int
    answers: list[QuizAnswer]

class ProgressUpdate(BaseModel):
    completed: bool

class AssignmentRubricItem(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    points: int = Field(ge=1, le=100)

class AssignmentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    instructions: str = Field(default="", max_length=10000)
    due_at: datetime | None = None
    class_ids: list[int] = Field(default_factory=list, max_length=100)
    rubric: list[AssignmentRubricItem] = Field(default_factory=list, max_length=20)

class SubmissionCreate(BaseModel):
    response: str
