import os, tempfile
from pathlib import Path
from datetime import date
tmp=tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"]="sqlite:///"+(Path(tmp.name)/"payroll_test.db").as_posix()
os.environ["JWT_SECRET"]="isolated-payroll-test-secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password

def check(ok,label):
    if not ok: raise AssertionError(label)
    print("PASS:",label)

def login(client,email,password):
    r=client.post("/api/auth/login",json={"email":email,"password":password})
    check(r.status_code==200,"Login "+email)
    return {"Authorization":"Bearer "+r.json()["access_token"]}

with TestClient(app) as client:
    with SessionLocal() as db:
        admin=models.User(full_name="Payroll Admin",email="pay-admin@example.com",password_hash=hash_password("AdminPassword123"),role="administrator")
        teacher=models.User(full_name="Payroll Teacher",email="pay-teacher@example.com",password_hash=hash_password("TeacherPassword123"),role="teacher")
        manager=models.User(full_name="Payroll Manager",email="pay-manager@example.com",password_hash=hash_password("ManagerPassword123"),role="school_admin")
        db.add_all([admin,teacher,manager]); db.flush()
        school=models.School(name="Payroll School",code="PAYTEST",county="Migori",created_by=admin.id)
        other=models.School(name="Other Payroll School",code="PAYOTHER",county="Kisumu",created_by=admin.id)
        db.add_all([school,other]); db.flush()
        db.add(models.SchoolAdminMembership(school_id=school.id,user_id=manager.id,previous_role="teacher",assigned_by=admin.id))
        cls=models.SchoolClass(school_id=school.id,name="Grade 8",level="Junior",stream="A",academic_year="2026")
        db.add(cls); db.flush()
        db.add(models.TeacherClassAssignment(class_id=cls.id,teacher_id=teacher.id,subject="English"))
        profile=models.SchoolStaffProfile(school_id=school.id,user_id=teacher.id,staff_number="P-001",job_title="Teacher",created_by=admin.id)
        db.add(profile); db.flush()
        school_id,other_id,profile_id=school.id,other.id,profile.id
        db.commit()
    admin_h=login(client,"pay-admin@example.com","AdminPassword123")
    teacher_h=login(client,"pay-teacher@example.com","TeacherPassword123")
    manager_h=login(client,"pay-manager@example.com","ManagerPassword123")
    salary=client.put(f"/api/admin/schools/{school_id}/payroll/staff/{profile_id}/salary",headers=manager_h,json={
        "basic_salary_kes":45000,"recurring_allowances_kes":5000,"recurring_deductions_kes":3000,
        "effective_from":str(date.today().replace(day=1)),"is_active":True,"notes":"Test salary"
    })
    check(salary.status_code==200 and salary.json()["basic_salary_kes"]==45000,"School admin configures staff salary")
    run=client.post(f"/api/admin/schools/{school_id}/payroll/runs",headers=manager_h,json={
        "period_year":date.today().year,"period_month":date.today().month})
    check(run.status_code==201 and run.json()["net_total_kes"]==47000,"Payroll draft snapshots gross, deductions and net")
    run_id=run.json()["id"]
    duplicate=client.post(f"/api/admin/schools/{school_id}/payroll/runs",headers=manager_h,json={
        "period_year":date.today().year,"period_month":date.today().month})
    check(duplicate.status_code==409,"Duplicate monthly payroll run is blocked")
    hidden=client.get("/api/staff/me/payslips",headers=teacher_h)
    check(hidden.status_code==200 and hidden.json()==[],"Draft payroll is not visible as a payslip")
    approved=client.post(f"/api/admin/schools/{school_id}/payroll/runs/{run_id}/approve",headers=manager_h)
    check(approved.status_code==200 and approved.json()["status"]=="approved","School admin approves payroll run")
    visible=client.get("/api/staff/me/payslips",headers=teacher_h)
    check(visible.status_code==200 and len(visible.json())==1 and visible.json()[0]["net_pay_kes"]==47000,"Staff sees their approved payslip")
    item_id=visible.json()[0]["id"]
    own=client.get(f"/api/staff/me/payslips/{item_id}",headers=teacher_h)
    check(own.status_code==200,"Staff can retrieve own payslip")
    wrong=client.get(f"/api/admin/schools/{other_id}/payroll/runs",headers=manager_h)
    check(wrong.status_code==403,"School admin cannot access another school's payroll")
    locked=client.post(f"/api/admin/schools/{school_id}/payroll/runs/{run_id}/approve",headers=manager_h)
    check(locked.status_code==409,"Approved payroll cannot be approved again")
    changed=client.put(f"/api/admin/schools/{school_id}/payroll/staff/{profile_id}/salary",headers=manager_h,json={
        "basic_salary_kes":50000,"recurring_allowances_kes":0,"recurring_deductions_kes":0,
        "effective_from":str(date.today()),"is_active":True,"notes":"Updated"
    })
    check(changed.status_code==200,"Salary profile can be updated for future payroll periods")
    old=client.get(f"/api/staff/me/payslips/{item_id}",headers=teacher_h)
    check(old.status_code==200 and old.json()["basic_salary_kes"]==45000,"Historical payslip remains unchanged after salary update")
print("School payroll API tests completed successfully.")
