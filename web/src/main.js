import "./style.css";

const API = (import.meta.env.DEV ? "http://localhost:8000" : window.location.origin).replace(/\/$/, "");
const root = document.querySelector("#app");
let token = localStorage.getItem("examprep_token") || "";
let user = JSON.parse(localStorage.getItem("examprep_user") || "null");
let tab = "dashboard";
let state = { stats: {}, teacherMyClasses: {classes:[],total_classes:0,total_students:0}, assignments: [], materials: [], users: [], courses: [], submissions: [], assignmentFiles: [], selectedAssignment: 0, practiceCourses: [], practiceQuestions: [], selectedCourse: 0, learningCourse: 0, learningLessons: [], lessonProgress: [], contentReview: null, schools: [], schoolClasses: {}, admissionsByClass: {}, schoolRegisterBySchool: {}, learnerProfile: null, learnerDocuments: [], learnerProfileHistory: [], interventionPlans: [], studentInterventionPlans: [], parentInterventionPlans: [], interventionOptions: [], interventionDashboard: null, financeSchoolId: 0, hrSchoolId: 0, hrStaff: [], hrCandidates: [], hrLeaves: [], hrSummary: null, hrAttendance: [], hrDate: new Date().toISOString().slice(0,10), payrollSchoolId: 0, payrollStaff: [], payrollSalaryProfiles: [], payrollRuns: [], payrollSelectedRun: null, myPayslips: [], financeOptions: [], financeCharges: [], financeLedger: null, financePaymentChannel: null, financeBankAccounts: [], financeBankReconciliation: [], financeWebhookEndpoints: [], financeWebhookEvents: [], financeWebhookSetup: null, studentFeeAccount: null, parentFeeAccounts: {}, attendanceClasses: [], attendanceClassId: 0, attendanceRoster: [], attendanceRecords: [], attendanceHistory: {}, classReport: null, reportClassId: 0, reportCard: null, reportCardComment: '', adminReportCards: [], parentReportCards: [], gradingScales: {}, academicTerms: {}, classTerms: [], analyticsData: null, analyticsSchoolId: 0, analyticsClassId: 0, analyticsExamId: 0, termReport: null, selectedTermId: 0, termReportCards: [], adminTermReportCards: [], parentTermReportCards: [], isTermReportCard: false, examClassId: 0, schoolExams: [], selectedExamId: 0, examPapers: [], selectedExamPaperId: 0, examMarkSheet: [], examResults: null, studentExams: [], studentExamResult: null, parentExams: [], parentExamResult: null, attendanceDate: new Date().toISOString().slice(0,10), parentStudents: [], parentStudentId: 0, parentPerformance: null, parentAttendance: [], parentAssignments: [], parentStudyPlan: null, studyPlan: null, teacherLiveSessions: [], studentLiveSessions: [], parentLiveSessions: [], timetable: [], timetableSubstitutions: [], calendarEvents: [], announcements: [], communicationThreads: [], selectedCommunicationThread: 0, communicationMessages: [], wellbeingCases: [], myWellbeingReports: [], cbcPortfolio: [], cbcParentPortfolios: {}, cbcOutcomesBySchool: {}, cbcOutcomes: [], cbcRoster: [], cbcAssessments: [], cbcClassId: 0, selectedWellbeingCase: 0, wellbeingDetail: null, quizResult: null, schoolOps:{summary:{},library:{books:[],loans:[]},transport:[],assets:[],activities:[]}, schoolPeople:{classes:[],students:[],loadedFor:0}, schoolFinanceOps:{summary:{},expenses:[],pledges:[],cashbook:{entries:[]}}, message: "", error: "" };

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
  if (mode === "student-login") {
    root.innerHTML = '<main class="auth-shell"><section class="auth-layout"><aside class="auth-aside"><a class="auth-brand" href="#" id="student-auth-home"><span class="brand-mark">EP</span><span>ExamPrep <b>Kenya</b></span></a><div class="auth-aside-copy"><p class="auth-kicker">STUDENT PORTAL</p><h2>Your school. Your admission number. Your learning space.</h2><p>Sign in using the official school name and the admission number issued by your school.</p></div><p class="auth-aside-foot">Secure school-based student access · ExamPrep Kenya</p></aside><section class="auth-card"><button class="link-button auth-back" id="student-auth-back">← Back to home</button><div class="auth-card-heading"><div class="brand-mark auth-mobile-mark">EP</div><p class="eyebrow">STUDENT SIGN IN</p><h1>Access your student portal</h1><p class="muted">Use your school name and admission number. Your admission number is also your password.</p></div><form id="student-auth-form"><label>School name<input name="school_name" required minlength="2" maxlength="200" autocomplete="organization" placeholder="Enter your official school name"></label><label>Admission number<input name="admission_number" required maxlength="40" autocomplete="username" placeholder="Enter your admission number"></label><button class="primary full auth-submit" id="student-auth-submit">Sign in to student portal →</button></form><p id="student-auth-error" class="form-error" role="alert"></p><button class="link-button auth-toggle" id="student-staff-login">Teacher, parent or administrator? Sign in here</button></section></section></main>';
    document.querySelector("#student-auth-home").addEventListener("click", e => { e.preventDefault(); authView("home"); });
    document.querySelector("#student-auth-back").addEventListener("click", () => authView("home"));
    document.querySelector("#student-staff-login").addEventListener("click", () => authView("login"));
    document.querySelector("#student-auth-form").addEventListener("submit", async event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const button = document.querySelector("#student-auth-submit");
      button.disabled = true; button.textContent = "Signing in…";
      document.querySelector("#student-auth-error").textContent = "";
      try {
        const result = await request("/api/auth/student-login", {method:"POST",body:JSON.stringify({school_name:form.get("school_name"),admission_number:form.get("admission_number")})});
        token = result.access_token; user = result.user;
        localStorage.setItem("examprep_token", token); localStorage.setItem("examprep_user", JSON.stringify(user));
        await refresh();
      } catch(error) { document.querySelector("#student-auth-error").textContent = error.message; }
      finally { button.disabled = false; button.textContent = "Sign in to student portal →"; }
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
  if (!register) { const studentButton = document.createElement("button"); studentButton.type = "button"; studentButton.className = "link-button auth-toggle"; studentButton.textContent = "Student? Sign in with school name and admission number"; studentButton.addEventListener("click", () => authView("student-login")); document.querySelector("#toggle-auth").after(studentButton); }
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
      if(user.must_change_password) render(); else await refresh();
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
      const [stats, assignments, materials, courses, attendanceClasses, teacherLiveSessions, teacherMyClasses] = await Promise.all([
        request("/api/teacher/dashboard"), request("/api/teacher/assignments"), request("/api/files?purpose=study_material"), request("/api/courses"), request("/api/teacher/classes"), request("/api/teacher/live-sessions"), request("/api/teacher/my-classes")
      ]);
      Object.assign(state, { stats, assignments, materials, practiceCourses: courses, attendanceClasses, teacherLiveSessions, teacherMyClasses });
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
  return '<div class="section-heading"><div><p class="eyebrow">YOUR SCHOOL</p><h2>'+esc(school.name)+'</h2><p>Manage your institution details and public-facing school identity.</p></div><span class="pill">'+(school.is_active?"Active":"Pending approval")+'</span></div><div class="school-branding-preview"><section class="school-home-hero"'+(school.cover_image_url?' style="--school-cover-image:url(&quot;'+esc(school.cover_image_url)+'&quot;)"':'')+'><div class="school-home-copy"><span class="school-home-kicker">SCHOOL MANAGEMENT PORTAL</span><div class="school-home-brand">'+(school.logo_url?'<img class="school-home-logo-image" src="'+esc(school.logo_url)+'" alt="'+esc(schoolName)+' logo">' : '<span class="school-home-logo">'+esc(initials)+'</span>')+'<div><h2>'+esc(schoolName)+'</h2><p>'+esc(school.county || "County not set")+' · '+esc(school.code || "School code pending")+'</p></div></div><h1>Welcome to your<br><span>school workspace.</span></h1><p class="school-home-lead">Your school’s day-to-day management, learning activities and administration — together in one organised space.</p><div class="school-home-meta"><span class="school-status-dot"></span>'+esc(status)+'<span class="school-home-separator">·</span><span>'+esc(new Date().toLocaleDateString("en-KE",{weekday:"long",day:"numeric",month:"long",year:"numeric"}))+'</span></div><div class="school-home-hero-actions"><button class="school-home-primary" data-tab="people">Manage learners <span aria-hidden="true">→</span></button><button class="school-home-secondary" data-tab="school-profile">View school profile</button></div></div><div class="school-home-photo" role="img" aria-label="School learning environment"><div class="school-photo-caption"><span>YOUR SCHOOL</span><b>Building brighter futures</b></div></div></section>'+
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
    const assignedClasses = state.teacherMyClasses?.classes || [];
    const assignedClassRows = assignedClasses.map(item => '<div class="dashboard-task"><span class="dashboard-task-mark">▦</span><div><b>' + esc(item.class_name) + (item.stream ? ' · ' + esc(item.stream) : '') + '</b><small>' + esc(item.school_name) + ' · ' + esc((item.subjects || []).join(", ")) + ' · ' + Number(item.student_count || 0) + ' learners</small></div><button class="secondary" data-tab="teaching">Open</button></div>').join("");
    focus = '<section class="dashboard-focus"><div class="dashboard-section-title"><div><span class="eyebrow">YOUR TEACHING LOAD</span><h2>Assigned classes</h2><p>' + Number(state.teacherMyClasses?.total_classes || 0) + ' classes · ' + Number(state.teacherMyClasses?.total_students || 0) + ' learners across your active assignments.</p></div><button class="link-button" data-tab="teaching">Teaching workspace →</button></div>' + (assignedClassRows || '<div class="dashboard-empty"><span>▦</span><div><b>No classes assigned yet</b><p>Ask your school administrator to assign your classes and subjects.</p></div></div>') + '<div class="dashboard-tip"><span>✦</span><div><b>Make time for feedback</b><p>Review submissions awaiting grading and give learners clear next steps.</p></div><button class="secondary" data-tab="assignments">Review work</button></div></section>';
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
  const teacherProvisionForm='<section class="panel create-panel"><h3>Add a teacher account</h3><p class="muted">Create the teacher’s ExamPrep login and assign their first class and subject. The temporary password is shown once after creation.</p><form id="school-teacher-provision-form"><div class="question-option-grid"><label>Teacher full name<input name="full_name" required minlength="2" maxlength="160"></label><label>Official email<input name="email" type="email" required maxlength="254"></label><label>Phone number<input name="phone" type="tel" maxlength="32"></label><label>Staff number<input name="staff_number" maxlength="40"></label><label>First class<select name="class_id" required><option value="">Choose class</option>'+classOptions+'</select></label><label>Subject<input name="subject" required maxlength="120" placeholder="Mathematics"></label><label>Job title<input name="job_title" value="Teacher" maxlength="120"></label><label>Department<input name="department" value="Teaching" maxlength="100"></label></div><button class="primary" '+(classes.length?"":"disabled")+'>Create teacher login</button></form>'+(state.teacherCreated?'<div class="notice success" role="status"><b>'+(state.teacherCreated.account_created?"Teacher account created":"Existing teacher account linked")+'</b><p>'+esc(state.teacherCreated.full_name)+' · '+esc(state.teacherCreated.email)+'</p>'+(state.teacherCreated.account_created?'<p>Temporary password: <code>'+esc(state.teacherCreated.temporary_password)+'</code></p><p class="tiny">Share this password privately. It will no longer be shown after you dismiss this message. The teacher must change it at first sign-in.</p><button type="button" class="secondary" id="copy-teacher-temp-password">Copy temporary password</button>':'<p class="tiny">The teacher keeps their existing ExamPrep password and can sign in immediately.</p>')+' <button type="button" class="link-button" id="dismiss-teacher-temp-password">Dismiss</button></div>':'')+'</section>';
  return '<div class="section-heading"><h2>Students, classes & admissions</h2><p>Manage this school’s class register, admissions and learner placement. Learners must register for ExamPrep first. Find their account by email, then complete admission and class placement.</p></div><div class="stats-grid"><article class="stat-card"><span>Classes / streams</span><b>'+classes.length+'</b></article><article class="stat-card"><span>Admitted learners</span><b>'+students.length+'</b></article><article class="stat-card"><span>Active learners</span><b>'+students.filter(x=>x.status==="active").length+'</b></article></div>'+teacherProvisionForm+'<form id="school-class-form" class="panel create-panel"><h3>Create class or stream</h3><div class="question-option-grid"><label>Class / grade / form<input name="name" required placeholder="Grade 7 or Form 1"></label><label>Level / curriculum<input name="level" placeholder="Junior Secondary / CBC"></label><label>Stream<input name="stream" placeholder="East, West, A"></label><label>Academic year<input name="academic_year" required value="'+new Date().getFullYear()+'"></label></div><button class="primary">Create class</button></form><form id="school-admission-form" class="panel create-panel"><h3>Admit an existing student account</h3><p class="muted">The learner must already have a student account. Admission and class enrolment are saved together.</p><div class="question-option-grid"><label>Student account ID<input name="student_id" type="number" min="1" required></label><label>Admission number<input name="admission_number" required maxlength="40"></label><label>Class / stream<select name="class_id" required><option value="">Select class</option>'+classOptions+'</select></label><label>Admission date<input name="admission_date" type="date" value="'+new Date().toISOString().slice(0,10)+'"></label><label>Parent / guardian name<input name="guardian_name"></label><label>Parent / guardian phone<input name="guardian_phone" type="tel"></label></div><label>Notes<textarea name="notes" rows="2"></textarea></label><button class="primary" '+(classes.length?"":"disabled")+'>Complete admission</button></form><section class="panel"><div class="panel-heading"><h3>Class register</h3><span>'+classes.length+' classes</span></div>'+(classes.length?'<div class="table-wrap"><table><thead><tr><th>Class</th><th>Level</th><th>Stream</th><th>Year</th><th>Learners</th><th>Teachers</th></tr></thead><tbody>'+classes.map(c=>'<tr><td>'+esc(c.name)+'</td><td>'+esc(c.level)+'</td><td>'+esc(c.stream)+'</td><td>'+esc(c.academic_year)+'</td><td>'+c.students+'</td><td>'+c.teachers+'</td></tr>').join("")+'</tbody></table></div>':'<div class="empty">Create your first class or stream.</div>')+'</section><section class="panel"><div class="panel-heading"><h3>Student admission register</h3><span>'+students.length+' records</span></div>'+(students.length?'<div class="table-wrap"><table><thead><tr><th>Learner</th><th>Admission no.</th><th>Class</th><th>Guardian</th><th>Status</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'<div class="empty">No learners have been admitted to this school yet.</div>')+'</section>';
}

function render() {
  if (!token || !user) return authView();
  if (user.must_change_password) {
    root.innerHTML = '<main class="auth-shell"><section class="auth-layout"><aside class="auth-aside"><div class="brand-mark">EP</div><h2>Secure your teacher account.</h2><p>Your school created this account. Set a private password before opening your workspace.</p></aside><section class="auth-card"><p class="eyebrow">FIRST SIGN-IN SECURITY</p><h1>Change your temporary password</h1><p class="muted">Choose a new password of at least 10 characters. Your teacher workspace stays locked until you complete this step.</p><form id="first-password-form"><label>Temporary password<input name="current_password" type="password" required autocomplete="current-password"></label><label>New password<input name="new_password" type="password" minlength="10" required autocomplete="new-password"></label><label>Confirm new password<input name="confirm_password" type="password" minlength="10" required autocomplete="new-password"></label><button class="primary full">Save new password</button></form><p id="first-password-error" class="form-error"></p><button class="link-button" id="first-password-logout">Sign out</button></section></section></main>';
    document.querySelector("#first-password-form").addEventListener("submit", async event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const next = String(data.get("new_password") || "");
      if (next !== String(data.get("confirm_password") || "")) {
        document.querySelector("#first-password-error").textContent = "The new passwords do not match.";
        return;
      }
      const button = event.currentTarget.querySelector("button");
      button.disabled = true; button.textContent = "Updating password...";
      try {
        await request("/api/auth/change-password", {method:"POST",body:JSON.stringify({
          current_password:String(data.get("current_password")||""),new_password:next
        })});
        user.must_change_password = false;
        localStorage.setItem("examprep_user", JSON.stringify(user));
        state.message = "Password changed. Your teacher workspace is now unlocked.";
        await refresh();
      } catch(error) {
        document.querySelector("#first-password-error").textContent = error.message;
        button.disabled = false; button.textContent = "Save new password";
      }
    });
    document.querySelector("#first-password-logout").addEventListener("click", () => {
      token=""; user=null; localStorage.removeItem("examprep_token"); localStorage.removeItem("examprep_user"); authView();
    });
    return;
  }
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
  const teacherProvisionFormEl=document.querySelector("#school-teacher-provision-form");
  if(teacherProvisionFormEl)teacherProvisionFormEl.addEventListener("submit",async event=>{
    event.preventDefault();
    const payload=Object.fromEntries(new FormData(teacherProvisionFormEl).entries());
    payload.class_id=Number(payload.class_id);
    try{
      state.teacherCreated=await request("/api/admin/schools/"+Number(state.schools?.[0]?.id||0)+"/teachers",{method:"POST",body:JSON.stringify(payload)});
      state.message="Teacher account created and assigned to the selected class.";
      render();
    }catch(error){state.error=error.message;render();}
  });
  const copyTeacherPassword=document.querySelector("#copy-teacher-temp-password");
  if(copyTeacherPassword)copyTeacherPassword.addEventListener("click",async()=>{
    try{await navigator.clipboard.writeText(state.teacherCreated?.temporary_password||"");state.message="Temporary password copied.";render();}
    catch(error){state.error="Could not copy automatically. Select and copy the password shown above.";render();}
  });
  const dismissTeacherPassword=document.querySelector("#dismiss-teacher-temp-password");
  if(dismissTeacherPassword)dismissTeacherPassword.addEventListener("click",()=>{state.teacherCreated=null;render();});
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

if (token && user) { if (user.must_change_password) render(); else refresh(); } else authView();
