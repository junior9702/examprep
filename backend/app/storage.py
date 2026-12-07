"""Authenticated file metadata and signed direct uploads to private Supabase Storage."""
from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .config import settings
from .database import get_db
from .security import decode_access_token

router = APIRouter(tags=["files"])
bearer = HTTPBearer(auto_error=False)
MAX_FILE_BYTES = 20 * 1024 * 1024
ALLOWED_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    return user


def _storage_config() -> tuple[str, str, str]:
    base = settings.supabase_url.strip().rstrip("/")
    key = settings.supabase_secret_key.strip()
    bucket = settings.supabase_storage_bucket.strip()
    if not base or not key or not bucket:
        raise HTTPException(503, "Supabase Storage is not configured on the server")
    return base, key, bucket


def _headers(key: str) -> dict[str, str]:
    return {"apikey": key, "Authorization": f"Bearer {key}"}


def _file_json(item: models.FileAsset) -> dict:
    return {
        "id": item.id,
        "uploader_id": item.uploader_id,
        "purpose": item.purpose,
        "original_name": item.original_name,
        "content_type": item.content_type,
        "size_bytes": item.size_bytes,
        "course_id": item.course_id,
        "assignment_id": item.assignment_id,
        "school_id": item.school_id,
        "created_at": item.created_at,
    }


def _user_school_ids(user: models.User, db: Session) -> set[int]:
    if user.role == "school_admin":
        return set(db.scalars(select(models.SchoolAdminMembership.school_id).where(
            models.SchoolAdminMembership.user_id == user.id,
            models.SchoolAdminMembership.is_active.is_(True))).all())
    if user.role == "teacher":
        return set(db.scalars(select(models.SchoolStaffProfile.school_id).where(
            models.SchoolStaffProfile.user_id == user.id,
            models.SchoolStaffProfile.is_active.is_(True))).all())
    if user.role == "student":
        return set(db.scalars(select(models.SchoolClass.school_id).join(
            models.SchoolEnrollment, models.SchoolEnrollment.class_id == models.SchoolClass.id
        ).where(models.SchoolEnrollment.student_id == user.id)).all())
    if user.role == "parent":
        return set(db.scalars(select(models.SchoolClass.school_id).join(
            models.SchoolEnrollment, models.SchoolEnrollment.class_id == models.SchoolClass.id
        ).join(models.ParentStudentLink, models.ParentStudentLink.student_id == models.SchoolEnrollment.student_id
        ).where(models.ParentStudentLink.parent_id == user.id)).all())
    return set()


def _validate_context(
    user: models.User,
    purpose: str,
    course_id: int | None,
    assignment_id: int | None,
    school_id: int | None,
    db: Session,
) -> None:
    if purpose == "study_material":
        if user.role not in {"teacher", "administrator", "school_admin", "guest"}:
            raise HTTPException(403, "Your account cannot upload study materials")
        if assignment_id is not None:
            raise HTTPException(400, "Study materials cannot be linked to an assignment")
        if user.role == "guest":
            if course_id is not None or school_id is not None:
                raise HTTPException(403, "Guest uploads belong only to your private guest workspace")
        elif user.role == "school_admin":
            if school_id is None or school_id not in _user_school_ids(user, db):
                raise HTTPException(403, "Choose a school linked to your administrator account")
        elif user.role == "teacher":
            allowed = _user_school_ids(user, db)
            if school_id is not None and school_id not in allowed:
                raise HTTPException(403, "You can only upload to a school where you are assigned")
            if course_id is not None:
                course = db.get(models.Course, course_id)
                if not course or course.created_by != user.id:
                    raise HTTPException(403, "You can only add materials to your own courses")
        elif school_id is not None:
            raise HTTPException(403, "Platform-wide uploads cannot be assigned to a school's private workspace")
        if course_id is not None and not db.get(models.Course, course_id):
            raise HTTPException(404, "Course not found")
    elif purpose == "assignment_attachment":
        if user.role not in {"student", "teacher", "administrator"}:
            raise HTTPException(403, "Your account cannot upload assignment attachments")
        if assignment_id is None:
            raise HTTPException(400, "assignment_id is required for assignment attachments")
        assignment = db.get(models.Assignment, assignment_id)
        if not assignment:
            raise HTTPException(404, "Assignment not found")
        if course_id is not None:
            raise HTTPException(400, "Assignment attachments cannot be linked to a course")
        if user.role == "teacher" and assignment.teacher_id != user.id:
            raise HTTPException(403, "You can only attach files to your own assignments")
    elif purpose == "student_document":
        if user.role != "administrator":
            raise HTTPException(403, "Only administrators can upload learner records")
        if course_id is not None or assignment_id is not None:
            raise HTTPException(400, "Learner documents cannot be linked to courses or assignments")
    else:
        raise HTTPException(400, "purpose must be study_material, assignment_attachment or student_document")


