package com.examprepkenya.app

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

object ExamApi {

    private suspend fun request(
        path: String,
        method: String = "GET",
        body: JSONObject? = null,
        token: String? = null
    ): String = withContext(Dispatchers.IO) {

        val connection = (URL(ApiConfig.BASE_URL + path)
            .openConnection() as HttpURLConnection)

        try {
            connection.requestMethod = method
            connection.connectTimeout = 10000
            connection.readTimeout = 15000
            connection.setRequestProperty("Accept", "application/json")

            if (token != null) {
                connection.setRequestProperty(
                    "Authorization", "Bearer $token"
                )
            }

            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty(
                    "Content-Type", "application/json"
                )
                connection.outputStream.use {
                    it.write(body.toString().toByteArray(Charsets.UTF_8))
                }
            }

            val status = connection.responseCode
            val stream = if (status in 200..299) {
                connection.inputStream
            } else {
                connection.errorStream
            }

            val response = stream?.bufferedReader()?.use {
                it.readText()
            } ?: ""

            if (status !in 200..299) {
                val message = try {
                    JSONObject(response).optString(
                        "detail", "Server error: $status"
                    )
                } catch (_: Exception) {
                    "Server error: $status"
                }
                throw Exception(message)
            }

            response
        } finally {
            connection.disconnect()
        }
    }

    suspend fun login(email: String, password: String): JSONObject {
        return JSONObject(
            request(
                "/api/auth/login",
                "POST",
                JSONObject()
                    .put("email", email.trim())
                    .put("password", password)
            )
        )
    }

    suspend fun register(
        name: String,
        email: String,
        phone: String,
        password: String,
        role: String
    ): JSONObject {
        val body = JSONObject()
            .put("full_name", name.trim())
            .put("email", email.trim())
            .put("password", password)
            .put("role", role)

        if (phone.isNotBlank()) body.put("phone", phone.trim())

        return JSONObject(
            request("/api/auth/register", "POST", body)
        )
    }

    suspend fun catalog(): JSONArray {
        return JSONArray(request("/api/catalog"))
    }

    suspend fun courses(
        token: String,
        category: String? = null,
        subject: String? = null
    ): JSONArray {
        val query = mutableListOf<String>()
        if (!category.isNullOrBlank()) {
            query.add("category=" + java.net.URLEncoder.encode(category, "UTF-8"))
        }
        if (!subject.isNullOrBlank()) {
            query.add("subject=" + java.net.URLEncoder.encode(subject, "UTF-8"))
        }
        val path = "/api/courses" +
            if (query.isEmpty()) "" else "?" + query.joinToString("&")

        return JSONArray(request(path, token = token))
    }

    suspend fun lessons(token: String, courseId: Int): JSONArray {
        return JSONArray(
            request("/api/courses/$courseId/lessons", token = token)
        )
    }

    suspend fun me(token: String): JSONObject {
        return JSONObject(request("/api/auth/me", token = token))
    }


    suspend fun studentDashboard(token: String) = JSONObject(
        request("/api/student/dashboard", token = token)
    )

    suspend fun teacherDashboard(token: String) = JSONObject(
        request("/api/teacher/dashboard", token = token)
    )

    suspend fun parentStudents(token: String) = JSONArray(
        request("/api/parent/students", token = token)
    )

    suspend fun parentPerformance(token: String, studentId: Int) = JSONObject(
        request("/api/parent/students/$studentId/performance", token = token)
    )

    suspend fun adminOverview(token: String) = JSONObject(
        request("/api/admin/overview", token = token)
    )

    suspend fun adminUsers(token: String, role: String? = null, search: String? = null) =
        request(
            "/api/admin/users" + listOfNotNull(
                role?.takeIf { it.isNotBlank() }?.let { "role=" + java.net.URLEncoder.encode(it, "UTF-8") },
                search?.takeIf { it.isNotBlank() }?.let { "search=" + java.net.URLEncoder.encode(it, "UTF-8") }
            ).takeIf { it.isNotEmpty() }?.joinToString("&", prefix = "?").orEmpty(),
            token = token
        ).let { JSONObject(it).optJSONArray("users") ?: JSONArray() }

    suspend fun setUserRole(token: String, userId: Int, role: String) = JSONObject(
        request(
            "/api/admin/users/$userId/role?role=" + java.net.URLEncoder.encode(role, "UTF-8"),
            "POST", token = token
        )
    )

    suspend fun questions(token: String, courseId: Int, limit: Int = 30) = JSONArray(
        request("/api/courses/$courseId/questions?limit=$limit", token = token)
    )

    suspend fun submitQuiz(token: String, courseId: Int, answers: JSONArray) = JSONObject(
        request(
            "/api/quizzes/submit", "POST",
            JSONObject().put("course_id", courseId).put("answers", answers), token
        )
    )

    suspend fun updateLessonProgress(token: String, lessonId: Int, completed: Boolean) = JSONObject(
        request(
            "/api/progress/lessons/$lessonId", "PUT",
            JSONObject().put("completed", completed), token
        )
    )

    suspend fun studentAssignments(token: String) = JSONArray(
        request("/api/student/assignments", token = token)
    )

    suspend fun submitAssignment(token: String, assignmentId: Int, response: String) = JSONObject(
        request(
            "/api/assignments/$assignmentId/submit", "POST",
            JSONObject().put("response", response), token
        )
    )

    suspend fun createAssignment(token: String, title: String, instructions: String) = JSONObject(
        request(
            "/api/teacher/assignments", "POST",
            JSONObject().put("title", title).put("instructions", instructions), token
        )
    )

    suspend fun teacherAssignments(token: String) = JSONArray(
        request("/api/teacher/assignments", token = token)
    )

    suspend fun assignmentSubmissions(token: String, assignmentId: Int) = JSONArray(
        request("/api/teacher/assignments/$assignmentId/submissions", token = token)
    )

    suspend fun gradeSubmission(token: String, submissionId: Int, score: Int, feedback: String) = JSONObject(
        request(
            "/api/teacher/submissions/$submissionId/grade", "PATCH",
            JSONObject().put("score", score).put("feedback", feedback), token
        )
    )

    suspend fun subscriptionPlans() = JSONArray(
        request("/api/subscription-plans")
    )

    suspend fun adminSubscriptionPlans(token: String) = JSONArray(
        request("/api/admin/subscription-plans", token = token)
    )

    suspend fun updateSubscriptionPlan(token: String, planId: Int, priceKes: Int, active: Boolean) = JSONObject(
        request(
            "/api/admin/subscription-plans/$planId", "PATCH",
            JSONObject().put("price_kes", priceKes).put("is_active", active), token
        )
    )

    suspend fun startPayment(token: String, planId: Int, phone: String) = JSONObject(
        request(
            "/api/payments/stk-push", "POST",
            JSONObject().put("plan_id", planId).put("phone_number", phone), token
        )
    )

    suspend fun paymentStatus(token: String, paymentId: Int) = JSONObject(
        request("/api/payments/$paymentId", token = token)
    )

    suspend fun mySubscription(token: String) = JSONObject(
        request("/api/subscriptions/me", token = token)
    )



    suspend fun adminCourses(token: String) = JSONArray(
        request("/api/admin/courses", token = token)
    )

    suspend fun createCourse(token: String, category: String, subject: String, title: String, description: String, level: String = "General") = JSONObject(
        request("/api/admin/courses", "POST", JSONObject()
            .put("category", category).put("subject", subject).put("title", title)
            .put("description", description).put("level", level), token)
    )

    suspend fun publishCourse(token: String, courseId: Int) = JSONObject(
        request("/api/admin/courses/$courseId/publish", "PATCH", token = token)
    )

    suspend fun createLesson(token: String, courseId: Int, title: String, body: String, type: String = "notes") = JSONObject(
        request("/api/admin/courses/$courseId/lessons", "POST", JSONObject()
            .put("title", title).put("body", body).put("lesson_type", type), token)
    )

    suspend fun publishLesson(token: String, lessonId: Int) = JSONObject(
        request("/api/admin/lessons/$lessonId/publish", "PATCH", token = token)
    )

    suspend fun createQuestion(token: String, courseId: Int, prompt: String, a: String, b: String, c: String, d: String, answer: String, explanation: String) = JSONObject(
        request("/api/admin/courses/$courseId/questions", "POST", JSONObject()
            .put("prompt", prompt).put("option_a", a).put("option_b", b)
            .put("option_c", c).put("option_d", d).put("answer", answer)
            .put("explanation", explanation), token)
    )

    suspend fun publishQuestion(token: String, questionId: Int) = JSONObject(
        request("/api/admin/questions/$questionId/publish", "PATCH", token = token)
    )

    suspend fun linkParentStudent(token: String, parentId: Int, studentId: Int) = JSONObject(
        request("/api/admin/parents/$parentId/students/$studentId", "POST", token = token)
    )

    suspend fun setUserActive(token: String, userId: Int, active: Boolean) = JSONObject(
        request("/api/admin/users/$userId/active", "PATCH", JSONObject().put("is_active", active), token)
    )


    suspend fun uploadFile(
        context: android.content.Context,
        token: String,
        uri: android.net.Uri,
        purpose: String,
        courseId: Int? = null,
        assignmentId: Int? = null
    ): JSONObject = withContext(Dispatchers.IO) {
        val resolver = context.contentResolver
        val name = resolver.query(uri, null, null, null, null)?.use { cursor ->
            val column = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME)
            if (cursor.moveToFirst() && column >= 0) cursor.getString(column) else null
        } ?: "attachment"
        val mime = resolver.getType(uri) ?: "application/octet-stream"
        val bytes = resolver.openInputStream(uri)?.use { it.readBytes() }
            ?: throw Exception("Could not read the selected file")
        if (bytes.isEmpty() || bytes.size > 20 * 1024 * 1024) {
            throw Exception("Choose a non-empty PDF or image no larger than 20 MB")
        }

        val boundary = "ExamPrepBoundary" + System.currentTimeMillis()
        val output = java.io.ByteArrayOutputStream()
        fun field(key: String, value: String) {
            output.write("--$boundary\\r\\n".toByteArray())
            output.write("Content-Disposition: form-data; name=\\"$key\\"\\r\\n\\r\\n".toByteArray())
            output.write(value.toByteArray(Charsets.UTF_8))
            output.write("\\r\\n".toByteArray())
        }
        field("purpose", purpose)
        courseId?.let { field("course_id", it.toString()) }
        assignmentId?.let { field("assignment_id", it.toString()) }
        val safeName = name.replace("\\", "_").replace("\\r", "").replace("\\n", "").replace("\\"", "_")
        output.write("--$boundary\\r\\n".toByteArray())
        output.write("Content-Disposition: form-data; name=\\"file\\"; filename=\\"$safeName\\"\\r\\n".toByteArray())
        output.write("Content-Type: $mime\\r\\n\\r\\n".toByteArray())
        output.write(bytes)
        output.write("\\r\\n--$boundary--\\r\\n".toByteArray())

        val connection = (URL(ApiConfig.BASE_URL + "/api/files/upload").openConnection() as HttpURLConnection)
        try {
            connection.requestMethod = "POST"
            connection.connectTimeout = 15000
            connection.readTimeout = 60000
            connection.doOutput = true
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("Authorization", "Bearer $token")
            connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
            connection.outputStream.use { it.write(output.toByteArray()) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val response = stream?.bufferedReader()?.use { it.readText() } ?: ""
            if (status !in 200..299) {
                val detail = try { JSONObject(response).optString("detail", "Upload failed: $status") }
                    catch (_: Exception) { "Upload failed: $status" }
                throw Exception(detail)
            }
            JSONObject(response)
        } finally {
            connection.disconnect()
        }
    }

    suspend fun files(
        token: String,
        purpose: String,
        courseId: Int? = null,
        assignmentId: Int? = null
    ) = JSONArray(withContext(Dispatchers.IO) {
        val query = mutableListOf("purpose=" + java.net.URLEncoder.encode(purpose, "UTF-8"))
        courseId?.let { query.add("course_id=$it") }
        assignmentId?.let { query.add("assignment_id=$it") }
        request("/api/files?" + query.joinToString("&"), token = token)
    })

    suspend fun fileSignedUrl(token: String, fileId: Int) = JSONObject(
        request("/api/files/$fileId/signed-url", token = token)
    )

}
