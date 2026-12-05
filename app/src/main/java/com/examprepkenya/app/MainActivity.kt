package com.examprepkenya.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

private val BrandBlue = Color(0xFF164E63)
private val BrandGreen = Color(0xFF0F766E)
private val PageBackground = Color(0xFFF4F7FA)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            MaterialTheme(
                colorScheme = lightColorScheme(
                    primary = BrandBlue,
                    secondary = BrandGreen,
                    background = PageBackground,
                    surface = Color.White
                )
            ) {
                ExamPrepApp()
            }
        }
    }
}

@Composable
fun ExamPrepApp() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val preferences = remember {
        context.getSharedPreferences("examprep_session", 0)
    }

    var token by remember {
        mutableStateOf(preferences.getString("token", null))
    }
    var user by remember {
        mutableStateOf(
            preferences.getString("user", null)?.let {
                try { JSONObject(it) } catch (_: Exception) { null }
            }
        )
    }

    var screen by remember { mutableStateOf("Home") }
    var selectedCategory by remember { mutableStateOf("") }
    var selectedSubject by remember { mutableStateOf("") }
    var selectedCourse by remember { mutableStateOf<JSONObject?>(null) }

    val scope = rememberCoroutineScope()

    if (token == null || user == null) {
        AuthScreen(
            onAuthenticated = { result ->
                token = result.optString("access_token")
                user = result.optJSONObject("user")
                preferences.edit()
                    .putString("token", token)
                    .putString("user", user.toString())
                    .apply()
            }
        )
        return
    }

    Scaffold(
        containerColor = PageBackground,
        bottomBar = {
            NavigationBar(containerColor = Color.White) {
                listOf("Home", "Explore", "Profile").forEach { item ->
                    NavigationBarItem(
                        selected = screen == item,
                        onClick = {
                            screen = item
                            selectedCategory = ""
                            selectedSubject = ""
                            selectedCourse = null
                        },
                        icon = {
                            Text(
                                when (item) {
                                    "Home" -> "⌂"
                                    "Explore" -> "▤"
                                    else -> "●"
                                },
                                fontSize = 21.sp
                            )
                        },
                        label = { Text(item) }
                    )
                }
            }
        }
    ) { padding ->
        Box(
            Modifier.fillMaxSize().padding(padding)
        ) {
            when (screen) {
                "Home" -> DashboardScreen(
                    token = token!!,
                    user = user!!,
                    onExplore = { screen = "Explore" }
                )
                "Explore" -> ExploreScreen(
                    token = token!!,
                    category = selectedCategory,
                    subject = selectedSubject,
                    course = selectedCourse,
                    onCategory = {
                        selectedCategory = it
                        selectedSubject = ""
                        selectedCourse = null
                    },
                    onSubject = { selectedSubject = it },
                    onCourse = { selectedCourse = it },
                    onBack = {
                        when {
                            selectedCourse != null -> selectedCourse = null
                            selectedSubject.isNotEmpty() -> selectedSubject = ""
                            selectedCategory.isNotEmpty() -> selectedCategory = ""
                        }
                    }
                )
                else -> ProfileScreen(
                    user = user!!,
                    onLogout = {
                        preferences.edit().clear().apply()
                        token = null
                        user = null
                        screen = "Home"
                    }
                )
            }
        }
    }
}