def _can_access(item: models.FileAsset, user: models.User, db: Session) -> bool:
    if not item.is_uploaded:
        return False
    if item.uploader_id == user.id:
        return True
    if item.purpose == "study_material":
        uploader = db.get(models.User, item.uploader_id)
        if uploader and uploader.role == "guest":
            return False
        if item.school_id is not None:
            return item.school_id in _user_school_ids(user, db) and user.role != "administrator"
        if item.course_id is None:
            return False
        # Only platform-authored published resources are global. Legacy teacher/school
        # uploads without a school_id remain private to their uploader.
        if not uploader or uploader.role != "administrator":
            return False
        course = db.get(models.Course, item.course_id)
        return bool(course and course.is_published and user.role not in {"guest", "administrator"})
    if item.assignment_id is not None:
        assignment = db.get(models.Assignment, item.assignment_id)
        if not assignment:
            return False
        if user.role == "teacher":
            return assignment.teacher_id == user.id
        uploader = db.get(models.User, item.uploader_id)
        # Students can see teacher-provided assignment files, but not other students' uploads.
        return bool(user.role == "student" and uploader and uploader.role in {"teacher", "administrator"})
    return False


class CreateUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    size_bytes: int = Field(gt=0, le=MAX_FILE_BYTES)
    purpose: str
    course_id: int | None = None
    assignment_id: int | None = None
    school_id: int | None = None


@router.post("/api/files/create-upload", status_code=201)
async def create_upload(
    data: CreateUploadRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    _validate_context(user, data.purpose, data.course_id, data.assignment_id, data.school_id, db)
    resolved_school_id = data.school_id
    if data.purpose == "study_material" and user.role == "teacher" and resolved_school_id is None:
        memberships = _user_school_ids(user, db)
        if len(memberships) == 1:
            resolved_school_id = next(iter(memberships))
        elif len(memberships) > 1:
            raise HTTPException(400, "Select the school workspace for this upload")
    original_name = Path(data.filename).name[:255]
    extension = Path(original_name).suffix.lower()
    expected_type = ALLOWED_TYPES.get(extension)
    if not expected_type or data.content_type.lower() != expected_type:
        raise HTTPException(415, "Only matching PDF, JPG, PNG and WEBP files are supported")

    base, key, bucket = _storage_config()
    object_path = f"{data.purpose}/{user.id}/{uuid.uuid4().hex}{extension}"
    encoded_path = quote(object_path, safe="/")
    endpoint = f"{base}/storage/v1/object/upload/sign/{quote(bucket, safe='')}/{encoded_path}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            # Match Supabase Storage's REST client request shape.
            response = await client.post(endpoint, json={}, headers=_headers(key))
        if response.status_code not in {200, 201}:
            try:
                error_payload = response.json()
            except ValueError:
                error_payload = {}
            reason = ""
            if isinstance(error_payload, dict):
                reason = str(
                    error_payload.get("message")
                    or error_payload.get("error_description")
                    or error_payload.get("error")
                    or ""
                ).strip()
            detail = f"Supabase rejected the upload-link request (HTTP {response.status_code})"
            if reason:
                detail += f": {reason[:240]}"
            raise HTTPException(502, detail)

        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}

        # The Storage REST API returns a URL with the token in its query string.
        # Some compatible responses return signedURL/signedUrl and token separately.
        raw_url = payload.get("url") or payload.get("signedURL") or payload.get("signedUrl")
        token = payload.get("token")
        if raw_url:
            raw_url = str(raw_url)
            parsed_url = urlparse(raw_url)
            if not token:
                token = (parse_qs(parsed_url.query).get("token") or [None])[0]
            if parsed_url.scheme and parsed_url.netloc:
                upload_url = raw_url
            elif raw_url.startswith("/storage/v1/"):
                upload_url = base + raw_url
            elif raw_url.startswith("/"):
                upload_url = base + "/storage/v1" + raw_url
            else:
                upload_url = base + "/storage/v1/" + raw_url.lstrip("/")
        elif token:
            upload_url = endpoint + "?token=" + quote(str(token), safe="")
        else:
            raise HTTPException(502, "Supabase did not return a signed upload URL or token")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not connect to Supabase Storage")

    item = models.FileAsset(
        uploader_id=user.id,
        purpose=data.purpose,
        original_name=original_name,
        storage_path=object_path,
        content_type=expected_type,
        size_bytes=data.size_bytes,
        course_id=data.course_id,
        assignment_id=data.assignment_id,
        school_id=resolved_school_id,
        is_uploaded=False,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "file_id": item.id,
        "storage_path": object_path,
        "upload_url": upload_url,
        "upload_token": token,
        "expires_in": 7200,
    }


