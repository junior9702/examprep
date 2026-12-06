import os, tempfile
from pathlib import Path
from datetime import date, timedelta
tmp=tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"]="sqlite:///"+(Path(tmp.name)/"employment_test.db").as_posix()
os.environ["JWT_SECRET"]="isolated-employment-test-secret"
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app import models
from app.security import hash_password

def check(ok,label):
    if not ok: raise AssertionError(label)
    print("PASS:",label)

def login(c,email,password):
    r=c.post("/api/auth/login",json={"email":email,"password":password})
    check(r.status_code==200,"Login "+email)
    return {"Authorization":"Bearer "+r.json()["access_token"]}

with TestClient(app) as c:
    with SessionLocal() as db:
        admin=models.User(full_name="Employment Admin",email="employment-admin@example.com",password_hash=hash_password("AdminPassword123"),role="administrator")
        manager=models.User(full_name="Employment Manager",email="employment-manager@example.com",password_hash=hash_password("ManagerPassword123"),role="school_admin")
        candidate=models.User(full_name="Candidate Teacher",email="candidate-teacher@example.com",password_hash=hash_password("TeacherPassword123"),role="teacher")
        outsider=models.User(full_name="Other Manager",email="other-manager@example.com",password_hash=hash_password("OtherPassword123"),role="school_admin")
        db.add_all([admin,manager,candidate,outsider]); db.flush()
        school=models.School(name="Employment School",code="EMPTEST",county="Migori",created_by=admin.id)
        other=models.School(name="Other Employment School",code="EMPOTHER",county="Kisumu",created_by=admin.id)
        db.add_all([school,other]); db.flush()
        db.add_all([models.SchoolAdminMembership(school_id=school.id,user_id=manager.id,previous_role="teacher",assigned_by=admin.id),
            models.SchoolAdminMembership(school_id=other.id,user_id=outsider.id,previous_role="teacher",assigned_by=admin.id)])
        school_id,other_id=school.id,other.id
        db.commit()
    admin_h=login(c,"employment-admin@example.com","AdminPassword123")
    manager_h=login(c,"employment-manager@example.com","ManagerPassword123")
    candidate_h=login(c,"candidate-teacher@example.com","TeacherPassword123")
    outsider_h=login(c,"other-manager@example.com","OtherPassword123")
    vacancy=c.post(f"/api/admin/schools/{school_id}/recruitment/vacancies",headers=manager_h,json={
        "title":"Mathematics Teacher","department":"STEM","employment_type":"permanent",
        "description":"Teach mathematics and support learner achievement.","requirements":"B.Ed Mathematics",
        "closing_date":str(date.today()+timedelta(days=30))})
    check(vacancy.status_code==201,"School admin publishes a vacancy")
    vacancy_id=vacancy.json()["id"]
    careers=c.get(f"/api/schools/{school_id}/careers",headers=candidate_h)
    check(careers.status_code==200 and len(careers.json())==1,"Authenticated candidate sees open vacancy")
    application=c.post(f"/api/schools/{school_id}/careers/{vacancy_id}/applications",headers=candidate_h,json={
        "phone":"0712345678","qualifications":"Bachelor of Education","experience":"Three years teaching",
        "cover_letter":"I am interested in this teaching role and meet the listed requirements."})
    check(application.status_code==201,"Candidate submits an application")
    app_id=application.json()["id"]
    duplicate=c.post(f"/api/schools/{school_id}/careers/{vacancy_id}/applications",headers=candidate_h,json={})
    check(duplicate.status_code==409,"Duplicate application is blocked")
    reviewed=c.patch(f"/api/admin/schools/{school_id}/recruitment/applications/{app_id}",headers=manager_h,json={
        "status":"offered","decision_note":"Successful interview"})
    check(reviewed.status_code==200 and reviewed.json()["status"]=="offered","School admin records offer decision")
    onboard=c.post(f"/api/admin/schools/{school_id}/recruitment/applications/{app_id}/onboard",headers=manager_h)
    check(onboard.status_code==201 and len(onboard.json()["document_checklist"])==8,"Offer converts teacher candidate into staff profile and checklist")
    staff_id=onboard.json()["staff_profile_id"]
    docs=c.get(f"/api/admin/schools/{school_id}/onboarding",headers=manager_h)
    check(docs.status_code==200 and len(docs.json()[0]["documents"])==8,"Onboarding checklist is available to school HR")
    doc_id=docs.json()[0]["documents"][0]["id"]
    verified=c.patch(f"/api/admin/schools/{school_id}/onboarding/{doc_id}",headers=manager_h,json={
        "status":"verified","document_name":"National ID (recorded externally)","notes":"Original checked in person"})
    check(verified.status_code==200 and verified.json()["status"]=="verified","HR verifies an onboarding document record")
    contract=c.post(f"/api/admin/schools/{school_id}/staff/{staff_id}/contracts",headers=manager_h,json={
        "contract_type":"permanent","start_date":str(date.today()),"terms_summary":"Full-time teaching contract."})
    check(contract.status_code==201,"HR creates an employment contract record")
    contract_id=contract.json()["id"]
    activated=c.patch(f"/api/admin/schools/{school_id}/contracts/{contract_id}",headers=manager_h,json={"status":"active"})
    check(activated.status_code==200 and activated.json()["status"]=="active","HR activates contract")
    case=c.post(f"/api/admin/schools/{school_id}/staff/{staff_id}/disciplinary-cases",headers=manager_h,json={
        "incident_date":str(date.today()),"category":"Attendance","severity":"low","allegation":"Repeated lateness was reported on scheduled school days."})
    check(case.status_code==201,"HR opens a confidential disciplinary case")
    case_id=case.json()["id"]
    cases=c.get(f"/api/admin/schools/{school_id}/disciplinary-cases",headers=manager_h)
    check(cases.status_code==200 and len(cases.json())==1,"HR retrieves school-scoped disciplinary cases")
    outcome=c.patch(f"/api/admin/schools/{school_id}/disciplinary-cases/{case_id}",headers=manager_h,json={
        "employee_response":"I acknowledge the dates and explained the transport disruption.",
        "hearing_date":str(date.today()),"outcome":"Verbal warning after hearing.",
        "action_taken":"Verbal warning","status":"resolved"})
    check(outcome.status_code==200 and outcome.json()["status"]=="resolved","HR records employee response and hearing outcome")
    forbidden=c.get(f"/api/admin/schools/{school_id}/disciplinary-cases",headers=outsider_h)
    check(forbidden.status_code==403,"Other school admin cannot access disciplinary records")
    cross=c.get(f"/api/admin/schools/{other_id}/onboarding",headers=manager_h)
    check(cross.status_code==403,"School admin cannot access another school's onboarding records")
print("School employment lifecycle API tests completed successfully.")
