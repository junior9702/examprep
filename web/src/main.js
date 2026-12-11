import "./style.css";

const API = (import.meta.env.DEV ? "http://localhost:8000" : window.location.origin).replace(/\/$/, "");
const root = document.querySelector("#app");
let token = localStorage.getItem("examprep_token") || "";
let user = JSON.parse(localStorage.getItem("examprep_user") || "null");
let tab = "dashboard";
let state = { stats: {}, assignments: [], materials: [], users: [], courses: [], submissions: [], assignmentFiles: [], selectedAssignment: 0, practiceCourses: [], practiceQuestions: [], selectedCourse: 0, learningCourse: 0, learningLessons: [], lessonProgress: [], contentReview: null, schools: [], schoolClasses: {}, admissionsByClass: {}, schoolRegisterBySchool: {}, learnerProfile: null, learnerDocuments: [], learnerProfileHistory: [], interventionPlans: [], studentInterventionPlans: [], parentInterventionPlans: [], interventionOptions: [], interventionDashboard: null, financeSchoolId: 0, hrSchoolId: 0, hrStaff: [], hrCandidates: [], hrLeaves: [], hrSummary: null, hrAttendance: [], hrDate: new Date().toISOString().slice(0,10), payrollSchoolId: 0, payrollStaff: [], payrollSalaryProfiles: [], payrollRuns: [], payrollSelectedRun: null, myPayslips: [], financeOptions: [], financeCharges: [], financeLedger: null, financePaymentChannel: null, financeBankAccounts: [], financeBankReconciliation: [], financeWebhookEndpoints: [], financeWebhookEvents: [], financeWebhookSetup: null, studentFeeAccount: null, parentFeeAccounts: {}, attendanceClasses: [], attendanceClassId: 0, attendanceRoster: [], attendanceRecords: [], attendanceHistory: {}, classReport: null, reportClassId: 0, reportCard: null, reportCardComment: '', adminReportCards: [], parentReportCards: [], gradingScales: {}, academicTerms: {}, classTerms: [], analyticsData: null, analyticsSchoolId: 0, analyticsClassId: 0, analyticsExamId: 0, termReport: null, selectedTermId: 0, termReportCards: [], adminTermReportCards: [], parentTermReportCards: [], isTermReportCard: false, examClassId: 0, schoolExams: [], selectedExamId: 0, examPapers: [], selectedExamPaperId: 0, examMarkSheet: [], examResults: null, studentExams: [], studentExamResult: null, parentExams: [], parentExamResult: null, attendanceDate: new Date().toISOString().slice(0,10), parentStudents: [], parentStudentId: 0, parentPerformance: null, parentAttendance: [], parentAssignments: [], parentStudyPlan: null, studyPlan: null, teacherLiveSessions: [], studentLiveSessions: [], parentLiveSessions: [], timetable: [], timetableSubstitutions: [], calendarEvents: [], announcements: [], communicationThreads: [], selectedCommunicationThread: 0, communicationMessages: [], wellbeingCases: [], myWellbeingReports: [], cbcPortfolio: [], cbcParentPortfolios: {}, cbcOutcomesBySchool: {}, cbcOutcomes: [], cbcRoster: [], cbcAssessments: [], cbcClassId: 0, selectedWellbeingCase: 0, wellbeingDetail: null, quizResult: null, schoolOps:{summary:{},library:{books:[],loans:[]},transport:[],assets:[],activities:[]}, schoolPeople:{classes:[],students:[],loadedFor:0}, schoolFinanceOps:{summary:{},expenses:[],pledges:[],cashbook:{entries:[]}}, message: "", error: "" };

const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
const roleName = (value) => value === "school_admin" ? "School administrator" : String(value || "").replace(/^./, (c) => c.toUpperCase());

function parseCsvRows(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (char === '"') quoted = false;
      else cell += char;
    } else if (char === '"') quoted = true;
    else if (char === ",") { row.push(cell.trim()); cell = ""; }
    else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[i + 1] === "\n") i++;
      row.push(cell.trim()); cell = "";
      if (row.some(value => value !== "")) rows.push(row);
      row = [];
    } else cell += char;
  }
  if (quoted) throw new Error("CSV contains an unclosed quoted field.");
  row.push(cell.trim());
  if (row.some(value => value !== "")) rows.push(row);
  if (rows.length < 2) throw new Error("CSV must include a header and at least one data row.");
  const headers = rows.shift().map(value => value.toLowerCase().replace(/^\uFEFF/, ""));
  return rows.map((values, index) => {
    const record = {};
    headers.forEach((header, i) => { record[header] = values[i] || ""; });
    if (!record.email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(record.email)) {
      throw new Error("Invalid or missing email on CSV row " + (index + 2) + ".");
    }
    return record;
  });
}


async function request(path, options = {}) {
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = "Bearer " + token;
  if (options.body && !(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const response = await fetch(API + path, { ...options, headers });
  const text = await response.text();
  let data = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { detail: text || "Unexpected server response" }; }
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((x) => x.msg).join(", ") : data.detail;
    throw new Error(detail || ("Request failed (" + response.status + ")"));
  }
  return data;
}

function notice() {
  if (state.error) return '<div class="notice error">' + esc(state.error) + '</div>';
  if (state.message) return '<div class="notice success">' + esc(state.message) + '</div>';
  return "";
}

async function startGuestSession() {
  const button = document.querySelector("#home-guest");
  if (button) { button.disabled = true; button.textContent = "Opening guest workspace…"; }
  try {
    const result = await request("/api/auth/guest", { method:"POST" });
    if (!result?.access_token || !result?.user || result.user.role !== "guest") {
      throw new Error("The guest session could not be created. Please try again.");
    }
    token = result.access_token;
    user = result.user;
    localStorage.setItem("examprep_token", token);
    localStorage.setItem("examprep_user", JSON.stringify(user));
    tab = "dashboard";
    await refresh();
  } catch(error) {
    token = "";
    user = null;
    localStorage.removeItem("examprep_token");
    localStorage.removeItem("examprep_user");
    authView("home");
    const alert = document.createElement("div");
    alert.className = "notice error";
    alert.setAttribute("role", "alert");
    alert.textContent = "Guest access could not open: " + (error?.message || "Please try again.");
    root.querySelector(".public-home")?.prepend(alert);
  }
}

function authView(mode = "home") {
  if (mode === "home") {
    root.innerHTML = '<main class="public-home"><header class="public-nav"><a class="public-brand" href="#" aria-label="ExamPrep Kenya home"><span class="brand-mark">EP</span><span>ExamPrep <b>Kenya</b></span></a><div class="public-nav-actions"><button class="link-button" id="home-school-register">Register school</button><button class="link-button" id="home-guest">Explore as guest</button><button class="secondary" id="home-sign-in">Sign in</button><button class="primary" id="home-get-started">Get started</button></div></header>' +
      '<section class="public-hero"><div class="public-hero-copy"><p class="eyebrow">YOUR LEARNING JOURNEY STARTS HERE</p><h1>Prepare with purpose.<br><span>Progress with confidence.</span></h1><p>One place to learn, practise exam questions, complete assignments and understand how you are improving.</p><div class="public-hero-actions"><button class="primary hero-cta" id="hero-get-started">Get started <span aria-hidden="true">→</span></button><button class="link-button" id="hero-sign-in">I already have an account</button></div><div class="public-proof"><span>✓ Learn at your pace</span><span>✓ Practise and review</span><span>✓ Track your progress</span></div></div><div class="public-hero-art" aria-hidden="true"><div class="study-card"><div class="study-card-top"><span>YOUR STUDY SPACE</span><span class="study-dot"></span></div><div class="study-card-title">Today’s progress</div><div class="study-progress"><span></span></div><div class="study-card-stats"><div><b>Learn</b><small>Explore lessons</small></div><div><b>Practise</b><small>Test your knowledge</small></div></div><div class="study-check">✓ Keep going — every session counts</div></div><div class="hero-orbit orbit-one"></div><div class="hero-orbit orbit-two"></div></div></section>' +
      '<section class="public-features"><div class="public-section-heading"><p class="eyebrow">BUILT AROUND YOUR GOALS</p><h2>Everything you need to keep learning</h2><p>Simple tools to help you stay organised, build understanding and prepare for assessments.</p></div><div class="public-feature-grid"><article><span>01</span><h3>Structured lessons</h3><p>Follow published learning materials and continue from where you stopped.</p></article><article><span>02</span><h3>Practice exams</h3><p>Answer questions, submit your work and review your results.</p></article><article><span>03</span><h3>Assignments</h3><p>See your tasks, due dates, submissions and teacher feedback in one place.</p></article><article><span>04</span><h3>Progress insights</h3><p>Follow your learning activity and identify areas to improve.</p></article></div></section>' +
      '<section class="public-faq"><div class="public-section-heading"><p class="eyebrow">QUICK ANSWERS</p><h2>Frequently asked questions</h2><p>Here are a few things to know before you begin.</p></div><div class="faq-list"><details><summary>Who can create an ExamPrep account?</summary><p>Students and parents can register. Teacher and administrator accounts are created or assigned by a school administrator.</p></details><details><summary>What can I do after signing in?</summary><p>Your dashboard gives you access to the tools available for your account, such as lessons, practice exams, assignments, reports or parent updates.</p></details><details><summary>Can I practise questions more than once?</summary><p>Yes. You can return to available practice exams and make another attempt to keep improving.</p></details><details><summary>How do parents follow a learner’s progress?</summary><p>Parents can view learners securely linked to their account by the school, including available learning and attendance updates.</p></details><details><summary>How do I get a teacher or administrator account?</summary><p>Contact your school administrator. Staff roles are assigned by an administrator rather than through public registration.</p></details></div></section>' +
      '<section class="public-bottom-cta"><div><p class="eyebrow">TAKE THE NEXT STEP</p><h2>Ready to make your next study session count?</h2><p>Create your student account and start exploring ExamPrep.</p></div><button class="primary hero-cta" id="bottom-get-started">Get started <span aria-hidden="true">→</span></button></section><footer class="public-footer">© ' + new Date().getFullYear() + ' ExamPrep Kenya · Learn. Practise. Progress.</footer></main>';
    document.querySelector("#home-school-register").addEventListener("click", () => authView("school-register"));
    document.querySelector("#home-guest").addEventListener("click", startGuestSession);
    ["#home-get-started", "#hero-get-started", "#bottom-get-started"].forEach(selector => document.querySelector(selector).addEventListener("click", () => authView("register")));
    ["#home-sign-in", "#hero-sign-in"].forEach(selector => document.querySelector(selector).addEventListener("click", () => authView("login")));
    return;
  }
  if (mode === "school-register") {
    root.innerHTML = '<main class="school-onboard-page"><header class="public-nav"><a class="public-brand" href="#" id="school-home"><span class="brand-mark">EP</span><span>ExamPrep <b>Kenya</b></span></a><button class="secondary" id="school-sign-in">Already registered? Sign in</button></header><section class="school-onboard-layout"><div class="school-onboard-intro"><p class="eyebrow">SCHOOL PARTNERSHIP</p><h1>Bring your school community together.</h1><p>Give your leadership team one secure place to manage teaching, learning and school operations.</p><ul><li>Academic and learner management</li><li>Teacher, parent and student workspaces</li><li>Fees, attendance, reporting and communication</li><li>Dedicated school administrator access</li></ul><div class="school-onboard-note"><b>What happens next?</b><p>Submit your school details. Our platform team reviews the application. Your principal account is activated after approval.</p></div></div><section class="school-onboard-card"><p class="eyebrow">NEW SCHOOL APPLICATION</p><h2>Register your school</h2><p class="muted">Use the principal or authorised representative’s details.</p><form id="school-onboard-form"><h3>School details</h3><label>Official school name<input name="school_name" required minlength="2" maxlength="200" placeholder="e.g. Rongo Secondary School"></label><div class="question-option-grid"><label>School code<input name="school_code" required minlength="2" maxlength="40" pattern="[A-Za-z0-9_-]+" autocomplete="off" autocapitalize="characters" placeholder="RONGO-001"><small class="field-hint">Use letters and numbers. Spaces become hyphens automatically, e.g. RONGO SECONDARY → RONGO-SECONDARY.</small></label><label>County<input name="county" required minlength="2" maxlength="100" placeholder="e.g. Migori"></label></div><label>School type<select name="school_type" required><option value="">Select school type</option><option>Primary</option><option>Junior Secondary</option><option>Senior Secondary</option><option>Mixed Primary & Secondary</option><option>TVET / College</option><option>Other</option></select></label><h3>Principal / representative account</h3><label>Full name<input name="full_name" required minlength="2" maxlength="160" autocomplete="name"></label><div class="question-option-grid"><label>Official email<input name="email" type="email" required maxlength="254" autocomplete="email"></label><label>Phone number<input name="phone" type="tel" required maxlength="32" placeholder="+254..."></label></div><label>Create password<input name="password" type="password" required minlength="8" autocomplete="new-password" placeholder="At least 8 characters"></label><label class="school-onboard-consent"><input type="checkbox" name="authorised" required> I confirm I am authorised to submit this school application.</label><button class="primary full auth-submit" id="school-onboard-submit">Submit school application →</button></form><p id="school-onboard-error" class="form-error"></p><div id="school-onboard-success" class="school-onboard-success" hidden></div></section></section><footer class="public-footer">© ' + new Date().getFullYear() + ' ExamPrep Kenya · School onboarding</footer></main>';
    document.querySelector("#school-home").addEventListener("click", e => { e.preventDefault(); authView("home"); });
    document.querySelector("#school-sign-in").addEventListener("click", () => authView("login"));
    const schoolCodeInput = document.querySelector("#school-onboard-form [name=school_code]");
    schoolCodeInput.addEventListener("input", () => {
      schoolCodeInput.value = schoolCodeInput.value.toUpperCase().replace(/\\s+/g, "-").replace(/[^A-Z0-9_-]/g, "").replace(/-+/g, "-").slice(0, 40);
    });
    document.querySelector("#school-onboard-form").addEventListener("submit", async event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget), button = document.querySelector("#school-onboard-submit");
      const payload = Object.fromEntries(["school_name","school_code","county","school_type","full_name","email","phone","password"].map(key => [key, String(form.get(key) || "").trim()]));
      button.disabled = true; button.textContent = "Submitting application...";
      document.querySelector("#school-onboard-error").textContent = "";
      try {
        const result = await request("/api/school-onboarding/applications", {method:"POST",body:JSON.stringify(payload)});
        document.querySelector("#school-onboard-form").hidden = true;
        document.querySelector("#school-onboard-success").hidden = false;
        document.querySelector("#school-onboard-success").innerHTML = '<b>Application received</b><p>' + esc(result.message) + '</p><p>Application reference: <strong>' + esc(result.application_reference) + '</strong></p><button class="primary" id="school-onboard-return">Return to sign in</button>';
        document.querySelector("#school-onboard-return").addEventListener("click", () => authView("login"));
      } catch(error) { document.querySelector("#school-onboard-error").textContent = error.message; }
      finally { button.disabled = false; button.textContent = "Submit school application →"; }
    });
    return;
  }
  let register = mode === "register";
  root.innerHTML = '<main class="auth-shell"><section class="auth-layout"><aside class="auth-aside"><a class="auth-brand" href="#" id="auth-home"><span class="brand-mark">EP</span><span>ExamPrep <b>Kenya</b></span></a><div class="auth-aside-copy"><p class="auth-kicker">ONE PLATFORM. EVERY SCHOOL JOURNEY.</p><h2>Learning, teaching and school life — connected.</h2><p>Secure access to the tools your school and family use every day.</p></div><div class="auth-role-list"><div><span>01</span><section><b>School administrators</b><small>Manage your school, staff, fees and academic operations.</small></section></div><div><span>02</span><section><b>Teachers</b><small>Teach classes, manage assignments and track learner progress.</small></section></div><div><span>03</span><section><b>Students</b><small>Learn, practise, submit work and view results.</small></section></div><div><span>04</span><section><b>Parents & guardians</b><small>Follow your children’s progress, fees and school updates.</small></section></div></div><p class="auth-aside-foot">Secure role-based access · ExamPrep Kenya</p></aside><section class="auth-card"><button class="link-button auth-back" id="auth-back">← Back to home</button><div class="auth-card-heading"><div class="brand-mark auth-mobile-mark">EP</div><p class="eyebrow">EXAMPREP KENYA</p><h1 id="auth-title">' + (register ? "Create your account" : "Welcome back") + '</h1><p class="muted">' + (register ? "Start your learning journey with ExamPrep." : "Sign in with the email address registered to your school or family account.") + '</p></div>' +
    '<form id="auth-form"><div id="register-fields" class="' + (register ? "" : "hidden") + '"><label>Full name<input name="full_name" minlength="2" autocomplete="name" ' + (register ? "required" : "") + '></label><label>Phone number (optional)<input name="phone" autocomplete="tel"></label></div>' +
    '<label>Email address<input name="email" type="email" placeholder="you@example.com" required autocomplete="email"></label><label>Password<input name="password" type="password" minlength="8" placeholder="Enter your password" required autocomplete="' + (register ? "new-password" : "current-password") + '"></label>' +
    '<button class="primary full auth-submit" id="auth-submit">' + (register ? "Create student account" : "Sign in securely") + ' <span aria-hidden="true">→</span></button></form><p id="auth-error" class="form-error"></p><button class="link-button auth-toggle" id="toggle-auth">' + (register ? "Already have an account? Sign in" : "New to ExamPrep? Create an account") + '</button><div class="auth-help"><b>Who can sign in?</b><p>School administrators, teachers, students and parents all use this same sign-in form. Your access is loaded automatically from your account. If you are a teacher or school administrator, use the account assigned by your school.</p></div></section></section></main>';
  document.querySelector("#auth-home").addEventListener("click", (event) => { event.preventDefault(); authView("home"); });
  document.querySelector("#auth-back").addEventListener("click", () => authView("home"));
  document.querySelector("#toggle-auth").addEventListener("click", () => authView(register ? "login" : "register"));
  document.querySelector("#auth-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = { email: form.get("email"), password: form.get("password") };
    if (register) Object.assign(payload, { full_name: form.get("full_name"), phone: form.get("phone"), role: "student" });
    const button = document.querySelector("#auth-submit");
    button.disabled = true; button.textContent = "Please wait...";
    try {
      const result = await request(register ? "/api/auth/register" : "/api/auth/login", { method: "POST", body: JSON.stringify(payload) });
      token = result.access_token; user = result.user;
      localStorage.setItem("examprep_token", token); localStorage.setItem("examprep_user", JSON.stringify(user));
      await refresh();
    } catch (error) {
      document.querySelector("#auth-error").textContent = error.message;
    } finally { button.disabled = false; button.textContent = register ? "Create my account" : "Sign in"; }
  });
}

async function refresh() {
  if (!token || !user) return authView();
  state.error = ""; state.message = "";
  try {
    const role = user.role;
    if (role === "student") {
      const [stats, assignments, materials, practiceCourses, studentExams, studentLiveSessions, studyPlan, studentInterventionPlans, studentFeeAccount] = await Promise.all([
        request("/api/student/dashboard"), request("/api/student/assignments"), request("/api/files?purpose=study_material"), request("/api/courses"), request("/api/student/exams"), request("/api/student/live-sessions"), request("/api/student/study-plan"), request("/api/student/intervention-plans"), request("/api/student/fee-account")
      ]);
      Object.assign(state, { stats, assignments, materials, practiceCourses, studentExams, studentLiveSessions, studyPlan, studentInterventionPlans, studentFeeAccount });
      state.myWellbeingReports = await request("/api/wellbeing/my-reports");
      state.cbcPortfolio = await request("/api/student/competencies");
    } else if (role === "teacher") {
      const [stats, assignments, materials, courses, attendanceClasses, teacherLiveSessions] = await Promise.all([
        request("/api/teacher/dashboard"), request("/api/teacher/assignments"), request("/api/files?purpose=study_material"), request("/api/courses"), request("/api/teacher/classes"), request("/api/teacher/live-sessions")
      ]);
      Object.assign(state, { stats, assignments, materials, practiceCourses: courses, attendanceClasses, teacherLiveSessions });
      state.careerVacancies = await request("/api/careers").catch(() => []);
      state.wellbeingCases = await request("/api/teacher/wellbeing/cases");
    } else if (role === "parent") {
      const [parentStudents, parentCommunicationOptions] = await Promise.all([request("/api/parent/students"), request("/api/parent/communication-options")]);
      Object.assign(state, { parentStudents, parentCommunicationOptions });
      const parentFeeAccounts = {};
      await Promise.all(parentStudents.map(async child => { parentFeeAccounts[child.id] = await request("/api/parent/students/" + child.id + "/fee-account"); }));
      state.parentFeeAccounts = parentFeeAccounts;
      state.myWellbeingReports = await request("/api/wellbeing/my-reports");
      const portfolios = {};
      await Promise.all(parentStudents.map(async child => { portfolios[child.id] = await request("/api/parent/students/" + child.id + "/competencies"); }));
      state.cbcParentPortfolios = portfolios;
    } else if (role === "guest") {
      const [practiceCourses, materials] = await Promise.all([request("/api/courses"),request("/api/files?purpose=study_material")]);
      Object.assign(state,{practiceCourses,materials});
      // Keep the guest on the guest home page after sign-in; uploads are opened from its navigation.
    } else if (role === "school_admin") {
      const schools = await request("/api/admin/schools");
      Object.assign(state, { schools });
      state.financeSchoolId = Number(schools[0]?.id || 0);
      if (state.financeSchoolId) {
        const id = state.financeSchoolId;
        const [financeOptions, financeCharges, financeLedger, financePaymentChannel, bankAccountsResult, bankReconciliationResult, webhookEndpointsResult, webhookEventsResult] = await Promise.all([
          request("/api/admin/schools/" + id + "/finance-options"),
          request("/api/admin/schools/" + id + "/fee-charges"),
          request("/api/admin/schools/" + id + "/fee-ledger"),
          request("/api/admin/schools/" + id + "/payment-channel"),
          request("/api/admin/schools/" + id + "/bank-accounts"),
          request("/api/admin/schools/" + id + "/bank-reconciliation"),
          request("/api/admin/schools/" + id + "/bank-webhook-endpoints").catch(() => ({endpoints:[]})),
          request("/api/admin/schools/" + id + "/bank-webhook-events").catch(() => ({events:[]}))
        ]);
        Object.assign(state, { financeOptions, financeCharges, financeLedger, financePaymentChannel, financeBankAccounts: bankAccountsResult.accounts || [], financeBankReconciliation: bankReconciliationResult.transactions || [], financeWebhookEndpoints: webhookEndpointsResult.endpoints || [], financeWebhookEvents: webhookEventsResult.events || [] });
        state.attendanceClasses = await request("/api/admin/schools/" + id + "/classes");
        const [terms, teacherCandidates] = await Promise.all([
          request("/api/admin/schools/" + id + "/terms"),
          request("/api/admin/schools/" + id + "/staff-candidates")
        ]);
        state.academicTerms[id] = terms;
        state.users = teacherCandidates.map(item => ({id:item.id,full_name:item.full_name,role:"teacher",is_active:true}));
        state.assignments = await request("/api/teacher/assignments");
        state.materials = await request("/api/files?purpose=study_material");
      }
      tab = "dashboard";
    } else if (role === "administrator") {
      // Platform admin loads only the school registry; no school records or private content.
      const schools = await request("/api/admin/schools");
      Object.assign(state, { schools, stats: {}, users: [], courses: [], assignments: [], materials: [] });
    } else {
      state.error = "This dashboard is not available for the current account role.";
    }
    if (role === "school_admin") {
      const schoolId=Number(state.schools?.[0]?.id||0);
      if(schoolId){state.wellbeingCases=await request("/api/admin/wellbeing/cases");}
    }
    if (["teacher","parent","school_admin"].includes(role)) {
      state.communicationThreads = await request("/api/communication/threads");
    }
    if (role !== "guest") {
      state.announcements = await request("/api/announcements");
      state.timetable = await request("/api/timetable");
      const [timetableSubstitutions, calendarEvents] = await Promise.all([
        request("/api/timetable/substitutions"), request("/api/calendar/events")
      ]);
      Object.assign(state, { timetableSubstitutions, calendarEvents });
    }
  } catch (error) { state.error = error.message; }
  render();
}

function shell(content) {
  const nav = user.role === "guest" ? [["dashboard","Guest home"],["materials","My uploads"]] : user.role === "school_admin" ? [["dashboard","Overview"],["school-profile","School profile"],["people","Students & admissions"],["attendance","Attendance"],["exams","Examinations"],["reports","Report cards"],["analytics","Academic analytics"],["timetable","Timetable"],["announcements","Announcements"],["communication","Messages"],["competencies","CBC assessment"],["interventions","Learner support"],["wellbeing","Safeguarding"],["materials","Learning materials"],["assignments","Assignments"],["hr","Staff & HR"],["payroll","Payroll"],["finance","Finance & fees"],["library","Library"],["transport","Transport"],["assets","Facilities & assets"],["activities","Clubs & activities"]] : user.role === "administrator" ? [["dashboard","Overview"],["registered-schools","Registered schools"]] : [["dashboard","Overview"],["announcements","Announcements"]];
  if (user.role === "student") nav.push(["fees","My fees"],["interventions","My support plan"],["competencies","CBC portfolio"],["wellbeing","Wellbeing & support"],["study-plan","Study planner"],["learning","Learning centre"],["practice","Practice exams"],["exam-results","Exam results"],["live-classroom","Live classroom"],["timetable","Timetable"]);
  if (user.role === "parent") nav.push(["fees","School fees"],["interventions","Learning support"],["competencies","CBC portfolios"],["wellbeing","Wellbeing & support"],["parent","My children"],["timetable","Timetable"],["communication","Messages"]);
  if (user.role === "teacher") nav.push(["careers","Job opportunities"],["interventions","Learner interventions"],["competencies","CBC assessment"],["wellbeing","Safeguarding cases"],["communication","Messages"],["teaching","Teaching workspace"],["live-classroom","Live classroom"],["timetable","Timetable"],["attendance","Attendance"],["exams","Examinations"],["reports","Performance reports"],["analytics","Exam analytics"],["hr","Staff & HR"],["payroll","Payroll & payslips"]);
  if (user.role === "teacher") nav.push(["assignments","Assignments"],["materials","Study materials"]);



  const navIcons = {dashboard:"⌂",announcements:"◉",fees:"▤",interventions:"✳",competencies:"✦",wellbeing:"♡","study-plan":"◷",learning:"▱",practice:"✎","exam-results":"▥","live-classroom":"◉",timetable:"▦",communication:"✉",careers:"↗",teaching:"▣",attendance:"✓",exams:"▤",reports:"▥",analytics:"⌁",hr:"♙",payroll:"▧",assignments:"☷",materials:"▤",finance:"◈",people:"♧",schools:"⌂"};
  const firstName = (user.full_name || "there").trim().split(/\s+/)[0];
  const todayLabel = new Date().toLocaleDateString("en-KE",{weekday:"long",day:"numeric",month:"long",year:"numeric"});
  root.innerHTML = '<div class="app-shell"><aside class="sidebar"><a class="brand" href="#" aria-label="ExamPrep home"><span class="brand-mark small">EP</span><span class="brand-copy">ExamPrep <b>Kenya</b><small>LEARN · PRACTISE · PROGRESS</small></span></a><div class="workspace-label"><span>YOUR WORKSPACE</span><span class="workspace-live"></span></div><nav class="side-navigation">' +
    nav.map(([id,label],index) => '<button class="nav-item ' + (tab === id ? "active" : "") + '" data-tab="' + id + '"><span class="nav-icon" aria-hidden="true">' + (navIcons[id] || "•") + '</span><span class="nav-label">' + label + '</span>' + (tab === id ? '<span class="nav-active-dot"></span>' : '') + '</button>').join("") +
    '</nav><div class="sidebar-bottom"><div class="sidebar-help"><span class="help-icon">✦</span><div><b>Keep making progress</b><small>Your next step starts here.</small></div></div><div class="user-mini"><div class="avatar">' + esc((user.full_name || "U").slice(0,1).toUpperCase()) + '</div><div class="user-mini-copy"><b>' + esc(user.full_name) + '</b><small>' + esc(roleName(user.role)) + '</small></div><button class="logout-icon" id="logout" aria-label="Sign out" title="Sign out">↗</button></div></div></aside>' +
    '<main class="main-area"><header class="topbar"><div class="topbar-heading"><p class="topbar-date">' + esc(todayLabel) + '</p><h1>' + esc(tabTitle()) + '</h1><p class="topbar-subtitle">Welcome back, ' + esc(firstName) + '. Here is your workspace at a glance.</p></div><div class="topbar-actions"><span class="secure-indicator"><i></i> Secure workspace</span><div class="top-user"><span class="top-user-avatar">' + esc((user.full_name || "U").slice(0,1).toUpperCase()) + '</span><span><b>' + esc(firstName) + '</b><small>' + esc(roleName(user.role)) + '</small></span></div></div></header><section class="content"><div class="content-inner">' + notice() + content + '</div></section></main></div>';
  document.querySelectorAll("[data-tab]").forEach((button) => button.addEventListener("click", async () => { tab=button.dataset.tab; if(tab==="payroll"){try{if(user.role==="teacher"){state.myPayslips=await request("/api/staff/me/payslips");}else{state.payrollSchoolId=Number(state.payrollSchoolId||state.schools?.[0]?.id||0);if(state.payrollSchoolId)await loadSchoolPayroll(state.payrollSchoolId);}}catch(error){state.error=error.message;}} if(tab==="hr"){try{state.hrSchoolId=Number(state.hrSchoolId||state.schools?.[0]?.id||0);if(state.hrSchoolId){const id=state.hrSchoolId;const [hrSummary,hrStaffResult,hrCandidates,hrLeaves]=await Promise.all([request("/api/admin/schools/"+id+"/hr-summary"),request("/api/admin/schools/"+id+"/staff"),request("/api/admin/schools/"+id+"/staff-candidates"),request("/api/admin/schools/"+id+"/leave-requests")]);Object.assign(state,{hrSummary,hrStaff:hrStaffResult.staff||[],hrCandidates,hrLeaves});await loadSchoolEmployment(id);}}catch(error){state.error=error.message;}} if(tab==="finance"){try{state.financeSchoolId=Number(state.financeSchoolId||state.schools?.[0]?.id||0);if(state.financeSchoolId){const id=state.financeSchoolId;const [financeOptions,financeCharges,financeLedger,financePaymentChannel,bankAccountsResult,bankReconciliationResult]=await Promise.all([request("/api/admin/schools/"+id+"/finance-options"),request("/api/admin/schools/"+id+"/fee-charges"),request("/api/admin/schools/"+id+"/fee-ledger"),request("/api/admin/schools/"+id+"/payment-channel"),request("/api/admin/schools/"+id+"/bank-accounts"),request("/api/admin/schools/"+id+"/bank-reconciliation")]);Object.assign(state,{financeOptions,financeCharges,financeLedger,financePaymentChannel,financeBankAccounts:bankAccountsResult.accounts||[],financeBankReconciliation:bankReconciliationResult.transactions||[]});await loadSchoolFinanceOperations(id);}}catch(error){state.error=error.message;}} if(tab==="fees"&&user.role==="student"){try{state.studentFeeAccount=await request("/api/student/fee-account");}catch(error){state.error=error.message;}} if(tab==="interventions"){try{if(user.role==="teacher"){state.interventionOptions=await request("/api/teacher/intervention-options");const d=await request("/api/teacher/intervention-dashboard");state.interventionDashboard=d;state.interventionPlans=d.plans;}else if(user.role==="administrator"){state.interventionPlans=[];state.interventionDashboard=null;}else if(user.role==="student")state.studentInterventionPlans=await request("/api/student/intervention-plans");else if(user.role==="parent"&&state.parentStudentId)state.parentInterventionPlans=await request("/api/parent/students/"+state.parentStudentId+"/intervention-plans");}catch(error){state.error=error.message;}} render(); }));
  document.querySelector("#logout").addEventListener("click", () => { token=""; user=null; localStorage.removeItem("examprep_token"); localStorage.removeItem("examprep_user"); authView(); });


  const payrollSchoolSelect=document.querySelector("#payroll-school-select");
  if(payrollSchoolSelect)payrollSchoolSelect.addEventListener("change",async()=>{try{await loadSchoolPayroll(Number(payrollSchoolSelect.value));render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll(".payroll-salary-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(form);const payload=Object.fromEntries(d.entries());for(const k of ["basic_salary_kes","recurring_allowances_kes","recurring_deductions_kes"])payload[k]=Number(payload[k]||0);try{await request("/api/admin/schools/"+state.payrollSchoolId+"/payroll/staff/"+form.dataset.payrollStaff+"/salary",{method:"PUT",body:JSON.stringify(payload)});state.message="Salary profile saved.";await loadSchoolPayroll(state.payrollSchoolId);render();}catch(error){state.error=error.message;render();}}));
  const payrollRunForm=document.querySelector("#payroll-run-create");
  if(payrollRunForm)payrollRunForm.addEventListener("submit",async event=>{event.preventDefault();const period=new FormData(payrollRunForm).get("period").split("-");try{const run=await request("/api/admin/schools/"+state.payrollSchoolId+"/payroll/runs",{method:"POST",body:JSON.stringify({period_year:Number(period[0]),period_month:Number(period[1])})});state.message="Draft payroll generated.";await loadSchoolPayroll(state.payrollSchoolId);state.payrollSelectedRun=await request("/api/admin/schools/"+state.payrollSchoolId+"/payroll/runs/"+run.id);render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-payroll-view]").forEach(button=>button.addEventListener("click",async()=>{try{state.payrollSelectedRun=await request("/api/admin/schools/"+state.payrollSchoolId+"/payroll/runs/"+button.dataset.payrollView);render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-payroll-approve]").forEach(button=>button.addEventListener("click",async()=>{if(!confirm("Approve this payroll? Approved payslips become visible to staff and the payroll snapshot is locked."))return;try{state.payrollSelectedRun=await request("/api/admin/schools/"+state.payrollSchoolId+"/payroll/runs/"+button.dataset.payrollApprove+"/approve",{method:"POST"});await loadSchoolPayroll(state.payrollSchoolId);state.message="Payroll approved. Payslips are now available to staff.";render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-payslip-print]").forEach(button=>button.addEventListener("click",async()=>{try{const p=await request("/api/staff/me/payslips/"+button.dataset.payslipPrint);const w=window.open("","_blank");if(!w)throw new Error("Allow pop-ups to print your payslip.");w.document.write('<html><head><title>ExamPrep payslip</title><style>body{font:14px Arial;padding:32px;color:#172033}h1{font-size:22px}table{width:100%;border-collapse:collapse;margin-top:20px}td{padding:12px;border-bottom:1px solid #ddd}td:last-child{text-align:right}</style></head><body><h1>'+String(p.school_name).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))+'</h1><h2>Payslip · '+p.period_label+'</h2><p>'+p.staff_name+'</p><table>'+[['Basic salary',p.basic_salary_kes],['Allowances',p.allowances_kes],['Gross pay',p.gross_pay_kes],['Deductions',p.deductions_kes],['Net pay',p.net_pay_kes]].map(x=>'<tr><td>'+x[0]+'</td><td>KES '+Number(x[1]).toLocaleString()+'</td></tr>').join("")+'</table><p>Approved: '+new Date(p.approved_at).toLocaleString()+'</p></body></html>');w.document.close();w.print();}catch(error){state.error=error.message;render();}}));
  const hrSchoolSelect=document.querySelector("#hr-school-select");
  if(hrSchoolSelect)hrSchoolSelect.addEventListener("change",async()=>{try{state.hrSchoolId=Number(hrSchoolSelect.value);const id=state.hrSchoolId;const [hrSummary,hrStaffResult,hrCandidates,hrLeaves]=await Promise.all([request("/api/admin/schools/"+id+"/hr-summary"),request("/api/admin/schools/"+id+"/staff"),request("/api/admin/schools/"+id+"/staff-candidates"),request("/api/admin/schools/"+id+"/leave-requests")]);Object.assign(state,{hrSummary,hrStaff:hrStaffResult.staff||[],hrCandidates,hrLeaves});await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}});
  const hrRefresh=document.querySelector("#hr-refresh");
  if(hrRefresh)hrRefresh.addEventListener("click",async()=>{try{const id=state.hrSchoolId;const [hrSummary,hrStaffResult,hrCandidates,hrLeaves]=await Promise.all([request("/api/admin/schools/"+id+"/hr-summary"),request("/api/admin/schools/"+id+"/staff"),request("/api/admin/schools/"+id+"/staff-candidates"),request("/api/admin/schools/"+id+"/leave-requests")]);Object.assign(state,{hrSummary,hrStaff:hrStaffResult.staff||[],hrCandidates,hrLeaves});await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}});
  const hrStaffForm=document.querySelector("#hr-staff-create");
  if(hrStaffForm)hrStaffForm.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(hrStaffForm);const payload=Object.fromEntries(d.entries());payload.user_id=Number(payload.user_id);payload.start_date=payload.start_date||null;try{await request("/api/admin/schools/"+state.hrSchoolId+"/staff",{method:"POST",body:JSON.stringify(payload)});state.message="Staff profile created.";const id=state.hrSchoolId;const [hrStaffResult,hrCandidates,hrSummary]=await Promise.all([request("/api/admin/schools/"+id+"/staff"),request("/api/admin/schools/"+id+"/staff-candidates"),request("/api/admin/schools/"+id+"/hr-summary")]);Object.assign(state,{hrStaff:hrStaffResult.staff||[],hrCandidates,hrSummary});await loadSchoolEmployment(id);render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-hr-leave]").forEach(button=>button.addEventListener("click",async()=>{const decision=button.dataset.hrDecision;const note=prompt("Optional decision note:")||"";try{await request("/api/admin/schools/"+state.hrSchoolId+"/leave-requests/"+button.dataset.hrLeave,{method:"PATCH",body:JSON.stringify({status:decision,decision_note:note})});state.hrLeaves=await request("/api/admin/schools/"+state.hrSchoolId+"/leave-requests");state.hrSummary=await request("/api/admin/schools/"+state.hrSchoolId+"/hr-summary");state.message="Leave request "+decision+".";render();}catch(error){state.error=error.message;render();}}));
  const careersRefresh=document.querySelector("#careers-refresh");
  if(careersRefresh)careersRefresh.addEventListener("click",async()=>{try{state.careerVacancies=await request("/api/careers");render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll(".career-application-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(form).entries());try{await request("/api/schools/"+form.dataset.careerSchool+"/careers/"+form.dataset.careerVacancy+"/applications",{method:"POST",body:JSON.stringify(d)});state.message="Application submitted successfully.";state.careerVacancies=await request("/api/careers");render();}catch(error){state.error=error.message;render();}}));
  const vacancyForm=document.querySelector("#hr-vacancy-form");
  if(vacancyForm)vacancyForm.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(vacancyForm).entries());d.closing_date=d.closing_date||null;try{await request("/api/admin/schools/"+state.hrSchoolId+"/recruitment/vacancies",{method:"POST",body:JSON.stringify(d)});state.message="Vacancy published.";await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-vacancy-close]").forEach(b=>b.addEventListener("click",async()=>{try{await request("/api/admin/schools/"+state.hrSchoolId+"/recruitment/vacancies/"+b.dataset.vacancyClose,{method:"PATCH",body:JSON.stringify({status:"closed"})});await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-application-review]").forEach(b=>b.addEventListener("click",async()=>{const note=prompt("Optional decision note:")||"";try{await request("/api/admin/schools/"+state.hrSchoolId+"/recruitment/applications/"+b.dataset.applicationReview,{method:"PATCH",body:JSON.stringify({status:b.dataset.reviewStatus,decision_note:note})});await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-application-onboard]").forEach(b=>b.addEventListener("click",async()=>{if(!confirm("Create a staff profile and onboarding checklist for this offered teacher?"))return;try{await request("/api/admin/schools/"+state.hrSchoolId+"/recruitment/applications/"+b.dataset.applicationOnboard+"/onboard",{method:"POST"});state.message="Candidate onboarded. Complete the document checklist.";const [hrStaffResult,hrSummary]=await Promise.all([request("/api/admin/schools/"+state.hrSchoolId+"/staff"),request("/api/admin/schools/"+state.hrSchoolId+"/hr-summary")]);state.hrStaff=hrStaffResult.staff||[];state.hrSummary=hrSummary;await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll(".onboarding-document-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(form).entries());try{await request("/api/admin/schools/"+state.hrSchoolId+"/onboarding/"+form.dataset.onboardingDocument,{method:"PATCH",body:JSON.stringify(d)});state.message="Onboarding record updated.";await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}}));
  const contractForm=document.querySelector("#hr-contract-form");
  if(contractForm)contractForm.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(contractForm).entries());const staffId=d.staff_profile_id;delete d.staff_profile_id;d.end_date=d.end_date||null;try{await request("/api/admin/schools/"+state.hrSchoolId+"/staff/"+staffId+"/contracts",{method:"POST",body:JSON.stringify(d)});state.message="Contract record created.";await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-contract-status]").forEach(b=>b.addEventListener("click",async()=>{try{await request("/api/admin/schools/"+state.hrSchoolId+"/contracts/"+b.dataset.contractStatus,{method:"PATCH",body:JSON.stringify({status:b.dataset.nextStatus})});await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll(".disciplinary-update-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(form).entries());d.hearing_date=d.hearing_date||null;try{await request("/api/admin/schools/"+state.hrSchoolId+"/disciplinary-cases/"+form.dataset.disciplinaryCase,{method:"PATCH",body:JSON.stringify(d)});state.message="Disciplinary record updated.";await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}}));
  const disciplinaryForm=document.querySelector("#hr-disciplinary-form");
  if(disciplinaryForm)disciplinaryForm.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(disciplinaryForm).entries());const staffId=d.staff_profile_id;delete d.staff_profile_id;d.hearing_date=d.hearing_date||null;try{await request("/api/admin/schools/"+state.hrSchoolId+"/staff/"+staffId+"/disciplinary-cases",{method:"POST",body:JSON.stringify(d)});state.message="Confidential case opened.";await loadSchoolEmployment(state.hrSchoolId);render();}catch(error){state.error=error.message;render();}});
  const hrAttendanceForm=document.querySelector("#hr-attendance-form");
  if(hrAttendanceForm)hrAttendanceForm.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(hrAttendanceForm);const records=state.hrStaff.filter(x=>x.is_active).map(x=>({staff_profile_id:x.id,status:d.get("staff_"+x.id),note:""}));try{await request("/api/admin/schools/"+state.hrSchoolId+"/staff-attendance",{method:"POST",body:JSON.stringify({attendance_date:d.get("attendance_date"),records})});state.message="Staff attendance saved for "+d.get("attendance_date")+".";render();}catch(error){state.error=error.message;render();}});

}

