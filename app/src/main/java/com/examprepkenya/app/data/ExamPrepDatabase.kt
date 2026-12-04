package com.examprepkenya.app.data

import android.content.Context
import androidx.room.*

@Entity(tableName = "categories")
data class CategoryEntity(
    @PrimaryKey val name: String,
    val subjectsJson: String,
    val cachedAt: Long = System.currentTimeMillis()
)

@Entity(tableName = "courses", indices = [Index("category"), Index("subject")])
data class CourseEntity(
    @PrimaryKey val id: String,
    val category: String,
    val subject: String,
    val title: String,
    val description: String,
    val level: String,
    val cachedAt: Long = System.currentTimeMillis()
)

@Entity(tableName = "lessons", indices = [Index("courseId")])
data class LessonEntity(
    @PrimaryKey val id: String,
    val courseId: String,
    val title: String,
    val lessonType: String,
    val body: String,
    val mediaUrl: String?,
    val position: Int,
    val cachedAt: Long = System.currentTimeMillis()
)

@Entity(tableName = "questions", indices = [Index("courseId")])
data class QuestionEntity(
    @PrimaryKey val id: String,
    val courseId: String,
    val prompt: String,
    val optionA: String,
    val optionB: String,
    val optionC: String,
    val optionD: String,
    val difficulty: String
)

@Entity(tableName = "lesson_progress")
data class LessonProgressEntity(
    @PrimaryKey val lessonId: String,
    val completed: Boolean,
    val updatedAt: Long = System.currentTimeMillis(),
    val pendingSync: Boolean = true
)

@Entity(tableName = "quiz_attempts")
data class QuizAttemptEntity(
    @PrimaryKey val localId: String,
    val courseId: String,
    val answersJson: String,
    val totalQuestions: Int,
    val score: Int?,
    val percentage: Double?,
    val submittedAt: Long = System.currentTimeMillis(),
    val synced: Boolean = false
)

@Dao
interface ExamPrepDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveCategories(items: List<CategoryEntity>)

    @Query("SELECT * FROM categories ORDER BY name")
    suspend fun getCategories(): List<CategoryEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveCourses(items: List<CourseEntity>)

    @Query("SELECT * FROM courses ORDER BY title")
    suspend fun getCourses(): List<CourseEntity>

    @Query("SELECT * FROM courses WHERE category = :category ORDER BY title")
    suspend fun getCoursesByCategory(category: String): List<CourseEntity>

    @Query("""
        SELECT * FROM courses
        WHERE category = :category AND subject = :subject
        ORDER BY title
    """)
    suspend fun getCoursesBySubject(
        category: String,
        subject: String
    ): List<CourseEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveLessons(items: List<LessonEntity>)

    @Query("SELECT * FROM lessons WHERE courseId = :courseId ORDER BY position")
    suspend fun getLessons(courseId: String): List<LessonEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveQuestions(items: List<QuestionEntity>)

    @Query("SELECT * FROM questions WHERE courseId = :courseId")
    suspend fun getQuestions(courseId: String): List<QuestionEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveProgress(item: LessonProgressEntity)

    @Query("SELECT * FROM lesson_progress ORDER BY updatedAt DESC")
    suspend fun getProgress(): List<LessonProgressEntity>

    @Query("SELECT * FROM lesson_progress WHERE pendingSync = 1")
    suspend fun getPendingProgress(): List<LessonProgressEntity>

    @Query("""
        UPDATE lesson_progress SET pendingSync = 0
        WHERE lessonId = :lessonId
    """)
    suspend fun markProgressSynced(lessonId: String)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveQuizAttempt(item: QuizAttemptEntity)

    @Query("SELECT * FROM quiz_attempts ORDER BY submittedAt DESC")
    suspend fun getQuizAttempts(): List<QuizAttemptEntity>

    @Query("SELECT * FROM quiz_attempts WHERE synced = 0")
    suspend fun getPendingQuizAttempts(): List<QuizAttemptEntity>

    @Query("""
        UPDATE quiz_attempts SET synced = 1
        WHERE localId = :localId
    """)
    suspend fun markQuizSynced(localId: String)
}

@Database(
    entities = [
        CategoryEntity::class,
        CourseEntity::class,
        LessonEntity::class,
        QuestionEntity::class,
        LessonProgressEntity::class,
        QuizAttemptEntity::class
    ],
    version = 1,
    exportSchema = false
)
abstract class ExamPrepDatabase : RoomDatabase() {

    abstract fun dao(): ExamPrepDao

    companion object {
        @Volatile
        private var INSTANCE: ExamPrepDatabase? = null

        fun getInstance(context: Context): ExamPrepDatabase {
            return INSTANCE ?: synchronized(this) {
                INSTANCE ?: Room.databaseBuilder(
                    context.applicationContext,
                    ExamPrepDatabase::class.java,
                    "examprep_kenya.db"
                ).build().also { INSTANCE = it }
            }
        }
    }
}