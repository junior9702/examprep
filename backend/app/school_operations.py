from datetime import datetime, date, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .database import get_db
from . import models
from .management import current_user

router = APIRouter()

def access(school_id, user, db):
    school=db.get(models.School,school_id)
    if not school or not school.is_active: raise HTTPException(404,"School not found or inactive")
    if user.role=="school_admin":
        ok=db.scalar(select(models.SchoolAdminMembership.id).where(models.SchoolAdminMembership.school_id==school_id,models.SchoolAdminMembership.user_id==user.id,models.SchoolAdminMembership.is_active.is_(True)))
        if not ok: raise HTTPException(403,"You do not administer this school")
        return
    if user.role=="teacher":
        ok=db.scalar(select(models.TeacherClassAssignment.id).join(models.SchoolClass,models.SchoolClass.id==models.TeacherClassAssignment.class_id).where(models.SchoolClass.school_id==school_id,models.TeacherClassAssignment.teacher_id==user.id))
        if not ok: raise HTTPException(403,"You are not assigned to this school")
        return
    raise HTTPException(403,"School staff access required")

class Book(BaseModel):
    isbn:str=""
    title:str=Field(min_length=1,max_length=240)
    author:str=""
    category:str=""
    copies_total:int=Field(default=1,ge=1,le=100000)
    shelf:str=""
class Loan(BaseModel):\n    student_id:int\n    due_at:datetime\nclass Transport(BaseModel):
    record_type:str=Field(pattern="^(vehicle|route)$")
    name:str=Field(min_length=1,max_length=180)
    registration_number:str=""
    route:str=""
    capacity:int=Field(default=0,ge=0,le=500)
    driver_name:str=""
    driver_phone:str=""
    notes:str=""
    is_active:bool=True
class Asset(BaseModel):
    asset_type:str
    name:str=Field(min_length=1,max_length=180)
    asset_tag:str=""
    location:str=""
    condition:str="good"
    quantity:int=Field(default=1,ge=1)
    purchase_value:int=Field(default=0,ge=0)
    maintenance_due:date|None=None
    notes:str=""
class Activity(BaseModel):
    record_type:str=Field(pattern="^(club|membership|event)$")
    name:str=Field(min_length=1,max_length=180)
    description:str=""
    student_id:int|None=None
    event_date:date|None=None
    status:str="active"

@router.get("/api/admin/schools/{school_id}/operations/summary")
def summary(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db)
    count=lambda model, *filters: db.scalar(select(func.count()).select_from(model).where(*filters)) or 0
    return {"books":count(models.SchoolLibraryBook,models.SchoolLibraryBook.school_id==school_id),"open_loans":count(models.SchoolLibraryLoan,models.SchoolLibraryLoan.school_id==school_id,models.SchoolLibraryLoan.status=="issued"),"transport":count(models.SchoolTransportRecord,models.SchoolTransportRecord.school_id==school_id),"assets":count(models.SchoolAssetRecord,models.SchoolAssetRecord.school_id==school_id),"clubs":count(models.SchoolClubRecord,models.SchoolClubRecord.school_id==school_id,models.SchoolClubRecord.record_type=="club"),"events":count(models.SchoolClubRecord,models.SchoolClubRecord.school_id==school_id,models.SchoolClubRecord.record_type=="event")}

@router.get("/api/admin/schools/{school_id}/library")
def library(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db)
    books=db.scalars(select(models.SchoolLibraryBook).where(models.SchoolLibraryBook.school_id==school_id).order_by(models.SchoolLibraryBook.title)).all()
    loans=db.scalars(select(models.SchoolLibraryLoan).where(models.SchoolLibraryLoan.school_id==school_id).order_by(models.SchoolLibraryLoan.issued_at.desc())).all()
    return {"books":[{"id":x.id,"isbn":x.isbn,"title":x.title,"author":x.author,"category":x.category,"copies_total":x.copies_total,"copies_available":x.copies_available,"shelf":x.shelf} for x in books],"loans":[{"id":x.id,"book_id":x.book_id,"student_id":x.student_id,"due_at":x.due_at,"status":x.status} for x in loans]}
@router.post("/api/admin/schools/{school_id}/library",status_code=201)
def add_book(school_id:int,data:Book,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db); x=models.SchoolLibraryBook(school_id=school_id,**data.model_dump(),copies_available=data.copies_total); db.add(x);db.commit();db.refresh(x);return {"id":x.id,"title":x.title}

@router.get("/api/admin/schools/{school_id}/transport")
def transport(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db); rows=db.scalars(select(models.SchoolTransportRecord).where(models.SchoolTransportRecord.school_id==school_id)).all()
    return {"records":[{"id":x.id,"record_type":x.record_type,"name":x.name,"registration_number":x.registration_number,"route":x.route,"capacity":x.capacity,"driver_name":x.driver_name,"driver_phone":x.driver_phone,"is_active":x.is_active,"notes":x.notes} for x in rows]}
