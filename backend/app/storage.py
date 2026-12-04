"""Authenticated file uploads backed by a private Supabase Storage bucket."""
from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import quote

import httpx
import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models
from .config import settings
from .database import get_db
from .security import ALGORITHM

router = APIRouter(tags=["files"])
bearer = HTTPBearer(auto_error=False)

MAX_FILE_BYTES = 20 * 1024 * 1024
MIME_BY_SIGNATURE = {
    b"%PDF-": ("application/pdf", ".pdf"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
}


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[ALGORITHM])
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
        "purpose": item.purpose,
        "original_name": item.original_name,
        "content_type": item.content_type,
        "size_bytes": item.size_bytes,
        "course_id": item.course_id,
        "assignment_id": item.assignment_id,
        "created_at": item.created_at,
    }


def _can_access(item: models.FileAsset, user: models.User, db: Session) -> bool:
    if user.role == "administrator" or item.uploader_id == user.id:
        return True
    if item.purpose == "study_material":
        if item.course_id is None:
            return True
        course = db.get(models.Course, item.course_id)
        return bool(course and (course.is_published or course.created_by == user.id))
    if item.assignment_id is not None:
        assignment = db.get(models.Assignment, item.assignment_id)
        if not assignment:
            return False
        if user.role in {"teacher", "administrator"}:
            return user.role == "administrator" or assignment.teacher_id == user.id
        uploader = db.get(models.User, item.uploader_id)
        # Students can see teacher-provided assignment files, but not other students' uploads.
        return bool(user.role == "student" and uploader and uploader.role in {"teacher", "administrator"})
    return False


@router.post("/api/files/upload", status_code=201)
async def upload_file(
    file: UploadFile = File(...),
    purpose: str = Form(...),
    assignment_id: int | None = Form(default=None),
    course_id: int | None = Form(default=None),
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    if purpose not in {"study_material", "assignment_attachment"}:
        raise HTTPException(400, "purpose must be study_material or assignment_attachment")

    if purpose == "study_material":
        if user.role not in {"teacher", "administrator"}:
            raise HTTPException(403, "Only teachers and administrators can upload study materials")
        if assignment_id is not None:
            raise HTTPException(400, "Study materials cannot be linked to an assignment")
        if course_id is not None:
            course = db.get(models.Course, course_id)
            if not course:
                raise HTTPException(404, "Course not found")
            if user.role == "teacher" and course.created_by != user.id:
                raise HTTPException(403, "You can only add materials to your own courses")
    else:
        if user.role not in {"student", "teacher", "administrator"}:
            raise HTTPException(403, "Your account cannot upload assignment attachments")
        if assignment_id is None:
            raise HTTPException(400, "assignment_id is required for assignment attachments")
        assignment = db.get(models.Assignment, assignment_id)
        if not assignment:
            raise HTTPException(404, "Assignment not found")
        if user.role == "teacher" and assignment.teacher_id != user.id:
            raise HTTPException(403, "You can only attach files to your own assignments")

    original_name = Path(file.filename or "upload").name[:255]
    extension = Path(original_name).suffix.lower()
    if extension not in {".pdf", ".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(415, "Only PDF, JPG, PNG and WEBP files are supported")

    data = await file.read(MAX_FILE_BYTES + 1)
    if not data:
        raise HTTPException(400, "The selected file is empty")
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Files must be 20 MB or smaller")

    detected = None
    for signature, details in MIME_BY_SIGNATURE.items():
        if data.startswith(signature):
            detected = details
            break
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        detected = ("image/webp", ".webp")
    if detected is None:
        raise HTTPException(415, "The file content is not a supported PDF or image")
    content_type, canonical_extension = detected
    if extension not in {canonical_extension, ".jpeg" if canonical_extension == ".jpg" else canonical_extension}:
        raise HTTPException(415, "The file extension does not match its content")

    base, key, bucket = _storage_config()
    object_path = f"{purpose}/{user.id}/{uuid.uuid4().hex}{canonical_extension}"
    url = f"{base}/storage/v1/object/{quote(bucket, safe='')}/{quote(object_path, safe='/')}"
    headers = _headers(key) | {"Content-Type": content_type, "x-upsert": "false"}

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(url, content=data, headers=headers)
        if response.status_code not in {200, 201}:
            raise HTTPException(502, "Supabase Storage rejected the upload")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not connect to Supabase Storage")

    item = models.FileAsset(
        uploader_id=user.id,
        purpose=purpose,
        original_name=original_name,
        storage_path=object_path,
        content_type=content_type,
        size_bytes=len(data),
        course_id=course_id,
        assignment_id=assignment_id,
    )
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
    except Exception:
        db.rollback()
        # Best-effort cleanup if the metadata insert fails.
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                await client.delete(url, headers=_headers(key))
        except httpx.HTTPError:
            pass
        raise HTTPException(500, "The file uploaded but its record could not be saved")
    return _file_json(item)


@router.get("/api/files")
def list_files(
    purpose: str | None = None,
    course_id: int | None = None,
    assignment_id: int | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    query = select(models.FileAsset).order_by(models.FileAsset.created_at.desc())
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
    path = quote(item.storage_path, safe="/")
    url = f"{base}/storage/v1/object/sign/{quote(bucket, safe='')}/{path}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                url,
                json={"expiresIn": 600},
                headers=_headers(key),
            )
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
