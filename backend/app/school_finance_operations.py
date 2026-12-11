from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .database import get_db
from . import models
from .management import current_user

router = APIRouter()

def school_access(school_id: int, user: models.User, db: Session):
    school=db.get(models.School,school_id)
    if not school or not school.is_active: raise HTTPException(404,"School not found or inactive")
    if user.role!="school_admin": raise HTTPException(403,"School administrator access required")
    membership=db.scalar(select(models.SchoolAdminMembership.id).where(
        models.SchoolAdminMembership.school_id==school_id,
        models.SchoolAdminMembership.user_id==user.id,
        models.SchoolAdminMembership.is_active.is_(True)))
    if not membership: raise HTTPException(403,"You do not administer this school")

class ExpenseCreate(BaseModel):
    expense_date: date = Field(default_factory=date.today)
    category: str = Field(min_length=2,max_length=80)
    description: str = Field(min_length=2,max_length=240)
    vendor: str = Field(default="",max_length=180)
    amount_kes: int = Field(gt=0,le=1000000000)
    payment_method: str = Field(default="bank",pattern="^(cash|bank|mpesa|cheque|other)$")
    reference: str = Field(default="",max_length=100)
    notes: str = Field(default="",max_length=5000)

class ExpenseTransition(BaseModel):
    status: str = Field(pattern="^(approved|rejected|paid)$")
    notes: str = Field(default="",max_length=1000)

class PledgeCreate(BaseModel):
    learner_id: int | None = None
    guardian_name: str = Field(min_length=2,max_length=160)
    guardian_phone: str = Field(default="",max_length=32)
    purpose: str = Field(min_length=2,max_length=240)
    amount_pledged: int = Field(gt=0,le=1000000000)
    due_date: date | None = None
    notes: str = Field(default="",max_length=5000)

class PledgeReceiptCreate(BaseModel):
    amount_kes: int = Field(gt=0,le=1000000000)
    payment_method: str = Field(pattern="^(cash|bank|mpesa|cheque|other)$")
    reference: str = Field(default="",max_length=100)

def expense_data(x):
    return {"id":x.id,"expense_date":x.expense_date,"category":x.category,"description":x.description,
        "vendor":x.vendor,"amount_kes":x.amount_kes,"payment_method":x.payment_method,
        "reference":x.reference,"status":x.status,"notes":x.notes,"created_by":x.created_by,
        "approved_by":x.approved_by,"paid_at":x.paid_at}

def pledge_data(x):
    return {"id":x.id,"learner_id":x.learner_id,"guardian_name":x.guardian_name,
        "guardian_phone":x.guardian_phone,"purpose":x.purpose,"amount_pledged":x.amount_pledged,
        "amount_received":x.amount_received,"balance":max(0,x.amount_pledged-x.amount_received),
        "due_date":x.due_date,"status":x.status,"notes":x.notes}

