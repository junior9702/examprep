from calendar import monthrange
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .database import get_db
from . import models
from .security import decode_access_token

router = APIRouter()
bearer = HTTPBearer(auto_error=False)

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
    raise HTTPException(403, "You do not have access to this school's payroll")

def staff_name(db, profile_id):
    profile = db.get(models.SchoolStaffProfile, profile_id)
    account = db.get(models.User, profile.user_id) if profile else None
    return account.full_name if account else "Staff member"

def audit(db, school_id, actor_id, entity_id, action, details=""):
    db.add(models.StaffHRAuditEvent(school_id=school_id, actor_id=actor_id,
        entity_type="payroll", entity_id=entity_id, action=action, details=details[:1500]))

def item_json(row, db):
    return {"id": row.id, "staff_profile_id": row.staff_profile_id, "staff_name": staff_name(db, row.staff_profile_id),
        "basic_salary_kes": row.basic_salary_kes, "allowances_kes": row.allowances_kes,
        "deductions_kes": row.deductions_kes, "gross_pay_kes": row.gross_pay_kes,
        "net_pay_kes": row.net_pay_kes, "adjustment_note": row.adjustment_note}

def run_json(row, db, include_items=True):
    result = {"id": row.id, "school_id": row.school_id, "period_year": row.period_year,
        "period_month": row.period_month, "period_label": date(row.period_year,row.period_month,1).strftime("%B %Y"),
        "status": row.status, "staff_count": row.staff_count, "gross_total_kes": row.gross_total_kes,
        "deductions_total_kes": row.deductions_total_kes, "net_total_kes": row.net_total_kes,
        "created_at": row.created_at, "approved_at": row.approved_at}
    if include_items:
        items = db.scalars(select(models.SchoolPayrollItem).where(models.SchoolPayrollItem.payroll_run_id == row.id).order_by(models.SchoolPayrollItem.id)).all()
        result["payslips"] = [item_json(x, db) for x in items]
    return result

class SalaryInput(BaseModel):
    basic_salary_kes: int = Field(ge=0, le=100_000_000)
    recurring_allowances_kes: int = Field(default=0, ge=0, le=100_000_000)
    recurring_deductions_kes: int = Field(default=0, ge=0, le=100_000_000)
    effective_from: date
    is_active: bool = True
    notes: str = Field(default="", max_length=1000)

class PayrollRunInput(BaseModel):
    period_year: int = Field(ge=2020, le=2100)
    period_month: int = Field(ge=1, le=12)

