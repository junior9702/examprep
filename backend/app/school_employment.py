from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import get_db
from . import models
from .security import decode_access_token

router = APIRouter()
bearer = HTTPBearer(auto_error=False)
DOCUMENT_TYPES = ("national_id", "kra_pin", "academic_certificates", "professional_registration", "good_conduct", "bank_details", "emergency_contact", "signed_contract")
EMPLOYMENT_TYPES = ("permanent", "contract", "part_time", "intern", "volunteer")


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        uid = int(decode_access_token(credentials.credentials)["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(models.User, uid)
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    return user


def school_access(school_id: int, user: models.User, db: Session):
    school = db.get(models.School, school_id)
    if not school or not school.is_active:
        raise HTTPException(404, "Active school not found")
    if user.role == "administrator":
        return school
    if user.role == "school_admin" and db.scalar(select(models.SchoolAdminMembership.id).where(
        models.SchoolAdminMembership.school_id == school_id,
        models.SchoolAdminMembership.user_id == user.id,
        models.SchoolAdminMembership.is_active.is_(True))):
        return school
    raise HTTPException(403, "You do not have access to this school's employment workspace")


def audit(db, school_id, actor_id, entity_type, entity_id, action, details=""):
    db.add(models.StaffHRAuditEvent(school_id=school_id, actor_id=actor_id,
        entity_type=entity_type, entity_id=entity_id, action=action, details=details[:1500]))


def staff_row(db, school_id, staff_id):
    row = db.scalar(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.id == staff_id, models.SchoolStaffProfile.school_id == school_id))
    if not row:
        raise HTTPException(404, "Staff profile not found")
    return row


class VacancyCreate(BaseModel):
    title: str = Field(min_length=2, max_length=140)
    department: str = Field(default="", max_length=100)
    employment_type: str = Field(default="permanent", pattern="^(permanent|contract|part_time|intern|volunteer)$")
    description: str = Field(min_length=10, max_length=10000)
    requirements: str = Field(default="", max_length=10000)
    closing_date: date | None = None


class VacancyStatus(BaseModel):
    status: str = Field(pattern="^(open|closed|filled|cancelled)$")


class ApplicationCreate(BaseModel):
    phone: str = Field(default="", max_length=32)
    qualifications: str = Field(default="", max_length=5000)
    experience: str = Field(default="", max_length=5000)
    cover_letter: str = Field(default="", max_length=8000)


class ApplicationReview(BaseModel):
    status: str = Field(pattern="^(shortlisted|interview|offered|rejected|withdrawn)$")
    decision_note: str = Field(default="", max_length=1200)


class OnboardingDocumentUpdate(BaseModel):
    status: str = Field(pattern="^(pending|received|verified|rejected)$")
    document_name: str = Field(default="", max_length=180)
    notes: str = Field(default="", max_length=1000)


class ContractCreate(BaseModel):
    contract_type: str = Field(default="permanent", pattern="^(permanent|contract|part_time|intern|volunteer)$")
    start_date: date
    end_date: date | None = None
    terms_summary: str = Field(default="", max_length=10000)
    document_name: str = Field(default="", max_length=180)

    @model_validator(mode="after")
    def dates_valid(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("Contract end date must be on or after its start date")
        return self


class ContractStatus(BaseModel):
    status: str = Field(pattern="^(issued|active|completed|terminated|cancelled)$")


class DisciplinaryCreate(BaseModel):
    incident_date: date
    category: str = Field(min_length=2, max_length=60)
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    allegation: str = Field(min_length=10, max_length=10000)
    hearing_date: date | None = None


class DisciplinaryUpdate(BaseModel):
    employee_response: str = Field(default="", max_length=10000)
    hearing_date: date | None = None
    outcome: str = Field(default="", max_length=10000)
    action_taken: str = Field(default="", max_length=500)
    status: str = Field(pattern="^(open|hearing|resolved|closed)$")


@router.get("/api/schools/{school_id}/careers")
def public_vacancies(school_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    rows = db.scalars(select(models.SchoolJobVacancy).where(
        models.SchoolJobVacancy.school_id == school_id,
        models.SchoolJobVacancy.status == "open").order_by(models.SchoolJobVacancy.created_at.desc())).all()
    return [vacancy_json(x) for x in rows]


def vacancy_json(x):
    return {"id": x.id, "school_id": x.school_id, "title": x.title, "department": x.department,
        "employment_type": x.employment_type, "description": x.description, "requirements": x.requirements,
        "closing_date": x.closing_date, "status": x.status, "created_at": x.created_at}


@router.post("/api/admin/schools/{school_id}/recruitment/vacancies", status_code=201)
def create_vacancy(school_id: int, data: VacancyCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    row = models.SchoolJobVacancy(school_id=school_id, title=data.title.strip(), department=data.department.strip(),
        employment_type=data.employment_type, description=data.description.strip(), requirements=data.requirements.strip(),
        closing_date=data.closing_date, created_by=user.id)
    db.add(row); db.flush(); audit(db, school_id, user.id, "vacancy", row.id, "created", row.title)
    db.commit(); db.refresh(row)
    return vacancy_json(row)


@router.get("/api/admin/schools/{school_id}/recruitment/vacancies")
def list_vacancies(school_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    return [vacancy_json(x) for x in db.scalars(select(models.SchoolJobVacancy).where(
        models.SchoolJobVacancy.school_id == school_id).order_by(models.SchoolJobVacancy.created_at.desc())).all()]


@router.patch("/api/admin/schools/{school_id}/recruitment/vacancies/{vacancy_id}")
def update_vacancy(school_id: int, vacancy_id: int, data: VacancyStatus, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    row = db.scalar(select(models.SchoolJobVacancy).where(models.SchoolJobVacancy.id == vacancy_id,
        models.SchoolJobVacancy.school_id == school_id))
    if not row: raise HTTPException(404, "Vacancy not found")
    row.status = data.status
    audit(db, school_id, user.id, "vacancy", row.id, data.status)
    db.commit(); db.refresh(row)
    return vacancy_json(row)


@router.post("/api/schools/{school_id}/careers/{vacancy_id}/applications", status_code=201)
def apply_for_vacancy(school_id: int, vacancy_id: int, data: ApplicationCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    row = db.scalar(select(models.SchoolJobVacancy).where(models.SchoolJobVacancy.id == vacancy_id,
        models.SchoolJobVacancy.school_id == school_id, models.SchoolJobVacancy.status == "open"))
    if not row or (row.closing_date and row.closing_date < date.today()):
        raise HTTPException(404, "This vacancy is not accepting applications")
    existing = db.scalar(select(models.SchoolJobApplication.id).where(
        models.SchoolJobApplication.vacancy_id == vacancy_id,
        models.SchoolJobApplication.applicant_user_id == user.id))
    if existing: raise HTTPException(409, "You have already applied for this vacancy")
    application = models.SchoolJobApplication(school_id=school_id, vacancy_id=vacancy_id,
        applicant_user_id=user.id, phone=data.phone.strip(), qualifications=data.qualifications.strip(),
        experience=data.experience.strip(), cover_letter=data.cover_letter.strip())
    db.add(application); db.commit(); db.refresh(application)
    return {"id": application.id, "status": application.status, "vacancy_id": vacancy_id}


def application_json(x, db):
    applicant = db.get(models.User, x.applicant_user_id)
    vacancy = db.get(models.SchoolJobVacancy, x.vacancy_id)
    return {"id": x.id, "vacancy_id": x.vacancy_id, "vacancy_title": vacancy.title if vacancy else "",
        "applicant_user_id": x.applicant_user_id, "applicant_name": applicant.full_name if applicant else "",
        "email": applicant.email if applicant else "", "phone": x.phone, "qualifications": x.qualifications,
        "experience": x.experience, "cover_letter": x.cover_letter, "status": x.status,
        "decision_note": x.decision_note, "created_at": x.created_at}


@router.get("/api/admin/schools/{school_id}/recruitment/applications")
def list_applications(school_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    rows = db.scalars(select(models.SchoolJobApplication).where(
        models.SchoolJobApplication.school_id == school_id).order_by(models.SchoolJobApplication.created_at.desc()).limit(500)).all()
    return [application_json(x, db) for x in rows]


@router.patch("/api/admin/schools/{school_id}/recruitment/applications/{application_id}")
def review_application(school_id: int, application_id: int, data: ApplicationReview, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    row = db.scalar(select(models.SchoolJobApplication).where(
        models.SchoolJobApplication.id == application_id, models.SchoolJobApplication.school_id == school_id))
    if not row: raise HTTPException(404, "Application not found")
    if row.status in ("hired", "rejected", "withdrawn"):
        raise HTTPException(409, "This application is already finalised")
    row.status = data.status; row.decision_note = data.decision_note.strip()
    row.reviewed_by = user.id; row.reviewed_at = datetime.now(timezone.utc)
    audit(db, school_id, user.id, "job_application", row.id, data.status, row.decision_note)
    db.commit(); db.refresh(row)
    return application_json(row, db)


@router.post("/api/admin/schools/{school_id}/recruitment/applications/{application_id}/onboard", status_code=201)
def onboard_candidate(school_id: int, application_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    application = db.scalar(select(models.SchoolJobApplication).where(
        models.SchoolJobApplication.id == application_id, models.SchoolJobApplication.school_id == school_id))
    if not application: raise HTTPException(404, "Application not found")
    if application.status != "offered": raise HTTPException(409, "Only candidates with an offer can be onboarded")
    account = db.get(models.User, application.applicant_user_id)
    if not account or account.role != "teacher" or not account.is_active:
        raise HTTPException(422, "Candidate must have an active teacher account before onboarding")
    profile = db.scalar(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.school_id == school_id, models.SchoolStaffProfile.user_id == account.id))
    if profile: raise HTTPException(409, "Candidate already has a staff profile at this school")
    vacancy = db.get(models.SchoolJobVacancy, application.vacancy_id)
    profile = models.SchoolStaffProfile(school_id=school_id, user_id=account.id,
        staff_number="", job_title=vacancy.title if vacancy else "Staff member",
        department=vacancy.department if vacancy else "", employment_type=vacancy.employment_type if vacancy else "permanent",
        start_date=date.today(), created_by=user.id)
    db.add(profile); db.flush()
    for kind in DOCUMENT_TYPES:
        db.add(models.StaffOnboardingDocument(school_id=school_id, staff_profile_id=profile.id, document_type=kind))
    application.status = "hired"
    audit(db, school_id, user.id, "staff_profile", profile.id, "onboarded", f"Application {application.id}; default document checklist created")
    db.commit(); db.refresh(profile)
    return {"staff_profile_id": profile.id, "application_id": application.id, "document_checklist": list(DOCUMENT_TYPES)}


@router.get("/api/admin/schools/{school_id}/onboarding")
def list_onboarding(school_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    profiles = db.scalars(select(models.SchoolStaffProfile).where(
        models.SchoolStaffProfile.school_id == school_id).order_by(models.SchoolStaffProfile.created_at.desc()).limit(500)).all()
    result=[]
    for p in profiles:
        account=db.get(models.User,p.user_id)
        docs=db.scalars(select(models.StaffOnboardingDocument).where(
            models.StaffOnboardingDocument.staff_profile_id==p.id).order_by(models.StaffOnboardingDocument.document_type)).all()
        result.append({"staff_profile_id":p.id,"staff_name":account.full_name if account else "",
            "documents":[{"id":d.id,"document_type":d.document_type,"status":d.status,
                "document_name":d.document_name,"notes":d.notes,"verified_at":d.verified_at} for d in docs]})
    return result


@router.patch("/api/admin/schools/{school_id}/onboarding/{document_id}")
def update_onboarding_document(school_id: int, document_id: int, data: OnboardingDocumentUpdate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id, user, db)
    row=db.scalar(select(models.StaffOnboardingDocument).where(
        models.StaffOnboardingDocument.id==document_id,models.StaffOnboardingDocument.school_id==school_id))
    if not row: raise HTTPException(404,"Onboarding document record not found")
    row.status=data.status; row.document_name=data.document_name.strip(); row.notes=data.notes.strip()
    row.verified_by=user.id if data.status=="verified" else None
    row.verified_at=datetime.now(timezone.utc) if data.status=="verified" else None
    audit(db,school_id,user.id,"onboarding_document",row.id,data.status,row.document_name)
    db.commit(); db.refresh(row)
    return {"id":row.id,"status":row.status,"document_name":row.document_name,"verified_at":row.verified_at}


def contract_json(x, db):
    p=db.get(models.SchoolStaffProfile,x.staff_profile_id); u=db.get(models.User,p.user_id) if p else None
    return {"id":x.id,"staff_profile_id":x.staff_profile_id,"staff_name":u.full_name if u else "",
        "contract_type":x.contract_type,"start_date":x.start_date,"end_date":x.end_date,
        "status":x.status,"terms_summary":x.terms_summary,"document_name":x.document_name,
        "issued_at":x.issued_at,"created_at":x.created_at}


@router.get("/api/admin/schools/{school_id}/contracts")
def list_contracts(school_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id,user,db)
    rows=db.scalars(select(models.StaffEmploymentContract).where(
        models.StaffEmploymentContract.school_id==school_id).order_by(models.StaffEmploymentContract.created_at.desc()).limit(500)).all()
    return [contract_json(x,db) for x in rows]


@router.post("/api/admin/schools/{school_id}/contracts",status_code=201)
def create_contract(school_id: int,data: ContractCreate,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db)
    staff_id=int(db.execute(select(models.SchoolStaffProfile.id).where(
        models.SchoolStaffProfile.school_id==school_id,
        models.SchoolStaffProfile.id==int(data.__dict__.get("staff_profile_id",0) or 0))).scalar_one_or_none() or 0)
    # staff_profile_id is supplied separately as a query parameter to keep the contract body focused.
    raise HTTPException(422,"Use the staff_profile_id query parameter")


@router.post("/api/admin/schools/{school_id}/staff/{staff_id}/contracts",status_code=201)
def add_contract(school_id: int,staff_id: int,data: ContractCreate,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db); staff_row(db,school_id,staff_id)
    row=models.StaffEmploymentContract(school_id=school_id,staff_profile_id=staff_id,
        contract_type=data.contract_type,start_date=data.start_date,end_date=data.end_date,
        terms_summary=data.terms_summary.strip(),document_name=data.document_name.strip(),issued_by=user.id)
    db.add(row); db.flush(); audit(db,school_id,user.id,"employment_contract",row.id,"created",data.contract_type)
    db.commit(); db.refresh(row); return contract_json(row,db)


@router.patch("/api/admin/schools/{school_id}/contracts/{contract_id}")
def update_contract_status(school_id: int,contract_id: int,data: ContractStatus,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db)
    row=db.scalar(select(models.StaffEmploymentContract).where(
        models.StaffEmploymentContract.id==contract_id,models.StaffEmploymentContract.school_id==school_id))
    if not row: raise HTTPException(404,"Contract not found")
    if row.status in ("completed","terminated","cancelled"): raise HTTPException(409,"Finalised contracts cannot be changed")
    row.status=data.status
    row.issued_at=datetime.now(timezone.utc) if data.status in ("issued","active") and not row.issued_at else row.issued_at
    audit(db,school_id,user.id,"employment_contract",row.id,data.status)
    db.commit(); db.refresh(row); return contract_json(row,db)


@router.get("/api/admin/schools/{school_id}/disciplinary-cases")
def list_disciplinary_cases(school_id: int,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db)
    rows=db.scalars(select(models.StaffDisciplinaryCase).where(
        models.StaffDisciplinaryCase.school_id==school_id).order_by(models.StaffDisciplinaryCase.created_at.desc()).limit(300)).all()
    result=[]
    for x in rows:
        p=db.get(models.SchoolStaffProfile,x.staff_profile_id); u=db.get(models.User,p.user_id) if p else None
        result.append({"id":x.id,"staff_profile_id":x.staff_profile_id,"staff_name":u.full_name if u else "",
            "incident_date":x.incident_date,"category":x.category,"severity":x.severity,"allegation":x.allegation,
            "employee_response":x.employee_response,"hearing_date":x.hearing_date,"outcome":x.outcome,
            "action_taken":x.action_taken,"status":x.status,"created_at":x.created_at})
    return result


@router.post("/api/admin/schools/{school_id}/disciplinary-cases",status_code=201)
def create_disciplinary_case(school_id: int,data: DisciplinaryCreate,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db)
    raise HTTPException(422,"Use the staff-specific disciplinary case endpoint")


@router.post("/api/admin/schools/{school_id}/staff/{staff_id}/disciplinary-cases",status_code=201)
def add_disciplinary_case(school_id: int,staff_id: int,data: DisciplinaryCreate,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db); staff_row(db,school_id,staff_id)
    row=models.StaffDisciplinaryCase(school_id=school_id,staff_profile_id=staff_id,
        incident_date=data.incident_date,category=data.category.strip(),severity=data.severity,
        allegation=data.allegation.strip(),hearing_date=data.hearing_date,created_by=user.id)
    db.add(row); db.flush(); audit(db,school_id,user.id,"disciplinary_case",row.id,"opened",data.category)
    db.commit(); db.refresh(row); return {"id":row.id,"status":row.status}


@router.patch("/api/admin/schools/{school_id}/disciplinary-cases/{case_id}")
def update_disciplinary_case(school_id: int,case_id: int,data: DisciplinaryUpdate,db: Session=Depends(get_db),user: models.User=Depends(current_user)):
    school_access(school_id,user,db)
    row=db.scalar(select(models.StaffDisciplinaryCase).where(
        models.StaffDisciplinaryCase.id==case_id,models.StaffDisciplinaryCase.school_id==school_id))
    if not row: raise HTTPException(404,"Disciplinary case not found")
    if row.status in ("resolved","closed"): raise HTTPException(409,"Resolved cases cannot be changed")
    row.employee_response=data.employee_response.strip(); row.hearing_date=data.hearing_date
    row.outcome=data.outcome.strip(); row.action_taken=data.action_taken.strip(); row.status=data.status
    if data.status in ("resolved","closed"): row.resolved_at=datetime.now(timezone.utc)
    audit(db,school_id,user.id,"disciplinary_case",row.id,data.status,"Case record updated")
    db.commit(); db.refresh(row); return {"id":row.id,"status":row.status,"resolved_at":row.resolved_at}