function guestWorkspace() {
  return '<section class="workspace-hero"><div><p class="eyebrow">GUEST LEARNING SPACE</p><h2>Explore learning at your own pace.</h2><p>Browse published courses and upload your own educational resources without joining a school.</p><button class="primary" data-tab="materials">Open my private materials →</button></div></section><div class="stats-grid">'+statCard("Available courses",(state.practiceCourses||[]).length)+statCard("My private uploads",(state.materials||[]).length)+'</div><div class="panel"><h3>Guest privacy</h3><p>Your uploads are visible only to this guest session. Schools cannot browse or download them.</p></div><div class="panel"><h3>Explore courses</h3>'+((state.practiceCourses||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.title)+'</b><small>'+esc(x.category)+' · '+esc(x.subject)+'</small></div><span class="pill">Published</span></div>').join("")||'<p class="muted">No public courses are available yet.</p>')+'</div>';
}
function schoolProfileWorkspace() {
  const school=(state.schools||[])[0];
  if(!school)return '<div class="empty">No school is linked to this administrator account.</div>';
  return '<div class="section-heading"><div><p class="eyebrow">YOUR SCHOOL</p><h2>'+esc(school.name)+'</h2><p>Manage your institution details and public-facing school identity.</p></div><span class="pill">'+(school.is_active?"Active":"Pending approval")+'</span></div><div class="school-branding-preview">'+(school.cover_image_url?'<img class="school-branding-cover" src="'+esc(school.cover_image_url)+'" alt="School cover image">':'<div class="school-branding-cover school-branding-placeholder">Add a school cover image</div>')+'<div class="school-branding-identity">'+(school.logo_url?'<img src="'+esc(school.logo_url)+'" alt="School logo">':'<span>'+esc(school.name.split(/\\s+/).filter(Boolean).slice(0,2).map(x=>x[0]).join("").toUpperCase())+'</span>')+'<div><b>'+esc(school.name)+'</b><small>'+esc(school.county||"County not set")+' · '+esc(school.code)+'</small></div></div></div><form id="school-branding-form" class="panel school-branding-form"><h3>School identity and images</h3><p class="muted">Add secure HTTPS image links for your official logo and a school photograph. These appear on your administrator welcome page.</p><label>School logo image URL<input name="logo_url" type="url" placeholder="https://..." value="'+esc(school.logo_url||"")+'"></label><label>School cover photograph URL<input name="cover_image_url" type="url" placeholder="https://..." value="'+esc(school.cover_image_url||"")+'"></label><button class="primary">Save school branding</button></form><div class="stats-grid">'+statCard("School code",school.code)+statCard("County",school.county||"Not set")+statCard("Classes",school.classes??"—")+'</div><div class="panel"><p>This workspace is scoped to your school. Other schools’ learners, finances and teaching materials are not available here.</p></div>';
}
function platformRegisteredSchoolsWorkspace() {
  const schools=state.schools||[];
  return '<div class="section-heading"><div><p class="eyebrow">PLATFORM OPERATIONS</p><h2>Registered schools</h2><p>Review registrations and activation status. School-level records and private learning materials are managed by each school.</p></div></div><form id="school-form" class="panel create-panel"><h3>Register a school</h3><div class="question-option-grid"><label>School name<input name="name" required maxlength="200"></label><label>School code<input name="code" required maxlength="40" pattern="[A-Za-z0-9_-]+"></label></div><label>County<input name="county" maxlength="100"></label><button class="primary">Register school</button></form><div class="stats-grid">'+statCard("Registered schools",schools.length)+statCard("Active",schools.filter(x=>x.is_active).length)+statCard("Awaiting approval",schools.filter(x=>!x.is_active).length)+'</div>'+(schools.map(x=>'<article class="panel school-card"><div class="panel-head"><div><span class="pill">'+esc(x.code)+'</span><h3>'+esc(x.name)+'</h3><p class="muted">'+esc(x.county||"County not set")+'</p></div><span class="pill">'+(x.is_active?"Active":"Pending approval")+'</span></div>'+(x.is_active?"":'<button class="primary" data-approve-school="'+x.id+'">Approve school & activate principal</button>')+'</article>').join("")||'<div class="empty">No schools have registered yet.</div>');
}
function tabTitle() { return ({ "school-profile":"School profile", "registered-schools":"Registered schools", careers:"Teaching job opportunities", finance:"School finance & fees", hr:"Staff & human resources", payroll:"Payroll & payslips", fees:"School fee account", interventions:"Learner intervention & recovery", dashboard:"Your dashboard", practice:"Practice exams", learning:"Learning centre", teaching:"Teaching workspace", assignments:"Assignments", materials:"Study materials", people:"Platform management", schools:"School management", attendance:"Attendance register", exams:"Examination management", reports:"Class performance reports", analytics:"Examination analytics", parent:"Parent portal", announcements:"Announcements", "study-plan":"Study planner & revision goals", wellbeing:"Student wellbeing & safeguarding", competencies:"CBC competencies & learner portfolios", "live-classroom":"Live classroom", timetable:"Class timetable" })[tab] || "Dashboard"; }
function statCard(label, value) { return '<article class="stat-card"><span>' + esc(label) + '</span><strong>' + esc(value ?? 0) + '</strong></article>'; }
function fileCard(file) {
  return '<article class="file-card"><div class="file-icon">FILE</div><div class="file-info"><b>' + esc(file.original_name) + '</b><small>' + Math.max(1, Math.round((file.size_bytes || 0)/1024)) + ' KB</small></div><button class="secondary" data-download="' + file.id + '">Download</button></article>';
}
function assignmentCard(item) {
  const submitted = !!item.submitted;
  const dueDate = item.due_at ? new Date(item.due_at) : null;
  const hoursToDue = dueDate ? (dueDate.getTime() - Date.now()) / 3600000 : null;
  const dueReminder = !submitted && hoursToDue !== null && hoursToDue >= 0 && hoursToDue <= 48 ? " · Due soon — submit within 48 hours" : (!submitted && hoursToDue !== null && hoursToDue < 0 ? " · Overdue — late submission may still be accepted" : "");
  const rubric = (item.rubric || []).map(x => '<li><b>'+esc(x.title)+'</b> · '+esc(x.points)+' points '+(x.description?'<span class="muted">'+esc(x.description)+'</span>':'')+'</li>').join('');
  return '<article class="panel assignment"><div class="panel-head"><div><span class="pill">' + (submitted ? (item.submitted_late ? "Submitted late" : "Submitted") : "Awaiting submission") + '</span><h3>' + esc(item.title) + '</h3></div><span class="muted small-text">' + (item.due_at ? "Due " + esc(new Date(item.due_at).toLocaleString()) : "No due date") + '</span></div><p>' + esc(dueReminder) + '</p><p>' + esc(item.instructions || "No additional instructions.") + '</p>' +
    (item.teacher ? '<small class="muted">Teacher: ' + esc(item.teacher) + '</small>' : "") +
    (rubric ? '<div class="rubric-preview"><b>Marking rubric</b><ul>'+rubric+'</ul></div>' : '') +
    (submitted ? '<div class="result-line">Score: ' + esc(item.score ?? "Pending") + ' / 100 · ' + esc(item.feedback || "No feedback yet") + (item.submitted_at?' · Submitted '+esc(new Date(item.submitted_at).toLocaleString()):'') + '</div>' :
    '<form class="submit-form" data-assignment="' + item.id + '"><label>Your response<textarea name="response" rows="3" placeholder="Write your answer here..."></textarea></label><label class="file-input">Attach your work (PDF or image)<input name="attachment" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp"></label><button class="primary">Submit assignment</button></form>') + '</article>';
}
function classReportsWorkspace() {
  const options = state.attendanceClasses.map(item => '<option value="' + item.id + '"' + (state.reportClassId === item.id ? ' selected' : '') + '>' + esc(item.school_name + ' · ' + item.name + (item.stream ? ' ' + item.stream : '')) + '</option>').join('');
  const report = state.classReport;
  if (state.reportCard) return reportCardWorkspace();
  const termOptions = state.classTerms.map(term => '<option value="' + term.id + '"' + (state.selectedTermId === term.id ? ' selected' : '') + '>' + esc(term.name + ' · ' + term.academic_year + ' · ' + term.start_date + ' to ' + term.end_date) + '</option>').join('');
  const termReport = state.termReport;
  return '<div class="section-heading"><div><h2>Class performance</h2><p>Review full-year results or focus on an individual academic term.</p></div></div>' +
    '<div class="panel"><div class="form-grid"><label>Select class<select id="report-class"><option value="">Choose a class</option>' + options + '</select></label><div class="form-actions"><button class="primary" id="load-class-report">Generate annual report</button></div></div></div>' +
    (report && state.classTerms.length ? '<div class="panel"><div class="form-grid"><label>Select academic term<select id="report-term"><option value="">Choose a term</option>' + termOptions + '</select></label><div class="form-actions"><button class="secondary" id="load-term-report">Generate term report</button></div></div></div>' : '') +
    (["administrator","school_admin"].includes(user.role) && report ? '<div class="panel"><button class="secondary" id="load-report-card-queue">Review report cards</button></div>' + (state.adminReportCards.length ? '<div class="panel"><h3>Report-card approval queue</h3>' + state.adminReportCards.map(item => '<div class="review-row"><div><b>' + esc(item.student_name) + '</b><small>' + esc(item.academic_year) + ' · ' + esc(item.status) + (item.teacher_comment ? ' · ' + esc(item.teacher_comment) : '') + '</small></div><div class="form-actions"><button class="secondary" data-review-report-card="' + item.id + '">Review</button>' + (item.status === 'draft' ? '<button class="primary" data-approve-report-card="' + item.id + '">Approve</button>' : '<span class="pill">Approved</span>') + '</div></div>').join('') + '</div>' : '') : '') +
    (!report ? '<div class="empty">Choose a class to generate its performance report.</div>' :
      '<div class="stats-grid">' +
      statCard("Learners", report.summary.students) +
      statCard("Class quiz average", report.summary.class_average_percentage == null ? "No data" : report.summary.class_average_percentage + "%") +
      statCard("Quiz attempts", report.summary.quiz_attempts) +
      statCard("Attendance", report.summary.attendance_percentage == null ? "No data" : report.summary.attendance_percentage + "%") +
      '</div><div class="panel"><h3>Subject performance</h3>' +
      (report.subject_performance.length ? '<div class="table-wrap"><table><thead><tr><th>Subject</th><th>Attempts</th><th>Average</th></tr></thead><tbody>' + report.subject_performance.map(x => '<tr><td>' + esc(x.subject) + '</td><td>' + x.attempts + '</td><td>' + x.average_percentage + '%</td></tr>').join('') + '</tbody></table></div>' : '<p class="muted">No quiz attempts recorded yet.</p>') +
      '</div><div class="panel"><h3>Learner ranking and attendance</h3><div class="table-wrap"><table><thead><tr><th>Rank</th><th>Learner</th><th>Quiz attempts</th><th>Average</th><th>Attendance</th><th>Report card</th></tr></thead><tbody>' +
      report.learners.map(x => '<tr><td>' + (x.rank ?? '—') + '</td><td>' + esc(x.student_name) + '</td><td>' + x.quiz_attempts + '</td><td>' + (x.average_percentage == null ? '—' : x.average_percentage + '%') + '</td><td>' + (x.attendance_percentage == null ? '—' : x.attendance_percentage + '%') + '</td><td><button class="secondary" data-report-card="' + x.student_id + '" data-report-class="' + report.class.id + '">Open</button></td></tr>').join('') +
      '</tbody></table></div><p class="tiny muted">Attendance percentage is based on recorded class sessions; late arrivals count as present. Learners without quiz attempts are unranked.</p></div>') +
    (termReport ? '<div class="panel"><p class="eyebrow">TERM RESULTS · ' + esc(termReport.term.name) + '</p><h3>' + esc(termReport.term.academic_year) + ' · ' + esc(termReport.term.start_date) + ' to ' + esc(termReport.term.end_date) + '</h3><div class="stats-grid">' +
      statCard("Term quiz average", termReport.summary.class_average_percentage == null ? "No data" : termReport.summary.class_average_percentage + "%") +
      statCard("Term quiz attempts", termReport.summary.quiz_attempts) +
      statCard("Term attendance", termReport.summary.attendance_percentage == null ? "No data" : termReport.summary.attendance_percentage + "%") +
      '</div><h4>Term learner results</h4><div class="table-wrap"><table><thead><tr><th>Rank</th><th>Learner</th><th>Attempts</th><th>Average</th><th>Attendance</th></tr></thead><tbody>' +
      termReport.learners.map(x => '<tr><td>' + (x.rank ?? '—') + '</td><td>' + esc(x.student_name) + '</td><td>' + x.quiz_attempts + '</td><td>' + (x.average_percentage == null ? '—' : x.average_percentage + '%') + '</td><td>' + (x.attendance_percentage == null ? '—' : x.attendance_percentage + '%') + '</td><td>' + (user.role === "teacher" && termReport.term.status === "closed" ? '<button class="secondary" data-create-term-card="' + x.student_id + '">Prepare card</button>' : '—') + '</td></tr>').join('') +
      '</tbody></table></div>' + (["administrator","school_admin"].includes(user.role) ? '<button class="secondary" id="load-term-card-queue">Review term cards</button>' : '') +
      (state.adminTermReportCards.length ? '<div class="panel"><h4>Term report-card approval queue</h4>' + state.adminTermReportCards.map(item => '<div class="review-row"><div><b>' + esc(item.student_name) + '</b><small>' + esc(item.term_name) + ' · ' + esc(item.status) + (item.teacher_comment ? ' · ' + esc(item.teacher_comment) : '') + '</small></div><div class="form-actions"><button class="secondary" data-review-term-card="' + item.id + '">Review</button>' + (item.status === "draft" ? '<button class="primary" data-approve-term-card="' + item.id + '">Approve</button>' : '<span class="pill">Approved</span>') + '</div></div>').join('') + '</div>' : '') + '</div>' : '');
}

function reportCardWorkspace() {
  const card = state.reportCard;
  const attendance = card.summary.attendance || {};
  return '<div class="report-actions"><button class="secondary" id="back-class-report">← Back</button>' + (["administrator","school_admin"].includes(user.role) && card.approval?.status === "draft" ? '<button class="primary" id="approve-open-report-card">Approve report card</button>' : '') + '<button class="primary" id="print-report-card">Print / Save as PDF</button></div>' +
    '<article class="panel report-card-print" id="printable-report-card">' +
    '<div class="report-card-header"><div><p class="eyebrow">EXAMPREP KENYA · STUDENT REPORT</p><h2>' + esc(card.school.name) + '</h2><p>' + esc(card.class.level || card.class.name) + ' ' + esc(card.class.stream || '') + ' · Academic year ' + esc(card.class.academic_year) + (card.term ? ' · ' + esc(card.term.name) : '') + '</p></div><div class="report-card-stamp">' + (card.term ? esc(card.term.name).toUpperCase() + '<br>REPORT' : 'ACADEMIC<br>REPORT') + '</div></div>' +
    '<div class="report-identity"><div><small>STUDENT NAME</small><strong>' + esc(card.student.name) + '</strong></div><div><small>CLASS</small><strong>' + esc(card.class.name + (card.class.stream ? " " + card.class.stream : "")) + '</strong></div><div><small>ISSUED</small><strong>' + esc(card.issued_at) + '</strong></div></div>' +
    '<h3>Academic performance</h3><div class="table-wrap"><table><thead><tr><th>Subject</th><th>Quiz attempts</th><th>Questions</th><th>Score</th><th>Average</th><th>Grade</th></tr></thead><tbody>' +
    card.subjects.map(x => '<tr><td>' + esc(x.subject) + '</td><td>' + x.attempts + '</td><td>' + x.total + '</td><td>' + x.score + '</td><td>' + (x.average_percentage == null ? 'No data' : x.average_percentage + '%') + '</td><td>' + esc(x.grade || '—') + '</td></tr>').join('') +
    '</tbody></table></div><div class="report-card-stats"><div><small>Overall quiz average</small><strong>' + (card.summary.average_percentage == null ? 'No data' : card.summary.average_percentage + '%') + '</strong></div><div><small>Quiz attempts</small><strong>' + card.summary.quiz_attempts + '</strong></div><div><small>Attendance rate</small><strong>' + (card.summary.attendance_percentage == null ? 'No data' : card.summary.attendance_percentage + '%') + '</strong></div></div>' +
    '<h3>Attendance record</h3><div class="report-attendance"><span>Present: <b>' + (attendance.present || 0) + '</b></span><span>Late: <b>' + (attendance.late || 0) + '</b></span><span>Absent: <b>' + (attendance.absent || 0) + '</b></span><span>Excused: <b>' + (attendance.excused || 0) + '</b></span><span>Total sessions: <b>' + card.summary.attendance_sessions + '</b></span></div>' +
    '<h3>Teacher comments</h3>' + (user.role === "teacher" ? '<textarea class="report-comment" id="report-card-comment" rows="4" placeholder="Add a teacher comment...">' + esc(card.teacher_comment || state.reportCardComment || '') + '</textarea><div class="report-actions"><button class="primary" id="save-report-card">Save comment and submit for approval</button></div>' : '<p>' + esc(card.teacher_comment || 'No teacher comment provided.') + '</p>') +
    '<div class="report-signatures"><div>Class teacher signature</div><div>Parent / guardian signature</div><div>School stamp</div></div><p class="report-card-footnote">Status: ' + esc(card.approval?.status || 'not saved') + (card.term ? ' · ' + esc(card.term.name) : '') + '. Parent access is enabled only after administrator approval.</p></article>';
}

function examResultSlip(result, isParent = false) {
  if (!result) return "";
  return '<div class="panel exam-result-slip"><div class="panel-head"><div><p class="eyebrow">OFFICIAL EXAMINATION RESULT</p><h2>' + esc(result.school || "School") + '</h2><p class="muted">'+esc(result.exam.title)+' · '+esc(result.exam.academic_year)+'</p></div><span class="pill">Published</span></div>' +
    '<div class="stats-grid">' + statCard("Learner", result.student.full_name) + statCard("Class position", result.class_position ? result.class_position + " / " + result.class_size : "—") + statCard("Total score", result.total_score + " / " + result.total_max_marks) + statCard("Overall percentage", result.percentage == null ? "—" : result.percentage + "%") + statCard("Grade", result.grade || "Not configured") + '</div>' +
    '<h3>Subject performance</h3><div class="table-wrap"><table><thead><tr><th>Subject</th><th>Paper</th><th>Score</th><th>Maximum</th><th>Subject %</th><th>Grade</th><th>Comment</th></tr></thead><tbody>' + result.subjects.map(subject => subject.papers.map(paper => '<tr><td>'+esc(subject.subject)+'</td><td>'+esc(paper.paper)+'</td><td>'+esc(paper.score)+'</td><td>'+esc(paper.max_marks)+'</td><td>'+esc(subject.percentage)+'%</td><td>'+esc(subject.grade || '—')+'</td><td>'+esc(paper.comment || "—")+'</td></tr>').join("")).join("") + '</tbody></table></div>' +
    '<div class="result-signatures"><span>Class teacher</span><span>Parent / guardian</span><span>School stamp</span></div><button class="primary" id="print-exam-result">Print / Save as PDF</button></div>';
}