@router.get("/api/admin/schools/{school_id}/finance/summary")
def finance_summary(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    fees=db.scalar(select(func.coalesce(func.sum(models.StudentFeePayment.amount_kes),0)).where(models.StudentFeePayment.school_id==school_id)) or 0
    pledges=db.scalar(select(func.coalesce(func.sum(models.SchoolPledgeReceipt.amount_kes),0)).where(models.SchoolPledgeReceipt.school_id==school_id)) or 0
    expenses=db.scalar(select(func.coalesce(func.sum(models.SchoolExpenseRecord.amount_kes),0)).where(models.SchoolExpenseRecord.school_id==school_id,models.SchoolExpenseRecord.status=="paid")) or 0
    outstanding=db.scalar(select(func.coalesce(func.sum(models.SchoolPledgeRecord.amount_pledged-models.SchoolPledgeRecord.amount_received),0)).where(models.SchoolPledgeRecord.school_id==school_id,models.SchoolPledgeRecord.status!="fulfilled")) or 0
    return {"fee_collections_kes":int(fees),"pledge_collections_kes":int(pledges),"paid_expenses_kes":int(expenses),"cash_in_kes":int(fees+pledges),"net_cashflow_kes":int(fees+pledges-expenses),"outstanding_pledges_kes":int(outstanding)}

@router.get("/api/admin/schools/{school_id}/expenses")
def list_expenses(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    rows=db.scalars(select(models.SchoolExpenseRecord).where(models.SchoolExpenseRecord.school_id==school_id).order_by(models.SchoolExpenseRecord.expense_date.desc(),models.SchoolExpenseRecord.id.desc()).limit(1000)).all()
    return {"expenses":[expense_data(x) for x in rows]}

@router.post("/api/admin/schools/{school_id}/expenses",status_code=201)
def create_expense(school_id:int,data:ExpenseCreate,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    x=models.SchoolExpenseRecord(school_id=school_id,created_by=user.id,**data.model_dump())
    db.add(x);db.commit();db.refresh(x)
    return expense_data(x)

@router.patch("/api/admin/schools/{school_id}/expenses/{expense_id}")
def transition_expense(school_id:int,expense_id:int,data:ExpenseTransition,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    x=db.scalar(select(models.SchoolExpenseRecord).where(models.SchoolExpenseRecord.id==expense_id,models.SchoolExpenseRecord.school_id==school_id))
    if not x: raise HTTPException(404,"Expense not found")
    allowed={"submitted":{"approved","rejected"},"approved":{"paid"}}
    if data.status not in allowed.get(x.status,set()): raise HTTPException(409,f"Cannot change expense from {x.status} to {data.status}")
    x.status=data.status
    if data.status=="approved": x.approved_by=user.id
    if data.status=="paid": x.paid_at=datetime.now(timezone.utc)
    if data.notes: x.notes=(x.notes+"\n"+data.notes).strip()
    db.commit();db.refresh(x)
    return expense_data(x)

@router.get("/api/admin/schools/{school_id}/pledges")
def list_pledges(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    rows=db.scalars(select(models.SchoolPledgeRecord).where(models.SchoolPledgeRecord.school_id==school_id).order_by(models.SchoolPledgeRecord.created_at.desc()).limit(1000)).all()
    return {"pledges":[pledge_data(x) for x in rows]}

@router.post("/api/admin/schools/{school_id}/pledges",status_code=201)
def create_pledge(school_id:int,data:PledgeCreate,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    if data.learner_id is not None:
        admitted=db.scalar(select(models.StudentAdmissionRecord.id).where(models.StudentAdmissionRecord.school_id==school_id,models.StudentAdmissionRecord.student_id==data.learner_id,models.StudentAdmissionRecord.status=="active"))
        enrolled=db.scalar(select(models.SchoolEnrollment.id).join(models.SchoolClass,models.SchoolClass.id==models.SchoolEnrollment.class_id).where(models.SchoolClass.school_id==school_id,models.SchoolEnrollment.student_id==data.learner_id))
        if not admitted and not enrolled: raise HTTPException(404,"Learner is not registered at this school")
    x=models.SchoolPledgeRecord(school_id=school_id,created_by=user.id,**data.model_dump())
    db.add(x);db.commit();db.refresh(x)
    return pledge_data(x)

@router.post("/api/admin/schools/{school_id}/pledges/{pledge_id}/receipts",status_code=201)
def receive_pledge(school_id:int,pledge_id:int,data:PledgeReceiptCreate,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    x=db.scalar(select(models.SchoolPledgeRecord).where(models.SchoolPledgeRecord.id==pledge_id,models.SchoolPledgeRecord.school_id==school_id).with_for_update())
    if not x: raise HTTPException(404,"Pledge not found")
    balance=x.amount_pledged-x.amount_received
    if data.amount_kes>balance: raise HTTPException(409,"Receipt exceeds the outstanding pledge balance")
    receipt=models.SchoolPledgeReceipt(school_id=school_id,pledge_id=pledge_id,received_by=user.id,**data.model_dump())
    x.amount_received+=data.amount_kes
    x.status="fulfilled" if x.amount_received==x.amount_pledged else "partial"
    db.add(receipt);db.commit();db.refresh(receipt)
    return {"receipt_id":receipt.id,"amount_received":x.amount_received,"balance":x.amount_pledged-x.amount_received,"status":x.status}

@router.get("/api/admin/schools/{school_id}/cashbook")
def cashbook(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    school_access(school_id,user,db)
    entries=[]
    payments=db.scalars(select(models.StudentFeePayment).where(models.StudentFeePayment.school_id==school_id)).all()
    for p in payments:
        entries.append({"date":p.received_at,"type":"income","category":"School fees","description":"Fee receipt "+p.receipt_number,"amount_kes":p.amount_kes,"method":p.payment_method,"reference":p.transaction_reference})
    receipts=db.scalars(select(models.SchoolPledgeReceipt).where(models.SchoolPledgeReceipt.school_id==school_id)).all()
    for p in receipts:
        entries.append({"date":p.received_at,"type":"income","category":"Pledge","description":"Pledge receipt #"+str(p.id),"amount_kes":p.amount_kes,"method":p.payment_method,"reference":p.reference})
    expenses=db.scalars(select(models.SchoolExpenseRecord).where(models.SchoolExpenseRecord.school_id==school_id,models.SchoolExpenseRecord.status=="paid")).all()
    for x in expenses:
        entries.append({"date":x.paid_at or x.expense_date,"type":"expense","category":x.category,"description":x.description,"amount_kes":x.amount_kes,"method":x.payment_method,"reference":x.reference})
    entries.sort(key=lambda x:x["date"] or datetime.min.replace(tzinfo=timezone.utc),reverse=True)
    income=sum(x["amount_kes"] for x in entries if x["type"]=="income")
    expense=sum(x["amount_kes"] for x in entries if x["type"]=="expense")
    return {"entries":entries,"total_income_kes":income,"total_expenses_kes":expense,"net_cashflow_kes":income-expense}
