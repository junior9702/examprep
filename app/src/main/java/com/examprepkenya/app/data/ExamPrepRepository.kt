package com.examprepkenya.app

import android.content.Context
import com.examprepkenya.app.data.*
import org.json.JSONArray
import org.json.JSONObject

class ExamPrepRepository(context: Context) {

    private val dao = ExamPrepDatabase.getInstance(context).dao()

    suspend fun catalog(): JSONArray {
        return try {
            val remote = ExamApi.catalog()
            val cached = mutableListOf<CategoryEntity>()

            for (i in 0 until remote.length()) {
                val item = remote.optJSONObject(i) ?: continue
                cached.add(
                    CategoryEntity(
                        name = item.optString("category"),
                        subjectsJson = item.optJSONArray("subjects")?.toString()
                            ?: "[]"
                    )
                )
            }

            if (cached.isNotEmpty()) dao.saveCategories(cached)
            remote
        } catch (e: Exception) {
            val saved = dao.getCategories()
            if (saved.isEmpty()) throw e

            JSONArray().apply {
                saved.forEach { category ->
                    put(
                        JSONObject()
                            .put("category", category.name)
                            .put("subjects", JSONArray(category.subjectsJson))
                    )
                }
            }
        }
    }

    suspend fun courses(
        token: String,
        category: String? = null,
        subject: String? = null
    ): JSONArray {
        return try {
            val remote = ExamApi.courses(token, category, subject)

            val cached = mutableListOf<CourseEntity>()

            for (i in 0 until remote.length()) {
                val item = remote.optJSONObject(i) ?: continue
                cached.add(
                    CourseEntity(
                        id = item.getInt("id").toString(),
                        category = item.optString("category"),
                        subject = item.optString("subject"),
                        title = item.optString("title"),
                        description = item.optString("description"),
                        level = item.optString("level")
                    )
                )
            }

            if (cached.isNotEmpty()) dao.saveCourses(cached)
            remote
        } catch (e: Exception) {
            val saved = when {
                !category.isNullOrBlank() && !subject.isNullOrBlank() ->
                    dao.getCoursesBySubject(category, subject)

                !category.isNullOrBlank() ->
                    dao.getCoursesByCategory(category)

                else -> dao.getCourses()
            }

            if (saved.isEmpty()) throw e

            JSONArray().apply {
                saved.forEach { item ->
                    put(
                        JSONObject()
                            .put("id", item.id.toInt())
                            .put("category", item.category)
                            .put("subject", item.subject)
                            .put("title", item.title)
                            .put("description", item.description)
                            .put("level", item.level)
                            .put("is_published", true)
                    )
                }
            }
        }
    }

    suspend fun lessons(token: String, courseId: Int): JSONArray {
        return try {
            val remote = ExamApi.lessons(token, courseId)
            val cached = mutableListOf<LessonEntity>()

            for (i in 0 until remote.length()) {
                val item = remote.optJSONObject(i) ?: continue

                val media = item.opt("media_url")
                val mediaUrl = if (
                    media == null || media == JSONObject.NULL
                ) null else media.toString()

                cached.add(
                    LessonEntity(
                        id = item.getInt("id").toString(),
                        courseId = item.getInt("course_id").toString(),
                        title = item.optString("title"),
                        lessonType = item.optString("lesson_type"),
                        body = item.optString("body"),
                        mediaUrl = mediaUrl,
                        position = item.optInt("position")
                    )
                )
            }

            if (cached.isNotEmpty()) dao.saveLessons(cached)
            remote
        } catch (e: Exception) {
            val saved = dao.getLessons(courseId.toString())
            if (saved.isEmpty()) throw e

            JSONArray().apply {
                saved.forEach { item ->
                    put(
                        JSONObject()
                            .put("id", item.id.toInt())
                            .put("course_id", item.courseId.toInt())
                            .put("title", item.title)
                            .put("lesson_type", item.lessonType)
                            .put("body", item.body)
                            .put(
                                "media_url",
                                item.mediaUrl ?: JSONObject.NULL
                            )
                            .put("position", item.position)
                    )
                }
            }
        }
    }
}