function examinationAnalyticsWorkspace() {
  const schools = (state.schools || []).map(x => '<option value="'+x.id+'"'+(state.analyticsSchoolId===x.id?' selected':'')+'>'+esc(x.name)+' · '+esc(x.county)+'</option>').join('');
  const classes = (state.attendanceClasses || []).map(x => '<option value="'+x.id+'"'+(state.analyticsClassId===x.id?' selected':'')+'>'+esc((x.school_name ? x.school_name+' · ' : '')+x.name+(x.stream?' '+x.stream:''))+'</option>').join('');
  const data=state.analyticsData;
  const exams=(data?.examinations || []).map(x=>'<option value="'+x.id+'"'+(state.analyticsExamId===x.id?' selected':'')+'>'+esc(x.title+' · '+x.start_date)+'</option>').join('');
  let html='<div class="section-heading"><div><h2>Examination analytics</h2><p>Analysis uses published examinations and administrator-approved papers only. The support benchmark is 50%.</p></div><button class="secondary" id="print-analytics">Print report</button></div>';
  html+='<div class="panel"><div class="form-grid">';
  if(["administrator","school_admin"].includes(user.role)) html+='<label>School<select id="analytics-school"><option value="">Choose a school</option>'+schools+'</select></label>';
  else html+='<label>Assigned class<select id="analytics-class"><option value="">All assigned classes</option>'+classes+'</select></label>';
  html+='<div class="form-actions"><button class="primary" id="load-analytics">Generate analytics</button></div></div>';
  if(data && exams.length) html+='<div class="form-grid"><label>Published examination filter<select id="analytics-exam"><option value="">All published examinations</option>'+exams+'</select></label><div class="form-actions"><button class="secondary" id="filter-analytics">Apply filter</button></div></div>';
  html+='</div>';
  if(!data) return html+'<div class="empty">Choose a school or assigned class to generate an examination analysis.</div>';
  const summary=data.summary||{};
  html+='<div class="stats-grid">'+statCard("Classes",summary.classes)+statCard("Learners",summary.students)+statCard("Published exams",summary.exams)+statCard("Overall average",summary.average_percentage==null?"No data":summary.average_percentage+"%")+statCard("Pass rate · 50% benchmark",summary.pass_rate==null?"No data":summary.pass_rate+"%")+'</div>';
  html+='<div class="panel"><h3>Class comparison</h3><div class="table-wrap"><table><thead><tr><th>Class</th><th>Learners</th><th>Assessed</th><th>Average</th><th>Pass rate</th></tr></thead><tbody>'+(data.classes||[]).map(x=>'<tr><td>'+esc(x.class_name+(x.stream?' '+x.stream:''))+'</td><td>'+x.students+'</td><td>'+x.learners_assessed+'</td><td>'+(x.average_percentage==null?'—':x.average_percentage+'%')+'</td><td>'+(x.pass_rate==null?'—':x.pass_rate+'%')+'</td></tr>').join('')+'</tbody></table></div></div>';
  html+='<div class="panel"><h3>Subject performance</h3><div class="table-wrap"><table><thead><tr><th>Subject</th><th>Classes</th><th>Marked papers</th><th>Average</th></tr></thead><tbody>'+(data.subjects||[]).map(x=>'<tr><td>'+esc(x.subject)+'</td><td>'+x.classes+'</td><td>'+x.marks+'</td><td>'+(x.average_percentage==null?'—':x.average_percentage+'%')+'</td></tr>').join('')+'</tbody></table></div></div>';
  if(["administrator","school_admin"].includes(user.role)) html+='<div class="panel"><h3>Teacher / subject performance</h3><div class="table-wrap"><table><thead><tr><th>Teacher</th><th>Subjects</th><th>Marked papers</th><th>Average</th></tr></thead><tbody>'+(data.teachers||[]).map(x=>'<tr><td>'+esc(x.teacher_name)+'</td><td>'+esc(x.subjects.join(", "))+'</td><td>'+x.marks+'</td><td>'+(x.average_percentage==null?'—':x.average_percentage+'%')+'</td></tr>').join('')+'</tbody></table></div></div>';
  html+='<div class="panel"><h3>Learners needing academic support</h3><p class="muted">Learners below the 50% benchmark across the selected published examination set.</p>'+((data.learners_needing_support||[]).length?'<div class="table-wrap"><table><thead><tr><th>Learner</th><th>Class</th><th>Average</th><th>Support indicator</th></tr></thead><tbody>'+(data.learners_needing_support||[]).map(x=>'<tr><td>'+esc(x.student_name)+'</td><td>'+esc(x.class_name)+'</td><td>'+x.average_percentage+'%</td><td>'+esc(x.reason)+'</td></tr>').join('')+'</tbody></table></div>':'<p>No learners are currently below the support benchmark in this selection.</p>')+'</div>';
  const progress=data.academic_progress||{};
  html+='<div class="panel"><h3>Academic progress across terms</h3><p class="muted">Based on approved term report cards. Comparisons are shown only where published school records exist.</p>'+
    ((progress.term_trends||[]).length?'<div class="table-wrap"><table><thead><tr><th>Academic year</th><th>Term</th><th>Learners reported</th><th>Average</th><th>Attendance</th></tr></thead><tbody>'+progress.term_trends.map(x=>'<tr><td>'+esc(x.academic_year)+'</td><td>'+esc(x.term)+'</td><td>'+x.learners_reported+'</td><td>'+x.average_percentage+'%</td><td>'+(x.attendance_percentage==null?'—':x.attendance_percentage+'%')+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">No approved term report cards are available for trend analysis yet.</p>')+'</div>';
  html+='<div class="panel"><h3>Class improvement by term</h3>'+
    ((progress.class_term_trends||[]).length?'<div class="table-wrap"><table><thead><tr><th>Class</th><th>Year</th><th>Term</th><th>Learners reported</th><th>Average</th></tr></thead><tbody>'+progress.class_term_trends.map(x=>'<tr><td>'+esc(x.class_name+(x.stream?' '+x.stream:''))+'</td><td>'+esc(x.academic_year)+'</td><td>'+esc(x.term)+'</td><td>'+x.learners_reported+'</td><td>'+x.average_percentage+'%</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">Class term comparisons will appear after report cards are approved.</p>')+'</div>';
  html+='<div class="panel"><h3>Learner improvement tracker</h3>'+
    ((progress.learner_progress||[]).length?'<div class="table-wrap"><table><thead><tr><th>Learner</th><th>Class</th><th>Latest average</th><th>Change vs previous term</th><th>Attendance</th></tr></thead><tbody>'+progress.learner_progress.map(x=>'<tr><td>'+esc(x.student_name)+'</td><td>'+esc(x.class_name)+'</td><td>'+x.latest_average+'%</td><td>'+(x.change_from_previous_term==null?'Not enough terms':(x.change_from_previous_term>0?'+':'')+x.change_from_previous_term+' pp')+'</td><td>'+(x.latest_attendance==null?'—':x.latest_attendance+'%')+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">No approved learner term records available yet.</p>')+'</div>';
  html+='<div class="panel"><h3>Early learner-support indicators</h3><p class="muted">These are prompts for teacher review, not diagnoses or automatic learner labels. Indicators include low term averages, low attendance and a marked decline.</p>'+
    ((progress.learners_needing_support||[]).length?'<div class="table-wrap"><table><thead><tr><th>Learner</th><th>Class</th><th>Latest average</th><th>Attendance</th><th>Change</th><th>Review indicators</th></tr></thead><tbody>'+progress.learners_needing_support.map(x=>'<tr><td>'+esc(x.student_name)+'</td><td>'+esc(x.class_name)+'</td><td>'+x.latest_average+'%</td><td>'+(x.latest_attendance==null?'—':x.latest_attendance+'%')+'</td><td>'+(x.change_from_previous_term==null?'—':x.change_from_previous_term+' pp')+'</td><td>'+x.reasons.map(esc).join('<br>')+'</td></tr>').join('')+'</tbody></table></div>':'<p>No early-support indicators were found in the approved term records.</p>')+'</div>';
  return html;
}


function announcementsWorkspace() {
  const rows = state.announcements || [];
  let html = '<div class="section-heading"><div><h2>School announcements</h2><p>Important updates for your school and classes. Unread notices are marked clearly.</p></div><span class="pill">'+rows.filter(item=>!item.is_read).length+' unread</span></div>';
  if (["teacher","administrator","school_admin"].includes(user.role)) {
    const targets = user.role === "administrator"
      ? '<label>School<select name="school_id" required><option value="">Choose school</option>'+(state.schools||[]).map(item=>'<option value="'+item.id+'">'+esc(item.name)+'</option>').join('')+'</select></label><label>Class (optional)<select name="class_id"><option value="">Whole school</option>'+(state.attendanceClasses||[]).map(item=>'<option value="'+item.id+'">'+esc(item.school_name+' · '+item.name+(item.stream?' '+item.stream:''))+'</option>').join('')+'</select></label>'
      : user.role === "school_admin"
        ? '<label>School<select name="school_id" required><option value="">Choose school</option>'+(state.schools||[]).map(item=>'<option value="'+item.id+'">'+esc(item.name)+'</option>').join('')+'</select></label><label>Class (optional)<select name="class_id"><option value="">Whole school</option>'+(state.attendanceClasses||[]).map(item=>'<option value="'+item.id+'">'+esc(item.name+(item.stream?' '+item.stream:''))+'</option>').join('')+'</select></label>'
        : '<label>Class<select name="class_id" required><option value="">Choose assigned class</option>'+(state.attendanceClasses||[]).map(item=>'<option value="'+item.id+'">'+esc(item.school_name+' · '+item.name+(item.stream?' '+item.stream:''))+'</option>').join('')+'</select></label>';
    html += '<form id="announcement-form" class="panel create-panel"><h3>Publish an announcement</h3>'+targets+'<label>Title<input name="title" required minlength="3" maxlength="180"></label><label>Message<textarea name="body" rows="5" required maxlength="10000"></textarea></label><button class="primary">Publish announcement</button></form>';
  }
  html += rows.length ? rows.map(item=>'<article class="panel announcement-card"><div class="panel-head"><div><span class="pill">'+(item.class_id?'Class notice':'School-wide')+'</span><h3>'+esc(item.title)+'</h3><small class="muted">'+esc(item.school_name)+(item.class_name?' · '+esc(item.class_name):'')+' · '+esc(item.author_name)+'</small></div><span class="tiny">'+esc(new Date(item.published_at).toLocaleString())+'</span></div><p>'+esc(item.body)+'</p><div class="form-actions">'+(item.is_read?'<span class="pill">Read</span>':'<button class="secondary" data-read-announcement="'+item.id+'">Mark as read</button>')+'</div></article>').join('') : '<div class="empty">There are no announcements for your school or classes yet.</div>';
  return html;
}



function competencyWorkspace() {
  const levelLabel = x => ({exceeding:"Exceeding expectations",meeting:"Meeting expectations",approaching:"Approaching expectations",emerging:"Emerging"}[x] || x);
  const portfolio = user.role === "parent" ? state.cbcParentPortfolios : null;
  if (user.role === "student") {
    const rows = state.cbcPortfolio || [];
    return '<div class="section-heading"><div><h2>My CBC learner portfolio</h2><p>Evidence of skills, knowledge and learning progress recorded by your teachers.</p></div></div>' +
      (rows.length ? '<div class="panel"><div class="table-wrap"><table><thead><tr><th>Learning area</th><th>Strand / sub-strand</th><th>Achievement</th><th>Evidence</th><th>Teacher</th><th>Date</th></tr></thead><tbody>' +
      rows.map(x=>'<tr><td>'+esc(x.learning_area)+'</td><td>'+esc(x.strand)+(x.sub_strand?' · '+esc(x.sub_strand):'')+'<small>'+esc(x.outcome)+'</small></td><td><span class="pill">'+esc(levelLabel(x.achievement_level))+'</span></td><td>'+esc(x.evidence)+'</td><td>'+esc(x.teacher_name)+'</td><td>'+esc(x.assessed_on)+'</td></tr>').join('') +
      '</tbody></table></div></div>' : '<div class="empty">Your CBC portfolio is waiting for teachers to record learning evidence.</div>');
  }
  if (user.role === "parent") {
    const children = state.parentStudents || [];
    return '<div class="section-heading"><div><h2>CBC learner portfolios</h2><p>Review competency progress and evidence for learners linked to your account.</p></div></div>' +
      (children.map(child=>{const rows=(portfolio||{})[child.id]||[];return '<section class="panel"><h3>'+esc(child.full_name)+'</h3>'+(rows.length?'<div class="table-wrap"><table><thead><tr><th>Learning area</th><th>Outcome</th><th>Achievement</th><th>Evidence</th><th>Date</th></tr></thead><tbody>'+rows.map(x=>'<tr><td>'+esc(x.learning_area)+'</td><td>'+esc(x.outcome)+'</td><td>'+esc(levelLabel(x.achievement_level))+'</td><td>'+esc(x.evidence)+'</td><td>'+esc(x.assessed_on)+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">No competency evidence has been recorded yet.</p>')+'</section>';}).join('') || '<div class="empty">No linked learners found.</div>');
  }
  if (["administrator","school_admin"].includes(user.role)) {
    const schools=state.schools||[];
    return '<div class="section-heading"><div><h2>Curriculum outcomes</h2><p>Configure school-specific CBC learning outcomes by class level and learning area.</p></div></div>' +
      schools.map(s=>'<section class="panel"><h3>'+esc(s.name)+' · '+esc(s.code)+'</h3><form class="cbc-outcome-form" data-cbc-school="'+s.id+'"><div class="form-grid"><label>Class level<input name="class_level" required placeholder="Grade 4 / Form 1"></label><label>Learning area<input name="learning_area" required placeholder="Mathematics"></label><label>Strand<input name="strand" placeholder="Numbers"></label><label>Sub-strand<input name="sub_strand" placeholder="Whole numbers"></label></div><label>Learning outcome<textarea name="outcome" minlength="8" required placeholder="Describe the expected learner knowledge, skill or competency"></textarea></label><button class="primary">Add CBC outcome</button></form>' +
      ((state.cbcOutcomesBySchool||{})[s.id]||[]).map(x=>'<article class="review-row"><div><b>'+esc(x.class_level)+' · '+esc(x.learning_area)+'</b><small>'+esc(x.strand)+(x.sub_strand?' / '+esc(x.sub_strand):'')+' — '+esc(x.outcome)+'</small></div></article>').join('')+'</section>').join('') || '<div class="empty">Register a school before adding CBC outcomes.</div>';
  }
  const classes=state.attendanceClasses||[];
  const outcomes=state.cbcOutcomes||[];
  const roster=state.cbcRoster||[];
  return '<div class="section-heading"><div><h2>CBC assessment workspace</h2><p>Record observable learner evidence against configured curriculum outcomes.</p></div></div>' +
    '<section class="panel"><label>Class / stream<select id="cbc-class"><option value="">Choose a class</option>'+classes.map(x=>'<option value="'+x.id+'" '+(Number(state.cbcClassId)===x.id?'selected':'')+'>'+esc(x.school_name)+' · '+esc(x.name)+' '+esc(x.stream||'')+' · '+esc(x.academic_year)+'</option>').join('')+'</select></label><button class="primary" id="load-cbc-class">Load outcomes and learners</button></section>' +
    (state.cbcClassId?'<section class="panel"><h3>Assess a learner</h3>'+(outcomes.length?'<form id="cbc-assessment-form"><label>Learner<select name="student_id" required><option value="">Choose learner</option>'+roster.map(x=>'<option value="'+x.id+'">'+esc(x.full_name)+'</option>').join('')+'</select></label><label>Learning outcome<select name="outcome_id" required><option value="">Choose outcome</option>'+outcomes.map(x=>'<option value="'+x.id+'">'+esc(x.learning_area)+' · '+esc(x.strand)+' · '+esc(x.outcome)+'</option>').join('')+'</select></label><div class="form-grid"><label>Achievement level<select name="achievement_level"><option value="emerging">Emerging</option><option value="approaching">Approaching expectations</option><option value="meeting">Meeting expectations</option><option value="exceeding">Exceeding expectations</option></select></label><label>Assessment date<input type="date" name="assessed_on" value="'+new Date().toISOString().slice(0,10)+'"></label></div><label>Evidence / teacher observation<textarea name="evidence" required minlength="5" placeholder="Describe what the learner demonstrated, produced or explained"></textarea></label><button class="primary">Save learner evidence</button></form>':'<p class="muted">No outcomes are configured for this class level. Ask an administrator to add CBC outcomes first.</p>')+'</section>' : '') + (state.cbcClassId && (state.cbcAssessments||[]).length ? '<section class="panel"><h3>Recent learner evidence</h3><div class="table-wrap"><table><thead><tr><th>Learner</th><th>Learning area</th><th>Achievement</th><th>Evidence</th><th>Date</th></tr></thead><tbody>'+(state.cbcAssessments||[]).map(x=>'<tr><td>'+esc((roster.find(s=>s.id===x.student_id)||{}).full_name||('Learner #'+x.student_id))+'</td><td>'+esc(x.learning_area)+'</td><td>'+esc(levelLabel(x.achievement_level))+'</td><td>'+esc(x.evidence)+'</td><td>'+esc(x.assessed_on)+'</td></tr>').join('')+'</tbody></table></div></section>' : '');
}
function studyPlannerWorkspace() {
  const plan = state.studyPlan || {tasks:[],weekly_target_minutes:300,completed_minutes_this_week:0,weekly_progress_percentage:0,planned_minutes_this_week:0,pending_tasks:0,overdue_tasks:0};
  const today = new Date().toISOString().slice(0,10);
  let html = '<div class="section-heading"><div><h2>My study planner</h2><p>Turn your revision goals into manageable daily tasks and track your consistency.</p></div></div>';
  html += '<div class="stats-grid">' + statCard('Weekly target', plan.weekly_target_minutes + ' min') + statCard('Completed this week', plan.completed_minutes_this_week + ' min') + statCard('Pending tasks', plan.pending_tasks) + statCard('Overdue tasks', plan.overdue_tasks) + '</div>';
  html += '<section class="panel study-progress-panel"><div class="panel-head"><div><h3>Weekly revision goal</h3><p class="muted">' + plan.completed_minutes_this_week + ' of ' + plan.weekly_target_minutes + ' minutes completed</p></div><b>' + plan.weekly_progress_percentage + '%</b></div><div class="progress-track"><span style="width:' + plan.weekly_progress_percentage + '%"></span></div><form id="study-goal-form" class="inline-form"><label>Weekly target (minutes)<input type="number" name="weekly_target_minutes" min="30" max="3000" step="15" value="' + plan.weekly_target_minutes + '" required></label><button class="secondary">Update goal</button></form></section>';
  html += '<form id="study-task-form" class="panel create-panel"><h3>Add a revision task</h3><div class="form-grid"><label>Task title<input name="title" minlength="3" maxlength="180" placeholder="e.g. Revise quadratic equations" required></label><label>Subject<input name="subject" maxlength="120" placeholder="Mathematics"></label><label>Study date<input type="date" name="target_date" min="' + today + '" value="' + today + '" required></label><label>Estimated time (minutes)<input type="number" name="estimated_minutes" min="5" max="480" value="30" required></label><label>Priority<select name="priority"><option value="normal">Normal</option><option value="high">High</option><option value="low">Low</option></select></label></div><label>Notes (optional)<textarea name="description" rows="2" maxlength="3000" placeholder="What do you want to cover?"></textarea></label><button class="primary">Add to my study plan</button></form>';
  const tasks = plan.tasks || [];
  html += '<section class="panel"><div class="panel-head"><div><h3>Revision schedule</h3><p class="muted">Mark tasks complete as you finish them.</p></div></div>';
  html += tasks.length ? tasks.map(t => '<article class="study-task ' + (t.status==='completed'?'is-complete':'') + '"><div class="study-task-main"><div class="study-task-meta"><span class="pill">' + esc(t.subject||'General') + '</span><span class="pill priority-' + esc(t.priority) + '">' + esc(t.priority) + ' priority</span>' + (t.status==='pending'&&t.target_date<today?'<span class="pill overdue">Overdue</span>':'') + '</div><h4>' + esc(t.title) + '</h4><p>' + esc(t.description||'No notes added.') + '</p><small>' + esc(t.target_date) + ' · ' + esc(t.estimated_minutes) + ' minutes · ' + esc(t.status) + '</small></div><div class="study-task-actions">' + (t.status==='pending'?'<button class="secondary" data-study-complete="' + t.id + '">Mark complete</button>':'<span class="pill">Completed</span>') + '<button class="text-button" data-study-delete="' + t.id + '">Delete</button></div></article>').join('') : '<p class="muted">Your revision plan is empty. Add your first task above.</p>';
  html += '</section>';
  return html;
}

function wellbeingWorkspace() {
  const categories = ["bullying","safety","mental_wellbeing","health_concern","neglect","harassment","other"];
  let html = '<div class="section-heading"><div><h2>Student wellbeing & safeguarding</h2><p>Confidential reporting and carefully restricted follow-up.</p></div></div>';
  html += '<div class="notice warning"><b>Not an emergency service.</b> If someone is in immediate danger, contact local emergency services or a trusted adult/school safeguarding lead now. Do not wait for an app response.</div>';
  if (user.role === "student" || user.role === "parent") {
    const learnerOptions = user.role === "parent" ? (state.parentStudents || []).map(x=>'<option value="'+x.id+'">'+esc(x.full_name)+'</option>').join("") : "";
    html += '<form id="wellbeing-report-form" class="panel create-panel"><h3>Submit a confidential concern</h3>'+(user.role==="parent"?'<label>Learner<select name="student_id" required>'+learnerOptions+'</select></label>':'<p class="muted">This report will be linked to your learner account.</p>')+'<div class="form-grid"><label>Concern type<select name="category" required>'+categories.map(x=>'<option value="'+x+'">'+esc(x.replaceAll("_"," ")) +'</option>').join("")+'</select></label><label>Urgency<select name="urgency"><option value="normal">Normal</option><option value="urgent">Urgent</option><option value="immediate">Immediate safety concern</option></select></label></div><label>What happened? Share only what is necessary<textarea name="description" rows="5" minlength="10" maxlength="12000" required></textarea></label><button class="primary">Submit confidential report</button><p class="muted">Your report is visible to you and authorised safeguarding staff only. Internal follow-up notes are not shared in this view.</p></form>';
    const mine = state.myWellbeingReports || [];
    html += '<section class="panel"><h3>My submitted reports</h3>'+(mine.length?'<div class="table-wrap"><table><thead><tr><th>Reference</th><th>Category</th><th>Urgency</th><th>Status</th><th>Submitted</th></tr></thead><tbody>'+mine.map(x=>'<tr><td>#'+x.id+'</td><td>'+esc(x.category)+'</td><td>'+esc(x.urgency)+'</td><td>'+esc(x.status)+'</td><td>'+esc(new Date(x.created_at).toLocaleDateString())+'</td></tr>').join("")+'</tbody></table></div>':'<p class="muted">You have not submitted any reports.</p>')+'</section>';
    return html;
  }
  const cases = state.wellbeingCases || [];
  html += '<section class="panel"><h3>'+(["administrator","school_admin"].includes(user.role)?"School safeguarding cases":"Cases assigned to you") +'</h3>'+(cases.length?'<div class="table-wrap"><table><thead><tr><th>Case</th><th>Learner</th><th>Concern</th><th>Urgency</th><th>Status</th><th>Assigned to</th><th></th></tr></thead><tbody>'+cases.map(x=>'<tr><td>#'+x.id+'</td><td>'+esc(x.student_name)+'</td><td>'+esc(x.category)+'</td><td>'+esc(x.urgency)+'</td><td>'+esc(x.status)+'</td><td>'+esc(x.assignee_name||"Unassigned")+'</td><td><button class="secondary" data-open-wellbeing="'+x.id+'">Review</button></td></tr>').join("")+'</tbody></table></div>':'<p class="muted">No safeguarding cases are currently assigned or recorded.</p>')+'</section>';
  const detail = state.wellbeingDetail;
  if (detail) {
    html += '<section class="panel"><div class="panel-head"><div><h3>Case #'+detail.id+' · '+esc(detail.student_name||"Your report")+'</h3><p>'+esc(detail.category)+' · '+esc(detail.urgency)+' · '+esc(detail.status)+'</p></div><button class="secondary" data-clear-wellbeing>Close</button></div><p class="case-description">'+esc(detail.description)+'</p>';
    if(["administrator","school_admin"].includes(user.role)) {
      const teachers=(state.users||[]).filter(x=>x.role==="teacher"&&x.is_active);
      html += '<form data-update-wellbeing="'+detail.id+'" class="form-grid"><label>Status<select name="status">'+["open","reviewing","referred","resolved"].map(x=>'<option '+(detail.status===x?"selected":"")+' value="'+x+'">'+x+'</option>').join("")+'</select></label><label>Assign to teacher<select name="assigned_to"><option value="">Unassigned</option>'+teachers.map(x=>'<option value="'+x.id+'" '+(detail.assigned_to===x.id?"selected":"")+'">'+esc(x.full_name)+'</option>').join("")+'</select></label><button class="primary">Save case</button></form>';
    }
    html += '<h4>Referrals</h4>'+(detail.referrals||[]).map(r=>'<article class="case-note"><b>'+esc(r.referral_type.replaceAll("_"," "))+' · '+esc(r.destination)+'</b><p>'+esc(r.reason)+'</p><small>Recorded by '+esc(r.created_by)+' · '+esc(new Date(r.created_at).toLocaleString())+'</small></article>').join("")+'<form id="wellbeing-referral-form" class="form-grid"><label>Referral type<select name="referral_type"><option value="school_counsellor">School counsellor</option><option value="health_provider">Health provider</option><option value="child_protection">Child protection</option><option value="emergency_services">Emergency services</option><option value="other">Other</option></select></label><label>Referral destination<input name="destination" minlength="2" maxlength="180" required></label><label>Reason<textarea name="reason" rows="2" minlength="5" maxlength="5000" required></textarea></label><button class="primary">Record referral</button></form><h4>Restricted follow-up notes</h4>'+(detail.internal_notes||[]).map(n=>'<article class="case-note"><b>'+esc(n.author)+'</b><p>'+esc(n.note)+'</p><small>'+esc(new Date(n.created_at).toLocaleString())+'</small></article>').join("")+'<form id="wellbeing-note-form"><label>Add internal note<textarea name="note" rows="3" minlength="3" maxlength="5000" required></textarea></label><button class="primary">Save follow-up note</button></form></section>';
  }
  return html;
}
function communicationWorkspace() {
  const threads = state.communicationThreads || [];
  let html = '<div class="section-heading"><div><h2>Parent–teacher messages</h2><p>Private, learner-linked conversations between a parent and an assigned class teacher.</p></div><span class="pill">'+threads.filter(x=>x.unread).length+' unread</span></div>';
  if (user.role === "parent") {
    const options = (state.parentCommunicationOptions || []).map(x => '<option value="' + x.student_id + ':' + x.class_id + ':' + x.teacher_id + '">' + esc(x.student_name + " · " + x.class_name + " · " + x.teacher_name + (x.subject ? " (" + x.subject + ")" : "")) + '</option>').join("");
    html += '<form id="communication-start-form" class="panel create-panel"><h3>Start a conversation</h3><label>Child, class and assigned teacher<select name="assignment" required><option value="">Choose a teacher</option>' + options + '</select></label><label>Subject<input name="subject" required maxlength="180"></label><label>Message<textarea name="message" required maxlength="10000" rows="4"></textarea></label><button class="primary">Send message</button></form>';
  }
  html += '<div class="communication-layout"><section class="panel"><h3>Conversations</h3>'+(threads.length ? threads.map(t=>'<button class="communication-thread '+(state.selectedCommunicationThread===t.id?'active':'')+'" data-open-communication="'+t.id+'"><b>'+esc(t.subject)+'</b><small>'+esc(user.role==='parent'?t.teacher_name:t.parent_name)+' · '+esc(t.student_name)+'</small><span>'+esc(t.last_message||'No messages yet')+'</span>'+(t.unread?'<em>Unread</em>':'')+'</button>').join('') : '<div class="empty">No conversations yet.</div>')+'</section><section class="panel"><h3>Conversation</h3>';
  const selected=threads.find(t=>t.id===state.selectedCommunicationThread);
  if(selected) {
    html += '<div class="panel-head"><div><b>'+esc(selected.subject)+'</b><small class="muted">'+esc(selected.student_name)+' · '+esc(selected.teacher_name)+' / '+esc(selected.parent_name)+'</small></div><span class="pill">'+esc(selected.status)+'</span></div><div class="message-list">'+(state.communicationMessages||[]).map(m=>'<article class="message-bubble '+(m.sender_id===user.id?'mine':'')+'"><small>'+esc(m.sender_name)+' · '+esc(m.sender_role)+'</small><p>'+esc(m.body)+'</p><small>'+esc(new Date(m.sent_at).toLocaleString())+(m.sender_id===user.id&&m.read_at?' · Read':'')+'</small></article>').join('')+'</div>';
    if(selected.status==='open') html += '<form id="communication-reply-form"><label>Reply<textarea name="body" rows="3" required maxlength="10000"></textarea></label><button class="primary">Send reply</button></form>';
    if(user.role==='administrator') html += '<button class="secondary" data-toggle-communication="'+selected.id+'" data-status="'+(selected.status==='open'?'closed':'open')+'">'+(selected.status==='open'?'Close conversation':'Reopen conversation')+'</button>';
  } else html += '<div class="empty">Choose a conversation to read and reply.</div>';
  html += '</section></div>';
  return html;
}

function timetableWorkspace() {
  const rows = state.timetable || [];
  const days = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
  let html = '<div class="section-heading"><div><h2>Class timetable & school calendar</h2><p>Weekly lessons, planned substitutions and one-off school events.</p></div></div>';
  if (["administrator","school_admin"].includes(user.role)) {
    const classes = (state.attendanceClasses || []).map(item => '<option value="' + item.id + '">' + esc(item.school_name + ' · ' + item.name + (item.stream ? ' ' + item.stream : '') + ' · ' + item.academic_year) + '</option>').join('');
    const teachers = (state.users || []).filter(item => item.role === "teacher" && item.is_active).map(item => '<option value="' + item.id + '">' + esc(item.full_name) + '</option>').join('');
    const terms = Object.values(state.academicTerms || {}).flat().map(term => '<option value="' + term.id + '">' + esc(term.name + ' · ' + term.academic_year) + '</option>').join('');
    html += '<form id="timetable-form" class="panel create-panel"><h3>Add a lesson slot</h3><div class="form-grid"><label>Class<select name="class_id" required><option value="">Choose class</option>' + classes + '</select></label><label>Academic term<select name="term_id" required><option value="">Choose term</option>' + terms + '</select></label><label>Subject<input name="subject" required maxlength="120"></label><label>Teacher<select name="teacher_id" required><option value="">Choose assigned subject teacher</option>' + teachers + '</select></label><label>Day<select name="weekday" required>' + days.map((day,index) => '<option value="' + index + '">' + day + '</option>').join('') + '</select></label><label>Room / venue<input name="room" maxlength="120"></label><label>Starts<input type="time" name="start_time" required></label><label>Ends<input type="time" name="end_time" required></label></div><p class="muted">New slots are saved as drafts. Clash checks run before saving and publishing.</p><button class="primary">Save timetable draft</button></form>';
    html += '<form id="calendar-event-form" class="panel create-panel"><h3>Add a one-off school event</h3><div class="form-grid"><label>School<select name="school_id" required><option value="">Choose school</option>' + (state.schools || []).map(school => '<option value="' + school.id + '">' + esc(school.name) + '</option>').join('') + '</select></label><label>Class scope (optional)<select name="class_id"><option value="">Whole school</option>' + (state.attendanceClasses || []).map(item => '<option value="' + item.id + '">' + esc(item.school_name + ' · ' + item.name + (item.stream ? ' ' + item.stream : '')) + '</option>').join('') + '</select></label><label>Academic term<select name="term_id" required><option value="">Choose term</option>' + terms + '</select></label><label>Event title<input name="title" required maxlength="180"></label><label>Type<select name="event_type"><option value="school_event">School event</option><option value="assembly">Assembly</option><option value="sports">Sports day</option><option value="examination">Examination</option><option value="meeting">Meeting</option><option value="holiday">Holiday</option></select></label><label>Date<input name="event_date" type="date" required></label><label>Venue<input name="venue" maxlength="160"></label><label>Starts (optional)<input name="start_time" type="time"></label><label>Ends (optional)<input name="end_time" type="time"></label></div><label>Description<textarea name="description" rows="2"></textarea></label><button class="primary">Save event draft</button></form>';
  }
  if (rows.length) {
    const grouped = rows.reduce((acc,item) => ((acc[item.weekday] ||= []).push(item),acc), {});
    html += Object.keys(grouped).sort((a,b)=>Number(a)-Number(b)).map(day => '<section class="panel"><h3>' + days[Number(day)] + '</h3><div class="table-wrap"><table><thead><tr><th>Time</th><th>Class</th><th>Subject</th><th>Teacher</th><th>Room</th><th>Term</th>' + (user.role === "administrator" ? '<th>Actions</th>' : '') + '</tr></thead><tbody>' +
      grouped[day].map(item => '<tr><td>' + esc(item.start_time + '–' + item.end_time) + '</td><td>' + esc(item.class_name) + '</td><td>' + esc(item.subject) + '</td><td>' + esc(item.teacher_name) + '</td><td>' + esc(item.room || '—') + '</td><td>' + esc(item.term_name + ' ' + item.academic_year) + '</td>' + (user.role === "administrator" ? '<td>' + esc(item.status) + (item.status !== "cancelled" ? ' <button class="secondary" data-edit-timetable="' + item.id + '">Edit</button><button class="secondary" data-timetable-history="' + item.id + '">History</button>' : '') + (item.status === "draft" ? ' <button class="secondary" data-timetable-status="' + item.id + '" data-status="published">Publish</button>' : item.status === "published" ? ' <button class="secondary" data-timetable-status="' + item.id + '" data-status="cancelled">Cancel</button><button class="secondary" data-substitute="' + item.id + '">Substitute</button>' : '') + '</td>' : '') + '</tr>').join('') + '</tbody></table></div></section>').join('');
  } else {
    html += '<div class="empty">No timetable slots are available for your account yet.</div>';
  }
  if (user.role === "administrator" && rows.some(item => item.status === "published")) {
    const teachers = (state.users || []).filter(item => item.role === "teacher" && item.is_active).map(item => '<option value="' + item.id + '">' + esc(item.full_name) + '</option>').join('');
    html += '<section class="panel"><h3>Record a teacher substitution</h3><form id="substitution-form"><div class="form-grid"><label>Published lesson<select name="entry_id" required><option value="">Choose lesson</option>' + rows.filter(item => item.status === "published").map(item => '<option value="' + item.id + '">' + esc(item.class_name + ' · ' + item.subject + ' · ' + item.weekday_name + ' ' + item.start_time) + '</option>').join('') + '</select></label><label>Substitute teacher<select name="substitute_teacher_id" required><option value="">Choose teacher</option>' + teachers + '</select></label><label>Effective date<input name="effective_date" type="date" required></label><label>Reason<input name="reason" maxlength="500" required></label></div><button class="primary">Record substitution</button></form></section>';
  }
  html += '<section class="panel"><h3>Teacher substitutions</h3>' + ((state.timetableSubstitutions || []).length ? '<div class="table-wrap"><table><thead><tr><th>Date</th><th>Class</th><th>Subject</th><th>Original teacher</th><th>Substitute</th><th>Reason</th></tr></thead><tbody>' + state.timetableSubstitutions.map(item => '<tr><td>' + esc(item.effective_date) + '</td><td>' + esc(item.class_name) + '</td><td>' + esc(item.subject) + '</td><td>' + esc(item.original_teacher) + '</td><td>' + esc(item.substitute_teacher) + '</td><td>' + esc(item.reason) + '</td></tr>').join('') + '</tbody></table></div>' : '<p class="muted">No substitutions recorded.</p>') + '</section>';
  html += '<section class="panel"><h3>School calendar</h3>' + ((state.calendarEvents || []).length ? state.calendarEvents.map(item => '<article class="panel"><div class="panel-head"><div><span class="pill">' + esc(item.event_type) + '</span><h3>' + esc(item.title) + '</h3><small>' + esc(item.school_name + ' · ' + item.class_name) + '</small></div><span>' + esc(item.event_date) + '</span></div><p>' + esc(item.description) + '</p><p class="muted">' + esc((item.start_time ? item.start_time + '–' + item.end_time : 'All day') + (item.venue ? ' · ' + item.venue : '')) + '</p>' + (user.role === "administrator" ? '<span class="pill">' + esc(item.status) + '</span>' + (item.status === "draft" ? ' <button class="secondary" data-calendar-status="' + item.id + '" data-status="published">Publish</button>' : item.status === "published" ? ' <button class="secondary" data-calendar-status="' + item.id + '" data-status="cancelled">Cancel</button>' : '') : '') + '</article>').join('') : '<p class="muted">No calendar events are available.</p>') + '</section>';
  return html;
}
function liveClassroomWorkspace() {
  if (user.role === "student") {
    const rows = state.studentLiveSessions || [];
    return '<div class="section-heading"><h2>My live classes</h2><p>Sessions scheduled for classes where you are enrolled.</p></div>' +
      (rows.length ? rows.map(item => '<article class="panel"><div class="panel-head"><div><span class="pill">'+esc(item.status)+'</span><h3>'+esc(item.title)+'</h3><small>'+esc(item.teacher_name)+' · Class '+esc(item.class_id)+'</small></div><span>'+esc(new Date(item.starts_at).toLocaleString())+'</span></div><p>'+esc(item.description)+'</p><a href="'+esc(item.meeting_url)+'" target="_blank" rel="noopener noreferrer">Open meeting</a> '+(item.status!=="completed"?'<button class="primary" data-join-live="'+item.id+'">'+(item.joined?'Joined':'I joined the session')+'</button>':'<span class="pill">Completed</span>')+(item.recording_url?'<p><a href="'+esc(item.recording_url)+'" target="_blank" rel="noopener noreferrer">Watch recording</a></p>':'')+'</article>').join("") : '<div class="empty">No live classes have been scheduled for your enrolled classes yet.</div>');
  }
  const rows = state.teacherLiveSessions || [];
  const classOptions = (state.attendanceClasses || []).map(item => '<option value="'+item.id+'">'+esc(item.school_name+' · '+item.name+(item.stream?' '+item.stream:''))+'</option>').join("");
  return '<div class="section-heading"><h2>Live classroom planner</h2><p>Schedule a virtual lesson for a class you teach. Meetings are hosted by your selected provider.</p></div>' +
    '<form id="live-session-form" class="panel create-panel"><h3>Schedule a live lesson</h3><label>Class<select name="class_id" required><option value="">Choose a class</option>'+classOptions+'</select></label><label>Session title<input name="title" required maxlength="180"></label><label>Description<textarea name="description" rows="3"></textarea></label><div class="question-option-grid"><label>Starts<input name="starts_at" type="datetime-local" required></label><label>Ends<input name="ends_at" type="datetime-local" required></label></div><label>Meeting URL<input name="meeting_url" type="url" required placeholder="https://meet.google.com/..."></label><button class="primary">Schedule live class</button></form>' +
    (rows.length ? rows.map(item => '<article class="panel"><span class="pill">'+esc(item.status)+'</span><h3>'+esc(item.title)+'</h3><p>'+esc(new Date(item.starts_at).toLocaleString())+' · Class '+esc(item.class_id)+'</p><a href="'+esc(item.meeting_url)+'" target="_blank" rel="noopener noreferrer">Open meeting</a> '+(item.status==="scheduled"?'<button class="secondary" data-live-status="'+item.id+'" data-status="live">Mark live</button>':'')+(item.status==="live"?'<button class="secondary" data-live-status="'+item.id+'" data-status="completed">Complete session</button>':'')+'</article>').join("") : '<div class="empty">No sessions scheduled yet.</div>');
}
function studentExamResultsWorkspace() {
  let html = '<div class="section-heading"><div><h2>My examination results</h2><p>Published school examination results and your subject-by-subject performance.</p></div></div>';
  html += state.studentExams.length ? state.studentExams.map(exam => '<div class="review-row"><div><b>'+esc(exam.title)+'</b><small>'+esc(exam.exam_type)+' · '+esc(exam.class_name)+' · '+esc(exam.academic_year)+'</small></div><button class="secondary" data-student-exam-result="'+exam.id+'">View result slip</button></div>').join("") : '<div class="empty">No examination results have been published for your class yet.</div>';
  if (state.studentExamResult) html += examResultSlip(state.studentExamResult);
  return html;
}
function examinationsWorkspace() {
  const classes = state.attendanceClasses || [];
  const classOptions = classes.map(item => '<option value="' + item.id + '"' + (state.examClassId === item.id ? ' selected' : '') + '>' + esc(item.school_name + ' · ' + item.name + (item.stream ? ' ' + item.stream : '') + ' · ' + item.academic_year) + '</option>').join('');
  const exams = state.schoolExams || [];
  const exam = exams.find(item => item.id === state.selectedExamId);
  const papers = state.examPapers || [];
  const teacherOptions = (state.users || []).filter(item => item.role === "teacher" && item.is_active).map(item => '<option value="' + item.id + '"' + (user.role === "teacher" && item.id === user.id ? ' selected' : '') + '>' + esc(item.full_name) + '</option>').join("");
  const canSchedule = ["administrator","school_admin"].includes(user.role) || user.role === "teacher";
  let html = '<div class="section-heading"><div><h2>School examinations</h2><p>Create class examinations, schedule subject papers, enter marks and publish moderated results.</p></div></div>';
  if (!classes.length) return html + '<div class="empty">No classes are available. Set up a school class and teacher assignments first.</div>';
  html += '<div class="panel"><label>Class / stream<select id="exam-class"><option value="">Choose a class</option>' + classOptions + '</select></label><button class="primary" id="load-exams">Load examinations</button></div>';
  if (state.examClassId) {
    if (["administrator","school_admin"].includes(user.role)) html += '<form id="create-exam-form" class="panel"><h3>Create examination</h3><div class="question-option-grid"><label>Exam title<input name="title" required maxlength="180" placeholder="e.g. Term 1 Mid-Term"></label><label>Exam type<select name="exam_type"><option value="internal">Internal</option><option value="midterm">Mid-term</option><option value="endterm">End-term</option><option value="mock">Mock</option><option value="national">National</option></select></label><label>Start date<input type="date" name="start_date" required></label><label>End date<input type="date" name="end_date" required></label></div><button class="primary">Create examination</button></form>';
    html += '<div class="panel"><h3>Examination list</h3>' + (exams.length ? exams.map(item => '<div class="review-row"><div><b>' + esc(item.title) + '</b><small>' + esc(item.exam_type) + ' · ' + esc(item.start_date) + ' to ' + esc(item.end_date) + ' · ' + esc(item.status) + '</small></div><button class="secondary" data-open-exam="' + item.id + '">Manage papers</button></div>').join('') : '<p class="muted">No examinations created for this class yet.</p>') + '</div>';
  }
  if (exam) {
    html += '<div class="panel"><div class="panel-head"><div><p class="eyebrow">EXAMINATION WORKSPACE</p><h3>' + esc(exam.title) + '</h3><p class="muted">' + esc(exam.start_date) + ' to ' + esc(exam.end_date) + ' · ' + esc(exam.status) + '</p></div>' + (["administrator","school_admin"].includes(user.role) ? '<button class="secondary" id="publish-exam" ' + (exam.status === "published" ? 'disabled' : '') + '>Publish results</button>' : '') + '</div>';
    if (exam.status === "draft") html += '<form id="create-exam-paper-form"><h4>Schedule a subject paper</h4><div class="question-option-grid"><label>Subject<input name="subject" required value="' + (user.role === "teacher" ? esc((state.practiceCourses[0] || {}).subject || "") : '') + '" placeholder="Mathematics"></label><label>Paper name<input name="paper_name" value="Paper 1" required></label><label>Exam date<input name="exam_date" type="date" required></label><label>Start time<input name="start_time" type="time" required></label><label>End time<input name="end_time" type="time" required></label><label>Maximum marks<input name="max_marks" type="number" min="1" max="1000" value="100" required></label><label>Venue<input name="venue" placeholder="Room / hall"></label>' + (["administrator","school_admin"].includes(user.role) ? '<label>Assigned teacher<select name="teacher_id" required><option value="">Choose teacher</option>' + teacherOptions + '</select></label>' : '<input type="hidden" name="teacher_id" value="' + user.id + '">') + '</div><button class="primary">Add paper to timetable</button></form>';
    html += '<h4>Subject paper timetable</h4>' + (papers.length ? papers.map(paper => '<div class="review-row"><div><b>' + esc(paper.subject) + ' · ' + esc(paper.paper_name) + '</b><small>' + esc(paper.exam_date) + ' · ' + esc(paper.start_time) + '–' + esc(paper.end_time) + ' · ' + esc(paper.venue || 'Venue not set') + ' · ' + esc(paper.teacher_name || '') + ' · ' + esc(paper.status) + '</small></div><button class="secondary" data-open-exam-paper="' + paper.id + '">Mark sheet</button>' + (["administrator","school_admin"].includes(user.role) && paper.status === "submitted" ? '<button class="primary" data-approve-exam-paper="' + paper.id + '">Approve marks</button>' : '') + '</div>').join('') : '<p class="muted">No papers scheduled yet.</p>') + '</div>';
    if (state.selectedExamPaperId) {
      const paper = papers.find(item => item.id === state.selectedExamPaperId);
      html += '<div class="panel"><h3>Mark sheet' + (paper ? ' · ' + esc(paper.subject) + ' ' + esc(paper.paper_name) : '') + '</h3><p class="muted">Enter each learner’s score out of ' + (paper ? paper.max_marks : '') + '. All enrolled learners need a mark before submission.</p>' +
        (state.examMarkSheet || []).map(row => '<form class="exam-mark-row" data-exam-student="' + row.student_id + '"><div><b>' + esc(row.student_name) + '</b></div><input name="score" type="number" min="0" max="' + (paper ? paper.max_marks : 100) + '" step="0.5" required placeholder="Score" value="' + (row.score == null ? '' : row.score) + '" ' + (paper && paper.status !== "draft" ? 'disabled' : '') + '><input name="teacher_comment" maxlength="1000" placeholder="Comment" value="' + esc(row.teacher_comment || '') + '" ' + (paper && paper.status !== "draft" ? 'disabled' : '') + '><button class="secondary" ' + (paper && paper.status !== "draft" ? 'disabled' : '') + '>Save mark</button></form>').join('') +
        (paper && paper.status === "draft" ? '<button class="primary" id="submit-exam-marks">Submit completed mark sheet</button>' : '<p class="pill">' + esc(paper ? paper.status : '') + '</p>') + '</div>';
    }
    if (state.examResults) html += '<div class="panel"><h3>Examination results ' + (state.examResults.published ? '· Published' : '· Moderated') + '</h3><div class="table-wrap"><table><thead><tr><th>Rank</th><th>Learner</th><th>Total</th><th>Out of</th><th>Percentage</th></tr></thead><tbody>' + state.examResults.results.map(row => '<tr><td>' + (row.rank ?? '—') + '</td><td>' + esc(row.student_name) + '</td><td>' + row.total_score + '</td><td>' + row.total_max_marks + '</td><td>' + (row.percentage == null ? '—' : row.percentage + '%') + '</td></tr>').join('') + '</tbody></table></div></div>';
  }
  return html;
}

function interventionsWorkspace() {
  const plans = user.role === "student" ? (state.studentInterventionPlans || []) : user.role === "parent" ? (state.parentInterventionPlans || []) : (state.interventionDashboard?.plans || state.interventionPlans || []);
  const summary = state.interventionDashboard?.summary || {};
  const options = state.interventionOptions || [];
  const classOptions = options.map(c=>'<option value="'+c.id+'">'+esc(c.name)+'</option>').join("");
  let html = '<div class="section-heading"><div><h2>Academic support & recovery</h2><p>Monitor intervention progress, follow-up deadlines and review meeting outcomes.</p></div></div>';
  if (["teacher","administrator","school_admin"].includes(user.role)) {
    html += '<div class="panel"><h3>Intervention dashboard filters</h3><div class="form-grid">'+(["administrator","school_admin"].includes(user.role)?'<label>School<select id="intervention-school"><option value="">Choose school</option>'+(state.schools||[]).map(x=>'<option value="'+x.id+'">'+esc(x.name)+'</option>').join("")+'</select></label>':'')+'<label>Class<select id="intervention-filter-class"><option value="">All assigned classes</option>'+classOptions+'</select></label><label>Learner<select id="intervention-filter-student"><option value="">All learners</option></select></label></div><button class="primary" id="load-interventions">Apply filters / refresh</button></div>';
    html += '<div class="stats-grid">'+statCard("Total plans",summary.total_plans??0)+statCard("Active plans",summary.active_plans??0)+statCard("Overdue reviews",summary.overdue_reviews??0)+statCard("Overdue activities",summary.overdue_activities??0)+statCard("Completed plans",summary.completed_plans??0)+'</div>';
    html += '<form id="intervention-create-form" class="panel"><h3>Create learner support plan</h3><div class="form-grid"><label>Class<select name="class_id" id="intervention-create-class" required><option value="">Choose class</option>'+classOptions+'</select></label><label>Learner<select name="student_id" id="intervention-create-student" required><option value="">Choose learner</option></select></label><label>Subject<input name="subject" maxlength="120"></label><label>Focus area<input name="focus_area" required maxlength="180"></label><label>Target average (%)<input name="target_average" type="number" min="0" max="100" step="0.1"></label><label>Review date<input name="review_date" type="date" required></label></div><label>Improvement goal<textarea name="goal" rows="2" required minlength="5"></textarea></label><label>Support strategy<textarea name="support_strategy" rows="2"></textarea></label><button class="primary">Save draft plan</button></form>';
  }
  if (!plans.length) html += '<div class="empty">No intervention plans match this view.</div>';
  html += plans.map(p=>'<article class="panel"><div class="panel-head"><div><span class="pill">'+esc(p.status)+'</span><h3>'+esc(p.student_name)+' · '+esc(p.focus_area)+'</h3><p class="muted">'+esc(p.class_name)+' · '+esc(p.subject||"General")+' · Review '+esc(p.review_date)+'</p></div>'+(["administrator","school_admin"].includes(user.role)&&p.status==="draft"?'<button class="primary" data-approve-intervention="'+p.id+'">Approve plan</button>':'')+'</div>'+(p.overdue_review?'<p class="warning-text">Review overdue</p>':'')+(p.overdue_activities?'<p class="warning-text">'+p.overdue_activities+' overdue activities</p>':'')+'<p><b>Goal:</b> '+esc(p.goal)+'</p><p><b>Support strategy:</b> '+esc(p.support_strategy||"Not specified")+'</p><div class="stats-grid">'+statCard("Baseline",p.baseline_average==null?"No approved result":p.baseline_average+"%")+statCard("Latest approved",p.latest_approved_average==null?"No new result":p.latest_approved_average+"%")+statCard("Change",p.change_from_baseline==null?"Not comparable":(p.change_from_baseline>0?"+":"")+p.change_from_baseline+" pp")+'</div>'+(["teacher","administrator","school_admin"].includes(user.role)?'<form class="intervention-activity-form" data-intervention-plan="'+p.id+'"><h4>Assign improvement activity</h4><div class="form-grid"><label>Activity<input name="title" required maxlength="180"></label><label>Due date<input name="due_date" type="date" required></label></div><label>Instructions<textarea name="instructions" rows="2"></textarea></label><button class="secondary">Assign activity</button></form>':'')+((p.reviews||[]).length?'<h4>Review meeting history</h4>'+p.reviews.map(r=>'<div class="review-row"><div><b>'+esc(r.meeting_date)+' · '+esc(r.status)+' · '+esc(r.outcome||"Outcome pending")+'</b><small>'+esc(r.progress_summary||"Meeting scheduled")+'</small>'+(r.agreed_actions?'<p>'+esc(r.agreed_actions)+'</p>':'')+(r.next_review_date?'<small>Next review: '+esc(r.next_review_date)+'</small>':'')+'</div></div>').join(""):'')+(["teacher","administrator","school_admin"].includes(user.role)&&p.status==="active"?'<form class="intervention-review-form" data-intervention-review="'+p.id+'"><h4>Record review meeting</h4><div class="form-grid"><label>Meeting date<input name="meeting_date" type="date" required></label><label>Meeting status<select name="status"><option value="scheduled">Scheduled</option><option value="completed">Completed</option><option value="cancelled">Cancelled</option></select></label><label>Outcome<select name="outcome"><option value="">Not recorded</option><option value="improving">Improving</option><option value="no_change">No change</option><option value="declining">Declining</option><option value="continue_support">Continue support</option><option value="achieved">Goal achieved</option></select></label><label>Next review date<input name="next_review_date" type="date"></label></div><label>Progress summary<textarea name="progress_summary" rows="2"></textarea></label><label>Agreed actions<textarea name="agreed_actions" rows="2"></textarea></label><button class="secondary">Save review record</button></form>':'')+'<h4>Improvement activities</h4>'+((p.activities||[]).length?p.activities.map(a=>'<div class="review-row"><div><b>'+esc(a.title)+'</b><small>'+esc(a.due_date)+' · '+esc(a.status)+(a.completion_note?' · '+esc(a.completion_note):'')+'</small></div>'+(user.role==="student"&&a.status==="pending"?'<button class="secondary" data-complete-intervention="'+a.id+'">Mark complete</button>':'')+'</div>').join(""):'<p class="muted">No activities assigned yet.</p>')+'</article>');
  return html;
}


function kes(value) { return "KSh " + Number(value || 0).toLocaleString("en-KE"); }

function feeAccountWorkspace() {
  const accounts = user.role === "student"
    ? [{ id: user.id, name: user.full_name, account: state.studentFeeAccount || { summary: {}, invoices: [] } }]
    : (state.parentStudents || []).map(child => ({
        id: child.id, name: child.full_name,
        account: state.parentFeeAccounts?.[child.id] || { summary: {}, invoices: [] }
      }));
  if (!accounts.length) return '<div class="empty">No linked learner accounts are available.</div>';
  const accountHtml = accounts.map(account => {
    const invoices = account.account.invoices || [];
    const invoiceHtml = invoices.map(invoice => {
      let payForm = "";
      if (invoice.balance_kes > 0) {
        payForm = '<form class="mpesa-stk-form" data-stk-invoice="' + invoice.id + '">' +
          '<h4>Pay securely with M-Pesa</h4>' +
          '<label>M-Pesa phone number<input name="phone_number" required inputmode="tel" maxlength="16" value="' + esc(user.phone || "") + '" placeholder="0712345678"></label>' +
          '<p class="small-text muted">You will receive an STK prompt. Complete it on your phone; the invoice updates only after PayHero confirms payment.</p>' +
          '<button class="primary">Pay ' + kes(invoice.balance_kes) + ' via M-Pesa</button></form>';
      }
      const payments = invoice.payments || [];
      const receiptHtml = payments.length
        ? '<details><summary>Receipts and payment history</summary>' + payments.map(payment =>
            '<div class="review-row"><div><b>' + esc(payment.receipt_number) + ' · ' + kes(payment.amount_kes) +
            '</b><small>' + esc(payment.payment_method) + ' · ' + esc(payment.received_at) + ' · ' +
            esc(payment.transaction_reference || "No transaction reference") + '</small></div>' +
            '<button class="secondary" data-print-receipt="' + payment.id + '" data-receipt-invoice="' + invoice.id + '">Print receipt</button></div>'
          ).join("") + '</details>'
        : '<p class="muted small-text">No payments recorded yet.</p>';
      const bankAccountsHtml = (invoice.bank_accounts || []).length
        ? '<details><summary>School bank transfer details</summary>' + invoice.bank_accounts.map(bank => '<div class="review-row"><div><b>' + esc(bank.bank_name) + ' · ' + esc(bank.account_name) + '</b><small>Account: ' + esc(bank.account_number) + ' · Branch: ' + esc(bank.branch_name || "Not specified") + ' · ' + esc(bank.payment_instructions || "Use the invoice payment reference above") + '</small></div></div>').join("") + '</details>'
        : '<p class="muted small-text">The school has not published bank transfer details yet.</p>';
      return '<div class="fee-invoice"><div class="panel-head"><div><b>' + esc(invoice.description) +
        '</b><small>' + esc(invoice.academic_year) + ' · ' + esc(invoice.term_name || "Fee") +
        ' · Due ' + esc(invoice.due_date) + '</small></div><span class="pill">' + esc(invoice.status) +
        '</span></div><div class="fee-amounts"><span>Charged <b>' + kes(invoice.amount_kes) +
        '</b></span><span>Paid <b>' + kes(invoice.paid_kes) + '</b></span><span>Balance <b>' +
        kes(invoice.balance_kes) + '</b></span></div><p class="small-text"><b>Bank transfer reference:</b> <code>' + esc(invoice.payment_reference || ("EPF-" + invoice.school_id + "-" + invoice.id)) + '</code>. Include this reference in your bank deposit narration.</p>' + bankAccountsHtml + payForm + receiptHtml + '</div>';
    }).join("");
    return '<article class="panel"><h3>' + esc(account.name) + '</h3><div class="stats-grid">' +
      statCard("Billed", kes(account.account.summary?.billed_kes)) +
      statCard("Paid", kes(account.account.summary?.paid_kes)) +
      statCard("Outstanding", kes(account.account.summary?.balance_kes)) + '</div>' +
      (invoiceHtml || '<p class="muted">No fee invoices have been issued for this learner.</p>') + '</article>';
  }).join("");
  return '<div class="section-heading"><div><h2>School fee accounts</h2>' +
    '<p>View invoices, payment history, receipts and outstanding balances. Amounts are shown in Kenyan shillings.</p>' +
    '</div></div>' + accountHtml;
}

function schoolFinanceWorkspace() {
  const schools=state.schools||[];
  const schoolId=Number(state.financeSchoolId||schools[0]?.id||0);
  const summary=state.financeLedger?.summary||{};
  const charges=state.financeCharges||[];
  const classes=state.financeOptions||[];
  const paymentChannel=state.financePaymentChannel?.channel||null;
  const classOptions=classes.map(c=>'<option value="'+c.id+'">'+esc(c.name)+' '+esc(c.stream||"")+' · '+esc(c.academic_year)+'</option>').join("");
  let html='<div class="section-heading"><div><h2>School finance & fee management</h2><p>Configure fee schedules, issue learner invoices, record payments and monitor outstanding balances. Currency: KES.</p></div></div>';
  html+='<div class="panel"><label>School<select id="finance-school-select"><option value="">Choose school</option>'+schools.map(x=>'<option value="'+x.id+'" '+(x.id===schoolId?'selected':'')+'>'+esc(x.name)+'</option>').join("")+'</select></label></div>';
  if(!schoolId)return html+'<div class="empty">Register a school before configuring fees.</div>';
  html+='<div class="stats-grid">'+statCard("Total billed",kes(summary.billed_kes))+statCard("Collected",kes(summary.collected_kes))+statCard("Outstanding",kes(summary.outstanding_kes))+statCard("Overdue",kes(summary.overdue_kes))+'</div>';
  html+='<article class="panel"><div class="panel-head"><div><h3>School M-Pesa collection account</h3><p class="muted">Connect this school to its own PayHero payment channel. API credentials stay on the server, not in this form.</p></div><span class="pill">'+(paymentChannel?.ready?'Connected':paymentChannel?.credential_configured?'Configured · inactive':'Setup required')+'</span></div>';
  html+='<form id="school-payment-channel-form"><div class="form-grid"><label>Payment provider<select name="provider"><option value="payhero">PayHero</option></select></label><label>Account type<select name="account_type"><option value="paybill" '+(paymentChannel?.account_type==='paybill'?'selected':'')+'>PayBill</option><option value="till" '+(paymentChannel?.account_type==='till'?'selected':'')+'>Till</option></select></label><label>School PayBill / Till number<input name="account_number" required maxlength="40" value="'+esc(paymentChannel?.account_number||'')+'" placeholder="Enter this school account number"></label><label>Account reference (optional)<input name="account_reference" maxlength="80" value="'+esc(paymentChannel?.account_reference||'')+'" placeholder="e.g. admission number / school code"></label><label>PayHero channel ID<input name="channel_id" type="number" min="1" required value="'+esc(paymentChannel?.channel_id||'')+'" placeholder="Channel ID from PayHero"></label><label>Credential key<input name="credential_key" required maxlength="48" pattern="[A-Z][A-Z0-9_]+" value="'+esc(paymentChannel?.credential_key||('SCHOOL_'+schoolId))+'" placeholder="SCHOOL_123"></label><label>Connection status<select name="is_active"><option value="false" '+(!paymentChannel?.is_active?'selected':'')+'>Keep disabled until tested</option><option value="true" '+(paymentChannel?.is_active?'selected':'')+'>Enable payments</option></select></label></div><p class="small-text muted">Server secret name: <b>PAYHERO_'+esc(paymentChannel?.credential_key||('SCHOOL_'+schoolId))+'_AUTH</b>. A platform operator installs the school PayHero Basic Auth token in Vercel. Never paste API secrets here.</p><button class="primary">Save school payment settings</button></form>';
  html+=paymentChannel?'<div class="result-line">Saved account: '+esc(paymentChannel.account_type.toUpperCase())+' '+esc(paymentChannel.account_number)+' · Channel '+esc(paymentChannel.channel_id)+' · Credentials '+(paymentChannel.credential_configured?'installed':'not installed')+' · '+(paymentChannel.ready?'ready for payment integration':'not yet ready')+'</div>':'<p class="muted small-text">No M-Pesa collection account has been configured for this school.</p>';
  html+='</article>';

  const bankAccounts=state.financeBankAccounts||[];
  const bankChoices=["Equity Bank","KCB Bank","Co-operative Bank","Absa Bank Kenya","NCBA Bank","Stanbic Bank Kenya","Standard Chartered Bank Kenya","I&M Bank","DTB Kenya","Family Bank","Sidian Bank","National Bank of Kenya","Access Bank Kenya","Prime Bank","Citibank Kenya","Other"];
  html+='<article class="panel"><div class="panel-head"><div><h3>School bank accounts</h3><p class="muted">Register every bank account this school uses. Accounts are private to this school.</p></div><span class="pill">'+bankAccounts.length+' account(s)</span></div>';
  html+='<form id="school-bank-account-form"><div class="form-grid"><label>Bank<select name="bank_name" required>'+bankChoices.map(b=>'<option value="'+esc(b)+'">'+esc(b)+'</option>').join("")+'</select></label><label>Account name<input name="account_name" required maxlength="160" placeholder="Registered school account name"></label><label>Account number<input name="account_number" required maxlength="80" autocomplete="off" placeholder="Bank account number"></label><label>Branch (optional)<input name="branch_name" maxlength="100"></label><label>Currency<select name="currency"><option value="KES">KES – Kenyan Shilling</option></select></label><label>Payment reference instructions<input name="payment_instructions" maxlength="500" placeholder="e.g. Use learner admission number"></label></div><button class="primary">Add bank account</button></form>';
  html+=bankAccounts.length?bankAccounts.map(a=>'<div class="review-row"><div><b>'+esc(a.bank_name)+' · '+esc(a.account_name)+'</b><small>Account '+esc(a.account_number)+' · '+esc(a.branch_name||"Branch not specified")+' · '+esc(a.payment_instructions||"No payment reference instructions")+'</small></div><button class="secondary" data-bank-account-toggle="'+a.id+'" data-active="'+(a.is_active?'true':'false')+'">'+(a.is_active?'Deactivate':'Activate')+'</button></div>').join(""):'<p class="muted">No bank accounts registered yet.</p>';
  html+='<p class="small-text muted">Registration displays payment details only. Automatic confirmation requires a supported bank connection or verified statement import; adding an account does not grant ExamPrep access to bank transactions.</p></article>';
  html+='<form id="fee-charge-form" class="panel"><h3>Create fee schedule</h3><p class="muted small-text">Leave class blank to apply the charge to every class in the selected academic year. Generating invoices will not duplicate existing invoices.</p><div class="form-grid"><label>Class (optional)<select name="class_id"><option value="">All classes in year</option>'+classOptions+'</select></label><label>Academic year<input name="academic_year" required maxlength="12" value="'+new Date().getFullYear()+'"></label><label>Term<input name="term_name" maxlength="40" placeholder="Term 1"></label><label>Fee description<input name="description" required maxlength="180" placeholder="Tuition / Activity / Transport"></label><label>Amount (KSh)<input name="amount_kes" type="number" min="1" max="10000000" step="1" required></label><label>Due date<input name="due_date" type="date" required></label></div><button class="primary">Save fee schedule</button></form>';
  html+='<article class="panel"><h3>Fee schedules</h3>'+(charges.length?charges.map(c=>'<div class="review-row"><div><b>'+esc(c.description)+' · '+kes(c.amount_kes)+'</b><small>'+esc(c.academic_year)+' · '+esc(c.term_name||"All terms")+' · '+esc(c.due_date)+' · '+(c.class_id?'Class '+c.class_id:'All classes')+'</small></div><button class="secondary" data-generate-fee-invoices="'+c.id+'">Generate invoices</button></div>').join(""):'<p class="muted">No fee schedules created yet.</p>')+'</article>';

  const activeBankAccounts=bankAccounts.filter(a=>a.is_active);
  html+='<div class="subsection"><h4>Import bank statement (CSV)</h4><p class="muted small-text">Upload your bank CSV export with a unique transaction ID, amount or credit column, and the ExamPrep invoice reference in its reference, narration or description. Exact references are matched automatically.</p>';
  html+='<form id="bank-statement-import-form"><div class="form-grid"><label>Bank account<select name="account_id" required><option value="">Choose bank account</option>'+activeBankAccounts.map(a=>'<option value="'+a.id+'">'+esc(a.bank_name)+' · '+esc(a.account_number)+'</option>').join("")+'</select></label><label>CSV statement<input type="file" name="statement" accept=".csv,text/csv" required></label></div><button class="primary" '+(activeBankAccounts.length?'':'disabled')+'>Upload and reconcile statement</button></form></div>';
  const webhookEndpoints=state.financeWebhookEndpoints||[];
  html+='<article class="panel"><div class="panel-head"><div><h3>Live bank notifications</h3><p class="muted">Create a secure notification endpoint for each bank account. A bank-approved adapter must authenticate and normalize the bank callback before forwarding it here.</p></div></div>';
  html+=activeBankAccounts.length?activeBankAccounts.map(account=>{const endpoint=webhookEndpoints.find(x=>x.bank_account_id===account.id);return '<div class="review-row"><div><b>'+esc(account.bank_name)+' · '+esc(account.account_number)+'</b><small>'+(endpoint?(endpoint.is_active?'Webhook endpoint active · ID '+endpoint.id:'Webhook endpoint disabled'):'No webhook endpoint configured')+'</small></div><button class="secondary" data-create-bank-webhook="'+account.id+'">'+(endpoint?'Rotate webhook token':'Create webhook endpoint')+'</button>'+(endpoint?'<button class="secondary" data-disable-bank-webhook="'+endpoint.id+'" '+(!endpoint.is_active?'disabled':'')+'>Disable</button>':'')+'</div>'}).join(""):'<p class="muted">Add and activate a school bank account to configure notifications.</p>';
  if(state.financeWebhookSetup){const setup=state.financeWebhookSetup;html+='<div class="notice success"><b>One-time webhook token</b><p>Copy this token now. It will not be shown again. Keep it private and provide it only to the approved bank integration adapter.</p><p><code>'+esc(setup.bearer_token)+'</code></p><small>POST '+esc(setup.endpoint.webhook_path)+' · Endpoint ID '+setup.endpoint.id+'</small><button class="secondary" id="dismiss-bank-webhook-token">I have copied the token</button></div>';}
  const webhookEvents=state.financeWebhookEvents||[];
  html+='<div class="panel-head"><div><h4>Notification event log</h4><p class="muted small-text">Incoming credits, matching results and duplicate deliveries</p></div><button class="secondary" id="refresh-bank-webhooks">Refresh events</button></div>';
  html+=webhookEvents.length?webhookEvents.map(e=>'<div class="review-row"><div><b>'+esc(e.provider_transaction_id)+' · '+kes(e.amount_kes)+'</b><small>'+esc(e.transaction_date||'Date not supplied')+' · '+esc(e.reference||e.narration||e.description||'No reference')+' · Invoice '+(e.matched_invoice_id||'Not matched')+'</small></div><span class="pill">'+esc(e.status)+'</span></div>').join(""):'<p class="muted">No live bank notifications received yet.</p>';
  html+='</article>';
  const reconciliation=state.financeBankReconciliation||[];
  html+='<article class="panel"><div class="panel-head"><div><h3>Bank reconciliation</h3><p class="muted">Recent imported deposits and their matching status</p></div><button class="secondary" id="refresh-bank-reconciliation">Refresh</button></div>';
  html+=reconciliation.length?reconciliation.map(t=>{const options=(state.financeLedger?.invoices||[]).filter(inv=>inv.balance_kes>=t.amount_kes&&inv.balance_kes>0);return '<div class="review-row"><div><b>'+esc(t.transaction_reference)+' · '+kes(t.amount_kes)+'</b><small>'+esc(t.transaction_date||'Date not supplied')+' · '+esc(t.description||t.narration||'Bank deposit')+' · Invoice '+(t.matched_invoice_id||'Not matched')+'</small>'+(t.status!=='matched'&&t.status!=='duplicate'?'<form class="bank-reconcile-form" data-bank-transaction="'+t.id+'"><select name="invoice_id" required><option value="">Select learner invoice</option>'+options.map(inv=>'<option value="'+inv.id+'">'+esc(inv.student_name)+' · '+esc(inv.description)+' · Balance '+kes(inv.balance_kes)+'</option>').join("")+'</select><button class="secondary">Match deposit</button></form>':'')+'</div><span class="pill">'+esc(t.status)+'</span></div>'}).join(""):'<p class="muted">No bank statement transactions imported yet.</p>';
  html+='</article>';
  const invoices=state.financeLedger?.invoices||[];
  html+='<article class="panel"><div class="panel-head"><div><h3>Learner fee ledger</h3><p class="muted">Record partial or full payments and print receipts.</p></div><button class="secondary" id="refresh-fee-ledger">Refresh</button></div>';
  html+=invoices.length?invoices.map(inv=>'<div class="fee-invoice"><div class="panel-head"><div><b>'+esc(inv.student_name)+' · '+esc(inv.description)+'</b><small>'+esc(inv.academic_year)+' · '+esc(inv.term_name||"")+' · Due '+esc(inv.due_date)+'</small></div><span class="pill">'+esc(inv.status)+'</span></div><div class="fee-amounts"><span>Charged <b>'+kes(inv.amount_kes)+'</b></span><span>Paid <b>'+kes(inv.paid_kes)+'</b></span><span>Balance <b>'+kes(inv.balance_kes)+'</b></span></div><p class="small-text"><b>Bank transfer reference:</b> <code>'+esc(inv.payment_reference||("EPF-"+inv.school_id+"-"+inv.id))+'</code></p>'+(inv.balance_kes>0?'<form class="fee-payment-form" data-fee-invoice="'+inv.id+'"><h4>Record payment</h4><div class="form-grid"><label>Receipt number<input name="receipt_number" required maxlength="60"></label><label>Amount (KSh)<input name="amount_kes" type="number" min="1" max="'+inv.balance_kes+'" required></label><label>Method<select name="payment_method"><option value="mpesa">M-Pesa</option><option value="cash">Cash</option><option value="bank">Bank</option><option value="cheque">Cheque</option><option value="other">Other</option></select></label><label>Transaction reference<input name="transaction_reference" maxlength="100"></label><label>Payer name<input name="payer_name" maxlength="160"></label></div><label>Notes<input name="notes" maxlength="1000"></label><button class="secondary">Save payment and issue receipt</button></form>':'')+((inv.payments||[]).length?'<details><summary>Payment receipts</summary>'+inv.payments.map(p=>'<div class="review-row"><div><b>'+esc(p.receipt_number)+' · '+kes(p.amount_kes)+'</b><small>'+esc(p.payment_method)+' · '+esc(p.received_at)+' · '+esc(p.transaction_reference||"")+'</small></div><button class="secondary" data-print-receipt="'+p.id+'" data-receipt-invoice="'+inv.id+'">Print receipt</button></div>').join("")+'</details>':'')+'</div>').join(""):'<p class="muted">No invoices have been generated yet.</p>';
  const financeOps=state.schoolFinanceOps||{};
  const opsSummary=financeOps.summary||{};
  html+='<article class="panel"><div class="panel-head"><div><h3>Cashflow, expenses & pledges</h3><p class="muted">Track operational spending, parent/community pledges and the school cashbook.</p></div></div><div class="stats-grid">'+statCard("Cash received",kes(opsSummary.cash_in_kes||0))+statCard("Paid expenses",kes(opsSummary.paid_expenses_kes||0))+statCard("Net cashflow",kes(opsSummary.net_cashflow_kes||0))+statCard("Pledges outstanding",kes(opsSummary.outstanding_pledges_kes||0))+'</div>';
  html+='<form id="school-expense-form" class="subsection"><h4>Record expense</h4><div class="form-grid"><label>Date<input name="expense_date" type="date" value="'+new Date().toISOString().slice(0,10)+'" required></label><label>Category<input name="category" required placeholder="Utilities, food, repairs"></label><label>Description<input name="description" required></label><label>Vendor / payee<input name="vendor"></label><label>Amount (KSh)<input name="amount_kes" type="number" min="1" required></label><label>Payment method<select name="payment_method"><option value="bank">Bank</option><option value="mpesa">M-Pesa</option><option value="cash">Cash</option><option value="cheque">Cheque</option><option value="other">Other</option></select></label><label>Reference<input name="reference"></label></div><label>Notes<textarea name="notes" rows="2"></textarea></label><button class="primary">Submit expense for approval</button></form>';
  html+='<h4>Expense approvals</h4>'+((financeOps.expenses||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.description)+' · '+kes(x.amount_kes)+'</b><small>'+esc(x.category)+' · '+esc(x.vendor)+' · '+esc(x.expense_date)+' · '+esc(x.reference)+'</small></div><span class="pill">'+esc(x.status)+'</span>'+(x.status==="submitted"?'<button class="secondary" data-expense-status="'+x.id+'" data-status="approved">Approve</button><button class="secondary" data-expense-status="'+x.id+'" data-status="rejected">Reject</button>':x.status==="approved"?'<button class="secondary" data-expense-status="'+x.id+'" data-status="paid">Mark paid</button>':'')+'</div>').join("")||'<p class="muted">No expenses recorded.</p>');
  html+='<form id="school-pledge-form" class="subsection"><h4>Register a pledge</h4><div class="form-grid"><label>Parent / donor name<input name="guardian_name" required></label><label>Phone<input name="guardian_phone"></label><label>Learner ID (optional)<input name="learner_id" type="number" min="1"></label><label>Purpose<input name="purpose" required placeholder="Bursary, development, books"></label><label>Amount pledged (KSh)<input name="amount_pledged" type="number" min="1" required></label><label>Due date<input name="due_date" type="date"></label></div><label>Notes<textarea name="notes" rows="2"></textarea></label><button class="primary">Save pledge</button></form>';
  html+='<h4>Pledge register</h4>'+((financeOps.pledges||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.guardian_name)+' · '+kes(x.amount_pledged)+'</b><small>'+esc(x.purpose)+' · '+esc(x.guardian_phone)+' · Received '+kes(x.amount_received)+' · Balance '+kes(x.balance)+'</small></div><span class="pill">'+esc(x.status)+'</span>'+(x.balance>0?'<form class="pledge-receipt-form" data-pledge="'+x.id+'"><input name="amount_kes" type="number" min="1" max="'+x.balance+'" placeholder="Amount received" required><select name="payment_method"><option value="mpesa">M-Pesa</option><option value="cash">Cash</option><option value="bank">Bank</option><option value="cheque">Cheque</option><option value="other">Other</option></select><input name="reference" placeholder="Receipt / transaction ref"><button class="secondary">Record receipt</button></form>':'')+'</div>').join("")||'<p class="muted">No pledges registered.</p>');
  const book=financeOps.cashbook||{};
  html+='<div class="panel-head"><div><h4>Cashbook</h4><p class="muted small-text">Fee collections, pledge receipts and paid expenses.</p></div><button class="secondary" id="refresh-school-cashbook">Refresh cashbook</button></div><div class="fee-amounts"><span>Income <b>'+kes(book.total_income_kes||0)+'</b></span><span>Expenses <b>'+kes(book.total_expenses_kes||0)+'</b></span><span>Net <b>'+kes(book.net_cashflow_kes||0)+'</b></span></div>';
  html+=(book.entries||[]).length?'<div class="table-wrap"><table><thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Method</th><th>Amount</th></tr></thead><tbody>'+book.entries.map(x=>'<tr><td>'+esc(x.date)+'</td><td>'+esc(x.type)+'</td><td>'+esc(x.description)+'<small>'+esc(x.category)+'</small></td><td>'+esc(x.method)+'</td><td>'+kes(x.amount_kes)+'</td></tr>').join("")+'</tbody></table></div>':'<p class="muted">No cashbook entries yet.</p>';
  html+='</article>';
  return html+'</article>';
}


function careerWorkspace() {
  const vacancies=state.careerVacancies||[];
  return '<div class="section-heading"><div><h2>Teaching opportunities</h2><p>Browse open roles from schools using ExamPrep and submit your application.</p></div><button class="secondary" id="careers-refresh">Refresh</button></div>'+
    (vacancies.length?vacancies.map(v=>'<article class="panel"><div class="section-heading"><div><h3>'+esc(v.title)+'</h3><p>'+esc(v.school_name)+' · '+esc(v.department||"General")+' · '+esc(v.employment_type)+'</p></div><span class="pill">Open</span></div><p>'+esc(v.description)+'</p><p><b>Requirements</b><br>'+esc(v.requirements||"Not specified")+'</p><p class="muted">Closing date: '+esc(v.closing_date||"Not specified")+'</p><form class="career-application-form" data-career-school="'+v.school_id+'" data-career-vacancy="'+v.id+'"><div class="question-option-grid"><label>Phone<input name="phone" maxlength="32" placeholder="07xx xxx xxx"></label><label>Qualifications<textarea name="qualifications" rows="2"></textarea></label></div><label>Teaching experience<textarea name="experience" rows="2"></textarea></label><label>Cover letter<textarea name="cover_letter" rows="3" placeholder="Explain your interest and suitability" required></textarea></label><button class="primary">Submit application</button></form></article>').join(""):'<div class="panel"><p class="muted">There are no open teaching opportunities at the moment.</p></div>');
}

function schoolHrWorkspace() {
  const schools = state.schools || [];
  if (!schools.length) return '<div class="panel"><h2>Staff & human resources</h2><p class="muted">No school is linked to this administrator account yet.</p></div>';
  const schoolId = Number(state.hrSchoolId || schools[0].id);
  const summary = state.hrSummary || {};
  const staff = state.hrStaff || [];
  const leaves = state.hrLeaves || [];
  const candidates = (state.hrCandidates || []).filter(x => !x.already_linked);
  const statusPill = status => '<span class="pill">' + esc(status.replaceAll("_"," ")) + '</span>';
  return '<div class="section-heading"><div><h2>Staff & human resources</h2><p>Manage staff profiles, leave approvals and daily staff attendance.</p></div><select id="hr-school-select">' + schools.map(x=>'<option value="'+x.id+'" '+(x.id===schoolId?'selected':'')+'>'+esc(x.name)+'</option>').join('') + '</select></div>' +
    '<div class="stats-grid">'+statCard("Active staff",summary.active_staff||0)+statCard("Pending leave",summary.pending_leave_requests||0)+statCard("Staff on leave today",summary.staff_on_leave_today||0)+'</div>' +
    '<div class="panel"><div class="section-heading"><div><h3>Staff directory</h3><p>Only active teacher accounts already associated with this school can be added.</p></div><button class="secondary" id="hr-refresh">Refresh</button></div>' +
    '<form id="hr-staff-create" class="create-panel"><div class="question-option-grid"><label>Teacher account<select name="user_id" required><option value="">Choose teacher</option>'+candidates.map(x=>'<option value="'+x.id+'">'+esc(x.full_name)+' · '+esc(x.email)+'</option>').join('')+'</select></label><label>Staff number<input name="staff_number" maxlength="40" placeholder="Optional"></label><label>Job title<input name="job_title" required placeholder="e.g. Mathematics teacher"></label><label>Department<input name="department" placeholder="e.g. Languages"></label><label>Employment type<select name="employment_type"><option value="permanent">Permanent</option><option value="contract">Contract</option><option value="part_time">Part-time</option><option value="intern">Intern</option><option value="volunteer">Volunteer</option></select></label><label>Start date<input name="start_date" type="date"></label></div><label>Internal notes<textarea name="notes" rows="2" maxlength="1000"></textarea></label><button class="primary">Add staff profile</button></form>' +
    (staff.length?staff.map(x=>'<div class="user-row"><div><b>'+esc(x.full_name)+'</b><small>'+esc(x.job_title)+' · '+esc(x.department||'No department')+' · '+esc(x.email)+' · '+esc(x.staff_number||'No staff number')+'</small></div>'+statusPill(x.is_active?'active':'inactive')+'</div>').join(''):'<p class="muted">No staff profiles have been added yet.</p>')+'</div>' +
    '<div class="panel"><h3>Leave requests</h3><p class="muted">Review pending applications and keep a record of each decision.</p>' +
    (leaves.length?leaves.map(x=>'<div class="review-row"><div><b>'+esc(x.staff_name)+' · '+esc(x.leave_type)+' leave</b><small>'+esc(x.start_date)+' to '+esc(x.end_date)+' · '+x.days_requested+' calendar days · '+esc(x.reason||'No reason supplied')+'</small><small>'+statusPill(x.status)+' '+esc(x.decision_note||'')+'</small></div>'+(x.status==='pending'?'<div class="inline-actions"><button class="secondary" data-hr-leave="'+x.id+'" data-hr-decision="approved">Approve</button><button class="secondary" data-hr-leave="'+x.id+'" data-hr-decision="rejected">Reject</button></div>':'')+'</div>').join(''):'<p class="muted">No leave requests have been submitted.</p>')+'</div>' +
    '<div class="panel"><h3>Daily staff attendance</h3><form id="hr-attendance-form"><label>Attendance date<input type="date" name="attendance_date" value="'+esc(state.hrDate)+'" required></label>' +
    (staff.filter(x=>x.is_active).map(x=>'<div class="user-row"><div><b>'+esc(x.full_name)+'</b><small>'+esc(x.job_title)+'</small></div><select name="staff_'+x.id+'"><option value="present">Present</option><option value="absent">Absent</option><option value="late">Late</option><option value="on_leave">On leave</option><option value="off_duty">Off duty</option></select></div>').join('')||'<p class="muted">Add staff profiles to record attendance.</p>')+
    '<button class="primary" '+(staff.some(x=>x.is_active)?'':'disabled')+'>Save daily attendance</button></form></div>' +
    '<div class="panel"><h3>Recruitment & vacancies</h3><p class="muted">Publish teaching vacancies and track applications from signed-in candidates.</p><form id="hr-vacancy-form" class="create-panel"><label>Job title<input name="title" required maxlength="140" placeholder="e.g. Mathematics teacher"></label><div class="question-option-grid"><label>Department<input name="department"></label><label>Employment type<select name="employment_type"><option value="permanent">Permanent</option><option value="contract">Contract</option><option value="part_time">Part-time</option><option value="intern">Intern</option><option value="volunteer">Volunteer</option></select></label><label>Closing date<input name="closing_date" type="date"></label></div><label>Description<textarea name="description" rows="3" minlength="10" required></textarea></label><label>Requirements<textarea name="requirements" rows="2"></textarea></label><button class="primary">Publish vacancy</button></form>' +
    ((state.hrVacancies||[]).map(v=>'<div class="user-row"><div><b>'+esc(v.title)+'</b><small>'+esc(v.department||"General")+' · '+esc(v.employment_type)+' · Closes '+esc(v.closing_date||"Not set")+'</small></div><span class="pill">'+esc(v.status)+'</span>'+(v.status==="open"?'<button class="secondary" data-vacancy-close="'+v.id+'">Close</button>':'')+'</div>').join("")||'<p class="muted">No vacancies published.</p>')+'</div>' +
    '<div class="panel"><h3>Applications</h3>' + ((state.hrApplications||[]).map(a=>'<div class="review-row"><div><b>'+esc(a.applicant_name)+' · '+esc(a.vacancy_title)+'</b><small>'+esc(a.email)+' · '+esc(a.phone||"No phone")+'</small><small>'+esc(a.qualifications||"No qualifications supplied")+' · '+esc(a.experience||"No experience supplied")+'</small><small>'+esc(a.cover_letter||"No cover letter")+'</small><span class="pill">'+esc(a.status)+'</span></div><div class="inline-actions">'+(a.status==="submitted"||a.status==="shortlisted"||a.status==="interview"?'<button class="secondary" data-application-review="'+a.id+'" data-review-status="shortlisted">Shortlist</button><button class="secondary" data-application-review="'+a.id+'" data-review-status="interview">Interview</button><button class="secondary" data-application-review="'+a.id+'" data-review-status="offered">Make offer</button><button class="secondary" data-application-review="'+a.id+'" data-review-status="rejected">Reject</button>':'')+(a.status==="offered"?'<button class="primary" data-application-onboard="'+a.id+'">Onboard candidate</button>':'')+'</div></div>').join("")||'<p class="muted">No applications received yet.</p>')+'</div>' +
    '<div class="panel"><h3>Onboarding documents</h3><p class="muted">Track whether required documents have been received and verified. This checklist records document metadata; it does not upload or store document files.</p>' +
    ((state.hrOnboarding||[]).map(p=>'<div class="onboarding-card"><b>'+esc(p.staff_name)+'</b>'+p.documents.map(d=>'<form class="inline-form onboarding-document-form" data-onboarding-document="'+d.id+'"><label>'+esc(d.document_type.replaceAll("_"," "))+'<select name="status"><option value="pending" '+(d.status==="pending"?"selected":"")+'>Pending</option><option value="received" '+(d.status==="received"?"selected":"")+'>Received</option><option value="verified" '+(d.status==="verified"?"selected":"")+'>Verified</option><option value="rejected" '+(d.status==="rejected"?"selected":"")+'>Rejected</option></select></label><label>Document name<input name="document_name" value="'+esc(d.document_name||"")+'" placeholder="Record name"></label><label>Notes<input name="notes" value="'+esc(d.notes||"")+'"></label><button class="secondary">Save</button></form>').join("")+'</div>').join("")||'<p class="muted">No onboarding checklists yet. Onboard an offered candidate to create one.</p>')+'</div>' +
    '<div class="panel"><h3>Employment contracts</h3><form id="hr-contract-form" class="create-panel"><div class="question-option-grid"><label>Staff member<select name="staff_profile_id" required><option value="">Choose staff</option>'+staff.map(x=>'<option value="'+x.id+'">'+esc(x.full_name)+'</option>').join("")+'</select></label><label>Contract type<select name="contract_type"><option value="permanent">Permanent</option><option value="contract">Contract</option><option value="part_time">Part-time</option><option value="intern">Intern</option><option value="volunteer">Volunteer</option></select></label><label>Start date<input name="start_date" type="date" required></label><label>End date<input name="end_date" type="date"></label></div><label>Terms summary<textarea name="terms_summary" rows="2"></textarea></label><label>Contract document name<input name="document_name" maxlength="180"></label><button class="primary">Create contract record</button></form>' +
    ((state.hrContracts||[]).map(c=>'<div class="user-row"><div><b>'+esc(c.staff_name)+' · '+esc(c.contract_type)+'</b><small>'+esc(c.start_date)+' to '+esc(c.end_date||"Open-ended")+' · '+esc(c.document_name||"No document recorded")+'</small></div><span class="pill">'+esc(c.status)+'</span>'+(c.status==="draft"?'<button class="secondary" data-contract-status="'+c.id+'" data-next-status="issued">Issue</button>':'')+(c.status==="issued"?'<button class="secondary" data-contract-status="'+c.id+'" data-next-status="active">Activate</button>':'')+'</div>').join("")||'<p class="muted">No contracts recorded.</p>')+'</div>' +
    '<div class="panel"><h3>Confidential disciplinary records</h3><p class="muted">Restricted to this school’s authorised HR administrators. Keep records factual and follow applicable employment procedures.</p><form id="hr-disciplinary-form" class="create-panel"><div class="question-option-grid"><label>Staff member<select name="staff_profile_id" required><option value="">Choose staff</option>'+staff.map(x=>'<option value="'+x.id+'">'+esc(x.full_name)+'</option>').join("")+'</select></label><label>Incident date<input name="incident_date" type="date" required></label><label>Category<input name="category" required maxlength="60"></label><label>Severity<select name="severity"><option value="low">Low</option><option value="medium" selected>Medium</option><option value="high">High</option><option value="critical">Critical</option></select></label></div><label>Allegation / incident summary<textarea name="allegation" rows="3" minlength="10" required></textarea></label><label>Hearing date<input name="hearing_date" type="date"></label><button class="primary">Open confidential case</button></form>' +
    ((state.hrDisciplinaryCases||[]).map(c=>'<div class="review-row"><div><b>'+esc(c.staff_name)+' · '+esc(c.category)+' ('+esc(c.severity)+')</b><small>'+esc(c.incident_date)+' · '+esc(c.allegation)+'</small><span class="pill">'+esc(c.status)+'</span></div>'+(c.status==="open"||c.status==="hearing"?'<form class="disciplinary-update-form" data-disciplinary-case="'+c.id+'"><label>Employee response<textarea name="employee_response" rows="2">'+esc(c.employee_response||"")+'</textarea></label><div class="question-option-grid"><label>Hearing date<input name="hearing_date" type="date" value="'+esc(c.hearing_date||"")+'"></label><label>Action taken<input name="action_taken" value="'+esc(c.action_taken||"")+'"></label><label>Case status<select name="status"><option value="open" '+(c.status==="open"?"selected":"")+'>Open</option><option value="hearing" '+(c.status==="hearing"?"selected":"")+'>Hearing</option><option value="resolved">Resolved</option><option value="closed">Closed</option></select></label></div><label>Outcome<textarea name="outcome" rows="2">'+esc(c.outcome||"")+'</textarea></label><button class="secondary">Save case update</button></form>':'<small>'+esc(c.employee_response||"No response recorded")+' · '+esc(c.outcome||"No outcome recorded")+'</small>')+'</div>').join("")||'<p class="muted">No disciplinary cases recorded.</p>')+'</div>';
}


async function loadSchoolEmployment(schoolId) {
  const [vacancies, applications, onboarding, contracts, disciplinaryCases] = await Promise.all([
    request("/api/admin/schools/"+schoolId+"/recruitment/vacancies"),
    request("/api/admin/schools/"+schoolId+"/recruitment/applications"),
    request("/api/admin/schools/"+schoolId+"/onboarding"),
    request("/api/admin/schools/"+schoolId+"/contracts"),
    request("/api/admin/schools/"+schoolId+"/disciplinary-cases")
  ]);
  Object.assign(state,{hrVacancies:vacancies,hrApplications:applications,hrOnboarding:onboarding,
    hrContracts:contracts,hrDisciplinaryCases:disciplinaryCases});
}

async function loadSchoolPayroll(schoolId) {
  const [staffResult, salaryProfiles, runs] = await Promise.all([
    request("/api/admin/schools/"+schoolId+"/staff"),
    request("/api/admin/schools/"+schoolId+"/payroll/salary-profiles"),
    request("/api/admin/schools/"+schoolId+"/payroll/runs")
  ]);
  Object.assign(state,{payrollSchoolId:Number(schoolId),payrollStaff:staffResult.staff||[],
    payrollSalaryProfiles:salaryProfiles||[],payrollRuns:runs||[],payrollSelectedRun:null});
}
function payrollWorkspace() {
  if (user.role === "teacher") {
    const slips=state.myPayslips||[];
    return '<div class="section-heading"><div><h2>My payslips</h2><p>Only payslips approved by your school are shown here.</p></div></div>'+
      (slips.length?slips.map(x=>'<div class="panel"><div class="section-heading"><div><h3>'+esc(x.period_label)+'</h3><p>'+esc(x.school_name)+'</p></div><b>KES '+Number(x.net_pay_kes).toLocaleString()+'</b></div><div class="stats-grid">'+statCard("Basic pay","KES "+Number(x.basic_salary_kes).toLocaleString())+statCard("Allowances","KES "+Number(x.allowances_kes).toLocaleString())+statCard("Deductions","KES "+Number(x.deductions_kes).toLocaleString())+'</div><button class="secondary" data-payslip-print="'+x.id+'">Print payslip</button></div>').join(""):'<div class="panel"><p class="muted">No approved payslips are available yet.</p></div>');
  }
  const schools=state.schools||[];
  if(!schools.length)return '<div class="panel"><h2>Payroll</h2><p class="muted">No school is linked to this administrator account.</p></div>';
  const schoolId=Number(state.payrollSchoolId||schools[0].id);
  const staff=(state.payrollStaff||[]).filter(x=>x.is_active);
  const salaries=state.payrollSalaryProfiles||[];
  const salaryByStaff=Object.fromEntries(salaries.map(x=>[x.staff_profile_id,x]));
  const runs=state.payrollRuns||[];
  const selected=state.payrollSelectedRun;
  const money=n=>'KES '+Number(n||0).toLocaleString();
  return '<div class="section-heading"><div><h2>Payroll management</h2><p>Configure pay, prepare monthly payroll and approve payslips for staff.</p></div><select id="payroll-school-select">'+schools.map(x=>'<option value="'+x.id+'" '+(x.id===schoolId?'selected':'')+'>'+esc(x.name)+'</option>').join("")+'</select></div>'+
    '<div class="panel"><h3>Salary register</h3><p class="muted">Enter monthly amounts in Kenyan shillings. Deductions are entered by the school; statutory calculations are not automatic.</p>'+
    (staff.length?staff.map(x=>{const p=salaryByStaff[x.id]||{};return '<form class="user-row payroll-salary-form" data-payroll-staff="'+x.id+'"><div class="payroll-staff-info"><b>'+esc(x.full_name)+'</b><small>'+esc(x.job_title)+' · '+esc(x.staff_number||'No staff number')+'</small></div><label>Basic KES<input name="basic_salary_kes" type="number" min="0" required value="'+(p.basic_salary_kes??'')+'" placeholder="Basic salary"></label><label>Allowances KES<input name="recurring_allowances_kes" type="number" min="0" value="'+(p.recurring_allowances_kes??0)+'"></label><label>Deductions KES<input name="recurring_deductions_kes" type="number" min="0" value="'+(p.recurring_deductions_kes??0)+'"></label><label>Effective from<input name="effective_from" type="date" required value="'+esc(p.effective_from||new Date().toISOString().slice(0,10))+'"></label><button class="secondary">Save salary</button></form>';}).join(""):'<p class="muted">Add staff profiles in Staff & HR before configuring payroll.</p>')+'</div>'+
    '<div class="panel"><h3>Generate monthly payroll</h3><p class="muted">A draft snapshots the active salary profiles for the selected month. Later salary changes do not alter that snapshot.</p><form id="payroll-run-create" class="inline-form"><label>Payroll month<input name="period" type="month" required value="'+new Date().toISOString().slice(0,7)+'"></label><button class="primary" '+(staff.length?'':'disabled')+'>Generate draft payroll</button></form></div>'+
    '<div class="panel"><h3>Payroll history</h3>'+(runs.length?runs.map(x=>'<div class="user-row"><div><b>'+esc(x.period_label)+'</b><small>'+x.staff_count+' staff · Gross '+money(x.gross_total_kes)+' · Deductions '+money(x.deductions_total_kes)+' · Net '+money(x.net_total_kes)+'</small></div><span class="pill">'+esc(x.status)+'</span><button class="secondary" data-payroll-view="'+x.id+'">View</button></div>').join(""):'<p class="muted">No payroll runs yet.</p>')+'</div>'+
    (selected?'<div class="panel" id="payroll-run-detail"><div class="section-heading"><div><h3>'+esc(selected.period_label)+' payroll</h3><p>'+esc(selected.status)+' · '+selected.staff_count+' staff</p></div>'+(selected.status==="draft"?'<button class="primary" data-payroll-approve="'+selected.id+'">Approve payroll</button>':'<span class="pill">Approved</span>')+'</div><div class="stats-grid">'+statCard("Gross",money(selected.gross_total_kes))+statCard("Deductions",money(selected.deductions_total_kes))+statCard("Net pay",money(selected.net_total_kes))+'</div>'+(selected.payslips||[]).map(x=>'<div class="user-row"><div><b>'+esc(x.staff_name)+'</b><small>Basic '+money(x.basic_salary_kes)+' · Allowances '+money(x.allowances_kes)+' · Deductions '+money(x.deductions_kes)+'</small></div><b>'+money(x.net_pay_kes)+'</b></div>').join("")+'</div>':'');
}

function dashboardAction(icon, title, description, target, tone = "blue") {
  return '<button class="dashboard-action ' + tone + '" data-tab="' + esc(target) + '"><span class="dashboard-action-icon">' + icon + '</span><span><b>' + esc(title) + '</b><small>' + esc(description) + '</small></span><i aria-hidden="true">→</i></button>';
}

function schoolAdminHomeWorkspace() {
  const school = (state.schools || [])[0] || {};
  const schoolName = school.name || "Your school";
  const initials = schoolName.split(/\\s+/).filter(Boolean).slice(0,2).map(part => part[0]).join("").toUpperCase() || "SC";
  const classCount = school.classes ?? "—";
  const status = school.is_active ? "Active school" : "Approval pending";
  const shortcuts = [
    ["people","♙","Admissions & learners","Register learners and manage class placement","blue"],
    ["attendance","✓","Attendance register","Track daily attendance and follow-up","teal"],
    ["exams","▤","Examinations","Prepare assessments and manage results","violet"],
    ["finance","◈","Fees & finance","Review charges, payments and balances","amber"],
    ["timetable","▦","School timetable","Organise lessons and school schedules","blue"],
    ["activities","✦","Clubs & activities","Coordinate clubs, events and participation","teal"]
  ];
  const activityItems = [
    ["01","Admissions & enrolment","Keep learner records and class lists up to date","people"],
    ["02","Teaching & learning","Coordinate lessons, assignments and learning resources","materials"],
    ["03","Student wellbeing","Review learner support and safeguarding workflows","wellbeing"],
    ["04","School operations","Manage library, transport, facilities and activities","library"]
  ];
  return '<section class="school-home-hero"'+(school.cover_image_url?' style="--school-cover-image:url(&quot;'+esc(school.cover_image_url)+'\\')"':'')+'><div class="school-home-copy"><span class="school-home-kicker">SCHOOL MANAGEMENT PORTAL</span><div class="school-home-brand">'+(school.logo_url?'<img class="school-home-logo-image" src="'+esc(school.logo_url)+'" alt="'+esc(schoolName)+' logo">' : '<span class="school-home-logo">'+esc(initials)+'</span>')+'<div><h2>'+esc(schoolName)+'</h2><p>'+esc(school.county || "County not set")+' · '+esc(school.code || "School code pending")+'</p></div></div><h1>Welcome to your<br><span>school workspace.</span></h1><p class="school-home-lead">Your school’s day-to-day management, learning activities and administration — together in one organised space.</p><div class="school-home-meta"><span class="school-status-dot"></span>'+esc(status)+'<span class="school-home-separator">·</span><span>'+esc(new Date().toLocaleDateString("en-KE",{weekday:"long",day:"numeric",month:"long",year:"numeric"}))+'</span></div><div class="school-home-hero-actions"><button class="school-home-primary" data-tab="people">Manage learners <span aria-hidden="true">→</span></button><button class="school-home-secondary" data-tab="school-profile">View school profile</button></div></div><div class="school-home-photo" role="img" aria-label="School learning environment"><div class="school-photo-caption"><span>YOUR SCHOOL</span><b>Building brighter futures</b></div></div></section>'+
  '<section class="school-home-stats"><article><span class="school-stat-icon">▦</span><div><small>Classes & streams</small><strong>'+esc(classCount)+'</strong><span>Organised learning groups</span></div></article><article><span class="school-stat-icon">✓</span><div><small>School status</small><strong class="school-stat-status">'+(school.is_active?"Active":"Pending")+'</strong><span>Account and access status</span></div></article><article><span class="school-stat-icon">⌂</span><div><small>School location</small><strong class="school-stat-location">'+esc(school.county || "Not set")+'</strong><span>County</span></div></article></section>'+
  '<section class="school-home-section"><div class="school-home-section-head"><div><span class="school-home-eyebrow">MANAGE YOUR SCHOOL</span><h2>Everything starts here</h2><p>Open a department to manage its records and daily work.</p></div><span class="school-home-section-note">YOUR SCHOOL · YOUR WORKSPACE</span></div><div class="school-home-shortcuts">'+shortcuts.map(([tabId,icon,title,description,tone])=>'<button class="school-home-shortcut '+tone+'" data-tab="'+tabId+'"><span class="school-shortcut-icon">'+icon+'</span><span class="school-shortcut-copy"><b>'+title+'</b><small>'+description+'</small></span><span class="school-shortcut-arrow">↗</span></button>').join("")+'</div></section>'+
  '<section class="school-home-section school-home-activities"><div class="school-home-section-head"><div><span class="school-home-eyebrow">SCHOOL ACTIVITIES</span><h2>Keep your school moving</h2><p>Key areas that help your school run smoothly throughout the term.</p></div></div><div class="school-activity-list">'+activityItems.map(([number,title,description,target])=>'<button class="school-activity-row" data-tab="'+target+'"><span class="school-activity-number">'+number+'</span><span class="school-activity-copy"><b>'+title+'</b><small>'+description+'</small></span><span class="school-activity-arrow">→</span></button>').join("")+'</div></section>';
}

function dashboardWorkspace() {
  const firstName = esc((user.full_name || "there").trim().split(/\s+/)[0]);
  const role = user.role;
  const isStudent = role === "student";
  const isTeacher = role === "teacher";
  const isParent = role === "parent";
  const isSchoolAdmin = role === "school_admin";
  const isPlatformAdmin = role === "administrator";
  if (isParent) return parentWorkspace();
  if (isSchoolAdmin) return schoolAdminHomeWorkspace();

  const today = new Date().toLocaleDateString(undefined, { weekday:"long", month:"long", day:"numeric" });
  let intro = "", metrics = "", actions = "", focus = "";
  if (isStudent) {
    intro = "Your learning journey, one focused step at a time.";
    metrics = statCard("Lessons completed", state.stats.completed_lessons) +
      statCard("Quiz attempts", state.stats.quiz_attempts) +
      statCard("Average score", state.stats.average_percentage == null ? "—" : state.stats.average_percentage + "%");
    actions = dashboardAction("▤","Continue learning","Open your lessons and course progress","learning","blue") +
      dashboardAction("✎","Practice questions","Build confidence with another attempt","practice","teal") +
      dashboardAction("◷","Study planner","Organise your revision time","study-plan","violet") +
      dashboardAction("▣","My assignments","Review tasks and due dates","assignments","amber");
    const pending = (state.assignments || []).filter(x => !x.submitted);
    focus = '<section class="dashboard-focus"><div class="dashboard-section-title"><div><span class="eyebrow">YOUR NEXT TASKS</span><h2>Assignments to work on</h2><p>Stay ahead of your due dates.</p></div><button class="link-button" data-tab="assignments">View all →</button></div>' +
      (pending.length ? pending.slice(0,3).map(x => '<div class="dashboard-task"><span class="dashboard-task-mark">▣</span><div><b>' + esc(x.title) + '</b><small>' + (x.due_at ? 'Due ' + esc(new Date(x.due_at).toLocaleDateString()) : 'No due date') + '</small></div><button class="secondary" data-tab="assignments">Open</button></div>').join("") : '<div class="dashboard-empty"><span>✓</span><div><b>You’re all caught up</b><p>No pending assignments at the moment. Use the time to practise or review a lesson.</p></div></div>');
  } else if (isTeacher) {
    intro = "Your teaching day at a glance. Focus on the learners and tasks that need your attention.";
    metrics = statCard("Assignments created", state.stats.assignments) +
      statCard("Submissions received", state.stats.submissions) +
      statCard("Awaiting grading", state.stats.pending_grading);
    actions = dashboardAction("▤","Teaching workspace","Prepare lessons and learning activities","teaching","blue") +
      dashboardAction("✓","Take attendance","Record today's class attendance","attendance","teal") +
      dashboardAction("✎","Assignments","Create tasks and review submissions","assignments","violet") +
      dashboardAction("▦","Examinations","Manage papers, marks and results","exams","amber");
    focus = '<section class="dashboard-focus"><div class="dashboard-section-title"><div><span class="eyebrow">TEACHING WORKFLOW</span><h2>Keep your classes moving</h2><p>Open the workspace for the next part of your teaching workflow.</p></div></div><div class="dashboard-tip"><span>✦</span><div><b>Make time for feedback</b><p>Review submissions awaiting grading and give learners clear next steps.</p></div><button class="secondary" data-tab="assignments">Review work</button></div></section>';
  } else if (isSchoolAdmin || isPlatformAdmin) {
    if (isPlatformAdmin) {
      intro = "A focused view of school registrations and platform access.";
      metrics = statCard("Registered schools",(state.schools||[]).length) +
        statCard("Active schools",(state.schools||[]).filter(x=>x.is_active).length) +
        statCard("Awaiting approval",(state.schools||[]).filter(x=>!x.is_active).length);
      actions = dashboardAction("⌂","Registered schools","Review applications and school activation status","registered-schools","blue");
      focus = '<section class="dashboard-focus"><div class="dashboard-section-title"><div><span class="eyebrow">PLATFORM ADMINISTRATION</span><h2>School registration oversight</h2><p>Platform access is limited to school registration and activation. School-level records and private materials remain under each school’s control.</p></div></div></section>';
    } else {
      intro = "A clear view of your school's learning and operations.";
      metrics = statCard("School", (state.schools||[])[0]?.name || "Not linked") +
        statCard("Status", (state.schools||[])[0]?.is_active ? "Active" : "Pending") +
        statCard("Classes", (state.schools||[])[0]?.classes ?? "—");
      actions = dashboardAction("▦","School profile","View your school's details","school-profile","blue") +
        dashboardAction("▤","Fees & finance","Charges, payments and reconciliation","finance","violet") +
        dashboardAction("♙","Staff & HR","Staff records and recruitment","hr","amber") +
        dashboardAction("▧","Payroll","Manage payroll and payslips","payroll","teal") +
        dashboardAction("▱","Learning materials","Manage resources for your school","materials","blue");
      focus = '<section class="dashboard-focus"><div class="dashboard-section-title"><div><span class="eyebrow">SCHOOL OPERATIONS</span><h2>Your school workspace</h2><p>Each area opens its own page. Your account is scoped to your assigned school.</p></div></div></section>';
    }
  } else {
    intro = "Welcome to your ExamPrep workspace.";
    metrics = statCard("Assignments", state.stats.assignments) + statCard("Submissions", state.stats.submissions);
    actions = dashboardAction("▤","Assignments","Open your learning workspace","assignments","blue");
  }
  return '<div class="dashboard-hero"><div class="dashboard-hero-copy"><span class="dashboard-date">' + esc(today) + '</span><p class="eyebrow">' + esc(roleName(role)).toUpperCase() + ' WORKSPACE</p><h2>Good day, ' + firstName + '<span>.</span></h2><p>' + intro + '</p></div><div class="dashboard-hero-art" aria-hidden="true"><div class="hero-orb orb-a"></div><div class="hero-orb orb-b"></div><div class="hero-art-mark">EP</div><div class="hero-art-caption">LEARN · PRACTISE · PROGRESS</div></div></div>' +
    '<div class="dashboard-metrics">' + metrics + '</div>' +
    '<section class="dashboard-quick"><div class="dashboard-section-title"><div><span class="eyebrow">QUICK ACCESS</span><h2>What would you like to do?</h2><p>Jump straight into the tools you use most.</p></div></div><div class="dashboard-action-grid">' + actions + '</div></section>' + focus;
}

function schoolOperationsWorkspace(kind) {
  const schoolId=Number(state.schools?.[0]?.id||0), op=state.schoolOps||{};
  const heading={library:"Library management",transport:"School transport",assets:"Facilities & asset register",activities:"Clubs & co-curricular activities"}[kind];
  let form="";
  if(kind==="library") form='<form id="ops-form" class="panel create-panel"><h3>Add book to catalogue</h3><div class="question-option-grid"><label>Title<input name="title" required></label><label>Author<input name="author"></label><label>ISBN<input name="isbn"></label><label>Category<input name="category"></label><label>Total copies<input name="copies_total" type="number" min="1" value="1" required></label><label>Shelf / location<input name="shelf"></label></div><button class="primary">Save book</button></form>';
  if(kind==="library") form+='<form id="loan-form" class="panel create-panel"><h3>Issue a book to a learner</h3><div class="question-option-grid"><label>Book<select name="book_id" required><option value="">Choose book</option>'+(op.library?.books||[]).filter(x=>x.copies_available>0).map(x=>'<option value="'+x.id+'">'+esc(x.title)+' · '+x.copies_available+' available</option>').join("")+'</select></label><label>Student registered email<input name="student_email" type="email" required placeholder="learner@example.com"></label><input name="student_id" id="admission-student-id" type="hidden"><button type="button" class="secondary" id="lookup-student-account">Find student account</button><p id="student-lookup-result" class="muted">Look up the learner’s registered ExamPrep account before admission.</p><label>Return due date<input name="due_at" type="datetime-local" required value="'+new Date(Date.now()+7*86400000).toISOString().slice(0,16)+'"></label></div><button class="primary">Issue book</button></form>';
  if(kind==="transport") form='<form id="ops-form" class="panel create-panel"><h3>Add vehicle or route</h3><div class="question-option-grid"><label>Record type<select name="record_type"><option value="vehicle">Vehicle</option><option value="route">Route</option></select></label><label>Name<input name="name" required></label><label>Registration number<input name="registration_number"></label><label>Route / pickup area<input name="route"></label><label>Capacity<input name="capacity" type="number" min="0" value="0"></label><label>Driver name<input name="driver_name"></label><label>Driver phone<input name="driver_phone"></label></div><label>Notes<textarea name="notes"></textarea></label><button class="primary">Save transport record</button></form>';
  if(kind==="assets") form='<form id="ops-form" class="panel create-panel"><h3>Register school asset</h3><div class="question-option-grid"><label>Asset name<input name="name" required></label><label>Category<input name="asset_type" required placeholder="Furniture, ICT, building..."></label><label>Asset tag<input name="asset_tag"></label><label>Location<input name="location"></label><label>Condition<select name="condition"><option>new</option><option selected>good</option><option>fair</option><option>poor</option><option>damaged</option><option>disposed</option></select></label><label>Quantity<input name="quantity" type="number" min="1" value="1"></label><label>Purchase value (KES)<input name="purchase_value" type="number" min="0" value="0"></label><label>Maintenance due<input name="maintenance_due" type="date"></label></div><label>Notes<textarea name="notes"></textarea></label><button class="primary">Save asset</button></form>';
  if(kind==="activities") form='<form id="ops-form" class="panel create-panel"><h3>Add club, membership or event</h3><div class="question-option-grid"><label>Record type<select name="record_type"><option value="club">Club / society</option><option value="membership">Student membership</option><option value="event">Event</option></select></label><label>Name<input name="name" required></label><label>Student ID (optional)<input name="student_id" type="number" min="1"></label><label>Event date<input name="event_date" type="date"></label><label>Status<input name="status" value="active"></label></div><label>Description<textarea name="description"></textarea></label><button class="primary">Save activity</button></form>';
  const rows=kind==="library"?(op.library?.books||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.title)+'</b><small>'+esc(x.author)+' · '+esc(x.category)+' · '+x.copies_available+'/'+x.copies_total+' available · '+esc(x.shelf)+'</small></div></div>').join("")+(op.library?.loans||[]).map(x=>'<div class="review-row"><div><b>Loan #'+x.id+'</b><small>Student #'+x.student_id+' · due '+esc(x.due_at)+' · '+esc(x.status)+'</small></div>'+(x.status==="issued"?'<button class="secondary" data-return-loan="'+x.id+'">Mark returned</button>':'')+'</div>').join("") : kind==="transport"?(op.transport||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.name)+' · '+esc(x.record_type)+'</b><small>'+esc(x.registration_number)+' · '+esc(x.route)+' · Driver: '+esc(x.driver_name)+' '+esc(x.driver_phone)+'</small></div></div>').join("") : kind==="assets"?(op.assets||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.name)+' · '+esc(x.asset_type)+'</b><small>'+esc(x.asset_tag)+' · '+esc(x.location)+' · '+esc(x.condition)+' · Qty '+x.quantity+' · KSh '+x.purchase_value+' · Maintenance '+esc(x.maintenance_due||"not scheduled")+'</small></div></div>').join("") :(op.activities||[]).map(x=>'<div class="review-row"><div><b>'+esc(x.name)+' · '+esc(x.record_type)+'</b><small>'+esc(x.description)+' · '+esc(x.event_date||"No date")+' · '+esc(x.status)+(x.student_id?' · Student #'+x.student_id:'')+'</small></div></div>').join("");
  return '<div class="section-heading"><h2>'+heading+'</h2><p>School-scoped records. Only authorised members of this school can access these operational records.</p></div><div class="stats-grid"><article class="stat-card"><span>Library books</span><b>'+Number(op.summary?.books||0)+'</b></article><article class="stat-card"><span>Open loans</span><b>'+Number(op.summary?.open_loans||0)+'</b></article><article class="stat-card"><span>Transport records</span><b>'+Number(op.summary?.transport||0)+'</b></article><article class="stat-card"><span>Assets</span><b>'+Number(op.summary?.assets||0)+'</b></article></div>'+form+'<section class="panel"><h3>Registered records</h3>'+(rows||'<div class="empty">No records have been added yet.</div>')+'</section><input type="hidden" id="ops-school-id" value="'+schoolId+'">';
}


function schoolPeopleWorkspace() {
  const schoolId=Number(state.schools?.[0]?.id||0), data=state.schoolPeople||{};
  const classes=data.classes||[], students=data.students||[];
  const classOptions=classes.map(c=>'<option value="'+c.id+'">'+esc(c.name)+' '+esc(c.stream)+' · '+esc(c.academic_year)+'</option>').join("");
  const rows=students.map(x=>'<tr><td><b>'+esc(x.student_name)+'</b><small>'+esc(x.student_email)+'</small></td><td>'+esc(x.admission_number)+'</td><td>'+esc(x.class_name||"Not assigned")+' '+esc(x.stream||"")+'</td><td>'+esc(x.guardian_name||"—")+'<small>'+esc(x.guardian_phone||"")+'</small></td><td><span class="status-pill">'+esc(x.status)+'</span></td></tr>').join("");
  return '<div class="section-heading"><h2>Students, classes & admissions</h2><p>Manage this school’s class register, admissions and learner placement. Learners must register for ExamPrep first. Find their account by email, then complete admission and class placement.</p></div><div class="stats-grid"><article class="stat-card"><span>Classes / streams</span><b>'+classes.length+'</b></article><article class="stat-card"><span>Admitted learners</span><b>'+students.length+'</b></article><article class="stat-card"><span>Active learners</span><b>'+students.filter(x=>x.status==="active").length+'</b></article></div><form id="school-class-form" class="panel create-panel"><h3>Create class or stream</h3><div class="question-option-grid"><label>Class / grade / form<input name="name" required placeholder="Grade 7 or Form 1"></label><label>Level / curriculum<input name="level" placeholder="Junior Secondary / CBC"></label><label>Stream<input name="stream" placeholder="East, West, A"></label><label>Academic year<input name="academic_year" required value="'+new Date().getFullYear()+'"></label></div><button class="primary">Create class</button></form><form id="school-admission-form" class="panel create-panel"><h3>Admit an existing student account</h3><p class="muted">The learner must already have a student account. Admission and class enrolment are saved together.</p><div class="question-option-grid"><label>Student account ID<input name="student_id" type="number" min="1" required></label><label>Admission number<input name="admission_number" required maxlength="40"></label><label>Class / stream<select name="class_id" required><option value="">Select class</option>'+classOptions+'</select></label><label>Admission date<input name="admission_date" type="date" value="'+new Date().toISOString().slice(0,10)+'"></label><label>Parent / guardian name<input name="guardian_name"></label><label>Parent / guardian phone<input name="guardian_phone" type="tel"></label></div><label>Notes<textarea name="notes" rows="2"></textarea></label><button class="primary" '+(classes.length?"":"disabled")+'>Complete admission</button></form><section class="panel"><div class="panel-heading"><h3>Class register</h3><span>'+classes.length+' classes</span></div>'+(classes.length?'<div class="table-wrap"><table><thead><tr><th>Class</th><th>Level</th><th>Stream</th><th>Year</th><th>Learners</th><th>Teachers</th></tr></thead><tbody>'+classes.map(c=>'<tr><td>'+esc(c.name)+'</td><td>'+esc(c.level)+'</td><td>'+esc(c.stream)+'</td><td>'+esc(c.academic_year)+'</td><td>'+c.students+'</td><td>'+c.teachers+'</td></tr>').join("")+'</tbody></table></div>':'<div class="empty">Create your first class or stream.</div>')+'</section><section class="panel"><div class="panel-heading"><h3>Student admission register</h3><span>'+students.length+' records</span></div>'+(students.length?'<div class="table-wrap"><table><thead><tr><th>Learner</th><th>Admission no.</th><th>Class</th><th>Guardian</th><th>Status</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'<div class="empty">No learners have been admitted to this school yet.</div>')+'</section>';
}

function render() {
  if (!token || !user) return authView();
  let html = "";
  if (tab === "dashboard" && user.role === "guest") {
    html = guestWorkspace();
  } else if (tab === "dashboard") {
    html = dashboardWorkspace();
  } else if (tab === "school-profile" && user.role === "school_admin") { html = schoolProfileWorkspace();
  } else if (tab === "people" && user.role === "school_admin") { html = schoolPeopleWorkspace();
  } else if (tab === "registered-schools" && user.role === "administrator") { html = platformRegisteredSchoolsWorkspace();
  } else if (tab === "finance" && ["administrator","school_admin"].includes(user.role)) { html = schoolFinanceWorkspace();
  } else if (tab === "library" && user.role === "school_admin") { html = schoolOperationsWorkspace("library");
  } else if (tab === "transport" && user.role === "school_admin") { html = schoolOperationsWorkspace("transport");
  } else if (tab === "assets" && user.role === "school_admin") { html = schoolOperationsWorkspace("assets");
  } else if (tab === "activities" && user.role === "school_admin") { html = schoolOperationsWorkspace("activities");
  } else if (tab === "careers" && user.role === "teacher") { html = careerWorkspace();
  } else if (tab === "hr" && ["administrator","school_admin","teacher"].includes(user.role)) { html = schoolHrWorkspace();
  } else if (tab === "payroll" && ["administrator","school_admin","teacher"].includes(user.role)) { html = payrollWorkspace();
  } else if (tab === "fees" && ["student","parent"].includes(user.role)) { html = feeAccountWorkspace();
  } else if (tab === "interventions") { html = interventionsWorkspace();
  } else if (tab === "study-plan" && user.role === "student") {
    html = studyPlannerWorkspace();
  } else if (tab === "learning" && user.role === "student") {
    html = learningCentre();
  } else if (tab === "teaching" && user.role === "teacher") {
    html = teachingWorkspace();
  } else if (tab === "practice" && user.role === "student") {
    html = practiceCentre();
  } else if (tab === "exam-results" && user.role === "student") {
    html = studentExamResultsWorkspace();
  } else if (tab === "announcements") {
    html = announcementsWorkspace();
  } else if (tab === "communication" && ["parent","teacher","administrator","school_admin"].includes(user.role)) {
    html = communicationWorkspace();
  } else if (tab === "wellbeing" && ["student","parent","teacher","administrator","school_admin"].includes(user.role)) {
    html = wellbeingWorkspace();
  } else if (tab === "competencies" && ["student","parent","teacher","administrator","school_admin"].includes(user.role)) {
    html = competencyWorkspace();
  } else if (tab === "timetable" && ["student","teacher","administrator","parent","school_admin"].includes(user.role)) {
    html = timetableWorkspace();
  } else if (tab === "live-classroom" && ["student","teacher","administrator"].includes(user.role)) {
    html = liveClassroomWorkspace();
  } else if (tab === "attendance" && ["teacher","administrator","school_admin"].includes(user.role)) {
    html = attendanceWorkspace();
  } else if (tab === "exams" && ["teacher","administrator","school_admin"].includes(user.role)) {
    html = examinationsWorkspace();
  } else if (tab === "reports" && ["teacher","administrator","school_admin"].includes(user.role)) {
    html = classReportsWorkspace();
  } else if (tab === "analytics" && ["teacher","administrator","school_admin"].includes(user.role)) {
    html = examinationAnalyticsWorkspace();
  } else if (tab === "parent" && user.role === "parent") {
    html = parentWorkspace();
  } else if (tab === "assignments") {
    html = user.role === "student" ? '<div class="section-heading"><h2>Your assignments</h2><p>Submit your written response and attach supporting files.</p></div>' + (state.assignments.map(assignmentCard).join("") || '<div class="empty">No assignments are available yet.</div>') : '<div class="section-heading"><h2>Assignment workspace</h2><p>Create assignments and review student work.</p></div>' + assignmentManager();
  } else if (tab === "learning" && user.role === "guest") {
    html = guestWorkspace();
  } else if (tab === "materials") {
    const canUpload = ["teacher","administrator","school_admin","guest"].includes(user.role);
    const schoolSelect = user.role === "school_admin" ? '<label>School<select name="school_id" required>' + (state.schools || []).map(x => '<option value="' + x.id + '">' + esc(x.name) + '</option>').join("") + '</select></label>' : "";
    const privacyNote = user.role === "guest" ? "Your uploads are private to this guest session and are never shared with schools." : ["school_admin","teacher"].includes(user.role) ? "Materials uploaded to your school are only available to authorised members of that school." : "Published platform resources are available to learners; private school and guest uploads remain isolated.";
    html = '<div class="section-heading"><h2>Learning materials</h2><p>' + privacyNote + '</p></div>' + (canUpload ? '<form id="material-form" class="panel upload-panel"><h3>Upload educational material</h3>' + schoolSelect + '<label>Choose a PDF or image<input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" required></label><button class="primary">Upload material</button></form>' : "") + (state.materials.map(fileCard).join("") || '<div class="empty">No study materials are available in this workspace yet.</div>');
  } else if (tab === "people") {
    html = '<div class="section-heading"><h2>Users & courses</h2><p>Assign staff roles and manage learning courses.</p></div><div class="panel"><h3>User accounts</h3>' +
      state.users.map((account) => '<div class="user-row"><div><b>' + esc(account.full_name) + '</b><small>' + esc(account.email) + ' · ' + esc(account.role) + '</small></div><select data-role-user="' + account.id + '"><option value="student" ' + (account.role==="student"?"selected":"") + '>Student</option><option value="teacher" ' + (account.role==="teacher"?"selected":"") + '>Teacher</option><option value="parent" ' + (account.role==="parent"?"selected":"") + '>Parent</option><option value="administrator" ' + (account.role==="administrator"?"selected":"") + '>Administrator</option></select></div>').join("") +
      '</div><form id="parent-link-form" class="panel create-panel"><h3>Link a parent to a learner</h3><p class="muted">Only administrators can create these account links.</p><div class="question-option-grid"><label>Parent account<select name="parent_id" required><option value="">Choose parent</option>' + state.users.filter(account => account.role === "parent").map(account => '<option value="' + account.id + '">' + esc(account.full_name) + ' · ' + esc(account.email) + '</option>').join('') + '</select></label><label>Student account<select name="student_id" required><option value="">Choose student</option>' + state.users.filter(account => account.role === "student").map(account => '<option value="' + account.id + '">' + esc(account.full_name) + ' · ' + esc(account.email) + '</option>').join('') + '</select></label></div><button class="primary">Link parent and student</button></form><form id="course-form" class="panel create-panel"><h3>Create a course</h3><label>Category<input name="category" required placeholder="e.g. KCSE"></label><label>Subject<input name="subject" required placeholder="e.g. Mathematics"></label><label>Course title<input name="title" required></label><label>Description<textarea name="description" rows="2"></textarea></label><label>Level<input name="level" value="General"></label><button class="primary">Create course</button></form><div class="panel"><h3>Courses</h3>' + state.courses.map((c) => '<div class="course-admin-card"><div class="user-row"><div><b>' + esc(c.title) + '</b><small>' + esc(c.category) + ' · ' + esc(c.subject) + '</small></div>' + (c.is_published ? '<span class="pill">Published</span><button class="secondary" data-review-course="' + c.id + '">Review teacher drafts</button>' : '<button class="secondary" data-publish-course="' + c.id + '">Publish course first</button>') + '</div>' + (c.is_published ? '<form class="question-create-form" data-course-question="' + c.id + '"><h4>Add an exam question</h4><label>Question<textarea name="prompt" rows="2" required></textarea></label><div class="question-option-grid"><label>Option A<input name="option_a" required></label><label>Option B<input name="option_b" required></label><label>Option C<input name="option_c" required></label><label>Option D<input name="option_d" required></label></div><div class="question-option-grid"><label>Correct answer<select name="answer"><option>A</option><option>B</option><option>C</option><option>D</option></select></label><label>Difficulty<select name="difficulty"><option>easy</option><option selected>medium</option><option>hard</option></select></label></div><label>Explanation<textarea name="explanation" rows="2" placeholder="Explain why the answer is correct"></textarea></label><button class="primary">Add and publish question</button></form><form class="lesson-create-form" data-course-lesson="' + c.id + '"><h4>Add a learning lesson</h4><label>Lesson title<input name="title" required maxlength="200"></label><div class="question-option-grid"><label>Content type<select name="lesson_type"><option value="notes">Lesson notes</option><option value="video">Video link</option><option value="document">Document link</option></select></label><label>Order<input name="position" type="number" min="0" value="0"></label></div><label>Lesson content / instructions<textarea name="body" rows="4" placeholder="Write lesson notes, examples and key points"></textarea></label><label>Media URL (optional)<input name="media_url" type="url" placeholder="https://..."></label><button class="primary">Create and publish lesson</button></form>' : '<p class="muted small-text">Publish this course before adding student questions or lessons.</p>') + '</div>').join("") + '</div>';
  }
  if (tab === "schools" && user.role === "administrator") {
    html = '<div class="section-heading"><h2>Schools, classes and streams</h2><p>Set up school records, organise classes and manage student and teacher placement.</p></div>' +
      '<form id="school-form" class="panel create-panel"><h3>Register a school</h3><div class="question-option-grid"><label>School name<input name="name" required maxlength="200" placeholder="e.g. Rongo Secondary School"></label><label>School code<input name="code" required maxlength="40" pattern="[A-Za-z0-9_-]+" placeholder="e.g. RONGO-001"></label></div><label>County<input name="county" maxlength="100" placeholder="e.g. Migori"></label><button class="primary">Register school</button></form>' +
      (state.schools.map(school => '<article class="panel school-card"><div class="panel-head"><div><span class="pill">' + esc(school.code) + '</span>' + (!school.is_active ? '<span class="pill pending-school">Pending approval</span><button class="primary" data-approve-school="' + school.id + '">Approve school & activate principal</button>' : '<span class="pill">Active</span>') + '<h3>' + esc(school.name) + '</h3><p class="muted">' + esc(school.county || "County not set") + ' · ' + esc(school.classes) + ' classes</p></div><button class="secondary" data-school-classes="' + school.id + '">Load classes</button></div>' +
      '<form class="school-admin-assign panel" data-school-admin-assign="'+ school.id +'"><h4>Assign school administrator</h4><p class="muted small-text">The person must already have a registered ExamPrep account. Their login will be limited to this school.</p><label>Account email<input name="email" type="email" required placeholder="staff@example.com"></label><button class="secondary">Grant school administrator access</button></form>' +
      '<details class="panel school-wide-register"><summary>School-wide student register & movement history</summary><form class="school-register-search" data-register-school="' + school.id + '"><div class="question-option-grid"><label>Search name, email or admission number<input name="search" placeholder="Search learner records"></label><label>Status<select name="status"><option value="">All statuses</option><option value="active">Active</option><option value="withdrawn">Withdrawn</option><option value="graduated">Graduated</option><option value="transferred">Transferred</option></select></label></div><button class="secondary">Search register</button><button type="button" class="secondary" data-school-duplicates="'+ school.id +'">Check duplicate IDs</button><button type="button" class="secondary" data-school-movements="'+ school.id +'">View movement history</button></form><div class="register-bulk-tools"><button type="button" class="secondary" data-register-export="' + school.id + '">Export CSV</button><form class="register-bulk-update" data-register-school="' + school.id + '"><label>County of origin<input name="county_of_origin" maxlength="100"></label><label>Home address<input name="home_address" maxlength="300"></label><label>Emergency contact name<input name="emergency_contact_name" maxlength="160"></label><label>Emergency contact phone<input name="emergency_contact_phone" maxlength="32"></label><button class="secondary">Update selected learners</button></form></div>' + ((state.schoolRegisterBySchool[school.id]?.students || []).map(item => '<div class="review-row"><label><input type="checkbox" class="register-select-student" value="' + item.student_id + '" data-register-school="' + school.id + '"> Select</label><div><b>' + esc(item.admission_number) + ' · ' + esc(item.student_name) + '</b><small>' + esc(item.student_email) + ' · ' + esc(item.class_name || 'No current class') + (item.stream ? ' ' + esc(item.stream) : '') + ' · ' + esc(item.status) + '</small></div><button class="secondary" data-learner-profile="' + item.student_id + '">Open profile</button></div>').join('') || '<p class="tiny muted">Search to load learners across this school.</p>') + ((state.schoolRegisterBySchool[school.id]?.movements || []).map(item => '<div class="review-row"><div><b>' + esc(item.student_name) + ' · ' + esc(item.event_type.replaceAll('_',' ')) + '</b><small>' + esc(item.created_at) + ' · ' + esc(item.from_class || item.previous_status || '—') + ' → ' + esc(item.to_class || item.new_status || '—') + ' · ' + esc(item.reason) + '</small></div></div>').join('')) + ((state.schoolRegisterBySchool[school.id]?.duplicates || []).map(group => '<div class="review-row"><div><b>Possible duplicate · ' + esc(group.match_field.replaceAll('_',' ')) + '</b><small>' + group.learners.map(x => esc(x.full_name) + ' (' + esc(x.email) + ')').join(' · ') + '</small></div></div>').join('')) + '</details>' +
      '<details class="panel"><summary>Academic terms and calendar</summary><p class="tiny muted">Create Term 1, 2 and 3 dates for this academic year. Dates in the same year cannot overlap.</p><form class="term-create-form" data-term-school="' + school.id + '"><div class="question-option-grid"><label>Academic year<input name="academic_year" required minlength="4" maxlength="12" value="' + new Date().getFullYear() + '"></label><label>Term<select name="term_number"><option value="1">Term 1</option><option value="2">Term 2</option><option value="3">Term 3</option></select></label><label>Start date<input type="date" name="start_date" required></label><label>End date<input type="date" name="end_date" required></label></div><button class="secondary">Add academic term</button></form>' + ((state.academicTerms[school.id] || []).map(term => '<div class="review-row"><div><b>' + esc(term.name) + ' · ' + esc(term.academic_year) + '</b><small>' + esc(term.start_date) + ' to ' + esc(term.end_date) + ' · ' + esc(term.status) + '</small></div>' + (term.status === 'open' ? '<button class="secondary" data-close-term="' + term.id + '">Close term</button>' : '<span class="pill">Closed</span>') + '</div>').join('') || '<p class="muted small-text">No terms configured for this school yet.</p>') + '</details>' +
      '<details class="panel"><summary>Configure grading scale</summary><p class="tiny muted">Ranges must cover 0–100 without gaps or overlaps.</p><form class="grading-scale-form" data-grading-school="' + school.id + '"><div class="question-option-grid">' + (state.gradingScales[school.id]?.length ? state.gradingScales[school.id].map(band => ({label:band.label,min:band.min_score,max:band.max_score})) : [{label:"E",min:0,max:49},{label:"D",min:50,max:59},{label:"C",min:60,max:69},{label:"B",min:70,max:79},{label:"A",min:80,max:100}]).map((band,i) => '<label>Grade ' + (i+1) + '<input name="label_' + i + '" value="' + band.label + '" maxlength="20" required></label><label>Minimum %<input name="min_' + i + '" type="number" min="0" max="100" value="' + band.min + '" required></label><label>Maximum %<input name="max_' + i + '" type="number" min="0" max="100" value="' + band.max + '" required></label>').join("") + '</div><button class="secondary">Save grading scale</button></form></details>' +
      '<form class="lesson-create-form" data-create-class="' + school.id + '"><h4>Create class / stream</h4><div class="question-option-grid"><label>Class name<input name="name" required placeholder="Form 1"></label><label>Level<input name="level" placeholder="Senior Secondary"></label><label>Stream<input name="stream" placeholder="East"></label><label>Academic year<input name="academic_year" required minlength="4" maxlength="12" value="' + new Date().getFullYear() + '"></label></div><button class="primary">Create class</button></form>' +
      ((state.schoolClasses[school.id] || []).map(cls => '<div class="review-row"><div><b>' + esc(cls.name) + (cls.stream ? ' · ' + esc(cls.stream) : '') + '</b><small>' + esc(cls.level) + ' · ' + esc(cls.academic_year) + ' · ' + esc(cls.students) + ' students · ' + esc(cls.teachers) + ' teachers</small></div><button class="secondary" data-open-attendance="' + cls.id + '">Take attendance</button></div>' +
      '<div class="question-option-grid"><form class="school-enrol-form" data-class-id="' + cls.id + '"><label>Enrol student<select name="student_id" required><option value="">Select student</option>' + state.users.filter(u => u.role === "student").map(u => '<option value="' + u.id + '">' + esc(u.full_name) + ' · ' + esc(u.email) + '</option>').join('') + '</select></label><button class="secondary">Enrol student</button></form><form class="school-teacher-form" data-class-id="' + cls.id + '"><label>Assign teacher<select name="teacher_id" required><option value="">Select teacher</option>' + state.users.filter(u => u.role === "teacher").map(u => '<option value="' + u.id + '">' + esc(u.full_name) + '</option>').join('') + '</select></label><label>Subject<input name="subject" placeholder="Mathematics"></label><button class="secondary">Assign teacher</button></form></div><details class="panel bulk-import-panel"><summary>Bulk import class roster (CSV)</summary><p class="tiny muted">Upload existing ExamPrep accounts only. Student CSV header: email. Teacher CSV headers: email,subject. Import skips duplicates, missing accounts and accounts with the wrong role.</p><div class="question-option-grid"><form class="bulk-roster-form" data-class-id="' + cls.id + '" data-roster-role="student"><label>Student CSV<input name="file" type="file" accept=".csv,text/csv" required></label><button class="secondary">Import students</button></form><form class="bulk-roster-form" data-class-id="' + cls.id + '" data-roster-role="teacher"><label>Teacher CSV<input name="file" type="file" accept=".csv,text/csv" required></label><button class="secondary">Import teachers</button></form></div><div class="tiny"><a download="examprep-students-template.csv" href="data:text/csv;charset=utf-8,email%0Astudent%40example.com">Student CSV template</a> · <a download="examprep-teachers-template.csv" href="data:text/csv;charset=utf-8,email%2Csubject%0Ateacher%40example.com%2CMathematics">Teacher CSV template</a></div></details><details class="panel admission-register-panel"><summary>Student admission register · ' + ((state.admissionsByClass[cls.id] || []).length) + ' records</summary><form class="admission-create-form" data-admission-class="' + cls.id + '"><div class="question-option-grid"><label>Enrolled student<select name="student_id" required><option value="">Select enrolled student</option>' + state.users.filter(u => u.role === "student" && u.is_active).map(u => '<option value="' + u.id + '">' + esc(u.full_name) + ' · ' + esc(u.email) + '</option>').join("") + '</select></label><label>Admission number<input name="admission_number" required maxlength="40" placeholder="e.g. RGS/2026/001"></label><label>Guardian name<input name="guardian_name" maxlength="160"></label><label>Guardian phone<input name="guardian_phone" maxlength="32"></label><label>Date of admission<input name="admission_date" type="date" value="' + new Date().toISOString().slice(0,10) + '"></label></div><label>Notes<textarea name="notes" rows="2" maxlength="2000"></textarea></label><button class="secondary">Create admission record</button></form><button class="secondary" data-load-admissions="' + cls.id + '">Load / refresh register</button>' + ((state.admissionsByClass[cls.id] || []).map(record => '<div class="review-row admission-row"><div><b>' + esc(record.admission_number) + ' · ' + esc(record.student_name) + '</b><small>' + esc(record.student_email) + ' · ' + esc(record.status) + ' · admitted ' + esc(record.admission_date) + (record.guardian_name ? ' · Guardian: ' + esc(record.guardian_name) : '') + (record.guardian_phone ? ' · ' + esc(record.guardian_phone) : '') + '</small></div><form class="admission-status-form" data-admission-id="' + record.id + '"><select name="status"><option value="active"' + (record.status === "active" ? " selected" : "") + '>Active</option><option value="withdrawn"' + (record.status === "withdrawn" ? " selected" : "") + '>Withdrawn</option><option value="graduated"' + (record.status === "graduated" ? " selected" : "") + '>Graduated</option><option value="transferred"' + (record.status === "transferred" ? " selected" : "") + '>Transferred</option></select><button class="secondary">Update status</button></form><form class="admission-transfer-form" data-admission-id="' + record.id + '"><select name="target_class_id" required><option value="">Transfer to class...</option>' + (state.schoolClasses[school.id] || []).filter(target => target.id !== cls.id).map(target => '<option value="' + target.id + '">' + esc(target.name) + (target.stream ? " · " + esc(target.stream) : "") + '</option>').join("") + '</select><input name="reason" required minlength="5" maxlength="500" placeholder="Reason for transfer"><button class="secondary"' + (record.status !== "active" ? " disabled" : "") + '>Transfer</button></form><button class="secondary" data-transfer-history="' + record.id + '">Transfer history</button><button class="secondary" data-learner-profile="' + record.student_id + '">Full learner profile</button></div>').join("") || '<p class="tiny muted">No admission records loaded. Enrol a learner first, then create an admission record.</p>') + '</details>'
      ).join('') || '<p class="muted small-text">Load this school’s classes to manage enrolments and teacher assignments.</p>') + '</article>').join('') || '<div class="empty">No schools registered yet. Register the first school above.</div>');
  }

    if (state.learnerProfile) {
      const p = state.learnerProfile, v = p.profile || {};
      html += '<article class="panel learner-profile-panel"><div class="panel-head"><div><p class="eyebrow">STUDENT RECORD</p><h3>' + esc(p.student.full_name) + '</h3><p class="muted">' + esc(p.student.email) + ' · ' + esc(p.current_class ? p.current_class.name : 'No current class') + '</p></div><button class="secondary" id="print-learner-profile">Print / Save PDF</button><button class="secondary" id="close-learner-profile">Close profile</button></div>' +
        '<div class="question-option-grid"><div><b>Admission</b><p>' + esc(p.admission ? p.admission.admission_number : 'Not recorded') + '</p><small>' + esc(p.admission ? p.admission.status : '') + '</small></div><div><b>Linked guardians</b><p>' + esc((p.guardians || []).map(g => g.full_name + (g.phone ? ' · ' + g.phone : '')).join(', ') || 'No guardian linked') + '</p></div></div>' +
        '<form id="learner-profile-form" data-student-id="' + p.student.id + '"><h4>Learner biodata</h4><div class="question-option-grid"><label>Date of birth<input name="date_of_birth" type="date" value="' + esc(v.date_of_birth || '') + '"></label><label>Gender<input name="gender" maxlength="24" value="' + esc(v.gender || '') + '"></label><label>National student number<input name="national_student_number" maxlength="60" value="' + esc(v.national_student_number || '') + '"></label><label>Birth certificate number<input name="birth_certificate_number" maxlength="60" value="' + esc(v.birth_certificate_number || '') + '"></label><label>County of origin<input name="county_of_origin" maxlength="100" value="' + esc(v.county_of_origin || '') + '"></label><label>Home address<input name="home_address" maxlength="300" value="' + esc(v.home_address || '') + '"></label><label>Emergency contact name<input name="emergency_contact_name" maxlength="160" value="' + esc(v.emergency_contact_name || '') + '"></label><label>Emergency contact phone<input name="emergency_contact_phone" maxlength="32" value="' + esc(v.emergency_contact_phone || '') + '"></label></div><label>Medical or learning-access notes<textarea name="medical_or_access_notes" maxlength="3000" rows="2">' + esc(v.medical_or_access_notes || '') + '</textarea></label><button class="primary">Save learner profile</button></form>' +
        '<h4>Previous schools</h4>' + ((p.previous_schools || []).map(x => '<div class="review-row"><div><b>' + esc(x.school_name) + '</b><small>' + esc(x.county) + ' · ' + esc(x.last_class) + ' · ' + esc(x.start_year || '') + '–' + esc(x.end_year || '') + '</small></div><button class="secondary" data-delete-previous-school="' + x.id + '" data-student-id="' + p.student.id + '">Remove</button></div>').join('') || '<p class="muted tiny">No previous schools recorded.</p>') +
        '<form id="previous-school-form" data-student-id="' + p.student.id + '"><div class="question-option-grid"><label>Previous school name<input name="school_name" required maxlength="200"></label><label>County<input name="county" maxlength="100"></label><label>Last class / grade<input name="last_class" maxlength="80"></label><label>Start year<input name="start_year" type="number" min="1950" max="2100"></label><label>End year<input name="end_year" type="number" min="1950" max="2100"></label></div><label>Reason for leaving<input name="leaving_reason" maxlength="300"></label><button class="secondary">Add previous school</button></form>' +
        '<h4>Class transfer history</h4>' + ((p.class_history || []).map(x => '<div class="review-row"><div><b>' + esc(x.from_class) + ' → ' + esc(x.to_class) + '</b><small>' + esc(x.changed_at) + ' · ' + esc(x.reason) + '</small></div></div>').join('') || '<p class="muted tiny">No class transfers recorded.</p>') +
      '<h4>Learner documents</h4><p class="tiny muted">PDF and image records are stored privately. Only administrators can currently view and download them.</p><form id="learner-document-form" data-student-id="' + p.student.id + '"><div class="question-option-grid"><label>Document title<input name="title" required maxlength="180" placeholder="e.g. Birth certificate"></label><label>Document type<select name="document_type"><option value="birth_certificate">Birth certificate</option><option value="identity_document">Identity document</option><option value="previous_report">Previous report</option><option value="medical_record">Medical record</option><option value="transfer_letter">Transfer letter</option><option value="other">Other</option></select></label></div><label>PDF or image<input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,.webp" required></label><button class="secondary">Upload private document</button></form>' +
      ((state.learnerDocuments || []).map(doc => '<div class="review-row"><div><b>' + esc(doc.title) + '</b><small>' + esc(doc.document_type.replaceAll('_',' ')) + ' · ' + esc(doc.original_name) + ' · ' + Math.round(doc.size_bytes / 1024) + ' KB · ' + esc(new Date(doc.created_at).toLocaleDateString()) + '</small></div><button class="secondary" data-student-document-download="' + doc.file_id + '">Secure download</button></div>').join('') || '<p class="muted tiny">No documents uploaded for this learner.</p>') +
      '<h4>Profile change history</h4>' + ((state.learnerProfileHistory || []).map(change => '<div class="review-row"><div><b>' + esc(change.field_name.replaceAll('_',' ')) + '</b><small>' + esc(change.old_value || '—') + ' → ' + esc(change.new_value || '—') + ' · ' + esc(change.changed_by) + ' · ' + esc(new Date(change.changed_at).toLocaleString()) + '</small></div></div>').join('') || '<p class="muted tiny">No profile changes recorded yet.</p>') + '</article>';
    }

  if (tab === "people" && state.contentReview) {
    const review = state.contentReview;
    html += '<div class="panel review-panel"><div class="panel-head"><div><p class="eyebrow">CONTENT MODERATION</p><h3>Draft review · ' + esc(review.course_title || "Course") + '</h3></div><button class="secondary" id="close-content-review">Close</button></div><h4>Lesson drafts (' + review.lessons.length + ')</h4>' + (review.lessons.map(item => '<div class="review-row"><div><b>' + esc(item.title) + '</b><small>' + esc(item.lesson_type) + ' · order ' + esc(item.position) + '</small></div><button class="primary" data-publish-draft-lesson="' + item.id + '">Publish lesson</button></div>').join("") || '<p class="muted">No lesson drafts waiting.</p>') + '<h4>Question drafts (' + review.questions.length + ')</h4>' + (review.questions.map(item => '<div class="review-row"><div><b>' + esc(item.prompt) + '</b><small>' + esc(item.difficulty) + '</small></div><button class="primary" data-publish-draft-question="' + item.id + '">Publish question</button></div>').join("") || '<p class="muted">No question drafts waiting.</p>') + '</div>';
  }
  shell(html);
  bindActions();
  const closeReview = document.querySelector("#close-content-review");
  if (closeReview) closeReview.addEventListener("click", () => { state.contentReview = null; render(); });
}

function parentWorkspace() {
  if (state.reportCard) return reportCardWorkspace();
  const children = state.parentStudents || [];
  let html = '<div class="welcome"><div><p class="eyebrow">PARENT PORTAL</p><h2>Stay connected to your child’s learning.</h2><p>Review learning progress, quiz performance and daily school attendance.</p></div><div class="welcome-symbol">⌂</div></div>';
  if (!children.length) return html + '<div class="empty"><h3>No linked learners yet</h3><p>Ask your school administrator to securely link your parent account to your child’s student account.</p></div>';
  html += '<div class="section-heading"><h2>Linked learners</h2><p>Only students linked to your account are shown here.</p></div>';
  html += '<div class="parent-child-grid">' + children.map(child => '<article class="panel parent-child-card"><div class="avatar">' + esc((child.full_name || 'S').slice(0,1).toUpperCase()) + '</div><h3>' + esc(child.full_name) + '</h3><p class="muted">' + esc(child.email) + '</p><button class="primary" data-parent-student="' + child.id + '">View learning report</button></article>').join('') + '</div>';
  if (state.parentStudentId && state.parentPerformance) {
    const child = children.find(item => item.id === Number(state.parentStudentId));
    const report = state.parentPerformance;
    const attendance = state.parentAttendance || [];
    const present = attendance.filter(item => item.status === 'present' || item.status === 'late').length;
    const attendanceRate = attendance.length ? Math.round(present * 1000 / attendance.length) / 10 : null;
    const lessonRate = report.lesson_completion_percentage ?? 0;
    html += '<div class="panel parent-report"><div class="panel-head"><div><p class="eyebrow">LEARNER REPORT</p><h3>' + esc(child?.full_name || 'Student') + '</h3><p class="muted">A snapshot of learning progress and school attendance.</p></div></div><div class="stats-grid">' +
      statCard('Lessons completed', report.completed_lessons + ' / ' + (report.available_lessons ?? '—')) +
      statCard('Lesson progress', lessonRate + '%') +
      statCard('Quiz attempts', report.quiz_attempts) +
      statCard('Average score', report.average_percentage + '%') +
      statCard('Attendance (latest ' + attendance.length + ' records)', attendanceRate == null ? 'No data' : attendanceRate + '%') + '</div>' +
      '<div class="progress-track"><span style="width:' + Math.min(100, Math.max(0, lessonRate)) + '%"></span></div>' +
      '<h4>Recent quiz attempts</h4>' +
      (report.recent_attempts.length ? report.recent_attempts.map(item => '<div class="review-row"><div><b>' + esc(item.percentage) + '% score</b><small>' + esc(item.score) + ' / ' + esc(item.total) + ' questions · ' + esc(item.completed_at ? new Date(item.completed_at).toLocaleString() : '') + '</small></div></div>').join('') : '<p class="muted">No quiz attempts yet.</p>') +
      '<h4>Study plan & revision goals</h4>' + (state.parentStudyPlan ? '<div class="stats-grid">' + statCard('Weekly study target', state.parentStudyPlan.weekly_target_minutes + ' min') + statCard('Completed this week', state.parentStudyPlan.completed_minutes_this_week + ' min') + statCard('Pending tasks', state.parentStudyPlan.pending_tasks) + '</div><div class="progress-track"><span style="width:' + state.parentStudyPlan.weekly_progress_percentage + '%"></span></div>' + (state.parentStudyPlan.tasks.length ? state.parentStudyPlan.tasks.map(t=>'<div class="review-row"><div><b>'+esc(t.title)+'</b><small>'+esc(t.subject||'General study')+' · '+esc(t.status)+' · '+esc(t.target_date)+' · '+esc(t.estimated_minutes)+' min</small></div></div>').join('') : '<p class="muted">No revision tasks yet.</p>') : '<p class="muted">Select a learner to view their revision plan.</p>') + '<h4>Assignments and homework</h4>' + ((state.parentAssignments||[]).length ? state.parentAssignments.map(item=>'<div class="review-row"><div><b>'+esc(item.title)+'</b><small>'+(item.submitted?(item.submitted_late?'Submitted late':'Submitted'):'Not submitted')+' · '+(item.due_at?'Due '+esc(new Date(item.due_at).toLocaleDateString()):'No deadline')+' · Score '+esc(item.score??'Pending')+(item.feedback?' · '+esc(item.feedback):'')+'</small></div></div>').join('') : '<p class="muted">No assignments available for this learner.</p>') +
      '<h4>Approved report cards</h4>' + ((state.parentReportCards || []).length ? state.parentReportCards.map(item => '<div class="review-row"><div><b>' + esc(item.academic_year) + ' report card</b><small>Approved ' + esc(item.approved_at ? new Date(item.approved_at).toLocaleDateString() : '') + '</small></div><button class="secondary" data-parent-report-card="' + item.id + '">View / print</button></div>').join('') : '<p class="muted">No approved report cards have been released yet.</p>') +
      '<h4>Approved term report cards</h4>' + ((state.parentTermReportCards || []).length ? state.parentTermReportCards.map(item => '<div class="review-row"><div><b>' + esc(item.term_name) + ' · ' + esc(item.academic_year) + '</b><small>Approved ' + esc(item.approved_at ? new Date(item.approved_at).toLocaleDateString() : '') + '</small></div><button class="secondary" data-parent-term-card="' + item.id + '">View / print</button></div>').join('') : '<p class="muted">No approved term report cards have been released yet.</p>') +
            '<h4>Published examination results</h4>' + ((state.parentExams || []).length ? state.parentExams.map(item => '<div class="review-row"><div><b>' + esc(item.title) + '</b><small>' + esc(item.exam_type) + ' · ' + esc(item.class_name) + ' · ' + esc(item.academic_year) + '</small></div><button class="secondary" data-parent-exam-result="' + item.id + '">View result slip</button></div>').join('') : '<p class="muted">No published examination results are available yet.</p>') +
      (state.parentExamResult ? examResultSlip(state.parentExamResult, true) : '') +
      '<h4>School announcements</h4>' + ((state.announcements || []).length ? state.announcements.map(item => '<div class="review-row"><div><b>'+esc(item.title)+'</b><small>'+esc(item.school_name)+(item.class_name?' · '+esc(item.class_name):' · School-wide')+' · '+esc(item.is_read?'Read':'Unread')+'</small></div></div>').join('') : '<p class="muted">No announcements available.</p>') +

      '<h4>Live class schedule</h4>' + ((state.parentLiveSessions || []).length ? state.parentLiveSessions.map(item => '<div class="review-row"><div><b>'+esc(item.title)+'</b><small>'+esc(item.status)+' · '+esc(new Date(item.starts_at).toLocaleString())+' · '+esc(item.teacher_name)+'</small></div>'+(item.recording_url?'<a href="'+esc(item.recording_url)+'" target="_blank" rel="noopener noreferrer">Recording</a>':'')+'</div>').join('') : '<p class="muted">No live class schedule loaded for this learner.</p>') +
            '<h4>Attendance history</h4><p class="tiny muted">' + present + ' present or late · ' + attendance.filter(item => item.status === 'absent').length + ' absent · ' + attendance.filter(item => item.status === 'excused').length + ' excused</p>' +
      (attendance.length ? attendance.map(item => '<div class="review-row"><div><b>' + esc(item.attendance_date) + ' · ' + esc(item.status) + '</b><small>' + esc(item.school_name) + ' · ' + esc(item.class_name) + (item.stream ? ' ' + esc(item.stream) : '') + (item.note ? ' · ' + esc(item.note) : '') + '</small></div></div>').join('') : '<p class="muted">No attendance records have been recorded yet.</p>') +
      '</div>';
  }
  return html;
}

function attendanceWorkspace() {
  const classes = state.attendanceClasses || [];
  const roster = state.attendanceRoster || [];
  const records = state.attendanceRecords || [];
  const counts = records.reduce((acc,row) => { acc[row.status]=(acc[row.status]||0)+1; return acc; },{});
  const total = roster.length;
  const marked = records.length;
  const percent = total ? Math.round(marked*100/total) : 0;
  let html = '<div class="workspace-hero attendance-hero"><div><p class="eyebrow">CLASS OPERATIONS</p><h2>Attendance, made simple.</h2><p>Keep a reliable daily register, record exceptions and review changes with a clear audit trail.</p></div><div class="workspace-hero-icon">✓</div></div>' +
    '<div class="workspace-stat-grid"><article><span>Enrolled learners</span><b>' + total + '</b><small>In the selected class</small></article><article><span>Marked today</span><b>' + marked + '</b><small>' + percent + '% register completion</small></article><article><span>Present</span><b>' + (counts.present||0) + '</b><small>Recorded as present</small></article><article><span>Needs follow-up</span><b>' + ((counts.absent||0)+(counts.late||0)) + '</b><small>Absent or late</small></article></div>' +
    '<section class="workspace-section"><div class="workspace-section-heading"><div><p class="eyebrow">DAILY REGISTER</p><h3>Choose your class</h3><p>Select a class and date to load the learner register.</p></div></div>';
  if (!classes.length) return html + '<div class="workspace-empty"><span>▦</span><div><b>No classes assigned yet</b><p>Ask your school administrator to assign your teaching classes before taking attendance.</p></div></div></section>';
  html += '<div class="workspace-filter-panel"><label>Class / stream<select id="attendance-class"><option value="">Choose a class</option>' +
    classes.map(item => '<option value="' + item.id + '" ' + (Number(state.attendanceClassId) === item.id ? 'selected' : '') + '>' + esc(item.school_name) + ' · ' + esc(item.name) + (item.stream ? ' ' + esc(item.stream) : '') + ' · ' + esc(item.academic_year) + '</option>').join('') +
    '</select></label><label>Attendance date<input id="attendance-date" type="date" value="' + esc(state.attendanceDate) + '"></label><button class="primary" id="load-attendance">Load register <span aria-hidden="true">→</span></button></div></section>';
  if (state.attendanceClassId) {
    html += '<section class="workspace-section"><div class="workspace-section-heading"><div><p class="eyebrow">LEARNER REGISTER</p><h3>Mark attendance</h3><p>' + esc(total) + ' enrolled learners · ' + esc(state.attendanceDate) + '</p></div><span class="workspace-status">' + percent + '% complete</span></div><div class="attendance-progress"><span style="width:' + percent + '%"></span></div>';
    if (!roster.length) html += '<div class="workspace-empty"><span>♙</span><div><b>No learners in this class</b><p>Enrol learners into this class to begin recording attendance.</p></div></div>';
    html += roster.map(student => {
      const existing = records.find(row => row.student_id === student.id);
      const status = existing?.status || 'present';
      return '<div class="attendance-entry"><form class="attendance-row" data-attendance-student="' + student.id + '" data-attendance-record="' + (existing?.id || '') + '"><div class="attendance-student"><span class="attendance-avatar">' + esc((student.full_name||"L").slice(0,1).toUpperCase()) + '</span><div><b>' + esc(student.full_name) + '</b><small>' + esc(student.email) + (existing ? ' · Saved: ' + esc(existing.status) : ' · Awaiting mark') + '</small></div></div><select name="status" aria-label="Attendance status for ' + esc(student.full_name) + '"><option value="present" ' + (status === 'present' ? 'selected' : '') + '>Present</option><option value="absent" ' + (status === 'absent' ? 'selected' : '') + '>Absent</option><option value="late" ' + (status === 'late' ? 'selected' : '') + '>Late</option><option value="excused" ' + (status === 'excused' ? 'selected' : '') + '>Excused</option></select><input name="note" maxlength="500" placeholder="Add a note (optional)" value="' + esc(existing?.note || '') + '">' + (existing ? '<input name="correction_reason" maxlength="500" minlength="5" placeholder="Reason for correction (required)" required>' : '') + '<button class="secondary">' + (existing ? 'Save change' : 'Save mark') + '</button>' + (existing ? '<button type="button" class="secondary" data-attendance-history="' + existing.id + '">History</button>' : '') + '</form>' + (existing && state.attendanceHistory[existing.id] ? '<div class="attendance-history"><b>Change history</b>' + state.attendanceHistory[existing.id].map(change => '<p><small>' + esc(change.changed_at) + ' · ' + esc(change.changed_by) + '</small><br>' + esc(change.old_status) + ' → ' + esc(change.new_status) + ' · ' + esc(change.reason) + '</p>').join('') + '</div>' : '') + '</div>';
    }).join('');
    html += '</section>';
  }
  return html;
}

function teachingWorkspace() {
  const courses = state.practiceCourses || [];
  const courseCount = courses.length;
  let html = '<div class="workspace-hero teaching-hero"><div><p class="eyebrow">TEACHER STUDIO</p><h2>Create learning that moves students forward.</h2><p>Build structured lessons and assessment questions, then send drafts for administrator review before they reach learners.</p><div class="workspace-hero-pills"><span>Lesson authoring</span><span>Question bank</span><span>Review workflow</span></div></div><div class="workspace-hero-icon">✎</div></div>' +
    '<div class="workspace-stat-grid teacher-stat-grid"><article><span>Published courses</span><b>' + courseCount + '</b><small>Available for your subject areas</small></article><article><span>Lesson drafts</span><b>＋</b><small>Create and submit lesson content</small></article><article><span>Assessment bank</span><b>✦</b><small>Build reusable questions</small></article><article><span>Quality review</span><b>✓</b><small>Administrator approval before publishing</small></article></div>' +
    '<section class="workspace-section"><div class="workspace-section-heading"><div><p class="eyebrow">COURSE LIBRARY</p><h3>Your teaching subjects</h3><p>Choose a published course to add lesson content and questions.</p></div><span class="workspace-status">' + courseCount + ' courses</span></div>';
  if (!courses.length) return html + '<div class="workspace-empty"><span>▤</span><div><b>No published courses available</b><p>Your school administrator needs to publish a course for your subject before you can create lesson drafts or assessment questions.</p></div></div></section>';
  html += '<div class="teacher-course-grid">' + courses.map((c,index) => '<article class="teacher-course-card"><div class="teacher-course-top"><span class="teacher-course-number">' + String(index+1).padStart(2,"0") + '</span><span class="teacher-course-category">' + esc(c.category) + '</span></div><h3>' + esc(c.subject) + '</h3><h4>' + esc(c.title) + '</h4><p>' + esc(c.description || "Add structured lessons and assessment questions for this course.") + '</p><div class="teacher-course-actions"><details class="teacher-authoring"><summary><span>＋</span> Create lesson draft</summary><form class="lesson-create-form teacher-authoring-form" data-course-lesson="' + c.id + '"><label>Lesson title<input name="title" required maxlength="200" placeholder="e.g. Introduction to fractions"></label><div class="question-option-grid"><label>Content type<select name="lesson_type"><option value="notes">Lesson notes</option><option value="video">Video link</option><option value="document">Document link</option></select></label><label>Display order<input name="position" type="number" min="0" value="0"></label></div><label>Lesson content<textarea name="body" rows="4" placeholder="Explain the topic, add examples and key points"></textarea></label><label>Media URL (optional)<input name="media_url" type="url" placeholder="https://..."></label><button class="primary">Save lesson draft</button></form></details><details class="teacher-authoring"><summary><span>＋</span> Add assessment question</summary><form class="question-create-form teacher-authoring-form" data-course-question="' + c.id + '"><label>Question<textarea name="prompt" rows="2" required placeholder="Write a clear question"></textarea></label><div class="question-option-grid"><label>Option A<input name="option_a" required></label><label>Option B<input name="option_b" required></label><label>Option C<input name="option_c" required></label><label>Option D<input name="option_d" required></label></div><div class="question-option-grid"><label>Correct answer<select name="answer"><option>A</option><option>B</option><option>C</option><option>D</option></select></label><label>Difficulty<select name="difficulty"><option>easy</option><option selected>medium</option><option>hard</option></select></label></div><label>Explanation<textarea name="explanation" rows="2" placeholder="Explain why the answer is correct"></textarea></label><button class="primary">Save question draft</button></form></details></div></article>').join('') + '</div></section>';
  return html;
}

function learningCentre() {
  const courses = state.practiceCourses || [];
  let html = '<div class="welcome"><div><p class="eyebrow">PERSONALISED LEARNING</p><h2>Learn one topic at a time.</h2><p>Work through structured lessons, track your progress and return whenever you are ready.</p></div><div class="welcome-symbol">✦</div></div>';
  html += '<div class="panel"><h3>Your subjects</h3><div class="practice-picker"><select id="learning-course"><option value="">Choose a subject</option>' + courses.map(c => '<option value="' + c.id + '" ' + (Number(state.learningCourse)===c.id?'selected':'') + '>' + esc(c.category) + ' · ' + esc(c.subject) + ' — ' + esc(c.title) + '</option>').join('') + '</select><button class="primary" id="load-lessons">Open learning plan</button></div>';
  if (!courses.length) html += '<p class="muted">No published subjects are available yet.</p>';
  html += '</div>';
  if (state.learningCourse && state.learningLessons.length) {
    const done = new Set(state.lessonProgress);
    const completed = state.learningLessons.filter(l => done.has(l.id)).length;
    const percent = Math.round(completed * 100 / state.learningLessons.length);
    html += '<div class="panel"><div class="panel-head"><div><h3>Learning progress</h3><p class="muted">' + completed + ' of ' + state.learningLessons.length + ' lessons completed</p></div><strong>' + percent + '%</strong></div><div class="progress-track"><span style="width:' + percent + '%"></span></div></div>';
    html += state.learningLessons.map((lesson,i) => '<article class="panel lesson-card"><div class="panel-head"><div><span class="pill">' + esc(lesson.lesson_type) + '</span><h3>' + (i+1) + '. ' + esc(lesson.title) + '</h3></div>' + (done.has(lesson.id) ? '<span class="pill">Completed</span>' : '<span class="muted small-text">In progress</span>') + '</div>' + (lesson.lesson_type === "video" && lesson.media_url ? '<div class="lesson-media"><a href="' + esc(lesson.media_url) + '" target="_blank" rel="noopener">Open lesson video</a></div>' : '') + '<div class="lesson-body">' + esc(lesson.body).replace(/\n/g,"<br>") + '</div>' + (done.has(lesson.id) ? '<button class="secondary" data-lesson-progress="' + lesson.id + '" data-completed="false">Mark as not complete</button>' : '<button class="primary" data-lesson-progress="' + lesson.id + '" data-completed="true">Mark lesson complete</button>') + '</article>').join("");
  } else if (state.learningCourse) html += '<div class="empty">No published lessons are available for this subject yet.</div>';
  return html;
}

function practiceCentre() {
  const courses = state.practiceCourses || [];
  let html = '<div class="welcome"><div><p class="eyebrow">EXAM PRACTICE CENTRE</p><h2>Train with purpose.</h2><p>Choose a published course, answer the questions and submit your attempt for instant marking.</p></div><div class="welcome-symbol">✎</div></div>';
  html += '<div class="panel"><h3>Choose a subject</h3><div class="practice-picker"><select id="practice-course"><option value="">Select a course</option>' + courses.map(c => '<option value="' + c.id + '" ' + (Number(state.selectedCourse)===c.id?'selected':'') + '>' + esc(c.category) + ' · ' + esc(c.subject) + ' — ' + esc(c.title) + '</option>').join('') + '</select><button class="primary" id="load-practice">Load questions</button></div>';
  if (!courses.length) html += '<p class="muted">No published courses are available yet. Ask your teacher to publish a course.</p>';
  html += '</div>';
  if (state.quizResult) html += '<div class="panel quiz-result"><p class="eyebrow">YOUR RESULT</p><h2>' + esc(state.quizResult.score) + ' / ' + esc(state.quizResult.total) + '</h2><p>' + esc(state.quizResult.percentage) + '% score · Attempt #' + esc(state.quizResult.attempt_id) + '</p><button class="secondary" id="retry-practice">Try again</button></div>';
  if (state.practiceQuestions.length) html += '<form id="practice-form" class="panel practice-questions"><div class="panel-head"><h3>Answer all questions</h3><span class="pill">' + state.practiceQuestions.length + ' questions</span></div>' + state.practiceQuestions.map((q,i) => '<fieldset class="practice-question"><legend>' + (i+1) + '. ' + esc(q.prompt) + '</legend>' + Object.entries(q.options || {}).map(([key,value]) => '<label class="answer-option"><input type="radio" name="q_' + q.id + '" value="' + key + '" required><span><b>' + key + '.</b> ' + esc(value) + '</span></label>').join('') + '</fieldset>').join('') + '<button class="primary full" type="submit">Submit answers and view score</button></form>';
  else if (state.selectedCourse && !state.quizResult) html += '<div class="empty">No published questions found for this course yet.</div>';
  return html;
}

function assignmentManager() {
  const classOptions=(state.attendanceClasses||[]).map(x=>'<option value="'+x.id+'">'+esc(x.school_name+' · '+x.name+(x.stream?' '+x.stream:''))+'</option>').join('');
  let html = '<form id="assignment-form" class="panel create-panel"><h3>Create an assignment</h3><label>Title<input name="title" required maxlength="200" placeholder="e.g. Algebra practice"></label><label>Instructions<textarea name="instructions" rows="3" placeholder="Explain what students should complete"></textarea></label><label>Submission deadline<input name="due_at" type="datetime-local"></label><label>Target classes <span class="muted">(leave empty for all learners)</span><select name="class_ids" multiple size="4">'+classOptions+'</select></label><label>Marking rubric <span class="muted">(one criterion per line: title | points | description; total must be 100)</span><textarea name="rubric" rows="4" placeholder="Correct method | 40 | Shows clear working\nFinal answer | 40 | Accurate answer\nPresentation | 20 | Clear layout"></textarea></label><button class="primary">Create assignment</button></form>';
  html += state.assignments.map((item) => '<article class="panel"><div class="panel-head"><div><h3>' + esc(item.title) + '</h3><small class="muted">' + esc(item.submissions ?? 0) + ' submissions · '+(item.due_at?'Due '+esc(new Date(item.due_at).toLocaleString()):'No deadline')+'</small></div><button class="secondary" data-review="' + item.id + '">Review work</button></div>'+(item.rubric?.length?'<p class="muted">Rubric: '+item.rubric.map(x=>esc(x.title)+' ('+x.points+')').join(' · ')+'</p>':'') + (state.selectedAssignment === item.id ? '<div class="submissions"><h4>Submitted files</h4>' + (state.assignmentFiles.map((file) => '<div class="file-card"><div class="file-info"><b>' + esc(file.original_name) + '</b><small>Uploaded by account #' + esc(file.uploader_id) + '</small></div><button class="secondary" data-download="' + file.id + '">Download</button></div>').join("") || '<p class="muted">No files attached.</p>') + (state.submissions.map((s) => '<div class="submission"><b>' + esc(s.student_name) + '</b><p>' + esc(s.response) + '</p><small class="muted">' + esc(s.submitted_at || "") + '</small><form class="grade-form" data-submission="' + s.id + '"><input name="score" type="number" min="0" max="100" value="' + esc(s.score ?? "") + '" placeholder="Score / 100" required><input name="feedback" value="' + esc(s.feedback || "") + '" placeholder="Feedback"><button class="secondary">Save grade</button></form></div>').join("") || '<p class="muted">No submissions yet.</p>') + '</div>' : '') + '</article>').join("");
  return html;
}

async function uploadFile(file, purpose, assignmentId, schoolId = null) {
  const extension = file.name.split(".").pop().toLowerCase();
  const types = { pdf:"application/pdf", jpg:"image/jpeg", jpeg:"image/jpeg", png:"image/png", webp:"image/webp" };
  const contentType = types[extension];
  if (!contentType) throw new Error("Choose a PDF, JPG, PNG or WEBP file.");
  if (!file.size || file.size > 20 * 1024 * 1024) throw new Error("File must be smaller than 20 MB.");
  const init = await request("/api/files/create-upload", { method:"POST", body:JSON.stringify({ filename:file.name, content_type:contentType, size_bytes:file.size, purpose, assignment_id:assignmentId ?? null, course_id:null, school_id:schoolId }) });
  const uploaded = await fetch(init.upload_url, { method:"PUT", headers:{ "Content-Type":contentType }, body:file });
  if (!uploaded.ok) throw new Error("Supabase upload failed (" + uploaded.status + ").");
  return request("/api/files/" + init.file_id + "/complete", { method:"POST" });
}

async function loadSchoolFinanceOperations(schoolId) {
  const [summary,expenses,pledges,cashbook]=await Promise.all([
    request("/api/admin/schools/"+schoolId+"/finance/summary"),
    request("/api/admin/schools/"+schoolId+"/expenses"),
    request("/api/admin/schools/"+schoolId+"/pledges"),
    request("/api/admin/schools/"+schoolId+"/cashbook")
  ]);
  state.schoolFinanceOps={summary,expenses:expenses.expenses||[],pledges:pledges.pledges||[],cashbook};
}

async function bindActions() {

  document.querySelectorAll("[data-learner-profile]").forEach(button => button.addEventListener("click", async () => {
    try {
      const studentId = button.dataset.learnerProfile;
      const [profile, documents, history] = await Promise.all([
        request("/api/admin/students/" + studentId + "/profile"),
        request("/api/admin/students/" + studentId + "/documents"),
        request("/api/admin/students/" + studentId + "/profile-history")
      ]);
      Object.assign(state, { learnerProfile: profile, learnerDocuments: documents, learnerProfileHistory: history });
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const printLearnerProfile = document.querySelector("#print-learner-profile");
  if (printLearnerProfile) printLearnerProfile.addEventListener("click", () => window.print());
  const closeLearnerProfile = document.querySelector("#close-learner-profile");
  if (closeLearnerProfile) closeLearnerProfile.addEventListener("click", () => { state.learnerProfile = null; render(); });
  const learnerProfileForm = document.querySelector("#learner-profile-form");
  if (learnerProfileForm) learnerProfileForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(learnerProfileForm);
    const payload = Object.fromEntries(data.entries());
    if (!payload.date_of_birth) payload.date_of_birth = null;
    try {
      const studentId = learnerProfileForm.dataset.studentId;
      state.learnerProfile = await request("/api/admin/students/" + studentId + "/profile", {method:"PUT", body:JSON.stringify(payload)});
      state.learnerProfileHistory = await request("/api/admin/students/" + studentId + "/profile-history");
      state.message = "Learner biodata saved and change history recorded."; render();
    } catch (error) { state.error = error.message; render(); }
  });
  const learnerDocumentForm = document.querySelector("#learner-document-form");
  if (learnerDocumentForm) learnerDocumentForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(learnerDocumentForm), file = data.get("file");
    const studentId = learnerDocumentForm.dataset.studentId;
    try {
      const uploaded = await uploadFile(file, "student_document");
      await request("/api/admin/students/" + studentId + "/documents", {method:"POST", body:JSON.stringify({file_id:uploaded.id, title:data.get("title"), document_type:data.get("document_type")})});
      state.learnerDocuments = await request("/api/admin/students/" + studentId + "/documents");
      state.message = "Learner document uploaded to private storage."; render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-student-document-download]").forEach(button => button.addEventListener("click", async () => {
    try { const result = await request("/api/files/" + button.dataset.studentDocumentDownload + "/signed-url"); window.open(result.url, "_blank", "noopener"); }
    catch (error) { state.error = error.message; render(); }
  }));
  const previousSchoolForm = document.querySelector("#previous-school-form");
  if (previousSchoolForm) previousSchoolForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(previousSchoolForm);
    const payload = Object.fromEntries(data.entries());
    for (const key of ["start_year","end_year"]) payload[key] = payload[key] ? Number(payload[key]) : null;
    try {
      await request("/api/admin/students/" + previousSchoolForm.dataset.studentId + "/previous-schools", {method:"POST", body:JSON.stringify(payload)});
      state.learnerProfile = await request("/api/admin/students/" + previousSchoolForm.dataset.studentId + "/profile");
      state.message = "Previous school added."; render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-delete-previous-school]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/students/" + button.dataset.studentId + "/previous-schools/" + button.dataset.deletePreviousSchool, {method:"DELETE"});
      state.learnerProfile = await request("/api/admin/students/" + button.dataset.studentId + "/profile");
      state.message = "Previous school record removed."; render();
    } catch (error) { state.error = error.message; render(); }
  }));

  document.querySelectorAll(".grading-scale-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault();
    const values = new FormData(form);
    const bands = Array.from({length:5}, (_,i) => ({
      label: String(values.get("label_" + i) || "").trim(),
      min_score: Number(values.get("min_" + i)),
      max_score: Number(values.get("max_" + i))
    }));
    try {
      await request("/api/admin/schools/" + form.dataset.gradingSchool + "/grading-scale", {method:"PUT", body:JSON.stringify({bands})});
      state.message = "School grading scale saved.";
      render();
    } catch (error) { state.error = error.message; render(); }
  }));

  document.querySelectorAll("[data-download]").forEach((button) => button.addEventListener("click", async () => {
    try { const result = await request("/api/files/" + button.dataset.download + "/signed-url"); window.open(result.url, "_blank", "noopener"); }
    catch (error) { state.error = error.message; render(); }
  }));
  const loadLessons = document.querySelector("#load-lessons");
  if (loadLessons) loadLessons.addEventListener("click", async () => {
    const courseId = Number(document.querySelector("#learning-course").value);
    if (!courseId) { state.error = "Choose a subject first."; render(); return; }
    try {
      const [lessons, progress] = await Promise.all([
        request("/api/courses/" + courseId + "/lessons"),
        request("/api/student/courses/" + courseId + "/progress")
      ]);
      state.learningCourse = courseId; state.learningLessons = lessons; state.lessonProgress = progress.completed_lesson_ids || [];
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-lesson-progress]").forEach(button => button.addEventListener("click", async () => {
    try {
      const completed = button.dataset.completed === "true";
      await request("/api/progress/lessons/" + button.dataset.lessonProgress, { method:"PUT", body:JSON.stringify({ completed }) });
      state.lessonProgress = completed ? [...new Set([...state.lessonProgress, Number(button.dataset.lessonProgress)])] : state.lessonProgress.filter(id => id !== Number(button.dataset.lessonProgress));
      state.stats = await request("/api/student/dashboard");
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const loadPractice = document.querySelector("#load-practice");
  if (loadPractice) loadPractice.addEventListener("click", async () => {
    const courseId = Number(document.querySelector("#practice-course").value);
    if (!courseId) { state.error = "Choose a course first."; render(); return; }
    try {
      state.selectedCourse = courseId; state.quizResult = null;
      state.practiceQuestions = await request("/api/courses/" + courseId + "/questions?limit=30");
      if (!state.practiceQuestions.length) state.message = "This course has no published questions yet.";
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  const practiceForm = document.querySelector("#practice-form");
  if (practiceForm) practiceForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(practiceForm);
    const answers = state.practiceQuestions.map(q => ({ question_id:q.id, answer:form.get("q_" + q.id) }));
    if (answers.some(a => !a.answer)) { state.error = "Please answer every question."; render(); return; }
    const button = practiceForm.querySelector("button[type=submit]");
    button.disabled = true; button.textContent = "Marking your attempt...";
    try {
      state.quizResult = await request("/api/quizzes/submit", { method:"POST", body:JSON.stringify({ course_id:state.selectedCourse, answers }) });
      state.practiceQuestions = [];
      state.stats = await request("/api/student/dashboard");
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  const retryPractice = document.querySelector("#retry-practice");
  if (retryPractice) retryPractice.addEventListener("click", async () => {
    state.quizResult = null;
    try { state.practiceQuestions = await request("/api/courses/" + state.selectedCourse + "/questions?limit=30"); render(); }
    catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll(".lesson-create-form").forEach((form) => form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const courseId = Number(form.dataset.courseLesson);
    const button = form.querySelector("button");
    button.disabled = true; button.textContent = "Creating lesson...";
    try {
      const created = await request("/api/admin/courses/" + courseId + "/lessons", { method:"POST", body:JSON.stringify({
        title:data.get("title"), lesson_type:data.get("lesson_type"), body:data.get("body") || "",
        media_url:data.get("media_url") || null, position:Number(data.get("position") || 0)
      }) });
      if (user.role === "administrator") await request("/api/admin/lessons/" + created.id + "/publish", { method:"PATCH" });
      state.message = user.role === "administrator" ? "Lesson created and published." : "Lesson draft saved for administrator review.";
      tab = user.role === "teacher" ? "teaching" : "people";
      await refresh(); render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".question-create-form").forEach((form) => form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const courseId = Number(form.dataset.courseQuestion);
    const button = form.querySelector("button");
    button.disabled = true; button.textContent = "Saving question...";
    try {
      const created = await request("/api/admin/courses/" + courseId + "/questions", { method:"POST", body:JSON.stringify({
        prompt:data.get("prompt"), option_a:data.get("option_a"), option_b:data.get("option_b"),
        option_c:data.get("option_c"), option_d:data.get("option_d"), answer:data.get("answer"),
        difficulty:data.get("difficulty"), explanation:data.get("explanation") || ""
      }) });
      if (user.role === "administrator") await request("/api/admin/questions/" + created.id + "/publish", { method:"PATCH" });
      state.message = user.role === "administrator" ? "Question published." : "Question draft saved for administrator review.";
      await refresh(); tab = user.role === "teacher" ? "teaching" : "people"; render();
    } catch (error) { state.error = error.message; render(); }
  }));

  const filterClass=document.querySelector("#intervention-filter-class");
  const filterStudent=document.querySelector("#intervention-filter-student");
  const populateLearners=(classId, target)=>{if(!target)return;const cls=(state.interventionOptions||[]).find(x=>x.id===Number(classId));target.innerHTML='<option value="">All learners</option>'+((cls?.learners||[]).map(x=>'<option value="'+x.id+'">'+esc(x.name)+'</option>').join(""));};
  if(filterClass)filterClass.addEventListener("change",()=>populateLearners(filterClass.value,filterStudent));
  const createClass=document.querySelector("#intervention-create-class");
  const createStudent=document.querySelector("#intervention-create-student");
  if(createClass)createClass.addEventListener("change",()=>{const cls=(state.interventionOptions||[]).find(x=>x.id===Number(createClass.value));if(createStudent)createStudent.innerHTML='<option value="">Choose learner</option>'+((cls?.learners||[]).map(x=>'<option value="'+x.id+'">'+esc(x.name)+'</option>').join(""));});
  const loadInterventions=document.querySelector("#load-interventions");
  if(loadInterventions)loadInterventions.addEventListener("click",async()=>{try{let url;if(["administrator","school_admin"].includes(user.role)){const id=Number(document.querySelector("#intervention-school").value);if(!id)throw new Error("Choose a school first.");state.interventionOptions=await request("/api/admin/schools/"+id+"/intervention-options");url="/api/admin/schools/"+id+"/intervention-dashboard";}else url="/api/teacher/intervention-dashboard";const cid=Number(filterClass?.value||0),sid=Number(filterStudent?.value||0);if(cid)url+=(url.includes("?")?"&":"?")+"class_id="+cid;if(sid)url+=(url.includes("?")?"&":"?")+"student_id="+sid;state.interventionDashboard=await request(url);state.interventionPlans=state.interventionDashboard.plans;render();}catch(error){state.error=error.message;render();}});
  const refreshInterventionDashboard=async()=>{let url;if(["administrator","school_admin"].includes(user.role)){const id=Number(document.querySelector("#intervention-school")?.value);if(!id)return;url="/api/admin/schools/"+id+"/intervention-dashboard";}else url="/api/teacher/intervention-dashboard";state.interventionDashboard=await request(url);state.interventionPlans=state.interventionDashboard.plans;};
  const interventionForm=document.querySelector("#intervention-create-form");
  if(interventionForm)interventionForm.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(interventionForm);try{const p=Object.fromEntries(d.entries());p.class_id=Number(p.class_id);p.student_id=Number(p.student_id);p.target_average=p.target_average===""?null:Number(p.target_average);await request("/api/teacher/intervention-plans",{method:"POST",body:JSON.stringify(p)});state.message="Draft plan saved for administrator approval.";await refreshInterventionDashboard();render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-approve-intervention]").forEach(b=>b.addEventListener("click",async()=>{try{await request("/api/admin/intervention-plans/"+b.dataset.approveIntervention+"/approve",{method:"PATCH"});state.message="Plan approved and shared with the learner and linked parent.";await refreshInterventionDashboard();render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll(".intervention-activity-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(form);try{await request("/api/teacher/intervention-plans/"+form.dataset.interventionPlan+"/activities",{method:"POST",body:JSON.stringify(Object.fromEntries(d.entries()))});await refreshInterventionDashboard();state.message="Improvement activity assigned.";render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-complete-intervention]").forEach(b=>b.addEventListener("click",async()=>{try{await request("/api/intervention-activities/"+b.dataset.completeIntervention,{method:"PATCH",body:JSON.stringify({status:"completed",completion_note:"Completed by learner."})});state.studentInterventionPlans=await request("/api/student/intervention-plans");state.message="Activity marked complete.";render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll(".intervention-review-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(form);const payload=Object.fromEntries(d.entries());payload.next_review_date=payload.next_review_date||null;try{await request("/api/teacher/intervention-plans/"+form.dataset.interventionReview+"/reviews",{method:"POST",body:JSON.stringify(payload)});state.message="Review meeting record saved.";await refreshInterventionDashboard();render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-parent-student]").forEach(button => button.addEventListener("click", async () => {
    try {
      state.parentStudentId = Number(button.dataset.parentStudent);
      const [performance, attendance, reportCards, termReportCards, parentExams, parentAssignments, parentLiveSessions, parentStudyPlan, parentInterventionPlans] = await Promise.all([
        request("/api/parent/students/" + state.parentStudentId + "/performance"),
        request("/api/parent/students/" + state.parentStudentId + "/attendance"),
        request("/api/parent/students/" + state.parentStudentId + "/report-cards"),
        request("/api/parent/students/" + state.parentStudentId + "/term-report-cards"),
        request("/api/parent/students/" + state.parentStudentId + "/exams"),
        request("/api/parent/students/" + state.parentStudentId + "/assignments"),
        request("/api/parent/students/" + state.parentStudentId + "/live-sessions"),
        request("/api/parent/students/" + state.parentStudentId + "/study-plan"), request("/api/parent/students/" + state.parentStudentId + "/intervention-plans")
      ]);
      state.parentPerformance = performance; state.parentAttendance = attendance; state.parentReportCards = reportCards; state.parentTermReportCards = termReportCards; state.parentExams = parentExams; state.parentAssignments=parentAssignments; state.parentLiveSessions=parentLiveSessions; state.parentStudyPlan=parentStudyPlan; state.parentInterventionPlans=parentInterventionPlans; state.parentExamResult = null;
      tab = "parent"; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-student-exam-result]").forEach(button => button.addEventListener("click", async () => {
    try { state.studentExamResult = await request("/api/student/exams/" + button.dataset.studentExamResult + "/result"); tab = "exam-results"; render(); }
    catch(error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-parent-exam-result]").forEach(button => button.addEventListener("click", async () => {
    try { state.parentExamResult = await request("/api/parent/students/" + state.parentStudentId + "/exams/" + button.dataset.parentExamResult + "/result"); tab = "parent"; render(); }
    catch(error) { state.error = error.message; render(); }
  }));
  const printExamResult = document.querySelector("#print-exam-result");
  if (printExamResult) printExamResult.addEventListener("click", () => window.print());
  const loadExams = document.querySelector("#load-exams");
  if (loadExams) loadExams.addEventListener("click", async () => {
    const classId = Number(document.querySelector("#exam-class").value);
    if (!classId) { state.error = "Choose a class."; render(); return; }
    try { state.examClassId = classId; state.schoolExams = await request("/api/classes/" + classId + "/exams"); state.selectedExamId = 0; state.examPapers = []; state.examResults = null; render(); }
    catch (error) { state.error = error.message; render(); }
  });
  const createExamForm = document.querySelector("#create-exam-form");
  if (createExamForm) createExamForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(createExamForm);
    try {
      await request("/api/admin/classes/" + state.examClassId + "/exams", {method:"POST",body:JSON.stringify({title:data.get("title"),exam_type:data.get("exam_type"),start_date:data.get("start_date"),end_date:data.get("end_date")})});
      state.schoolExams = await request("/api/classes/" + state.examClassId + "/exams"); state.message = "Examination created."; render();
    } catch(error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-open-exam]").forEach(button => button.addEventListener("click", async () => {
    try {
      state.selectedExamId = Number(button.dataset.openExam);
      const [papers, results] = await Promise.all([
        request("/api/exams/" + state.selectedExamId + "/papers"),
        request("/api/classes/" + state.examClassId + "/exams/" + state.selectedExamId + "/results")
      ]);
      state.examPapers = papers; state.examResults = results; state.selectedExamPaperId = 0; state.examMarkSheet = []; render();
    } catch(error) { state.error = error.message; render(); }
  }));
  const createPaperForm = document.querySelector("#create-exam-paper-form");
  if (createPaperForm) createPaperForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(createPaperForm);
    try {
      await request("/api/exams/" + state.selectedExamId + "/papers", {method:"POST",body:JSON.stringify({
        subject:data.get("subject"),paper_name:data.get("paper_name"),exam_date:data.get("exam_date"),
        start_time:data.get("start_time"),end_time:data.get("end_time"),venue:data.get("venue") || "",
        max_marks:Number(data.get("max_marks")),teacher_id:Number(data.get("teacher_id"))
      })});
      state.examPapers = await request("/api/exams/" + state.selectedExamId + "/papers"); state.message = "Subject paper scheduled."; render();
    } catch(error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-open-exam-paper]").forEach(button => button.addEventListener("click", async () => {
    try {
      state.selectedExamPaperId = Number(button.dataset.openExamPaper);
      state.examMarkSheet = await request("/api/exam-papers/" + state.selectedExamPaperId + "/marks"); render();
    } catch(error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".exam-mark-row").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(form);
    try {
      await request("/api/exam-papers/" + state.selectedExamPaperId + "/marks/" + form.dataset.examStudent,{method:"POST",body:JSON.stringify({score:Number(data.get("score")),teacher_comment:data.get("teacher_comment") || ""})});
      state.examMarkSheet = await request("/api/exam-papers/" + state.selectedExamPaperId + "/marks"); state.message = "Learner mark saved."; render();
    } catch(error) { state.error = error.message; render(); }
  }));
  const submitExamMarks = document.querySelector("#submit-exam-marks");
  if (submitExamMarks) submitExamMarks.addEventListener("click", async () => {
    try {
      await request("/api/exam-papers/" + state.selectedExamPaperId + "/submit",{method:"POST"});
      state.examPapers = await request("/api/exams/" + state.selectedExamId + "/papers"); state.examMarkSheet = await request("/api/exam-papers/" + state.selectedExamPaperId + "/marks"); state.message = "Mark sheet submitted for administrator moderation."; render();
    } catch(error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-approve-exam-paper]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/exam-papers/" + button.dataset.approveExamPaper + "/approve",{method:"PATCH"});
      state.examPapers = await request("/api/exams/" + state.selectedExamId + "/papers"); state.examResults = await request("/api/classes/" + state.examClassId + "/exams/" + state.selectedExamId + "/results"); state.message = "Exam marks approved."; render();
    } catch(error) { state.error = error.message; render(); }
  }));
  const publishExam = document.querySelector("#publish-exam");
  if (publishExam) publishExam.addEventListener("click", async () => {
    try {
      await request("/api/admin/exams/" + state.selectedExamId + "/publish",{method:"PATCH"});
      state.schoolExams = await request("/api/classes/" + state.examClassId + "/exams"); state.examResults = await request("/api/classes/" + state.examClassId + "/exams/" + state.selectedExamId + "/results"); state.message = "Examination results published."; render();
    } catch(error) { state.error = error.message; render(); }
  });


  const timetableForm = document.querySelector("#timetable-form");
  if (timetableForm) timetableForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(timetableForm);
    try {
      await request("/api/admin/timetable", {method:"POST", body:JSON.stringify({
        term_id:Number(data.get("term_id")), class_id:Number(data.get("class_id")),
        subject:data.get("subject"), teacher_id:Number(data.get("teacher_id")),
        weekday:Number(data.get("weekday")), start_time:data.get("start_time"),
        end_time:data.get("end_time"), room:data.get("room") || ""
      })});
      state.timetable = await request("/api/timetable"); state.message = "Timetable draft saved. Review the complete schedule before publishing."; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-timetable-status]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/timetable/" + button.dataset.timetableStatus + "/status", {method:"PATCH", body:JSON.stringify({status:button.dataset.status})});
      state.timetable = await request("/api/timetable"); state.message = "Timetable status updated."; render();
    } catch(error) { state.error=error.message; render(); }
  }));
  const calendarEventForm = document.querySelector("#calendar-event-form");
  if (calendarEventForm) calendarEventForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(calendarEventForm);
    try {
      await request("/api/admin/calendar/events", {method:"POST", body:JSON.stringify({
        school_id:Number(data.get("school_id")), term_id:Number(data.get("term_id")),
        class_id:data.get("class_id") ? Number(data.get("class_id")) : null,
        title:data.get("title"), description:data.get("description") || "",
        event_type:data.get("event_type"), event_date:data.get("event_date"),
        start_time:data.get("start_time") || "", end_time:data.get("end_time") || "",
        venue:data.get("venue") || ""
      })});
      state.calendarEvents=await request("/api/calendar/events"); state.message="Calendar event saved as a draft."; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-calendar-status]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/calendar/events/"+button.dataset.calendarStatus+"/status",{method:"PATCH",body:JSON.stringify({status:button.dataset.status})});
      state.calendarEvents=await request("/api/calendar/events"); state.message="Calendar event status updated."; render();
    } catch(error) { state.error=error.message; render(); }
  }));
  const substitutionForm = document.querySelector("#substitution-form");
  if (substitutionForm) substitutionForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(substitutionForm);
    try {
      await request("/api/admin/timetable/"+data.get("entry_id")+"/substitutions",{method:"POST",body:JSON.stringify({
        effective_date:data.get("effective_date"), substitute_teacher_id:Number(data.get("substitute_teacher_id")), reason:data.get("reason")
      })});
      state.timetableSubstitutions=await request("/api/timetable/substitutions"); state.message="Teacher substitution recorded."; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-timetable-history]").forEach(button => button.addEventListener("click", async () => {
    try {
      const history=await request("/api/admin/timetable/"+button.dataset.timetableHistory+"/history");
      alert(history.length ? history.map(item => new Date(item.changed_at).toLocaleString()+" by "+item.changed_by+"\nPrevious: "+JSON.stringify(item.previous)).join("\n\n") : "No edits have been recorded for this timetable slot.");
    } catch(error) { state.error=error.message; render(); }
  }));
  document.querySelectorAll("[data-edit-timetable]").forEach(button => button.addEventListener("click", async () => {
    const item=state.timetable.find(x=>x.id===Number(button.dataset.editTimetable)); if(!item)return;
    const start_time=prompt("Start time (HH:MM)",item.start_time); if(start_time===null)return;
    const end_time=prompt("End time (HH:MM)",item.end_time); if(end_time===null)return;
    const room=prompt("Room / venue",item.room || ""); if(room===null)return;
    try {
      await request("/api/admin/timetable/"+item.id,{method:"PATCH",body:JSON.stringify({
        term_id:item.term_id,class_id:item.class_id,subject:item.subject,teacher_id:item.teacher_id,
        weekday:item.weekday,start_time,end_time,room
      })});
      state.timetable=await request("/api/timetable"); state.message="Timetable slot updated; previous values were recorded."; render();
    } catch(error) { state.error=error.message; render(); }
  }));
  const announcementForm = document.querySelector("#announcement-form");
  if (announcementForm) announcementForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(announcementForm);
    const payload = {title:data.get("title"), body:data.get("body")};
    if (["administrator","school_admin"].includes(user.role)) {
      payload.school_id = Number(data.get("school_id"));
      if (data.get("class_id")) payload.class_id = Number(data.get("class_id"));
    } else payload.class_id = Number(data.get("class_id"));
    try {
      await request("/api/announcements", {method:"POST", body:JSON.stringify(payload)});
      state.announcements = await request("/api/announcements");
      state.message = "Announcement published."; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-read-announcement]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/announcements/"+button.dataset.readAnnouncement+"/read", {method:"POST"});
      state.announcements = await request("/api/announcements");
      state.message = "Announcement marked as read."; render();
    } catch(error) { state.error=error.message; render(); }
  }));
  const startCommunication = document.querySelector("#communication-start-form");
  if (startCommunication) startCommunication.addEventListener("submit", async event => {
    event.preventDefault(); const d = new FormData(startCommunication); const [student_id,class_id,teacher_id] = String(d.get("assignment") || "").split(":").map(Number);
    try { const row = await request("/api/communication/threads", {method:"POST",body:JSON.stringify({class_id,student_id,teacher_id,subject:d.get("subject"),message:d.get("message")})}); state.communicationThreads = await request("/api/communication/threads"); state.selectedCommunicationThread = row.id; state.communicationMessages = await request("/api/communication/threads/"+row.id+"/messages"); state.message = "Conversation started."; render(); } catch(error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-open-communication]").forEach(button => button.addEventListener("click", async () => { try { state.selectedCommunicationThread = Number(button.dataset.openCommunication); state.communicationMessages = await request("/api/communication/threads/"+state.selectedCommunicationThread+"/messages"); state.communicationThreads = await request("/api/communication/threads"); render(); } catch(error) { state.error = error.message; render(); } }));
  const replyForm = document.querySelector("#communication-reply-form");
  if (replyForm) replyForm.addEventListener("submit", async event => { event.preventDefault(); const body = new FormData(replyForm).get("body"); try { await request("/api/communication/threads/"+state.selectedCommunicationThread+"/messages", {method:"POST",body:JSON.stringify({body})}); state.communicationMessages = await request("/api/communication/threads/"+state.selectedCommunicationThread+"/messages"); state.communicationThreads = await request("/api/communication/threads"); render(); } catch(error) { state.error = error.message; render(); } });
  document.querySelectorAll("[data-toggle-communication]").forEach(button => button.addEventListener("click", async () => { try { await request("/api/admin/communication/threads/"+button.dataset.toggleCommunication+"/status?status="+button.dataset.status, {method:"PATCH"}); state.communicationThreads = await request("/api/communication/threads"); render(); } catch(error) { state.error = error.message; render(); } }));
    document.querySelectorAll(".cbc-outcome-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault(); const d=new FormData(form), schoolId=Number(form.dataset.cbcSchool);
    try { await request("/api/admin/schools/"+schoolId+"/competencies",{method:"POST",body:JSON.stringify({class_level:d.get("class_level"),learning_area:d.get("learning_area"),strand:d.get("strand"),sub_strand:d.get("sub_strand"),outcome:d.get("outcome")})}); state.cbcOutcomesBySchool[schoolId]=await request("/api/admin/schools/"+schoolId+"/competencies"); state.message="CBC learning outcome added."; render(); }
    catch(error) { state.error=error.message; render(); }
  }));
  const loadCbc=document.querySelector("#load-cbc-class");
  if(loadCbc) loadCbc.addEventListener("click",async()=>{
    const selected=Number(document.querySelector("#cbc-class")?.value||0);
    if(!selected){state.error="Choose a class first.";render();return;}
    try { state.cbcClassId=selected; const [cbcOutcomes,cbcRoster,cbcAssessments]=await Promise.all([request("/api/teacher/classes/"+selected+"/competencies"),request("/api/classes/"+selected+"/students"),request("/api/teacher/classes/"+selected+"/competency-assessments")]); Object.assign(state,{cbcOutcomes,cbcRoster,cbcAssessments}); render(); }
    catch(error) { state.error=error.message; render(); }
  });
  const cbcAssessmentForm=document.querySelector("#cbc-assessment-form");
  if(cbcAssessmentForm) cbcAssessmentForm.addEventListener("submit",async event=>{
    event.preventDefault(); const d=new FormData(cbcAssessmentForm);
    try { await request("/api/teacher/classes/"+state.cbcClassId+"/competencies/"+Number(d.get("outcome_id"))+"/assessments",{method:"POST",body:JSON.stringify({student_id:Number(d.get("student_id")),achievement_level:d.get("achievement_level"),evidence:d.get("evidence"),assessed_on:d.get("assessed_on")||null})}); state.cbcAssessments=await request("/api/teacher/classes/"+state.cbcClassId+"/competency-assessments"); state.message="CBC learner evidence saved."; render(); }
    catch(error) { state.error=error.message; render(); }
  });