@router.get("/api/admin/schools/{school_id}/payroll/salary-profiles")
def list_salary_profiles(school_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    school_access(school_id,user,db)
    rows=db.scalars(select(models.StaffSalaryProfile).where(models.StaffSalaryProfile.school_id==school_id).order_by(models.StaffSalaryProfile.is_active.desc(),models.StaffSalaryProfile.updated_at.desc())).all()
    return [{"id":x.id,"staff_profile_id":x.staff_profile_id,"staff_name":staff_name(db,x.staff_profile_id),
        "basic_salary_kes":x.basic_salary_kes,"recurring_allowances_kes":x.recurring_allowances_kes,
        "recurring_deductions_kes":x.recurring_deductions_kes,"effective_from":x.effective_from,
        "is_active":x.is_active,"notes":x.notes} for x in rows]

@router.put("/api/admin/schools/{school_id}/payroll/staff/{staff_profile_id}/salary")
def save_salary_profile(school_id:int,staff_profile_id:int,data:SalaryInput,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    staff=db.scalar(select(models.SchoolStaffProfile).where(models.SchoolStaffProfile.id==staff_profile_id,models.SchoolStaffProfile.school_id==school_id))
    if not staff: raise HTTPException(404,"Staff profile not found in this school")
    row=db.scalar(select(models.StaffSalaryProfile).where(models.StaffSalaryProfile.staff_profile_id==staff_profile_id))
    if row:
        row.basic_salary_kes=data.basic_salary_kes; row.recurring_allowances_kes=data.recurring_allowances_kes
        row.recurring_deductions_kes=data.recurring_deductions_kes; row.effective_from=data.effective_from
        row.is_active=data.is_active; row.notes=data.notes.strip(); action="salary_updated"
    else:
        row=models.StaffSalaryProfile(school_id=school_id,staff_profile_id=staff_profile_id,
            basic_salary_kes=data.basic_salary_kes,recurring_allowances_kes=data.recurring_allowances_kes,
            recurring_deductions_kes=data.recurring_deductions_kes,effective_from=data.effective_from,
            is_active=data.is_active,notes=data.notes.strip(),configured_by=user.id)
        db.add(row); action="salary_created"
    audit(db,school_id,user.id,staff_profile_id,action,"Salary profile saved; existing payroll snapshots are unchanged")
    db.commit(); db.refresh(row)
    return {"staff_profile_id":staff_profile_id,"staff_name":staff_name(db,staff_profile_id),
        "basic_salary_kes":row.basic_salary_kes,"recurring_allowances_kes":row.recurring_allowances_kes,
        "recurring_deductions_kes":row.recurring_deductions_kes,"effective_from":row.effective_from,
        "is_active":row.is_active,"notes":row.notes}

@router.post("/api/admin/schools/{school_id}/payroll/runs",status_code=201)
def create_payroll_run(school_id:int,data:PayrollRunInput,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    existing=db.scalar(select(models.SchoolPayrollRun).where(models.SchoolPayrollRun.school_id==school_id,
        models.SchoolPayrollRun.period_year==data.period_year,models.SchoolPayrollRun.period_month==data.period_month))
    if existing: raise HTTPException(409,"A payroll run already exists for this month")
    end=date(data.period_year,data.period_month,monthrange(data.period_year,data.period_month)[1])
    salaries=db.scalars(select(models.StaffSalaryProfile).join(models.SchoolStaffProfile,
        models.SchoolStaffProfile.id==models.StaffSalaryProfile.staff_profile_id).where(
        models.StaffSalaryProfile.school_id==school_id,models.StaffSalaryProfile.is_active.is_(True),
        models.StaffSalaryProfile.effective_from<=end,models.SchoolStaffProfile.is_active.is_(True))).all()
    if not salaries: raise HTTPException(422,"No active staff salary profiles are effective in this payroll month")
    run=models.SchoolPayrollRun(school_id=school_id,period_year=data.period_year,period_month=data.period_month,
        status="draft",staff_count=len(salaries),created_by=user.id)
    db.add(run); db.flush()
    gross_total=deductions_total=net_total=0
    for salary in salaries:
        gross=salary.basic_salary_kes+salary.recurring_allowances_kes
        deductions=salary.recurring_deductions_kes; net=gross-deductions
        if net<0: raise HTTPException(422,f"Deductions exceed gross pay for {staff_name(db,salary.staff_profile_id)}")
        db.add(models.SchoolPayrollItem(payroll_run_id=run.id,school_id=school_id,staff_profile_id=salary.staff_profile_id,
            basic_salary_kes=salary.basic_salary_kes,allowances_kes=salary.recurring_allowances_kes,
            deductions_kes=deductions,gross_pay_kes=gross,net_pay_kes=net))
        gross_total+=gross; deductions_total+=deductions; net_total+=net
    run.gross_total_kes=gross_total; run.deductions_total_kes=deductions_total; run.net_total_kes=net_total
    audit(db,school_id,user.id,run.id,"draft_created",f"{data.period_year}-{data.period_month:02d}; {len(salaries)} staff; KES {net_total} net")
    db.commit(); db.refresh(run)
    return run_json(run,db)

@router.get("/api/admin/schools/{school_id}/payroll/runs")
def list_payroll_runs(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    rows=db.scalars(select(models.SchoolPayrollRun).where(models.SchoolPayrollRun.school_id==school_id).order_by(models.SchoolPayrollRun.period_year.desc(),models.SchoolPayrollRun.period_month.desc()).limit(120)).all()
    return [run_json(x,db,False) for x in rows]

@router.get("/api/admin/schools/{school_id}/payroll/runs/{run_id}")
def get_payroll_run(school_id:int,run_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    row=db.scalar(select(models.SchoolPayrollRun).where(models.SchoolPayrollRun.id==run_id,models.SchoolPayrollRun.school_id==school_id))
    if not row: raise HTTPException(404,"Payroll run not found")
    return run_json(row,db)

@router.post("/api/admin/schools/{school_id}/payroll/runs/{run_id}/approve")
def approve_payroll_run(school_id:int,run_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    row=db.scalar(select(models.SchoolPayrollRun).where(models.SchoolPayrollRun.id==run_id,models.SchoolPayrollRun.school_id==school_id))
    if not row: raise HTTPException(404,"Payroll run not found")
    if row.status!="draft": raise HTTPException(409,"Only draft payroll runs can be approved")
    count=db.scalar(select(func.count()).select_from(models.SchoolPayrollItem).where(models.SchoolPayrollItem.payroll_run_id==row.id)) or 0
    if count!=row.staff_count or count==0: raise HTTPException(409,"Payroll snapshot is incomplete")
    row.status="approved"; row.approved_by=user.id; row.approved_at=datetime.now(timezone.utc)
    audit(db,school_id,user.id,row.id,"approved",f"Approved {row.period_year}-{row.period_month:02d}; KES {row.net_total_kes} net")
    db.commit(); db.refresh(row)
    return run_json(row,db)

@router.get("/api/staff/me/payslips")
def my_payslips(db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    profiles=db.scalars(select(models.SchoolStaffProfile).where(models.SchoolStaffProfile.user_id==user.id,models.SchoolStaffProfile.is_active.is_(True))).all()
    if not profiles: raise HTTPException(404,"No active staff profile is linked to your account")
    ids=[x.id for x in profiles]
    items=db.scalars(select(models.SchoolPayrollItem).join(models.SchoolPayrollRun,models.SchoolPayrollRun.id==models.SchoolPayrollItem.payroll_run_id).where(
        models.SchoolPayrollItem.staff_profile_id.in_(ids),models.SchoolPayrollRun.status=="approved").order_by(
        models.SchoolPayrollRun.period_year.desc(),models.SchoolPayrollRun.period_month.desc()).limit(120)).all()
    result=[]
    for item in items:
        run=db.get(models.SchoolPayrollRun,item.payroll_run_id); school=db.get(models.School,item.school_id)
        result.append({**item_json(item,db),"school_name":school.name if school else "",
            "period_year":run.period_year,"period_month":run.period_month,
            "period_label":date(run.period_year,run.period_month,1).strftime("%B %Y"),"approved_at":run.approved_at})
    return result

@router.get("/api/staff/me/payslips/{item_id}")
def get_my_payslip(item_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    profile_ids=db.scalars(select(models.SchoolStaffProfile.id).where(models.SchoolStaffProfile.user_id==user.id,models.SchoolStaffProfile.is_active.is_(True))).all()
    item=db.get(models.SchoolPayrollItem,item_id)
    if not item or item.staff_profile_id not in profile_ids: raise HTTPException(404,"Payslip not found")
    run=db.get(models.SchoolPayrollRun,item.payroll_run_id)
    if not run or run.status!="approved": raise HTTPException(404,"Payslip not found")
    school=db.get(models.School,item.school_id)
    return {**item_json(item,db),"school_name":school.name if school else "",
        "period_year":run.period_year,"period_month":run.period_month,
        "period_label":date(run.period_year,run.period_month,1).strftime("%B %Y"),"approved_at":run.approved_at}