@router.post("/api/files/{file_id}/complete")
async def complete_upload(
    file_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    item = db.get(models.FileAsset, file_id)
    if not item or item.uploader_id != user.id:
        raise HTTPException(404, "Pending upload not found")
    if item.is_uploaded:
        return _file_json(item)

    base, key, bucket = _storage_config()
    url = f"{base}/storage/v1/object/{quote(bucket, safe='')}/{quote(item.storage_path, safe='/')}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.head(url, headers=_headers(key))
        if response.status_code != 200:
            raise HTTPException(409, "The file has not finished uploading")
        remote_size = response.headers.get("content-length")
        if remote_size and int(remote_size) != item.size_bytes:
            raise HTTPException(409, "Uploaded file size does not match the selected file")
        remote_type = response.headers.get("content-type", "").split(";")[0].lower()
        if remote_type and remote_type != item.content_type:
            raise HTTPException(409, "Uploaded file type does not match the selected file")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not verify the uploaded file in Supabase Storage")

    item.is_uploaded = True
    db.commit()
    db.refresh(item)
    return _file_json(item)


@router.get("/api/files")
def list_files(
    purpose: str | None = None,
    course_id: int | None = None,
    assignment_id: int | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    query = select(models.FileAsset).where(models.FileAsset.is_uploaded.is_(True)).order_by(models.FileAsset.created_at.desc())
    if purpose:
        query = query.where(models.FileAsset.purpose == purpose)
    if course_id is not None:
        query = query.where(models.FileAsset.course_id == course_id)
    if assignment_id is not None:
        query = query.where(models.FileAsset.assignment_id == assignment_id)
    return [_file_json(item) for item in db.scalars(query).all() if _can_access(item, user, db)]


@router.get("/api/files/{file_id}/signed-url")
async def file_signed_url(
    file_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    item = db.get(models.FileAsset, file_id)
    if not item or not _can_access(item, user, db):
        raise HTTPException(404, "File not found")
    base, key, bucket = _storage_config()
    url = f"{base}/storage/v1/object/sign/{quote(bucket, safe='')}/{quote(item.storage_path, safe='/')}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(url, json={"expiresIn": 600}, headers=_headers(key))
        if response.status_code not in {200, 201}:
            raise HTTPException(502, "Could not create a secure download link")
        payload = response.json()
        signed = payload.get("signedURL") or payload.get("signedUrl")
        if not signed:
            raise HTTPException(502, "Supabase did not return a download link")
        if signed.startswith("/storage/v1/"):
            signed = base + signed
        elif signed.startswith("/"):
            signed = base + "/storage/v1" + signed
        return {"url": signed, "expires_in": 600, "file": _file_json(item)}
    except httpx.HTTPError:
        raise HTTPException(502, "Could not connect to Supabase Storage")