@router.post("/api/admin/schools/{school_id}/transport",status_code=201)
def add_transport(school_id:int,data:Transport,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db);x=models.SchoolTransportRecord(school_id=school_id,**data.model_dump());db.add(x);db.commit();db.refresh(x);return {"id":x.id,"name":x.name}

@router.get("/api/admin/schools/{school_id}/assets")
def assets(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db); rows=db.scalars(select(models.SchoolAssetRecord).where(models.SchoolAssetRecord.school_id==school_id)).all()
    return {"assets":[{"id":x.id,"asset_type":x.asset_type,"name":x.name,"asset_tag":x.asset_tag,"location":x.location,"condition":x.condition,"quantity":x.quantity,"purchase_value":x.purchase_value,"maintenance_due":x.maintenance_due,"notes":x.notes} for x in rows]}
@router.post("/api/admin/schools/{school_id}/assets",status_code=201)
def add_asset(school_id:int,data:Asset,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db);x=models.SchoolAssetRecord(school_id=school_id,**data.model_dump());db.add(x);db.commit();db.refresh(x);return {"id":x.id,"name":x.name}

@router.get("/api/admin/schools/{school_id}/activities")
def activities(school_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db); rows=db.scalars(select(models.SchoolClubRecord).where(models.SchoolClubRecord.school_id==school_id)).all()
    return {"records":[{"id":x.id,"record_type":x.record_type,"name":x.name,"description":x.description,"student_id":x.student_id,"event_date":x.event_date,"status":x.status} for x in rows]}
@router.post("/api/admin/schools/{school_id}/activities",status_code=201)
def add_activity(school_id:int,data:Activity,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db)
    if data.student_id is not None:
        enrolled=db.scalar(select(models.StudentAdmissionRecord.id).where(models.StudentAdmissionRecord.school_id==school_id,models.StudentAdmissionRecord.student_id==data.student_id,models.StudentAdmissionRecord.status=="active"))
        if not enrolled: raise HTTPException(404,"Learner is not registered at this school")
    x=models.SchoolClubRecord(school_id=school_id,**data.model_dump());db.add(x);db.commit();db.refresh(x);return {"id":x.id,"name":x.name}

@router.post("/api/admin/schools/{school_id}/library/{book_id}/loans",status_code=201)
def issue_book(school_id:int,book_id:int,data:Loan,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db)
    enrolled=db.scalar(select(models.StudentAdmissionRecord.id).where(models.StudentAdmissionRecord.school_id==school_id,models.StudentAdmissionRecord.student_id==data.student_id,models.StudentAdmissionRecord.status=="active"))
    if not enrolled:
        enrolled=db.scalar(select(models.SchoolEnrollment.id).join(models.SchoolClass,models.SchoolClass.id==models.SchoolEnrollment.class_id).where(models.SchoolClass.school_id==school_id,models.SchoolEnrollment.student_id==data.student_id))
    if not enrolled: raise HTTPException(404,"Learner is not registered at this school")
    book=db.scalar(select(models.SchoolLibraryBook).where(models.SchoolLibraryBook.id==book_id,models.SchoolLibraryBook.school_id==school_id))
    if not book: raise HTTPException(404,"Book not found")
    if book.copies_available<1: raise HTTPException(409,"No copies are currently available")
    if data.due_at.replace(tzinfo=timezone.utc)<=datetime.now(timezone.utc): raise HTTPException(400,"Due date must be in the future")
    book.copies_available-=1
    loan=models.SchoolLibraryLoan(school_id=school_id,book_id=book_id,student_id=data.student_id,issued_by=user.id,due_at=data.due_at)
    db.add(loan);db.commit();db.refresh(loan)
    return {"loan_id":loan.id,"status":loan.status,"copies_available":book.copies_available}

@router.post("/api/admin/schools/{school_id}/library/loans/{loan_id}/return")
def return_book(school_id:int,loan_id:int,db:Session=Depends(get_db),user:models.User=Depends(current_user)):
    access(school_id,user,db)
    loan=db.scalar(select(models.SchoolLibraryLoan).where(models.SchoolLibraryLoan.id==loan_id,models.SchoolLibraryLoan.school_id==school_id))
    if not loan: raise HTTPException(404,"Loan not found")
    if loan.status=="returned": raise HTTPException(409,"Book has already been returned")
    book=db.get(models.SchoolLibraryBook,loan.book_id)
    loan.status="returned";loan.returned_at=datetime.now(timezone.utc)
    if book: book.copies_available=min(book.copies_total,book.copies_available+1)
    db.commit()
    return {"loan_id":loan.id,"status":loan.status}