const studyTaskForm = document.querySelector("#study-task-form");
  if (studyTaskForm) studyTaskForm.addEventListener("submit", async event => { event.preventDefault(); const d = new FormData(studyTaskForm); try { await request("/api/student/study-plan/tasks",{method:"POST",body:JSON.stringify({title:d.get("title"),subject:d.get("subject"),description:d.get("description"),target_date:d.get("target_date"),estimated_minutes:Number(d.get("estimated_minutes")),priority:d.get("priority")})}); state.studyPlan=await request("/api/student/study-plan"); state.message="Revision task added."; render(); } catch(error) { state.error=error.message; render(); } });
  const studyGoalForm = document.querySelector("#study-goal-form");
  if (studyGoalForm) studyGoalForm.addEventListener("submit", async event => { event.preventDefault(); const weekly_target_minutes=Number(new FormData(studyGoalForm).get("weekly_target_minutes")); try { await request("/api/student/study-plan/goal",{method:"PUT",body:JSON.stringify({weekly_target_minutes})}); state.studyPlan=await request("/api/student/study-plan"); state.message="Weekly revision goal updated."; render(); } catch(error) { state.error=error.message; render(); } });
  document.querySelectorAll("[data-study-complete]").forEach(button=>button.addEventListener("click",async()=>{try{await request("/api/student/study-plan/tasks/"+button.dataset.studyComplete,{method:"PATCH",body:JSON.stringify({status:"completed"})});state.studyPlan=await request("/api/student/study-plan");render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-study-delete]").forEach(button=>button.addEventListener("click",async()=>{if(!confirm("Delete this study task?"))return;try{await request("/api/student/study-plan/tasks/"+button.dataset.studyDelete,{method:"DELETE"});state.studyPlan=await request("/api/student/study-plan");render();}catch(error){state.error=error.message;render();}}));
  const wellbeingForm = document.querySelector("#wellbeing-report-form");
  if (wellbeingForm) wellbeingForm.addEventListener("submit", async event => { event.preventDefault(); const d = new FormData(wellbeingForm); try { await request("/api/wellbeing/reports", {method:"POST",body:JSON.stringify({student_id:d.get("student_id")?Number(d.get("student_id")):null,category:d.get("category"),urgency:d.get("urgency"),description:d.get("description")})}); state.myWellbeingReports = await request("/api/wellbeing/my-reports"); state.message = "Your confidential report was submitted."; render(); } catch(error) { state.error = error.message; render(); } });
  document.querySelectorAll("[data-open-wellbeing]").forEach(button => button.addEventListener("click", async () => { try { state.selectedWellbeingCase = Number(button.dataset.openWellbeing); state.wellbeingDetail = await request("/api/wellbeing/cases/"+state.selectedWellbeingCase); render(); } catch(error) { state.error = error.message; render(); } }));
  document.querySelectorAll("[data-clear-wellbeing]").forEach(button => button.addEventListener("click", () => { state.wellbeingDetail = null; render(); }));
  const wellbeingReferralForm = document.querySelector("#wellbeing-referral-form");
  if (wellbeingReferralForm) wellbeingReferralForm.addEventListener("submit", async event => { event.preventDefault(); const d = new FormData(wellbeingReferralForm); try { await request("/api/wellbeing/cases/"+state.selectedWellbeingCase+"/referrals", {method:"POST",body:JSON.stringify({referral_type:d.get("referral_type"),destination:d.get("destination"),reason:d.get("reason")})}); state.wellbeingDetail = await request("/api/wellbeing/cases/"+state.selectedWellbeingCase); state.message = "Referral recorded."; render(); } catch(error) { state.error = error.message; render(); } });
  const wellbeingNoteForm = document.querySelector("#wellbeing-note-form");
  if (wellbeingNoteForm) wellbeingNoteForm.addEventListener("submit", async event => { event.preventDefault(); const note = new FormData(wellbeingNoteForm).get("note"); try { await request("/api/wellbeing/cases/"+state.selectedWellbeingCase+"/notes", {method:"POST",body:JSON.stringify({note})}); state.wellbeingDetail = await request("/api/wellbeing/cases/"+state.selectedWellbeingCase); state.message = "Restricted follow-up note saved."; render(); } catch(error) { state.error = error.message; render(); } });
  document.querySelectorAll("[data-update-wellbeing]").forEach(form => form.addEventListener("submit", async event => { event.preventDefault(); const d = new FormData(form); try { await request("/api/admin/wellbeing/cases/"+form.dataset.updateWellbeing, {method:"PATCH",body:JSON.stringify({status:d.get("status"),assigned_to:d.get("assigned_to")?Number(d.get("assigned_to")):null})}); state.wellbeingCases = await request("/api/admin/wellbeing/cases"); state.wellbeingDetail = await request("/api/wellbeing/cases/"+form.dataset.updateWellbeing); state.message = "Safeguarding case updated."; render(); } catch(error) { state.error = error.message; render(); } }));
  const liveForm = document.querySelector("#live-session-form");
  if (liveForm) liveForm.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(liveForm);
    try {
      await request("/api/teacher/live-sessions", {method:"POST", body:JSON.stringify({class_id:Number(data.get("class_id")), title:data.get("title"), description:data.get("description") || "", starts_at:new Date(data.get("starts_at")).toISOString(), ends_at:new Date(data.get("ends_at")).toISOString(), meeting_url:data.get("meeting_url")})});
      state.teacherLiveSessions = await request("/api/teacher/live-sessions"); state.message = "Live class scheduled."; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-live-status]").forEach(button => button.addEventListener("click", async () => {
    try { await request("/api/teacher/live-sessions/"+button.dataset.liveStatus+"/status", {method:"PATCH", body:JSON.stringify({status:button.dataset.status})}); state.teacherLiveSessions=await request("/api/teacher/live-sessions"); state.message="Session status updated."; render(); }
    catch(error) { state.error=error.message; render(); }
  }));
  document.querySelectorAll("[data-join-live]").forEach(button => button.addEventListener("click", async () => {
    try { await request("/api/student/live-sessions/"+button.dataset.joinLive+"/join", {method:"POST"}); state.studentLiveSessions=await request("/api/student/live-sessions"); state.message="Your participation has been recorded."; render(); }
    catch(error) { state.error=error.message; render(); }
  }));
  const loadAnalytics = document.querySelector("#load-analytics");
  if(loadAnalytics) loadAnalytics.addEventListener("click", async () => {
    try {
      if(["administrator","school_admin"].includes(user.role)) {
        state.analyticsSchoolId=Number(document.querySelector("#analytics-school").value);
        if(!state.analyticsSchoolId) throw new Error("Choose a school first.");
        state.analyticsData=await request("/api/admin/schools/"+state.analyticsSchoolId+"/examination-analytics");
      } else {
        state.analyticsClassId=Number(document.querySelector("#analytics-class").value)||0;
        state.analyticsData=await request("/api/teacher/examination-analytics"+(state.analyticsClassId?"?class_id="+state.analyticsClassId:""));
      }
      state.analyticsExamId=0; render();
    } catch(error) { state.error=error.message; render(); }
  });
  const filterAnalytics=document.querySelector("#filter-analytics");
  if(filterAnalytics) filterAnalytics.addEventListener("click", async () => {
    try {
      state.analyticsExamId=Number(document.querySelector("#analytics-exam").value)||0;
      const query=state.analyticsExamId?"?exam_id="+state.analyticsExamId:"";
      if(["administrator","school_admin"].includes(user.role)) state.analyticsData=await request("/api/admin/schools/"+state.analyticsSchoolId+"/examination-analytics"+query);
      else state.analyticsData=await request("/api/teacher/examination-analytics"+(state.analyticsClassId?"?class_id="+state.analyticsClassId+"&":"?")+query.slice(1));
      render();
    } catch(error) { state.error=error.message; render(); }
  });
  const printAnalytics=document.querySelector("#print-analytics");
  if(printAnalytics) printAnalytics.addEventListener("click",()=>window.print());
  const loadReport = document.querySelector("#load-class-report");
  if (loadReport) loadReport.addEventListener("click", async () => {
    const classId = Number(document.querySelector("#report-class").value);
    if (!classId) { state.error = "Choose a class first."; render(); return; }
    try {
      state.reportClassId = classId;
      const [annual, terms] = await Promise.all([
        request("/api/classes/" + classId + "/reports"),
        request("/api/classes/" + classId + "/terms")
      ]);
      state.classReport = annual; state.classTerms = terms; state.termReport = null;
      state.selectedTermId = terms[0]?.id || 0;
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  const loadTermReport = document.querySelector("#load-term-report");
  if (loadTermReport) loadTermReport.addEventListener("click", async () => {
    const termId = Number(document.querySelector("#report-term").value);
    if (!termId) { state.error = "Choose an academic term."; render(); return; }
    try {
      state.selectedTermId = termId;
      state.termReport = await request("/api/classes/" + state.reportClassId + "/terms/" + termId + "/reports");
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-report-card]").forEach(button => button.addEventListener("click", async () => {
    try {
      state.reportCard = await request("/api/classes/" + button.dataset.reportClass + "/students/" + button.dataset.reportCard + "/report-card");
      state.isTermReportCard = false;
      state.reportClassId = Number(button.dataset.reportClass);
      state.reportCardComment = state.reportCard.teacher_comment || "";
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const backReport = document.querySelector("#back-class-report");
  if (backReport) backReport.addEventListener("click", () => { state.reportCard = null; state.isTermReportCard = false; render(); });
  const saveReport = document.querySelector("#save-report-card");
  if (saveReport) saveReport.addEventListener("click", async () => {
    try {
      const commentText = document.querySelector("#report-card-comment").value;
      if (state.isTermReportCard) {
        await request("/api/classes/" + state.reportClassId + "/terms/" + state.selectedTermId + "/students/" + state.reportCard.student.id + "/report-card/draft", { method: "POST", body: JSON.stringify({ teacher_comment: commentText }) });
        state.message = "Term report card saved and submitted for administrator approval.";
      } else {
        await request("/api/classes/" + state.reportClassId + "/students/" + state.reportCard.student.id + "/report-card/draft", { method: "POST", body: JSON.stringify({ teacher_comment: commentText }) });
        state.reportCard = await request("/api/classes/" + state.reportClassId + "/students/" + state.reportCard.student.id + "/report-card");
        state.message = "Report card comment saved and submitted for administrator approval.";
      }
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  const queueButton = document.querySelector("#load-report-card-queue");
  if (queueButton) queueButton.addEventListener("click", async () => {
    try { state.adminReportCards = await request("/api/admin/classes/" + state.reportClassId + "/report-cards"); render(); }
    catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-review-report-card]").forEach(button => button.addEventListener("click", () => {
    const record = state.adminReportCards.find(item => item.id === Number(button.dataset.reviewReportCard));
    if (!record) return;
    state.reportCard = { ...record.snapshot, teacher_comment: record.teacher_comment, approval: { status: record.status, approved_at: record.approved_at }, record_id: record.id };
    state.isTermReportCard = false;
    render();
  }));
  const approveOpen = document.querySelector("#approve-open-report-card");
  if (approveOpen && state.isTermReportCard) approveOpen.addEventListener("click", async () => {
    try {
      await request("/api/admin/term-report-cards/" + state.reportCard.record_id + "/approve", {method:"PATCH"});
      state.reportCard.approval = {status:"approved"}; state.message = "Term report card approved."; render();
    } catch (error) { state.error = error.message; render(); }
  });
  if (approveOpen && !state.isTermReportCard) approveOpen.addEventListener("click", async () => {
    try {
      await request("/api/admin/report-cards/" + state.reportCard.record_id + "/approve", { method: "PATCH" });
      state.adminReportCards = await request("/api/admin/classes/" + state.reportClassId + "/report-cards");
      state.reportCard = null;
      state.message = "Report card approved and released to the linked parent.";
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-approve-report-card]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/report-cards/" + button.dataset.approveReportCard + "/approve", { method: "PATCH" });
      state.adminReportCards = await request("/api/admin/classes/" + state.reportClassId + "/report-cards");
      state.message = "Report card approved and released to the linked parent.";
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-parent-report-card]").forEach(button => button.addEventListener("click", () => {
    const record = state.parentReportCards.find(item => item.id === Number(button.dataset.parentReportCard));
    if (!record) return;
    state.reportCard = { ...record.snapshot, teacher_comment: record.teacher_comment, approval: { status: record.status, approved_at: record.approved_at } };
    state.isTermReportCard = false;
    tab = "parent"; render();
  }));
  document.querySelectorAll("[data-create-term-card]").forEach(button => button.addEventListener("click", async () => {
    try {
      const studentId = Number(button.dataset.createTermCard);
      const result = await request("/api/classes/" + state.reportClassId + "/terms/" + state.selectedTermId + "/students/" + studentId + "/report-card/draft", {method:"POST", body:JSON.stringify({teacher_comment:""})});
      state.reportCard = result.snapshot; state.reportCard.record_id = result.id;
      state.reportCard.teacher_comment = result.teacher_comment; state.reportCard.approval = {status:result.status};
      state.isTermReportCard = true; state.reportCardComment = result.teacher_comment || ""; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const termQueueButton = document.querySelector("#load-term-card-queue");
  if (termQueueButton) termQueueButton.addEventListener("click", async () => {
    try { state.adminTermReportCards = await request("/api/admin/classes/" + state.reportClassId + "/terms/" + state.selectedTermId + "/report-cards"); render(); }
    catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-review-term-card]").forEach(button => button.addEventListener("click", () => {
    const record = state.adminTermReportCards.find(item => item.id === Number(button.dataset.reviewTermCard));
    if (!record) return;
    state.reportCard = {...record.snapshot, teacher_comment:record.teacher_comment, approval:{status:record.status, approved_at:record.approved_at}, record_id:record.id};
    state.isTermReportCard = true; render();
  }));
  document.querySelectorAll("[data-approve-term-card]").forEach(button => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/term-report-cards/" + button.dataset.approveTermCard + "/approve", {method:"PATCH"});
      state.adminTermReportCards = await request("/api/admin/classes/" + state.reportClassId + "/terms/" + state.selectedTermId + "/report-cards");
      state.message = "Term report card approved and released to the linked parent."; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const parentTermCardButtons = document.querySelectorAll("[data-parent-term-card]");
  parentTermCardButtons.forEach(button => button.addEventListener("click", async () => {
    try {
      const snapshot = await request("/api/parent/students/" + state.parentStudentId + "/term-report-cards/" + button.dataset.parentTermCard);
      state.reportCard = snapshot; state.isTermReportCard = true; tab = "parent"; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const printReport = document.querySelector("#print-report-card");
  if (printReport) printReport.addEventListener("click", () => window.print());
  const comment = document.querySelector("#report-card-comment");
  if (comment) comment.addEventListener("input", () => { state.reportCardComment = comment.value; });
  const loadAttendance = document.querySelector("#load-attendance");
  if (loadAttendance) loadAttendance.addEventListener("click", async () => {
    const classId = Number(document.querySelector("#attendance-class").value);
    const date = document.querySelector("#attendance-date").value;
    if (!classId || !date) { state.error = "Choose a class and attendance date."; render(); return; }
    try {
      state.attendanceClassId = classId; state.attendanceDate = date;
      const [roster, records] = await Promise.all([
        request("/api/classes/" + classId + "/students"),
        request("/api/classes/" + classId + "/attendance?attendance_date=" + encodeURIComponent(date))
      ]);
      state.attendanceRoster = roster; state.attendanceRecords = records;
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll("[data-open-attendance]").forEach(button => button.addEventListener("click", async () => {
    try {
      state.attendanceClassId = Number(button.dataset.openAttendance);
      state.attendanceDate = new Date().toISOString().slice(0,10);
      const [roster, records] = await Promise.all([
        request("/api/classes/" + state.attendanceClassId + "/students"),
        request("/api/classes/" + state.attendanceClassId + "/attendance?attendance_date=" + encodeURIComponent(state.attendanceDate))
      ]);
      state.attendanceRoster = roster; state.attendanceRecords = records;
      tab = "attendance"; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".attendance-row").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(form);
    const studentId = Number(form.dataset.attendanceStudent);
    const existing = state.attendanceRecords.find(row => row.student_id === studentId);
    try {
      if (existing) {
        const reason = String(data.get("correction_reason") || "").trim();
        if (reason.length < 5) throw new Error("Enter a reason of at least 5 characters for this correction.");
        await request("/api/classes/" + state.attendanceClassId + "/attendance/" + existing.id + "/corrections", { method:"PATCH", body:JSON.stringify({
          status: data.get("status"), note: data.get("note") || "", reason
        }) });
        state.attendanceHistory[existing.id] = undefined;
        state.message = "Attendance corrected and audit history saved.";
      } else {
        await request("/api/classes/" + state.attendanceClassId + "/attendance", { method:"POST", body:JSON.stringify({
          student_id: studentId, attendance_date: state.attendanceDate, status: data.get("status"), note: data.get("note") || ""
        }) });
        state.message = "Attendance saved.";
      }
      state.attendanceRecords = await request("/api/classes/" + state.attendanceClassId + "/attendance?attendance_date=" + encodeURIComponent(state.attendanceDate));
      render();
    } catch (error) { state.error = error.message; render(); }
  }));

  document.querySelectorAll("[data-attendance-history]").forEach(button => button.addEventListener("click", async () => {
    try {
      const recordId = Number(button.dataset.attendanceHistory);
      state.attendanceHistory[recordId] = await request("/api/classes/" + state.attendanceClassId + "/attendance/" + recordId + "/history");
      render();
    } catch (error) { state.error = error.message; render(); }
  }));

  document.querySelectorAll(".school-admin-assign").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault();
    const schoolId = Number(form.dataset.schoolAdminAssign);
    const data = new FormData(form);
    try {
      await request("/api/admin/schools/" + schoolId + "/administrators", {
        method:"POST", body:JSON.stringify({email:data.get("email")})
      });
      state.message = "School administrator access granted. They can now sign in with their existing account.";
      form.reset();
    } catch (error) { state.error = error.message; }
    render();
  }));
  const schoolBrandingForm = document.querySelector("#school-branding-form");
  if (schoolBrandingForm) schoolBrandingForm.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(schoolBrandingForm);
    const school = (state.schools || [])[0];
    if (!school) return;
    try {
      await request("/api/admin/schools/" + school.id + "/branding", {method:"PUT", body:JSON.stringify({logo_url:String(data.get("logo_url")||"").trim()||null, cover_image_url:String(data.get("cover_image_url")||"").trim()||null})});
      state.message = "School branding saved.";
      await refresh();
      tab = "school-profile";
      render();
    } catch (error) { state.error = error.message; render(); }
  });
  const schoolForm = document.querySelector("#school-form");
  document.querySelectorAll("[data-approve-school]").forEach(button => button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await request("/api/admin/school-onboarding/applications/" + button.dataset.approveSchool + "/approve", {method:"POST"});
      state.message = "School approved. The principal account is now active.";
      await refresh(); tab = "schools"; render();
    } catch(error) { state.error = error.message; render(); }
  }));
  if (schoolForm) schoolForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(schoolForm);
    try {
      await request("/api/admin/schools", { method:"POST", body:JSON.stringify({ name:data.get("name"), code:data.get("code"), county:data.get("county") || "" }) });
      state.message = "School registered.";
      await refresh(); tab = "schools"; render();
    } catch (error) { state.error = error.message; render(); }
  });
  document.querySelectorAll(".term-create-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(form), schoolId = Number(form.dataset.termSchool);
    try {
      await request("/api/admin/schools/" + schoolId + "/terms", { method:"POST", body:JSON.stringify({
        academic_year:data.get("academic_year"), term_number:Number(data.get("term_number")),
        start_date:data.get("start_date"), end_date:data.get("end_date")
      }) });
      state.academicTerms[schoolId] = await request("/api/admin/schools/" + schoolId + "/terms");
      state.message = "Academic term created.";
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-close-term]").forEach(button => button.addEventListener("click", async () => {
    try {
      const termId = Number(button.dataset.closeTerm);
      await request("/api/admin/terms/" + termId + "/status", { method:"PATCH", body:JSON.stringify({status:"closed"}) });
      await refresh(); tab = "schools"; state.message = "Academic term closed."; render();
    } catch (error) { state.error = error.message; render(); }
  }));

  document.querySelectorAll("[data-register-export]").forEach(button => button.addEventListener("click", async () => {
    try {
      const data = await request("/api/admin/schools/" + button.dataset.registerExport + "/students/export");
      const columns = ["student_id","student_name","email","admission_number","admission_date","status","class_name","stream","date_of_birth","gender","national_student_number","birth_certificate_number","county_of_origin","home_address","emergency_contact_name","emergency_contact_phone"];
      const quote = value => '"' + String(value ?? "").replaceAll('"','""') + '"';
      const csv = [columns.join(","), ...data.students.map(row => columns.map(key => quote(row[key])).join(","))].join("\r\n");
      const url = URL.createObjectURL(new Blob(["\uFEFF" + csv], {type:"text/csv;charset=utf-8"}));
      const link = document.createElement("a"); link.href = url; link.download = "examprep-" + button.dataset.registerExport + "-student-register.csv"; link.click(); URL.revokeObjectURL(url);
      state.message = "Exported " + data.total + " learner records to CSV."; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".register-bulk-update").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault();
    const schoolId = form.dataset.registerSchool;
    const selected = Array.from(document.querySelectorAll('.register-select-student[data-register-school="' + schoolId + '"]:checked')).map(input => Number(input.value));
    if (!selected.length) { state.error = "Select at least one learner first."; render(); return; }
    const formData = new FormData(form), updates = {};
    for (const key of ["county_of_origin","home_address","emergency_contact_name","emergency_contact_phone"]) {
      const value = String(formData.get(key) || "").trim(); if (value) updates[key] = value;
    }
    if (!Object.keys(updates).length) { state.error = "Enter at least one field to update."; render(); return; }
    if (!window.confirm("Apply these changes to " + selected.length + " selected learner profiles?")) return;
    try {
      const result = await request("/api/admin/schools/" + schoolId + "/students/bulk-profile-update", {method:"POST",body:JSON.stringify({student_ids:selected,updates})});
      state.message = "Updated " + result.updated + " learner profiles."; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".school-register-search").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(form); const schoolId = form.dataset.registerSchool;
    const params = new URLSearchParams(); if (data.get("search")) params.set("search", data.get("search")); if (data.get("status")) params.set("status", data.get("status"));
    try { state.schoolRegisterBySchool[schoolId] = {students:(await request("/api/admin/schools/" + schoolId + "/students?" + params.toString())).students}; render(); }
    catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-school-duplicates]").forEach(button => button.addEventListener("click", async () => {
    const id = button.dataset.schoolDuplicates;
    try { const data = await request("/api/admin/schools/" + id + "/students/duplicates"); state.schoolRegisterBySchool[id] = {...(state.schoolRegisterBySchool[id]||{}), duplicates:data.groups}; state.message = data.total_groups ? "Possible duplicate identity records found: " + data.total_groups : "No duplicate national student or birth certificate numbers found."; render(); }
    catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-school-movements]").forEach(button => button.addEventListener("click", async () => {
    const id = button.dataset.schoolMovements;
    try { const data = await request("/api/admin/schools/" + id + "/student-movements"); state.schoolRegisterBySchool[id] = {...(state.schoolRegisterBySchool[id]||{}), movements:data}; render(); }
    catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-load-admissions]").forEach(button => button.addEventListener("click", async () => {
    try { const id = Number(button.dataset.loadAdmissions); state.admissionsByClass[id] = await request("/api/admin/classes/" + id + "/admissions"); render(); }
    catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".admission-create-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(form);
    try {
      const payload = { student_id:Number(data.get("student_id")), admission_number:data.get("admission_number"), guardian_name:data.get("guardian_name") || "", guardian_phone:data.get("guardian_phone") || "", notes:data.get("notes") || "" };
      if (data.get("admission_date")) payload.admission_date = data.get("admission_date");
      await request("/api/admin/classes/" + form.dataset.admissionClass + "/admissions", { method:"POST", body:JSON.stringify(payload) });
      state.admissionsByClass[form.dataset.admissionClass] = await request("/api/admin/classes/" + form.dataset.admissionClass + "/admissions");
      state.message = "Student admission record created."; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".admission-status-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(form);
    try {
      await request("/api/admin/admissions/" + form.dataset.admissionId + "/status", { method:"PATCH", body:JSON.stringify({status:data.get("status")}) });
      state.message = "Student status updated."; await refresh(); tab = "schools"; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".admission-transfer-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault(); const data = new FormData(form);
    try {
      const result = await request("/api/admin/admissions/" + form.dataset.admissionId + "/transfers", { method:"POST", body:JSON.stringify({target_class_id:Number(data.get("target_class_id")),reason:data.get("reason")}) });
      state.message = "Student transferred. Previous class and new class have been recorded.";
      await refresh(); tab = "schools";
      for (const school of state.schools) if (state.schoolClasses[school.id]) state.schoolClasses[school.id] = await request("/api/admin/schools/" + school.id + "/classes");
      state.admissionsByClass[result.to_class_id] = await request("/api/admin/classes/" + result.to_class_id + "/admissions");
      state.admissionsByClass[result.from_class_id] = await request("/api/admin/classes/" + result.from_class_id + "/admissions");
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-transfer-history]").forEach(button => button.addEventListener("click", async () => {
    try {
      const rows = await request("/api/admin/admissions/" + button.dataset.transferHistory + "/transfers");
      state.message = rows.length ? rows.map(row => "Class " + row.from_class_id + " → " + row.to_class_id + ": " + row.reason).join(" | ") : "No class transfers recorded for this learner.";
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-school-classes]").forEach(button => button.addEventListener("click", async () => {
    try {
      const id = Number(button.dataset.schoolClasses);
      state.schoolClasses[id] = await request("/api/admin/schools/" + id + "/classes");
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-create-class]").forEach(form => form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    try {
      await request("/api/admin/schools/" + form.dataset.createClass + "/classes", { method:"POST", body:JSON.stringify({
        name:data.get("name"), level:data.get("level") || "", stream:data.get("stream") || "", academic_year:data.get("academic_year")
      }) });
      state.schoolClasses[form.dataset.createClass] = await request("/api/admin/schools/" + form.dataset.createClass + "/classes");
      state.message = "Class created.";
      await refresh(); tab = "schools"; render();
    } catch (error) { state.error = error.message; render(); }
  }));

  document.querySelectorAll(".bulk-roster-form").forEach(form => form.addEventListener("submit", async event => {
    event.preventDefault();
    const file = new FormData(form).get("file");
    if (!file || !file.size) { state.error = "Choose a CSV file first."; render(); return; }
    const button = form.querySelector("button");
    button.disabled = true; button.textContent = "Importing...";
    try {
      const parsed = parseCsvRows(await file.text());
      const role = form.dataset.rosterRole;
      const rows = parsed.map(item => ({ email: item.email, subject: role === "teacher" ? (item.subject || "") : "" }));
      const result = await request("/api/admin/classes/" + form.dataset.classId + "/bulk-" + (role === "student" ? "students" : "teachers"), {
        method: "POST", body: JSON.stringify({ rows })
      });
      const summary = roleName(role) + " import complete: " + result.imported + " imported, " + result.skipped + " skipped.";
      const details = result.results.filter(item => item.status === "skipped").map(item => "Row " + item.row + " (" + item.email + "): " + item.reason);
      await refresh(); tab = "schools";
      const owningSchool = state.schools.find(school => (state.schoolClasses[school.id] || []).some(cls => cls.id === Number(form.dataset.classId)));
      if (owningSchool) state.schoolClasses[owningSchool.id] = await request("/api/admin/schools/" + owningSchool.id + "/classes");
      state.message = summary + (details.length ? " " + details.slice(0, 5).join(" · ") : "");
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".school-enrol-form").forEach(form => form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    try {
      await request("/api/admin/classes/" + form.dataset.classId + "/students", { method:"POST", body:JSON.stringify({ student_id:Number(data.get("student_id")) }) });
      state.message = "Student enrolled.";
      await refresh(); tab = "schools"; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll(".school-teacher-form").forEach(form => form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    try {
      await request("/api/admin/classes/" + form.dataset.classId + "/teachers", { method:"POST", body:JSON.stringify({ teacher_id:Number(data.get("teacher_id")), subject:data.get("subject") || "" }) });
      state.message = "Teacher assigned.";
      await refresh(); tab = "schools"; render();
    } catch (error) { state.error = error.message; render(); }
  }));
  const parentLinkForm = document.querySelector("#parent-link-form");
  if (parentLinkForm) parentLinkForm.addEventListener("submit", async event => {
    event.preventDefault();
    const data = new FormData(parentLinkForm);
    try {
      await request("/api/admin/parents/" + Number(data.get("parent_id")) + "/students/" + Number(data.get("student_id")), { method:"POST" });
      state.message = "Parent account linked to the student.";
      await refresh(); tab = "people"; render();
    } catch (error) { state.error = error.message; render(); }
  });
  const courseForm = document.querySelector("#course-form");
  if (courseForm) courseForm.addEventListener("submit", async (event) => {
    event.preventDefault(); const data = new FormData(courseForm);
    try {
      await request("/api/admin/courses", { method:"POST", body:JSON.stringify({ category:data.get("category"), subject:data.get("subject"), title:data.get("title"), description:data.get("description") || "", level:data.get("level") || "General" }) });
      state.message="Course created."; await refresh(); tab="people"; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-review-course]").forEach((button) => button.addEventListener("click", async () => {
    try {
      state.contentReview = await request("/api/admin/courses/" + button.dataset.reviewCourse + "/review");
      state.contentReview.course_title = state.courses.find(c => c.id === Number(button.dataset.reviewCourse))?.title || "Course";
      render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-publish-draft-lesson]").forEach((button) => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/lessons/" + button.dataset.publishDraftLesson + "/publish", { method:"PATCH" });
      state.message = "Lesson published for students.";
      const courseId = state.contentReview?.course_id;
      state.contentReview = courseId ? await request("/api/admin/courses/" + courseId + "/review") : null;
      await refresh(); render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-publish-draft-question]").forEach((button) => button.addEventListener("click", async () => {
    try {
      await request("/api/admin/questions/" + button.dataset.publishDraftQuestion + "/publish", { method:"PATCH" });
      state.message = "Question published for students.";
      const courseId = state.contentReview?.course_id;
      state.contentReview = courseId ? await request("/api/admin/courses/" + courseId + "/review") : null;
      await refresh(); render();
    } catch (error) { state.error = error.message; render(); }
  }));
  document.querySelectorAll("[data-publish-course]").forEach((button) => button.addEventListener("click", async () => {
    try { await request("/api/admin/courses/" + button.dataset.publishCourse + "/publish", { method:"PATCH" }); state.message="Course published."; await refresh(); tab="people"; render(); }
    catch(error) { state.error=error.message; render(); }
  }));
  const assignmentForm = document.querySelector("#assignment-form");
  if (assignmentForm) assignmentForm.addEventListener("submit", async (event) => {
    event.preventDefault(); const form = new FormData(assignmentForm);
    try {
      const rubric=String(form.get("rubric")||"").split("\n").map(line=>line.trim()).filter(Boolean).map(line=>{
        const parts=line.split("|").map(x=>x.trim());
        if(parts.length<2 || !Number.isFinite(Number(parts[1]))) throw new Error("Each rubric line must use: title | points | description");
        return {title:parts[0],points:Number(parts[1]),description:parts.slice(2).join(" | ")};
      });
      const due=form.get("due_at");
      const classSelect=assignmentForm.querySelector('[name="class_ids"]');
      const class_ids=Array.from(classSelect.selectedOptions).map(x=>Number(x.value));
      await request("/api/teacher/assignments", { method:"POST", body:JSON.stringify({ title:form.get("title"), instructions:form.get("instructions") || "", due_at:due?new Date(due).toISOString():null, class_ids, rubric }) });
      state.message="Assignment created and assigned."; await refresh(); tab="assignments"; render();
    } catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll(".submit-form").forEach((form) => form.addEventListener("submit", async (event) => {
    event.preventDefault(); const data = new FormData(form); const id = form.dataset.assignment;
    const button = form.querySelector("button"); button.disabled=true; button.textContent="Submitting...";
    try {
      const file = data.get("attachment");
      if (file && file.size) await uploadFile(file, "assignment_attachment", Number(id));
      await request("/api/assignments/" + id + "/submit", { method:"POST", body:JSON.stringify({ response:data.get("response") || (file && file.size ? "See attached file." : "") }) });
      state.message="Assignment submitted successfully."; await refresh();
    } catch(error) { state.error=error.message; render(); }
  }));
  const materialForm = document.querySelector("#material-form");
  if (materialForm) materialForm.addEventListener("submit", async (event) => {
    event.preventDefault(); const data = new FormData(materialForm), file = data.get("file");
    const schoolId = data.get("school_id") ? Number(data.get("school_id")) : null;
    try { await uploadFile(file, "study_material", null, schoolId); state.message="Study material uploaded to your private workspace."; await refresh(); tab="materials"; render(); }
    catch(error) { state.error=error.message; render(); }
  });
  document.querySelectorAll("[data-review]").forEach((button) => button.addEventListener("click", async () => {
    try { state.selectedAssignment=Number(button.dataset.review); const results=await Promise.all([request("/api/teacher/assignments/" + state.selectedAssignment + "/submissions"), request("/api/files?purpose=assignment_attachment&assignment_id=" + state.selectedAssignment)]); state.submissions=results[0]; state.assignmentFiles=results[1]; render(); }
    catch(error) { state.error=error.message; render(); }
  }));
  document.querySelectorAll(".grade-form").forEach((form) => form.addEventListener("submit", async (event) => {
    event.preventDefault(); const data=new FormData(form);
    try { await request("/api/teacher/submissions/" + form.dataset.submission + "/grade", { method:"PATCH", body:JSON.stringify({ score:Number(data.get("score")), feedback:data.get("feedback") || "" }) }); state.message="Grade saved."; await refresh(); if(state.selectedAssignment){state.submissions=await request("/api/teacher/assignments/"+state.selectedAssignment+"/submissions");render();} }
    catch(error) { state.error=error.message; render(); }
  }));

  const financeSchoolSelect=document.querySelector("#finance-school-select");
  if(financeSchoolSelect)financeSchoolSelect.addEventListener("change",async()=>{try{state.financeSchoolId=Number(financeSchoolSelect.value);const id=state.financeSchoolId;const [financeOptions,financeCharges,financeLedger,financePaymentChannel,bankAccountsResult,bankReconciliationResult]=await Promise.all([request("/api/admin/schools/"+id+"/finance-options"),request("/api/admin/schools/"+id+"/fee-charges"),request("/api/admin/schools/"+id+"/fee-ledger"),request("/api/admin/schools/"+id+"/payment-channel"),request("/api/admin/schools/"+id+"/bank-accounts"),request("/api/admin/schools/"+id+"/bank-reconciliation")]);Object.assign(state,{financeOptions,financeCharges,financeLedger,financePaymentChannel,financeBankAccounts:bankAccountsResult.accounts||[],financeBankReconciliation:bankReconciliationResult.transactions||[]});render();}catch(error){state.error=error.message;render();}});
  const schoolPaymentChannelForm=document.querySelector("#school-payment-channel-form");
  if(schoolPaymentChannelForm)schoolPaymentChannelForm.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(schoolPaymentChannelForm);const payload=Object.fromEntries(d.entries());payload.channel_id=Number(payload.channel_id);payload.is_active=payload.is_active==="true";try{state.financePaymentChannel=await request("/api/admin/schools/"+state.financeSchoolId+"/payment-channel",{method:"PUT",body:JSON.stringify(payload)});state.message=state.financePaymentChannel.channel.ready?"School payment channel saved and marked ready.":"School payment settings saved. Add the PayHero credential in Vercel before enabling payments.";render();}catch(error){state.error=error.message;render();}});

  const schoolBankAccountForm=document.querySelector("#school-bank-account-form");
  if(schoolBankAccountForm)schoolBankAccountForm.addEventListener("submit",async event=>{event.preventDefault();const payload=Object.fromEntries(new FormData(schoolBankAccountForm).entries());try{await request("/api/admin/schools/"+state.financeSchoolId+"/bank-accounts",{method:"POST",body:JSON.stringify(payload)});const result=await request("/api/admin/schools/"+state.financeSchoolId+"/bank-accounts");state.financeBankAccounts=result.accounts||[];state.message="School bank account added.";render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-bank-account-toggle]").forEach(button=>button.addEventListener("click",async()=>{try{const id=button.dataset.bankAccountToggle;const active=button.dataset.active!=="true";await request("/api/admin/schools/"+state.financeSchoolId+"/bank-accounts/"+id,{method:"PATCH",body:JSON.stringify({is_active:active})});const result=await request("/api/admin/schools/"+state.financeSchoolId+"/bank-accounts");state.financeBankAccounts=result.accounts||[];state.message=active?"Bank account activated.":"Bank account deactivated.";render();}catch(error){state.error=error.message;render();}}));

  const bankStatementImportForm=document.querySelector("#bank-statement-import-form");
  if(bankStatementImportForm)bankStatementImportForm.addEventListener("submit",async event=>{event.preventDefault();const data=new FormData(bankStatementImportForm);const accountId=data.get("account_id");const file=data.get("statement");if(!file||!file.size)return;const button=bankStatementImportForm.querySelector("button");button.disabled=true;button.textContent="Uploading and matching...";try{const payload=new FormData();payload.append("file",file);const result=await request("/api/admin/schools/"+state.financeSchoolId+"/bank-accounts/"+accountId+"/statement-imports",{method:"POST",body:payload});state.financeBankReconciliation=(await request("/api/admin/schools/"+state.financeSchoolId+"/bank-reconciliation")).transactions||[];state.financeLedger=await request("/api/admin/schools/"+state.financeSchoolId+"/fee-ledger");state.message="Statement imported: "+result.matched+" matched, "+result.needs_review+" need review, "+result.duplicates+" duplicates skipped.";render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll(".bank-reconcile-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();try{const transactionId=form.dataset.bankTransaction;const invoiceId=Number(new FormData(form).get("invoice_id"));await request("/api/admin/schools/"+state.financeSchoolId+"/bank-reconciliation/"+transactionId+"/match",{method:"POST",body:JSON.stringify({invoice_id:invoiceId})});state.financeBankReconciliation=(await request("/api/admin/schools/"+state.financeSchoolId+"/bank-reconciliation")).transactions||[];state.financeLedger=await request("/api/admin/schools/"+state.financeSchoolId+"/fee-ledger");state.message="Bank deposit matched and fee receipt issued.";render();}catch(error){state.error=error.message;render();}}));
  const refreshBankReconciliation=document.querySelector("#refresh-bank-reconciliation");
  if(refreshBankReconciliation)refreshBankReconciliation.addEventListener("click",async()=>{try{state.financeBankReconciliation=(await request("/api/admin/schools/"+state.financeSchoolId+"/bank-reconciliation")).transactions||[];render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-create-bank-webhook]").forEach(button=>button.addEventListener("click",async()=>{if(!confirm("Create or rotate this bank webhook token? Any previous token will stop working."))return;try{const accountId=button.dataset.createBankWebhook;const result=await request("/api/admin/schools/"+state.financeSchoolId+"/bank-accounts/"+accountId+"/webhook-endpoint",{method:"POST"});state.financeWebhookSetup=result;state.financeWebhookEndpoints=(await request("/api/admin/schools/"+state.financeSchoolId+"/bank-webhook-endpoints")).endpoints||[];state.message="Webhook endpoint is ready. Copy the one-time token before dismissing it.";render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-disable-bank-webhook]").forEach(button=>button.addEventListener("click",async()=>{if(!confirm("Disable this bank webhook endpoint? New notifications will be rejected."))return;try{await request("/api/admin/schools/"+state.financeSchoolId+"/bank-webhook-endpoints/"+button.dataset.disableBankWebhook,{method:"DELETE"});state.financeWebhookEndpoints=(await request("/api/admin/schools/"+state.financeSchoolId+"/bank-webhook-endpoints")).endpoints||[];state.message="Bank webhook endpoint disabled.";render();}catch(error){state.error=error.message;render();}}));
  const dismissBankWebhookToken=document.querySelector("#dismiss-bank-webhook-token");
  if(dismissBankWebhookToken)dismissBankWebhookToken.addEventListener("click",()=>{state.financeWebhookSetup=null;render();});
  const refreshBankWebhooks=document.querySelector("#refresh-bank-webhooks");
  if(refreshBankWebhooks)refreshBankWebhooks.addEventListener("click",async()=>{try{state.financeWebhookEvents=(await request("/api/admin/schools/"+state.financeSchoolId+"/bank-webhook-events")).events||[];render();}catch(error){state.error=error.message;render();}});
  const expenseForm=document.querySelector("#school-expense-form");
  if(expenseForm)expenseForm.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(expenseForm).entries());d.amount_kes=Number(d.amount_kes);try{await request("/api/admin/schools/"+state.financeSchoolId+"/expenses",{method:"POST",body:JSON.stringify(d)});await loadSchoolFinanceOperations(state.financeSchoolId);state.message="Expense submitted for approval.";render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-expense-status]").forEach(button=>button.addEventListener("click",async()=>{try{await request("/api/admin/schools/"+state.financeSchoolId+"/expenses/"+button.dataset.expenseStatus,{method:"PATCH",body:JSON.stringify({status:button.dataset.status})});await loadSchoolFinanceOperations(state.financeSchoolId);state.message="Expense status updated.";render();}catch(error){state.error=error.message;render();}}));
  const pledgeForm=document.querySelector("#school-pledge-form");
  if(pledgeForm)pledgeForm.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(pledgeForm).entries());d.learner_id=d.learner_id?Number(d.learner_id):null;d.amount_pledged=Number(d.amount_pledged);d.due_date=d.due_date||null;try{await request("/api/admin/schools/"+state.financeSchoolId+"/pledges",{method:"POST",body:JSON.stringify(d)});await loadSchoolFinanceOperations(state.financeSchoolId);state.message="Pledge registered.";render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll(".pledge-receipt-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(form).entries());d.amount_kes=Number(d.amount_kes);try{await request("/api/admin/schools/"+state.financeSchoolId+"/pledges/"+form.dataset.pledge+"/receipts",{method:"POST",body:JSON.stringify(d)});await loadSchoolFinanceOperations(state.financeSchoolId);state.message="Pledge receipt recorded.";render();}catch(error){state.error=error.message;render();}}));
  const refreshCashbook=document.querySelector("#refresh-school-cashbook");
  if(refreshCashbook)refreshCashbook.addEventListener("click",async()=>{try{await loadSchoolFinanceOperations(state.financeSchoolId);render();}catch(error){state.error=error.message;render();}});
  const feeChargeForm=document.querySelector("#fee-charge-form");
  if(feeChargeForm)feeChargeForm.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(feeChargeForm);const payload=Object.fromEntries(d.entries());payload.class_id=payload.class_id?Number(payload.class_id):null;payload.amount_kes=Number(payload.amount_kes);try{await request("/api/admin/schools/"+state.financeSchoolId+"/fee-charges",{method:"POST",body:JSON.stringify(payload)});state.message="Fee schedule created.";state.financeCharges=await request("/api/admin/schools/"+state.financeSchoolId+"/fee-charges");render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll("[data-generate-fee-invoices]").forEach(button=>button.addEventListener("click",async()=>{try{const result=await request("/api/admin/fee-charges/"+button.dataset.generateFeeInvoices+"/generate-invoices",{method:"POST"});state.message=result.created_invoices+" learner invoices generated.";state.financeLedger=await request("/api/admin/schools/"+state.financeSchoolId+"/fee-ledger");render();}catch(error){state.error=error.message;render();}}));
  const refreshFeeLedger=document.querySelector("#refresh-fee-ledger");
  if(refreshFeeLedger)refreshFeeLedger.addEventListener("click",async()=>{try{state.financeLedger=await request("/api/admin/schools/"+state.financeSchoolId+"/fee-ledger");render();}catch(error){state.error=error.message;render();}});
  document.querySelectorAll(".mpesa-stk-form").forEach(form=>form.addEventListener("submit",async event=>{
    event.preventDefault();const button=form.querySelector("button");button.disabled=true;button.textContent="Requesting M-Pesa prompt...";
    try{
      const data=new FormData(form);const started=await request("/api/fee-invoices/"+form.dataset.stkInvoice+"/mpesa/stk-push",{method:"POST",body:JSON.stringify({phone_number:data.get("phone_number")})});
      state.message="M-Pesa prompt requested. Enter your PIN on your phone. Waiting for confirmed payment...";
      for(let attempt=0;attempt<24;attempt++){
        await new Promise(resolve=>setTimeout(resolve,5000));
        const status=await request("/api/fee-payment-attempts/"+started.attempt_id);
        if(status.status==="success"){
          if(user.role==="student")state.studentFeeAccount=await request("/api/student/fee-account");
          else {const children=state.parentStudents||[];const accounts={};await Promise.all(children.map(async child=>{accounts[child.id]=await request("/api/parent/students/"+child.id+"/fee-account");}));state.parentFeeAccounts=accounts;}
          state.message="M-Pesa payment confirmed. Your receipt is now available in the fee account.";break;
        }
        if(["failed","initiation_failed","review"].includes(status.status)){state.error=status.message||"Payment was not confirmed. Check the fee account or contact the school.";break;}
      }
      if(!state.error&&state.message.includes("Waiting for confirmed"))state.message="The M-Pesa request is still pending. Refresh your fee account shortly; it will update automatically after confirmation.";
      render();
    }catch(error){state.error=error.message;render();}
    finally{button.disabled=false;}
  }));
  document.querySelectorAll(".fee-payment-form").forEach(form=>form.addEventListener("submit",async event=>{event.preventDefault();const d=new FormData(form);const payload=Object.fromEntries(d.entries());payload.amount_kes=Number(payload.amount_kes);try{await request("/api/admin/fee-invoices/"+form.dataset.feeInvoice+"/payments",{method:"POST",body:JSON.stringify(payload)});state.message="Payment recorded and receipt issued.";state.financeLedger=await request("/api/admin/schools/"+state.financeSchoolId+"/fee-ledger");render();}catch(error){state.error=error.message;render();}}));
  document.querySelectorAll("[data-print-receipt]").forEach(button=>button.addEventListener("click",()=>{const allInvoices=(state.financeLedger?.invoices||[]).concat(Object.values(state.parentFeeAccounts||{}).flatMap(x=>x.invoices||[]),state.studentFeeAccount?.invoices||[]);const invoice=allInvoices.find(x=>x.id===Number(button.dataset.receiptInvoice));const payment=invoice?.payments?.find(x=>x.id===Number(button.dataset.printReceipt));if(!invoice||!payment){state.error="Receipt details are not loaded.";render();return;}const w=window.open("","_blank");if(!w){state.error="Allow pop-ups to print the receipt.";render();return;}w.document.write('<html><head><title>Fee receipt '+esc(payment.receipt_number)+'</title><style>body{font:14px Arial;padding:32px;color:#172033}h1{font-size:22px}.row{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #ddd}</style></head><body><h1>ExamPrep Kenya · Fee payment receipt</h1><p>'+esc(invoice.school_name||"School")+'</p><div class="row"><b>Receipt number</b><span>'+esc(payment.receipt_number)+'</span></div><div class="row"><b>Learner</b><span>'+esc(invoice.student_name)+'</span></div><div class="row"><b>Description</b><span>'+esc(invoice.description)+'</span></div><div class="row"><b>Amount received</b><b>'+kes(payment.amount_kes)+'</b></div><div class="row"><b>Payment method</b><span>'+esc(payment.payment_method)+'</span></div><div class="row"><b>Transaction reference</b><span>'+esc(payment.transaction_reference||"—")+'</span></div><div class="row"><b>Received</b><span>'+esc(payment.received_at)+'</span></div><div class="row"><b>Received by</b><span>'+esc(payment.received_by)+'</span></div><p>Thank you.</p></body></html>');w.document.close();w.onload=()=>w.print();}));

  if(["library","transport","assets","activities"].includes(tab) && user.role==="school_admin") {
    const sid=Number(state.schools?.[0]?.id||0);
    if(sid && !state.schoolOps.loadedFor?.[tab+"-"+sid]) {
      try {
        const base="/api/admin/schools/"+sid;
        const [summary,library,transport,assets,activities]=await Promise.all([
          request(base+"/operations/summary"),request(base+"/library"),request(base+"/transport"),request(base+"/assets"),request(base+"/activities")
        ]);
        state.schoolOps={summary,library,transport:transport.records||[],assets:assets.assets||[],activities:activities.records||[],loadedFor:{...(state.schoolOps.loadedFor||{}),[tab+"-"+sid]:true}};
        render();
      } catch(error){state.error=error.message;render();}
    }
  }

  if(tab==="competencies" && user.role==="school_admin") {
    try {
      const schools=state.schools||[];
      const results=await Promise.all(schools.map(x=>request("/api/admin/schools/"+x.id+"/competencies")));
      state.cbcOutcomesBySchool=Object.fromEntries(schools.map((x,i)=>[x.id,results[i]]));
    } catch(error){state.error=error.message;}
  }
  if(tab==="interventions" && user.role==="school_admin") {
    try {
      const id=Number(state.schools?.[0]?.id||0);
      if(id){
        const [options,dashboard]=await Promise.all([
          request("/api/admin/schools/"+id+"/intervention-options"),
          request("/api/admin/schools/"+id+"/intervention-dashboard")
        ]);
        state.interventionOptions=options;
        state.interventionDashboard=dashboard;
        state.interventionPlans=dashboard.plans||[];
      }
    } catch(error){state.error=error.message;}
  }
  if(tab==="people" && user.role==="school_admin") {
    const sid=Number(state.schools?.[0]?.id||0);
    if(sid && state.schoolPeople.loadedFor!==sid) {
      try {
        const [classes,register]=await Promise.all([
          request("/api/admin/schools/"+sid+"/classes"),
          request("/api/admin/schools/"+sid+"/students?limit=500")
        ]);
        state.schoolPeople={classes,students:register.students||[],loadedFor:sid};
        render();
      } catch(error){state.error=error.message;render();}
    }
  }
  const classForm=document.querySelector("#school-class-form");
  if(classForm) classForm.addEventListener("submit",async event=>{
    event.preventDefault();const payload=Object.fromEntries(new FormData(classForm).entries()),sid=Number(state.schools?.[0]?.id||0);
    try{await request("/api/admin/schools/"+sid+"/classes",{method:"POST",body:JSON.stringify(payload)});state.schoolPeople.loadedFor=0;state.message="Class created.";render();}catch(error){state.error=error.message;render();}
  });
  const lookupStudent=document.querySelector("#lookup-student-account");
  if(lookupStudent)lookupStudent.addEventListener("click",async()=>{
    const email=document.querySelector("#school-admission-form [name=student_email]")?.value?.trim();
    const result=document.querySelector("#student-lookup-result"),sid=Number(state.schools?.[0]?.id||0);
    if(!email){if(result)result.textContent="Enter the learner's registered email first.";return;}
    try{const found=await request("/api/admin/schools/"+sid+"/student-accounts/lookup?email="+encodeURIComponent(email));document.querySelector("#admission-student-id").value=found.id;if(result)result.textContent=found.full_name+" · account verified · ID "+found.id;}catch(error){document.querySelector("#admission-student-id").value="";if(result)result.textContent=error.message;}
  });
  const admissionForm=document.querySelector("#school-admission-form");
  if(admissionForm) admissionForm.addEventListener("submit",async event=>{
    event.preventDefault();const d=Object.fromEntries(new FormData(admissionForm).entries()),sid=Number(state.schools?.[0]?.id||0);
    const payload={student_id:Number(d.student_id),class_id:Number(d.class_id),admission_number:d.admission_number,guardian_name:d.guardian_name,guardian_phone:d.guardian_phone,admission_date:d.admission_date||null,notes:d.notes};
    try{await request("/api/admin/schools/"+sid+"/admissions",{method:"POST",body:JSON.stringify(payload)});state.schoolPeople.loadedFor=0;state.message="Learner admitted and enrolled successfully.";render();}catch(error){state.error=error.message;render();}
  });
  document.querySelectorAll("[data-return-loan]").forEach(button=>button.addEventListener("click",async()=>{const sid=Number(state.schools?.[0]?.id||0);try{await request("/api/admin/schools/"+sid+"/library/loans/"+button.dataset.returnLoan+"/return",{method:"POST"});state.schoolOps.loadedFor={};state.message="Book return recorded.";render();}catch(error){state.error=error.message;render();}}));
  const loanForm=document.querySelector("#loan-form");
  if(loanForm)loanForm.addEventListener("submit",async event=>{event.preventDefault();const d=Object.fromEntries(new FormData(loanForm).entries()),sid=Number(state.schools?.[0]?.id||0);try{await request("/api/admin/schools/"+sid+"/library/"+Number(d.book_id)+"/loans",{method:"POST",body:JSON.stringify({student_id:Number(d.student_id),due_at:new Date(d.due_at).toISOString()})});state.schoolOps.loadedFor={};state.message="Book issued successfully.";render();}catch(error){state.error=error.message;render();}});
  const opsForm=document.querySelector("#ops-form");
  if(opsForm) opsForm.addEventListener("submit",async event=>{
    event.preventDefault();const d=new FormData(opsForm),payload=Object.fromEntries(d.entries()),sid=Number(state.schools?.[0]?.id||0);
    for(const key of ["copies_total","capacity","quantity","purchase_value","student_id"]) if(payload[key]!==undefined) payload[key]=payload[key]===""?null:Number(payload[key]);
    const endpoint={library:"library",transport:"transport",assets:"assets",activities:"activities"}[tab];
    try{await request("/api/admin/schools/"+sid+"/"+endpoint,{method:"POST",body:JSON.stringify(payload)});state.schoolOps.loadedFor={};state.message="School record saved successfully.";render();}catch(error){state.error=error.message;render();}
  });
  document.querySelectorAll("[data-role-user]").forEach((select) => select.addEventListener("change", async () => {
    try { await request("/api/admin/users/" + select.dataset.roleUser + "/role?role=" + encodeURIComponent(select.value), { method:"POST" }); state.message="User role updated."; await refresh(); tab="people"; render(); }
    catch(error) { state.error=error.message; render(); }
  }));
}

if (token && user) refresh(); else authView();