@Composable
fun AuthScreen(onAuthenticated: (JSONObject) -> Unit) {
    var register by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var phone by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var role by remember { mutableStateOf("student") }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }

    val scope = rememberCoroutineScope()

    Column(
        Modifier.fillMaxSize().padding(24.dp),
        verticalArrangement = Arrangement.Center
    ) {
        Text(
            "ExamPrep Kenya",
            fontSize = 30.sp,
            fontWeight = FontWeight.Bold,
            color = BrandBlue
        )
        Text(
            "Learn. Practise. Pass.",
            color = Color.Gray
        )
        Spacer(Modifier.height(26.dp))

        Text(
            if (register) "Create your account" else "Welcome back",
            fontSize = 22.sp,
            fontWeight = FontWeight.Bold
        )
        Spacer(Modifier.height(12.dp))

        if (register) {
            OutlinedTextField(
                name, { name = it },
                label = { Text("Full name") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true
            )
            Spacer(Modifier.height(8.dp))
        }

        OutlinedTextField(
            email, { email = it },
            label = { Text("Email address") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )
        Spacer(Modifier.height(8.dp))

        if (register) {
            OutlinedTextField(
                phone, { phone = it },
                label = { Text("Phone number (optional)") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true
            )
            Spacer(Modifier.height(8.dp))

            Text("Account type")
            Row(verticalAlignment = Alignment.CenterVertically) {
                RadioButton(
                    selected = role == "student",
                    onClick = { role = "student" }
                )
                Text("Student")
                Spacer(Modifier.width(12.dp))
                RadioButton(
                    selected = role == "parent",
                    onClick = { role = "parent" }
                )
                Text("Parent")
            }
        }

        OutlinedTextField(
            password, { password = it },
            label = { Text("Password") },
            visualTransformation = PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth(),
            singleLine = true
        )

        if (error.isNotBlank()) {
            Spacer(Modifier.height(8.dp))
            Text(error, color = MaterialTheme.colorScheme.error)
        }

        Spacer(Modifier.height(16.dp))

        Button(
            onClick = {
                error = ""
                loading = true
                scope.launch {
                    try {
                        val result = if (register) {
                            ExamApi.register(
                                name, email, phone, password, role
                            )
                        } else {
                            ExamApi.login(email, password)
                        }
                        onAuthenticated(result)
                    } catch (e: Exception) {
                        error = e.message ?: "Unable to connect to server"
                    } finally {
                        loading = false
                    }
                }
            },
            enabled = !loading &&
                email.isNotBlank() &&
                password.length >= 8 &&
                (!register || name.length >= 2),
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(
                if (loading) "Please wait..."
                else if (register) "Create account" else "Sign in"
            )
        }

        TextButton(
            onClick = {
                register = !register
                error = ""
            },
            modifier = Modifier.align(Alignment.CenterHorizontally)
        ) {
            Text(
                if (register) "Already registered? Sign in"
                else "New here? Create an account"
            )
        }

        Text(
            "Teacher and administrator accounts are created by an administrator.",
            fontSize = 12.sp,
            color = Color.Gray
        )
    }
}

@Composable
fun DashboardScreen(
    token: String,
    user: JSONObject,
    onExplore: () -> Unit
) {
    val role = user.optString("role", "student")
    val scope = rememberCoroutineScope()
    var stats by remember { mutableStateOf(JSONObject()) }
    var plans by remember { mutableStateOf(JSONArray()) }
    var adminCourses by remember { mutableStateOf(JSONArray()) }
    var selectedAdminCourseId by remember { mutableStateOf(0) }
    var newCourseCategory by remember { mutableStateOf("KCSE") }
    var newCourseSubject by remember { mutableStateOf("") }
    var newCourseTitle by remember { mutableStateOf("") }
    var newCourseDescription by remember { mutableStateOf("") }
    var newLessonTitle by remember { mutableStateOf("") }
    var newLessonBody by remember { mutableStateOf("") }
    var lastLessonId by remember { mutableStateOf(0) }
    var questionPrompt by remember { mutableStateOf("") }
    var optionA by remember { mutableStateOf("") }
    var optionB by remember { mutableStateOf("") }
    var optionC by remember { mutableStateOf("") }
    var optionD by remember { mutableStateOf("") }
    var correctAnswer by remember { mutableStateOf("A") }
    var questionExplanation by remember { mutableStateOf("") }
    var lastQuestionId by remember { mutableStateOf(0) }
    var assignments by remember { mutableStateOf(JSONArray()) }
    var submissions by remember { mutableStateOf(JSONArray()) }
    var selectedAssignmentId by remember { mutableStateOf(0) }
    var students by remember { mutableStateOf(JSONArray()) }
    var adminUsers by remember { mutableStateOf(JSONArray()) }
    var parentIdInput by remember { mutableStateOf("") }
    var studentIdInput by remember { mutableStateOf("") }
    var performance by remember { mutableStateOf<JSONObject?>(null) }
    var subscription by remember { mutableStateOf(JSONObject()) }
    var phone by remember { mutableStateOf(user.optString("phone")) }
    var paymentId by remember { mutableStateOf(0) }
    var message by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(true) }
    var assignmentTitle by remember { mutableStateOf("") }
    var assignmentInstructions by remember { mutableStateOf("") }

    suspend fun reload() {
        loading = true
        error = ""
        try {
            when (role) {
                "administrator" -> {
                    stats = ExamApi.adminOverview(token)
                    plans = ExamApi.adminSubscriptionPlans(token)
                    adminUsers = ExamApi.adminUsers(token)
                    adminCourses = ExamApi.adminCourses(token)
                    assignments = ExamApi.teacherAssignments(token)
                }
                "teacher" -> {
                    stats = ExamApi.teacherDashboard(token)
                    assignments = ExamApi.teacherAssignments(token)
                }
                "parent" -> students = ExamApi.parentStudents(token)
                else -> {
                    stats = ExamApi.studentDashboard(token)
                    subscription = ExamApi.mySubscription(token)
                    plans = ExamApi.subscriptionPlans()
                    assignments = ExamApi.studentAssignments(token)
                }
            }
        } catch (e: Exception) {
            error = e.message ?: "Unable to load dashboard"
        } finally {
            loading = false
        }
    }

    LaunchedEffect(token, role) { reload() }

    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(18.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        item {
            Text("ExamPrep Kenya", fontSize = 26.sp, fontWeight = FontWeight.Bold, color = BrandBlue)
            Text("${role.replaceFirstChar { it.uppercase() }} dashboard · ${user.optString("full_name")}", color = Color.Gray)
        }
        if (loading) item { LinearProgressIndicator(Modifier.fillMaxWidth()) }
        if (error.isNotBlank()) item { Text(error, color = MaterialTheme.colorScheme.error) }
        when (role) {
            "administrator" -> {
                item {
                    Text("Platform overview", fontSize = 19.sp, fontWeight = FontWeight.Bold)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("Users" to "users", "Courses" to "courses", "Lessons" to "lessons", "Questions" to "questions").forEach { pair ->
                            Card(Modifier.weight(1f)) {
                                Column(Modifier.padding(10.dp)) {
                                    Text(stats.optInt(pair.second).toString(), fontSize = 20.sp, fontWeight = FontWeight.Bold)
                                    Text(pair.first, fontSize = 11.sp, color = Color.Gray)
                                }
                            }
                        }
                    }
                }
                item { Text("Course management", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Create a course", fontWeight = FontWeight.Bold)
                            OutlinedTextField(newCourseCategory, { newCourseCategory = it }, label = { Text("Category (e.g. KCSE)") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(newCourseSubject, { newCourseSubject = it }, label = { Text("Subject (must match catalogue)") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(newCourseTitle, { newCourseTitle = it }, label = { Text("Course title") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(newCourseDescription, { newCourseDescription = it }, label = { Text("Description") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                            Button(onClick = {
                                if (newCourseSubject.isBlank() || newCourseTitle.isBlank()) message = "Enter the course subject and title."
                                else scope.launch {
                                    try {
                                        ExamApi.createCourse(token, newCourseCategory.trim(), newCourseSubject.trim(), newCourseTitle.trim(), newCourseDescription.trim())
                                        newCourseTitle = ""; newCourseDescription = ""
                                        adminCourses = ExamApi.adminCourses(token)
                                        message = "Course created. Add lessons, then publish it."
                                    } catch (e: Exception) { message = e.message ?: "Could not create course; check category and subject spelling." }
                                }
                            }) { Text("Create course") }
                        }
                    }
                }
                items(adminCourses.length()) { index ->
                    val courseItem = adminCourses.optJSONObject(index) ?: JSONObject()
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text(courseItem.optString("title"), fontWeight = FontWeight.Bold)
                            Text("${courseItem.optString("category")} · ${courseItem.optString("subject")} · ${courseItem.optInt("lessons")} lessons", color = Color.Gray)
                            Text(if (courseItem.optBoolean("is_published")) "Published" else "Draft", color = BrandGreen)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                TextButton(onClick = { selectedAdminCourseId = courseItem.optInt("id") }) { Text("Add lesson") }
                                if (!courseItem.optBoolean("is_published")) TextButton(onClick = {
                                    scope.launch {
                                        try {
                                            ExamApi.publishCourse(token, courseItem.optInt("id"))
                                            adminCourses = ExamApi.adminCourses(token)
                                            message = "Course published."
                                        } catch (e: Exception) { message = e.message ?: "Could not publish course" }
                                    }
                                }) { Text("Publish course") }
                            }
                        }
                    }
                }
                if (selectedAdminCourseId > 0) item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Add lesson to course #$selectedAdminCourseId", fontWeight = FontWeight.Bold)
                            OutlinedTextField(newLessonTitle, { newLessonTitle = it }, label = { Text("Lesson title") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(newLessonBody, { newLessonBody = it }, label = { Text("Lesson notes / content") }, modifier = Modifier.fillMaxWidth(), minLines = 4)
                            Button(onClick = {
                                if (newLessonTitle.isBlank()) message = "Enter a lesson title."
                                else scope.launch {
                                    try {
                                        val created = ExamApi.createLesson(token, selectedAdminCourseId, newLessonTitle, newLessonBody)
                                        lastLessonId = created.optInt("id")
                                        newLessonTitle = ""; newLessonBody = ""
                                        adminCourses = ExamApi.adminCourses(token)
                                        message = "Lesson created as a draft. Publish it after the course is published."
                                    } catch (e: Exception) { message = e.message ?: "Could not create lesson" }
                                }
                            }) { Text("Create lesson") }
                            if (lastLessonId > 0) {
                                Text("New lesson ID: $lastLessonId", color = Color.Gray, fontSize = 12.sp)
                                Button(onClick = {
                                    scope.launch {
                                        try {
                                            ExamApi.publishLesson(token, lastLessonId)
                                            message = "Lesson published."
                                        } catch (e: Exception) { message = e.message ?: "Publish the course first, then publish the lesson." }
                                    }
                                }) { Text("Publish new lesson") }
                            }
                            FileLibrarySection(token, "study_material", courseId = selectedAdminCourseId)
                            Divider()
                            Text("Add a multiple-choice question", fontWeight = FontWeight.Bold)
                            OutlinedTextField(questionPrompt, { questionPrompt = it }, label = { Text("Question") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                            OutlinedTextField(optionA, { optionA = it }, label = { Text("Option A") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(optionB, { optionB = it }, label = { Text("Option B") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(optionC, { optionC = it }, label = { Text("Option C") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(optionD, { optionD = it }, label = { Text("Option D") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(correctAnswer, { correctAnswer = it.uppercase().take(1) }, label = { Text("Correct answer: A, B, C or D") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
                            OutlinedTextField(questionExplanation, { questionExplanation = it }, label = { Text("Explanation") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                            Button(onClick = {
                                if (questionPrompt.isBlank() || listOf(optionA, optionB, optionC, optionD).any { it.isBlank() } || correctAnswer !in listOf("A", "B", "C", "D")) {
                                    message = "Complete the question, all four options and a correct answer."
                                } else scope.launch {
                                    try {
                                        val created = ExamApi.createQuestion(token, selectedAdminCourseId, questionPrompt, optionA, optionB, optionC, optionD, correctAnswer, questionExplanation)
                                        lastQuestionId = created.optInt("id")
                                        questionPrompt = ""; optionA = ""; optionB = ""; optionC = ""; optionD = ""; questionExplanation = ""; correctAnswer = "A"
                                        message = "Question created as a draft."
                                    } catch (e: Exception) { message = e.message ?: "Could not create question" }
                                }
                            }) { Text("Create question") }
                            if (lastQuestionId > 0) Button(onClick = {
                                scope.launch {
                                    try {
                                        ExamApi.publishQuestion(token, lastQuestionId)
                                        message = "Question published."
                                    } catch (e: Exception) { message = e.message ?: "Publish the course first, then publish the question." }
                                }
                            }) { Text("Publish new question") }
                        }
                    }
                }
                item { Text("Assignment management", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Create an assignment", fontWeight = FontWeight.Bold)
                            OutlinedTextField(assignmentTitle, { assignmentTitle = it }, label = { Text("Assignment title") }, modifier = Modifier.fillMaxWidth())
                            OutlinedTextField(assignmentInstructions, { assignmentInstructions = it }, label = { Text("Instructions") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                            Button(onClick = {
                                if (assignmentTitle.isBlank()) message = "Enter an assignment title."
                                else scope.launch {
                                    try {
                                        ExamApi.createAssignment(token, assignmentTitle, assignmentInstructions)
                                        assignmentTitle = ""; assignmentInstructions = ""
                                        assignments = ExamApi.teacherAssignments(token)
                                        message = "Assignment created."
                                    } catch (e: Exception) { message = e.message ?: "Could not create assignment" }
                                }
                            }) { Text("Create assignment") }
                        }
                    }
                }
                items(assignments.length()) { index ->
                    val assignment = assignments.optJSONObject(index) ?: JSONObject()
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text(assignment.optString("title"), fontWeight = FontWeight.Bold)
                            Text("Submissions: ${assignment.optInt("submissions")}", color = Color.Gray)
                            FileLibrarySection(token, "assignment_attachment", assignmentId = assignment.optInt("id"))
                        }
                    }
                }
                item { Text("Subscription pricing (KES)", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                items(plans.length()) { index ->
                    val plan = plans.optJSONObject(index) ?: JSONObject()
                    var price by remember(plan.optInt("id")) { mutableStateOf(plan.optInt("price_kes").takeIf { it > 0 }?.toString() ?: "") }
                    var active by remember(plan.optInt("id")) { mutableStateOf(plan.optBoolean("is_active")) }
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("${plan.optString("name")} · ${plan.optInt("duration_days")} days", fontWeight = FontWeight.Bold)
                            OutlinedTextField(value = price, onValueChange = { price = it.filter(Char::isDigit) }, label = { Text("Price in KES") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text("Available for students", modifier = Modifier.weight(1f))
                                Switch(checked = active, onCheckedChange = { active = it })
                            }
                            Button(onClick = {
                                val amount = price.toIntOrNull()
                                if (amount == null || amount <= 0) message = "Enter a valid price for ${plan.optString("name")}."
                                else scope.launch {
                                    try {
                                        ExamApi.updateSubscriptionPlan(token, plan.optInt("id"), amount, active)
                                        message = "${plan.optString("name")} plan saved."
                                        plans = ExamApi.adminSubscriptionPlans(token)
                                    } catch (e: Exception) { message = e.message ?: "Could not save plan" }
                                }
                            }) { Text("Save plan") }
                        }
                    }
                }
                item { Text("Set the three prices here. Plans remain unavailable to students until enabled.", color = Color.Gray, fontSize = 12.sp) }
                item { Text("Parent–student linking", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(parentIdInput, { parentIdInput = it.filter(Char::isDigit) }, label = { Text("Parent account ID") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(studentIdInput, { studentIdInput = it.filter(Char::isDigit) }, label = { Text("Student account ID") }, modifier = Modifier.fillMaxWidth())
                        Button(onClick = {
                            val parentId = parentIdInput.toIntOrNull()
                            val studentId = studentIdInput.toIntOrNull()
                            if (parentId == null || studentId == null) message = "Enter both account IDs."
                            else scope.launch {
                                try {
                                    ExamApi.linkParentStudent(token, parentId, studentId)
                                    message = "Parent and student linked."
                                    parentIdInput = ""; studentIdInput = ""
                                } catch (e: Exception) { message = e.message ?: "Could not link accounts" }
                            }
                        }) { Text("Link parent to student") }
                        Text("Use the account IDs shown in the user list below. The backend checks that the roles are parent and student.", color = Color.Gray, fontSize = 12.sp)
                    }
                }
                item { Text("User accounts", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                items(adminUsers.length()) { index ->
                    val account = adminUsers.optJSONObject(index) ?: JSONObject()
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text(account.optString("full_name"), fontWeight = FontWeight.Bold)
                            Text("ID ${account.optInt("id")} · ${account.optString("email")} · ${account.optString("role")}", color = Color.Gray)
                            Text(if (account.optBoolean("is_active", true)) "Active" else "Disabled", color = if (account.optBoolean("is_active", true)) BrandGreen else MaterialTheme.colorScheme.error)
                            TextButton(onClick = {
                                scope.launch {
                                    try {
                                        ExamApi.setUserActive(token, account.optInt("id"), !account.optBoolean("is_active", true))
                                        adminUsers = ExamApi.adminUsers(token)
                                        message = "Account status updated."
                                    } catch (e: Exception) { message = e.message ?: "Could not update account" }
                                }
                            }) { Text(if (account.optBoolean("is_active", true)) "Disable account" else "Enable account") }
                            if (account.optString("role") == "student") {
                                TextButton(onClick = {
                                    scope.launch {
                                        try {
                                            ExamApi.setUserRole(token, account.optInt("id"), "teacher")
                                            adminUsers = ExamApi.adminUsers(token)
                                            message = "Teacher role assigned."
                                        } catch (e: Exception) { message = e.message ?: "Could not update role" }
                                    }
                                }) { Text("Promote to teacher") }
                            }
                        }
                    }
                }
            }
            "teacher" -> {
                item { Text("Teaching overview", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                item { FileLibrarySection(token, "study_material") }
                item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text("Assignments: ${stats.optInt("assignments")}")
                            Text("Submissions: ${stats.optInt("submissions")}")
                            Text("Pending grading: ${stats.optInt("pending_grading")}")
                        }
                    }
                }
                item { Text("Create an assignment", fontSize = 18.sp, fontWeight = FontWeight.Bold) }
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(assignmentTitle, { assignmentTitle = it }, label = { Text("Assignment title") }, modifier = Modifier.fillMaxWidth())
                        OutlinedTextField(assignmentInstructions, { assignmentInstructions = it }, label = { Text("Instructions") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                        Button(onClick = {
                            if (assignmentTitle.isBlank()) message = "Enter an assignment title."
                            else scope.launch {
                                try {
                                    ExamApi.createAssignment(token, assignmentTitle, assignmentInstructions)
                                    assignmentTitle = ""; assignmentInstructions = ""
                                    assignments = ExamApi.teacherAssignments(token)
                                    message = "Assignment created."
                                } catch (e: Exception) { message = e.message ?: "Could not create assignment" }
                            }
                        }) { Text("Create assignment") }
                    }
                }
                items(assignments.length()) { index ->
                    val item = assignments.optJSONObject(index) ?: JSONObject()
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp)) {
                            Text(item.optString("title"), fontWeight = FontWeight.Bold)
                            Text("Submissions: ${item.optInt("submissions")}", color = Color.Gray)
                            TextButton(onClick = {
                                scope.launch {
                                    try {
                                        selectedAssignmentId = item.optInt("id")
                                        submissions = ExamApi.assignmentSubmissions(token, selectedAssignmentId)
                                    } catch (e: Exception) { message = e.message ?: "Could not load submissions" }
                                }
                            }) { Text("Review submissions") }
                            FileLibrarySection(token, "assignment_attachment", assignmentId = item.optInt("id"))
                        }
                    }
                }
                if (selectedAssignmentId > 0) item { Text("Assignment submissions", fontSize = 18.sp, fontWeight = FontWeight.Bold) }
                items(submissions.length()) { index ->
                    val submission = submissions.optJSONObject(index) ?: JSONObject()
                    var grade by remember(submission.optInt("id")) { mutableStateOf(submission.opt("score")?.toString()?.takeUnless { it == "null" } ?: "") }
                    var feedback by remember(submission.optInt("id")) { mutableStateOf(submission.optString("feedback")) }
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(submission.optString("student_name"), fontWeight = FontWeight.Bold)
                            Text(submission.optString("response"))
                            OutlinedTextField(grade, { grade = it.filter(Char::isDigit).take(3) }, label = { Text("Score (0–100)") }, singleLine = true)
                            OutlinedTextField(feedback, { feedback = it }, label = { Text("Feedback") }, modifier = Modifier.fillMaxWidth())
                            Button(onClick = {
                                val score = grade.toIntOrNull()
                                if (score == null || score !in 0..100) message = "Enter a score from 0 to 100."
                                else scope.launch {
                                    try {
                                        ExamApi.gradeSubmission(token, submission.optInt("id"), score, feedback)
                                        message = "Submission graded."
                                    } catch (e: Exception) { message = e.message ?: "Could not grade submission" }
                                }
                            }) { Text("Save grade") }
                        }
                    }
                }
            }
            "parent" -> {
                item { Text("Linked students", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                items(students.length()) { index ->
                    val child = students.optJSONObject(index) ?: JSONObject()
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(child.optString("full_name"), fontWeight = FontWeight.Bold)
                            Text(child.optString("email"), color = Color.Gray)
                            Button(onClick = {
                                scope.launch {
                                    try { performance = ExamApi.parentPerformance(token, child.optInt("id")) }
                                    catch (e: Exception) { message = e.message ?: "Could not load performance" }
                                }
                            }) { Text("View performance") }
                        }
                    }
                }
                performance?.let { result ->
                    item {
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(14.dp)) {
                                Text("Student performance", fontWeight = FontWeight.Bold)
                                Text("Completed lessons: ${result.optInt("completed_lessons")}")
                                Text("Quiz attempts: ${result.optInt("quiz_attempts")}")
                                Text("Average: ${result.optDouble("average_percentage").toInt()}%")
                            }
                        }
                    }
                }
                if (!loading && students.length() == 0) item { Text("No students have been linked to this parent account yet.", color = Color.Gray) }
            }
            else -> {
                item {
                    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = BrandBlue)) {
                        Column(Modifier.padding(18.dp)) {
                            Text("YOUR LEARNING JOURNEY", color = Color(0xFFBFE8E7), fontWeight = FontWeight.Bold)
                            Text("Prepare with confidence.", color = Color.White, fontSize = 23.sp, fontWeight = FontWeight.Bold)
                            Text("Explore courses, study lessons and practise for your examinations.", color = Color.White)
                            Spacer(Modifier.height(10.dp))
                            Button(onClick = onExplore, colors = ButtonDefaults.buttonColors(containerColor = Color.White, contentColor = BrandBlue)) { Text("Explore learning") }
                        }
                    }
                }
                item {
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                            Text("Learning progress", fontWeight = FontWeight.Bold)
                            Text("Completed lessons: ${stats.optInt("completed_lessons")}")
                            Text("Quiz attempts: ${stats.optInt("quiz_attempts")}")
                            Text("Average score: ${stats.optDouble("average_percentage").toInt()}%")
                        }
                    }
                }
                item { Text("Subscription", fontSize = 19.sp, fontWeight = FontWeight.Bold) }
                item {
                    val activeSub = subscription.optBoolean("active")
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp)) {
                            Text(if (activeSub) "Subscription active" else "No active subscription", fontWeight = FontWeight.Bold, color = if (activeSub) BrandGreen else MaterialTheme.colorScheme.error)
                            subscription.optJSONObject("subscription")?.let { Text("${it.optString("plan")} · expires ${it.optString("ends_at")}") }
                        }
                    }
                }
                item {
                    OutlinedTextField(phone, { phone = it }, label = { Text("M-Pesa phone number") }, placeholder = { Text("0712345678") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                }
                items(plans.length()) { index ->
                    val plan = plans.optJSONObject(index) ?: JSONObject()
                    Card(Modifier.fillMaxWidth()) {
                        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(plan.optString("name"), fontWeight = FontWeight.Bold)
                                Text("KES ${plan.optInt("price_kes")} · ${plan.optInt("duration_days")} days", color = Color.Gray)
                            }
                            Button(onClick = {
                                scope.launch {
                                    try {
                                        val response = ExamApi.startPayment(token, plan.optInt("id"), phone)
                                        paymentId = response.optJSONObject("payment")?.optInt("id") ?: 0
                                        message = "STK Push sent. Enter your M-Pesa PIN on your phone, then check payment status."
                                    } catch (e: Exception) { message = e.message ?: "Could not start payment" }
                                }
                            }, enabled = phone.isNotBlank()) { Text("Pay") }
                        }
                    }
                }
                if (paymentId > 0) item {
                    OutlinedButton(onClick = {
                        scope.launch {
                            try {
                                val result = ExamApi.paymentStatus(token, paymentId)
                                message = "Payment status: ${result.optString("status")}."
                                subscription = ExamApi.mySubscription(token)
                            } catch (e: Exception) { message = e.message ?: "Could not check payment" }
                        }
                    }) { Text("Check payment status") }
                }
                item {
                    Text("Assignments", fontSize = 19.sp, fontWeight = FontWeight.Bold)
                    if (assignments.length() == 0) Text("No assignments available.", color = Color.Gray)
                }
                items(assignments.length()) { index ->
                    val assignment = assignments.optJSONObject(index) ?: JSONObject()
                    var responseText by remember(assignment.optInt("id")) { mutableStateOf("") }
                    Card(Modifier.fillMaxWidth()) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(assignment.optString("title"), fontWeight = FontWeight.Bold)
                            Text(assignment.optString("instructions"), color = Color.Gray)
                            Text(if (assignment.optBoolean("submitted")) "Submitted" else "Not submitted", color = BrandGreen)
                            if (assignment.optBoolean("submitted")) {
                                Text("Score: ${assignment.opt("score")?.toString() ?: "Pending"}")
                                Text(assignment.optString("feedback"))
                            } else {
                                OutlinedTextField(responseText, { responseText = it }, label = { Text("Your answer") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                                Button(onClick = {
                                    if (responseText.isBlank()) message = "Write your assignment response first."
                                    else scope.launch {
                                        try {
                                            ExamApi.submitAssignment(token, assignment.optInt("id"), responseText)
                                            assignments = ExamApi.studentAssignments(token)
                                            message = "Assignment submitted."
                                        } catch (e: Exception) { message = e.message ?: "Could not submit assignment" }
                                    }
                                }) { Text("Submit assignment") }
                            }
                            FileLibrarySection(token, "assignment_attachment", assignmentId = assignment.optInt("id"))
                        }
                    }
                }
            }
        }
        if (message.isNotBlank()) item { Text(message, color = BrandGreen) }
        item { OutlinedButton(onClick = { scope.launch { reload() } }) { Text("Refresh dashboard") } }
    }
}

@Composable
fun HomeScreen(
    user: JSONObject,
    onExplore: () -> Unit
) {
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        item {
            Text(
                "ExamPrep Kenya",
                fontSize = 27.sp,
                fontWeight = FontWeight.Bold,
                color = BrandBlue
            )
            Text(
                "Welcome, ${user.optString("full_name")}",
                color = Color.Gray
            )
        }
        item {
            Card(
                colors = CardDefaults.cardColors(
                    containerColor = BrandBlue
                ),
                shape = RoundedCornerShape(20.dp)
            ) {
                Column(Modifier.padding(22.dp)) {
                    Text(
                        "YOUR LEARNING JOURNEY",
                        color = Color(0xFFBFE8E7),
                        fontWeight = FontWeight.Bold
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        "Prepare with confidence.",
                        color = Color.White,
                        fontSize = 25.sp,
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        "Explore courses, study lessons and practise for your examinations.",
                        color = Color.White
                    )
                    Spacer(Modifier.height(14.dp))
                    Button(
                        onClick = onExplore,
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color.White,
                            contentColor = BrandBlue
                        )
                    ) {
                        Text("Explore learning")
                    }
                }
            }
        }
        item {
            Text(
                "Examination categories",
                fontSize = 20.sp,
                fontWeight = FontWeight.Bold
            )
        }
        items(
            listOf(
                "KCSE" to "Secondary school examinations",
                "University" to "University courses and units",
                "KASNEB" to "CPA and professional qualifications",
                "KMTC & Nursing" to "Medical and nursing studies",
                "NTSA" to "Driving theory and road safety"
            )
        ) { item ->
            Card(
                modifier = Modifier.fillMaxWidth().clickable {
                    onExplore()
                }
            ) {
                Column(Modifier.padding(16.dp)) {
                    Text(item.first, fontWeight = FontWeight.Bold)
                    Text(item.second, color = Color.Gray)
                }
            }
        }
    }
}

@Composable
fun ExploreScreen(
    token: String,
    category: String,
    subject: String,
    course: JSONObject?,
    onCategory: (String) -> Unit,
    onSubject: (String) -> Unit,
    onCourse: (JSONObject) -> Unit,
    onBack: () -> Unit
) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val repository = remember(context) { ExamPrepRepository(context) }

    var catalog by remember { mutableStateOf(JSONArray()) }
    var courses by remember { mutableStateOf(JSONArray()) }
    var lessons by remember { mutableStateOf(JSONArray()) }
    var questions by remember { mutableStateOf(JSONArray()) }
    var selectedAnswers = remember { mutableStateMapOf<Int, String>() }
    var quizResult by remember { mutableStateOf<JSONObject?>(null) }
    var progressMessage by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }

    val scope = rememberCoroutineScope()

    LaunchedEffect(category, subject, course?.optInt("id")) {
        loading = true
        error = ""

        try {
            when {
                course != null -> {
                    lessons = repository.lessons(token, course.optInt("id"))
                    questions = JSONArray()
                    selectedAnswers.clear()
                    quizResult = null
                    progressMessage = ""
                }

                category.isNotEmpty() && subject.isNotEmpty() -> {
                    courses = repository.courses(
                        token, category, subject
                    )
                }

                category.isNotEmpty() -> {
                    courses = repository.courses(token, category)
                }

                else -> {
                    catalog = repository.catalog()
                }
            }
        } catch (e: Exception) {
            error = e.message ?: "Could not load learning materials"
        } finally {
            loading = false
        }
    }

    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Row(
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (category.isNotEmpty() || course != null) {
                TextButton(onClick = onBack) { Text("← Back") }
            }
            Text(
                when {
                    course != null -> course.optString("title")
                    subject.isNotEmpty() -> subject
                    category.isNotEmpty() -> category
                    else -> "Explore learning"
                },
                fontSize = 21.sp,
                fontWeight = FontWeight.Bold,
                color = BrandBlue
            )
        }

        if (loading) {
            LinearProgressIndicator(Modifier.fillMaxWidth())
        }

        if (error.isNotBlank()) {
            Text(error, color = MaterialTheme.colorScheme.error)
            Text(
                "Check that the backend is running and the phone is connected.",
                color = Color.Gray,
                fontSize = 12.sp
            )
        }

        when {
            course != null -> {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    item { FileLibrarySection(token, "study_material", courseId = course.optInt("id"), allowUpload = false) }
                    item {
                        Button(onClick = {
                            scope.launch {
                                try {
                                    questions = ExamApi.questions(token, course.optInt("id"))
                                    selectedAnswers.clear()
                                    quizResult = null
                                    if (questions.length() == 0) progressMessage = "No published practice questions are available yet."
                                } catch (e: Exception) { error = e.message ?: "Could not load questions" }
                            }
                        }, modifier = Modifier.fillMaxWidth()) { Text("Load practice quiz") }
                    }
                    if (progressMessage.isNotBlank()) item { Text(progressMessage, color = BrandGreen) }
                    items(lessons.length()) { index ->
                        val lesson = lessons.optJSONObject(index)
                            ?: JSONObject()
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(16.dp)) {
                                Text(
                                    lesson.optString("title"),
                                    fontWeight = FontWeight.Bold
                                )
                                Text(
                                    lesson.optString("lesson_type"),
                                    color = BrandGreen
                                )
                                if (lesson.optString("body").isNotBlank()) {
                                    Spacer(Modifier.height(8.dp))
                                    Text(lesson.optString("body"))
                                }
                                if (lesson.optString("media_url").isNotBlank()) {
                                    Text(
                                        "Media: ${lesson.optString("media_url")}",
                                        color = Color.Gray
                                    )
                                }
                                TextButton(onClick = {
                                    scope.launch {
                                        try {
                                            ExamApi.updateLessonProgress(token, lesson.optInt("id"), true)
                                            progressMessage = "Lesson marked complete."
                                        } catch (e: Exception) { progressMessage = e.message ?: "Could not save lesson progress" }
                                    }
                                }) { Text("Mark lesson complete") }
                            }
                        }
                    }
                    items(questions.length()) { index ->
                        val question = questions.optJSONObject(index) ?: JSONObject()
                        val questionId = question.optInt("id")
                        val options = question.optJSONObject("options") ?: JSONObject()
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text("${index + 1}. ${question.optString("prompt")}", fontWeight = FontWeight.Bold)
                                listOf("A", "B", "C", "D").forEach { choice ->
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        RadioButton(
                                            selected = selectedAnswers[questionId] == choice,
                                            onClick = { selectedAnswers[questionId] = choice }
                                        )
                                        Text("$choice. ${options.optString(choice)}")
                                    }
                                }
                            }
                        }
                    }
                    if (questions.length() > 0) item {
                        Button(onClick = {
                            scope.launch {
                                try {
                                    val answerArray = JSONArray()
                                    for (i in 0 until questions.length()) {
                                        val q = questions.optJSONObject(i) ?: continue
                                        val selected = selectedAnswers[q.optInt("id")] ?: continue
                                        answerArray.put(JSONObject().put("question_id", q.optInt("id")).put("answer", selected))
                                    }
                                    quizResult = ExamApi.submitQuiz(token, course.optInt("id"), answerArray)
                                } catch (e: Exception) { error = e.message ?: "Could not submit quiz" }
                            }
                        }, enabled = selectedAnswers.isNotEmpty(), modifier = Modifier.fillMaxWidth()) { Text("Submit quiz") }
                    }
                    quizResult?.let { result ->
                        item {
                            Card(Modifier.fillMaxWidth()) {
                                Column(Modifier.padding(14.dp)) {
                                    Text("Quiz result", fontWeight = FontWeight.Bold)
                                    Text("Score: ${result.optInt("score")} / ${result.optInt("total")}")
                                    Text("${result.optDouble("percentage").toInt()}%", color = BrandGreen, fontWeight = FontWeight.Bold)
                                }
                            }
                        }
                    }
                    if (!loading && lessons.length() == 0) {
                        item { Text("No published lessons in this course yet.") }
                    }
                }
            }
            category.isNotEmpty() && subject.isNotEmpty() -> {
                CourseList(
                    courses = courses,
                    loading = loading,
                    onCourse = onCourse
                )
            }
            category.isNotEmpty() -> {
                val subjects = (0 until catalog.length()).mapNotNull {
                    catalog.optJSONObject(it)
                }.firstOrNull {
                    it.optString("category") == category
                }?.optJSONArray("subjects") ?: JSONArray()

                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(subjects.length()) { index ->
                        val name = subjects.optString(index)
                        Card(
                            Modifier.fillMaxWidth().clickable {
                                onSubject(name)
                            }
                        ) {
                            Text(
                                name,
                                Modifier.padding(18.dp),
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                }
            }
            else -> {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    items(catalog.length()) { index ->
                        val item = catalog.optJSONObject(index)
                            ?: JSONObject()
                        Card(
                            Modifier.fillMaxWidth().clickable {
                                onCategory(item.optString("category"))
                            }
                        ) {
                            Column(Modifier.padding(18.dp)) {
                                Text(
                                    item.optString("category"),
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 18.sp
                                )
                                Text(
                                    "${item.optJSONArray("subjects")?.length() ?: 0} subjects",
                                    color = Color.Gray
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun CourseList(
    courses: JSONArray,
    loading: Boolean,
    onCourse: (JSONObject) -> Unit
) {
    LazyColumn(
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        items(courses.length()) { index ->
            val item = courses.optJSONObject(index) ?: JSONObject()
            Card(
                Modifier.fillMaxWidth().clickable {
                    onCourse(item)
                }
            ) {
                Column(Modifier.padding(16.dp)) {
                    Text(
                        item.optString("title"),
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        item.optString("description"),
                        color = Color.Gray
                    )
                    Text(
                        item.optString("level"),
                        color = BrandGreen,
                        fontSize = 12.sp
                    )
                }
            }
        }
        if (!loading && courses.length() == 0) {
            item {
                Text(
                    "No published courses are available yet. Your learning catalogue will appear here when an administrator publishes courses.",
                    color = Color.Gray
                )
            }
        }
    }
}

@Composable
fun ProfileScreen(
    user: JSONObject,
    onLogout: () -> Unit
) {
    Column(
        Modifier.fillMaxSize().padding(22.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text(
            "My account",
            fontSize = 26.sp,
            fontWeight = FontWeight.Bold,
            color = BrandBlue
        )
        Card(Modifier.fillMaxWidth()) {
            Column(
                Modifier.padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(
                    user.optString("full_name"),
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold
                )
                Text(user.optString("email"))
                Text("Role: ${user.optString("role")}")
                Text("Account ID: ${user.optInt("id")}")
            }
        }
        Button(
            onClick = onLogout,
            modifier = Modifier.fillMaxWidth(),
            colors = ButtonDefaults.buttonColors(
                containerColor = MaterialTheme.colorScheme.error
            )
        ) {
            Text("Sign out")
        }
    }
}


@Composable
fun FileLibrarySection(
    token: String,
    purpose: String,
    courseId: Int? = null,
    assignmentId: Int? = null,
    allowUpload: Boolean = true
) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    var assets by remember { mutableStateOf(JSONArray()) }
    var message by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }

    suspend fun refreshFiles() {
        loading = true
        try {
            assets = ExamApi.files(token, purpose, courseId, assignmentId)
        } catch (e: Exception) {
            message = e.message ?: "Could not load attachments"
        } finally {
            loading = false
        }
    }

    LaunchedEffect(token, purpose, courseId, assignmentId) {
        refreshFiles()
    }

    val picker = androidx.activity.compose.rememberLauncherForActivityResult(
        contract = androidx.activity.result.contract.ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            scope.launch {
                loading = true
                message = ""
                try {
                    ExamApi.uploadFile(context, token, uri, purpose, courseId, assignmentId)
                    message = "File uploaded successfully."
                    refreshFiles()
                } catch (e: Exception) {
                    message = e.message ?: "Upload failed"
                    loading = false
                }
            }
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        if (allowUpload) {
            OutlinedButton(
                onClick = {
                    picker.launch(arrayOf("application/pdf", "image/jpeg", "image/png", "image/webp"))
                },
                enabled = !loading
            ) {
                Text(if (loading) "Please wait..." else if (purpose == "study_material") "Upload PDF / study image" else "Attach PDF / image")
            }
        }
        if (message.isNotBlank()) {
            Text(message, color = if (message.contains("successfully")) BrandGreen else MaterialTheme.colorScheme.error, fontSize = 12.sp)
        }
        if (assets.length() > 0) {
            Text(if (purpose == "study_material") "Learning materials" else "Attachments", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
            for (index in 0 until assets.length()) {
                val asset = assets.optJSONObject(index) ?: JSONObject()
                TextButton(
                    onClick = {
                        scope.launch {
                            try {
                                val result = ExamApi.fileSignedUrl(token, asset.optInt("id"))
                                val link = result.optString("url")
                                if (link.isNotBlank()) {
                                    context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(link)))
                                } else {
                                    message = "Could not create a download link."
                                }
                            } catch (e: Exception) {
                                message = e.message ?: "Could not open file"
                            }
                        }
                    },
                    contentPadding = PaddingValues(horizontal = 4.dp, vertical = 0.dp)
                ) {
                    Text("↗ ${asset.optString("original_name")}", fontSize = 12.sp)
                }
            }
        }
    }
}
