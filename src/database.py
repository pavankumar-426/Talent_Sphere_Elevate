from datetime import datetime, timedelta
from pathlib import Path
from src.quiz_evaluator import evaluate_quiz
import sqlite3
import json

DATABASE_NAME = str(Path(__file__).resolve().parent.parent / "talent_sphere.db")


def get_connection():

    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def create_users_table():

    connection = get_connection()

    # Create users table if it does not exist
    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Check whether is_active column already exists
    columns = connection.execute(
        "PRAGMA table_info(users)"
    ).fetchall()

    column_names = [column["name"] for column in columns]

    # Add is_active column only if missing
    if "is_active" not in column_names:

        connection.execute("""
            ALTER TABLE users
            ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1
        """)

        print("User status column added successfully!")

    connection.commit()
    connection.close()

    # Add admin_role and permissions columns only if missing
    if "admin_role" not in column_names or "permissions" not in column_names:
        migration_conn = get_connection()
        try:
            if "admin_role" not in column_names:
                migration_conn.execute("""
                    ALTER TABLE users
                    ADD COLUMN admin_role TEXT DEFAULT NULL
                """)

            if "permissions" not in column_names:
                migration_conn.execute("""
                    ALTER TABLE users
                    ADD COLUMN permissions TEXT DEFAULT NULL
                """)

            migration_conn.commit()
        finally:
            migration_conn.close()

    # Add student profile columns only if missing
    profile_columns = {
        "phone": "TEXT NOT NULL DEFAULT ''",
        "student_id_number": "TEXT NOT NULL DEFAULT ''",
        "department": "TEXT NOT NULL DEFAULT ''",
        "date_of_birth": "TEXT NOT NULL DEFAULT ''",
        "gender": "TEXT NOT NULL DEFAULT ''",
        "city": "TEXT NOT NULL DEFAULT ''",
        "address": "TEXT NOT NULL DEFAULT ''",
        "bio": "TEXT NOT NULL DEFAULT ''",
        "profile_picture": "TEXT NOT NULL DEFAULT ''",
        "otp_verified": "INTEGER NOT NULL DEFAULT 0"
    }
    missing_profile_cols = [col for col in profile_columns if col not in column_names]
    if missing_profile_cols:
        migration_conn = get_connection()
        try:
            for col in missing_profile_cols:
                migration_conn.execute(
                    f"ALTER TABLE users ADD COLUMN {col} {profile_columns[col]}"
                )
            migration_conn.commit()
        finally:
            migration_conn.close()

    print("Users table initialized successfully!")






def create_quiz_results_table():

    connection = get_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS quiz_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            topic TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            total_questions INTEGER NOT NULL,
            correct_answers INTEGER NOT NULL,
            wrong_answers INTEGER NOT NULL,
            score REAL NOT NULL,
            percentage REAL NOT NULL,
            status TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    connection.commit()
    connection.close()

    print("Quiz results table initialized successfully!")
def save_quiz_result(user_id, topic, difficulty, result):

    connection = get_connection()

    connection.execute("""
        INSERT INTO quiz_results (
            user_id,
            topic,
            difficulty,
            total_questions,
            correct_answers,
            wrong_answers,
            score,
            percentage,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        topic,
        difficulty,
        result["total_questions"],
        result["correct_answers"],
        result["wrong_answers"],
        result["score"],
        result["percentage"],
        result["status"]
    ))

    connection.commit()
    connection.close()

    return "Quiz result saved successfully!"

def get_quiz_results(user_id):

    connection = get_connection()

    results = connection.execute("""
        SELECT *
        FROM quiz_results
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    connection.close()

    return [dict(row) for row in results]
    
def create_quiz_sessions_table():

    connection = get_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS quiz_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            topic TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            questions TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ongoing',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    connection.commit()
    connection.close()

    print("Quiz sessions table initialized successfully!")
def create_quiz_session(user_id, topic, difficulty, questions):

    connection = get_connection()

    cursor = connection.execute("""
        INSERT INTO quiz_sessions (
            user_id, topic, difficulty, questions
        )
        VALUES (?, ?, ?, ?)
    """, (
        user_id,
        topic,
        difficulty,
        json.dumps(questions)
    ))

    session_id = cursor.lastrowid

    connection.commit()
    connection.close()

    print("Quiz session created successfully!")

    return session_id
def get_quiz_session(session_id, user_id):

    connection = get_connection()

    session_data = connection.execute("""
        SELECT *
        FROM quiz_sessions
        WHERE id = ? AND user_id = ?
    """, (session_id, user_id)).fetchone()

    connection.close()

    if session_data is None:
        return None

    result = dict(session_data)

    result["questions"] = json.loads(result["questions"])

    return result

def complete_quiz_session(session_id, user_id, user_answers):

    connection = get_connection()

    try:
        # Get the exam belonging to this student
        exam = connection.execute("""
            SELECT *
            FROM quiz_sessions
            WHERE id = ? AND user_id = ?
        """, (session_id, user_id)).fetchone()

        if exam is None:
            return {"error": "Exam not found!"}

        # Prevent submitting the same exam twice
        if exam["status"] != "ongoing":
            return {"error": "Exam already submitted!"}

        # Get the questions stored in the database
        try:
            questions = json.loads(exam["questions"])
        except (json.JSONDecodeError, TypeError):
            return {"error": "Invalid exam session data!"}

        # Evaluate the student's answers
        result = evaluate_quiz(questions, user_answers)

        # Mark the exam as submitted
        cursor = connection.execute("""
            UPDATE quiz_sessions
            SET status = 'submitted'
            WHERE id = ? AND user_id = ? AND status = 'ongoing'
        """, (session_id, user_id))

        if cursor.rowcount != 1:
            connection.rollback()
            return {"error": "Exam already submitted!"}

        # Save the result
        connection.execute("""
            INSERT INTO quiz_results (
                user_id, topic, difficulty, total_questions,
                correct_answers, wrong_answers, score, percentage, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            exam["topic"],
            exam["difficulty"],
            result["total_questions"],
            result["correct_answers"],
            result["wrong_answers"],
            result["score"],
            result["percentage"],
            result["status"]
        ))

        connection.commit()

        return {
            "topic": exam["topic"],
            "difficulty": exam["difficulty"],
            "result": result
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
def get_student_dashboard_stats(user_id):

    connection = get_connection()

    try:
        stats = connection.execute("""
            SELECT
                COUNT(*) AS total_exams,
                ROUND(AVG(percentage), 2) AS average_percentage,
                MAX(percentage) AS highest_percentage
            FROM quiz_results
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        return {
            "total_exams": stats["total_exams"],
            "average_percentage": stats["average_percentage"] or 0,
            "highest_percentage": stats["highest_percentage"] or 0
        }

    finally:
        connection.close()


def get_admin_dashboard_stats():

    connection = get_connection()

    try:
        # 1. Total registered users
        total_users = connection.execute("""
            SELECT COUNT(*) FROM users
        """).fetchone()[0]

        # 2. Student account statistics
        user_stats = connection.execute("""
            SELECT
                COUNT(*) AS total_students,
                SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_students,
                SUM(CASE WHEN is_active = 0 THEN 1 ELSE 0 END) AS inactive_students
            FROM users
            WHERE role = 'user'
        """).fetchone()

        # 3. Overall examination statistics
        exam_stats = connection.execute("""
            SELECT
                COUNT(*) AS total_exams,
                ROUND(AVG(percentage), 2) AS average_percentage
            FROM quiz_results
        """).fetchone()

        # 4. Recent examination activity
        recent_exams = connection.execute("""
            SELECT
                quiz_results.id AS exam_id,
                users.name AS student_name,
                quiz_results.topic,
                quiz_results.difficulty,
                quiz_results.percentage,
                quiz_results.status,
                quiz_results.created_at
            FROM quiz_results
            JOIN users ON quiz_results.user_id = users.id
            ORDER BY quiz_results.id DESC
            LIMIT 5
        """).fetchall()

        # 5. Exam performance trend (last 7 exam dates)
        score_trend = connection.execute("""
            SELECT
                date(created_at) AS exam_date,
                ROUND(AVG(percentage), 2) AS average_score,
                COUNT(*) AS exam_count
            FROM quiz_results
            GROUP BY date(created_at)
            ORDER BY exam_date DESC
            LIMIT 7
        """).fetchall()

        # Display dates in chronological order
        score_trend = list(reversed(score_trend))

        # 6. Individual student performance
        student_performance = connection.execute("""
            SELECT
                users.id AS student_id,
                users.name AS student_name,
                COUNT(quiz_results.id) AS exams_attempted,
                ROUND(AVG(quiz_results.percentage), 2) AS average_score,
                MAX(quiz_results.percentage) AS highest_score
            FROM users
            LEFT JOIN quiz_results
                ON users.id = quiz_results.user_id
            WHERE users.role = 'user'
            GROUP BY users.id, users.name
            ORDER BY average_score DESC
        """).fetchall()

        # 7. Return dashboard data
        return {
            "total_users": total_users,
            "total_students": user_stats["total_students"] or 0,
            "active_students": user_stats["active_students"] or 0,
            "inactive_students": user_stats["inactive_students"] or 0,
            "total_exams": exam_stats["total_exams"] or 0,
            "average_score": exam_stats["average_percentage"] or 0,

            "recent_exam_activity": [
                dict(exam) for exam in recent_exams
            ],

            "score_trend": [
                dict(item) for item in score_trend
            ],

            "student_performance": [
                dict(student) for student in student_performance
            ]
        }

    finally:
        connection.close()


def get_student_performance_details(student_id):

    connection = get_connection()

    try:
        # 1. Get student information
        student = connection.execute("""
            SELECT
                id,
                name,
                email,
                role,
                created_at,
                is_active,
                phone,
                student_id_number,
                department,
                date_of_birth,
                gender,
                city,
                address,
                bio,
                profile_picture
            FROM users
            WHERE id = ? AND role = 'user'
        """, (student_id,)).fetchone()

        if student is None:
            return None

        # 2. Get overall performance statistics
        stats = connection.execute("""
            SELECT
                COUNT(*) AS total_exams,
                ROUND(AVG(percentage), 2) AS average_score,
                MAX(percentage) AS highest_score,
                MIN(percentage) AS lowest_score,
                SUM(correct_answers) AS total_correct,
                SUM(wrong_answers) AS total_wrong
            FROM quiz_results
            WHERE user_id = ?
        """, (student_id,)).fetchone()

        # 3. Get complete exam history
        exam_history = connection.execute("""
            SELECT
                id,
                topic,
                difficulty,
                total_questions,
                correct_answers,
                wrong_answers,
                score,
                percentage,
                status,
                created_at
            FROM quiz_results
            WHERE user_id = ?
            ORDER BY id DESC
        """, (student_id,)).fetchall()

        # 4. Get topic-wise performance
        topic_performance = connection.execute("""
            SELECT
                topic,
                COUNT(*) AS exams_attempted,
                ROUND(AVG(percentage), 2) AS average_score,
                MAX(percentage) AS highest_score,
                MIN(percentage) AS lowest_score
            FROM quiz_results
            WHERE user_id = ?
            GROUP BY topic
            ORDER BY average_score DESC
        """, (student_id,)).fetchall()

        topics = [dict(item) for item in topic_performance]

        # 5. Identify strongest and weakest topics
        strongest_topic = topics[0] if topics else None
        weakest_topic = topics[-1] if topics else None

        # 6. Return complete performance details
        return {
            "student": dict(student),

            "statistics": {
                "total_exams": stats["total_exams"] or 0,
                "average_score": stats["average_score"] or 0,
                "highest_score": stats["highest_score"] or 0,
                "lowest_score": stats["lowest_score"] or 0,
                "total_correct": stats["total_correct"] or 0,
                "total_wrong": stats["total_wrong"] or 0
            },

            "exam_history": [
                dict(exam) for exam in exam_history
            ],

            "topic_performance": topics,

            "strongest_topic": strongest_topic,
            "weakest_topic": weakest_topic
        }

    finally:
        connection.close()

# ---------------------------------
# ADMIN EXAM CONDUCTION DATABASE
# ---------------------------------

def create_admin_exam_tables():

    connection = get_connection()

    try:

        # Table 1: Store examinations created by admins
        connection.execute("""
            CREATE TABLE IF NOT EXISTS admin_exams (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                exam_title TEXT NOT NULL,

                subject TEXT NOT NULL,

                difficulty TEXT NOT NULL
                    CHECK(difficulty IN ('Easy', 'Medium', 'Hard')),

                duration_minutes INTEGER NOT NULL,

                start_time TEXT NOT NULL,

                end_time TEXT NOT NULL,

                status TEXT NOT NULL DEFAULT 'Draft'
                    CHECK(status IN ('Draft', 'Published', 'Closed')),

                created_by INTEGER NOT NULL,

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (created_by)
                    REFERENCES users(id)
            )
        """)

        # Table 2: Store admin-created MCQ questions
        connection.execute("""
            CREATE TABLE IF NOT EXISTS admin_exam_questions (

                id INTEGER PRIMARY KEY AUTOINCREMENT,

                exam_id INTEGER NOT NULL,

                question TEXT NOT NULL,

                option_a TEXT NOT NULL,

                option_b TEXT NOT NULL,

                option_c TEXT NOT NULL,

                option_d TEXT NOT NULL,

                correct_answer TEXT NOT NULL
                    CHECK(correct_answer IN ('A', 'B', 'C', 'D')),

                explanation TEXT,

                marks REAL NOT NULL DEFAULT 1,

                FOREIGN KEY (exam_id)
                    REFERENCES admin_exams(id)
                    ON DELETE CASCADE
            )
        """)

        # Improve question lookup performance
        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_admin_questions_exam
            ON admin_exam_questions(exam_id)
        """)

        connection.commit()

        # Ensure newer columns exist on admin_exams without altering existing data
        exam_columns = [
            col["name"]
            for col in connection.execute("PRAGMA table_info(admin_exams)").fetchall()
        ]
        if "description" not in exam_columns:
            connection.execute("""
                ALTER TABLE admin_exams
                ADD COLUMN description TEXT NOT NULL DEFAULT ''
            """)
        if "results_published" not in exam_columns:
            connection.execute("""
                ALTER TABLE admin_exams
                ADD COLUMN results_published INTEGER NOT NULL DEFAULT 0
            """)

        # Table 3: Student attempts for scheduled admin examinations
        connection.execute("""
            CREATE TABLE IF NOT EXISTS admin_exam_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exam_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                started_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                submitted_at TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress'
                    CHECK(status IN ('in_progress', 'submitted', 'auto_submitted')),
                total_questions INTEGER NOT NULL DEFAULT 0,
                total_marks REAL NOT NULL DEFAULT 0,
                obtained_marks REAL NOT NULL DEFAULT 0,
                correct_answers INTEGER NOT NULL DEFAULT 0,
                wrong_answers INTEGER NOT NULL DEFAULT 0,
                unanswered INTEGER NOT NULL DEFAULT 0,
                percentage REAL NOT NULL DEFAULT 0,
                result_status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK(result_status IN ('Pending', 'Pass', 'Fail')),
                UNIQUE(exam_id, user_id),
                FOREIGN KEY (exam_id)
                    REFERENCES admin_exams(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        # Table 4: Student answers per question in an attempt
        connection.execute("""
            CREATE TABLE IF NOT EXISTS admin_exam_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attempt_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                selected_answer TEXT
                    CHECK(selected_answer IN ('A', 'B', 'C', 'D')),
                is_correct INTEGER NOT NULL DEFAULT 0,
                marks_awarded REAL NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                UNIQUE(attempt_id, question_id),
                FOREIGN KEY (attempt_id)
                    REFERENCES admin_exam_attempts(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (question_id)
                    REFERENCES admin_exam_questions(id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_admin_attempts_exam
            ON admin_exam_attempts(exam_id)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_admin_attempts_user
            ON admin_exam_attempts(user_id)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_admin_answers_attempt
            ON admin_exam_answers(attempt_id)
        """)

        connection.commit()
        print("Admin exam tables created successfully!")

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()

# ---------------------------------
# CREATE ADMIN EXAM
# ---------------------------------

def create_admin_exam(
    exam_title,
    subject,
    difficulty,
    duration_minutes,
    start_time,
    end_time,
    created_by
):

    connection = get_connection()

    try:

        cursor = connection.execute("""
            INSERT INTO admin_exams (
                exam_title,
                subject,
                difficulty,
                duration_minutes,
                start_time,
                end_time,
                status,
                created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Draft', ?)
        """, (
            exam_title,
            subject,
            difficulty,
            duration_minutes,
            start_time,
            end_time,
            created_by
        ))

        exam_id = cursor.lastrowid

        connection.commit()

        return exam_id

    except Exception:

        connection.rollback()
        raise

    finally:

        connection.close()









# ---------------------------------
# SCHEDULED ONLINE EXAMINATION HELPERS
# ---------------------------------

def _format_question_row(row, include_answers=True):
    """Format a question database row for API responses."""
    data = {
        "id": row["id"],
        "exam_id": row["exam_id"],
        "question": row["question"],
        "options": {
            "A": row["option_a"],
            "B": row["option_b"],
            "C": row["option_c"],
            "D": row["option_d"]
        },
        "marks": row["marks"]
    }
    if include_answers:
        data["correct_answer"] = row["correct_answer"]
        data["explanation"] = row["explanation"] or ""
    return data


def _compute_exam_availability(exam_row, now=None):
    """Return runtime availability label based on status and schedule."""
    status = exam_row["status"]
    if status == "Draft":
        return "Draft"
    if status == "Closed":
        return "Closed"

    now = now or datetime.now()
    try:
        start_dt = datetime.fromisoformat(exam_row["start_time"])
        end_dt = datetime.fromisoformat(exam_row["end_time"])
    except (ValueError, TypeError):
        return "Scheduled"

    if now < start_dt:
        return "Upcoming"
    if now < end_dt:
        return "Active"
    return "Ended"


def _finalize_attempt(connection, attempt_id, auto_submitted=False, submitted_at=None):
    """Score saved answers and finalize an in-progress exam attempt atomically."""
    attempt = connection.execute(
        "SELECT * FROM admin_exam_attempts WHERE id = ?",
        (attempt_id,)
    ).fetchone()

    if attempt is None or attempt["status"] != "in_progress":
        return False

    questions = connection.execute(
        "SELECT * FROM admin_exam_questions WHERE exam_id = ? ORDER BY id ASC",
        (attempt["exam_id"],)
    ).fetchall()

    saved_rows = connection.execute(
        "SELECT question_id, selected_answer FROM admin_exam_answers WHERE attempt_id = ?",
        (attempt_id,)
    ).fetchall()
    saved_map = {row["question_id"]: row["selected_answer"] for row in saved_rows}

    total_questions = len(questions)
    total_marks = round(sum(float(q["marks"]) for q in questions), 2)
    obtained_marks = 0.0
    correct_answers = 0
    wrong_answers = 0
    unanswered = 0
    now_iso = submitted_at or datetime.now().isoformat(timespec="seconds")

    for question in questions:
        selected = saved_map.get(question["id"])
        q_marks = float(question["marks"])
        if selected is None:
            unanswered += 1
            is_correct = 0
            awarded = 0.0
        elif selected == question["correct_answer"]:
            correct_answers += 1
            is_correct = 1
            awarded = q_marks
            obtained_marks += q_marks
        else:
            wrong_answers += 1
            is_correct = 0
            awarded = 0.0

        connection.execute("""
            INSERT INTO admin_exam_answers (
                attempt_id, question_id, selected_answer, is_correct, marks_awarded, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                is_correct = excluded.is_correct,
                marks_awarded = excluded.marks_awarded,
                updated_at = excluded.updated_at
        """, (attempt_id, question["id"], selected, is_correct, round(awarded, 2), now_iso))

    obtained_marks = round(obtained_marks, 2)
    percentage = round((obtained_marks / total_marks) * 100, 2) if total_marks > 0 else 0.0
    result_status = "Pass" if percentage >= 40 else "Fail"
    final_status = "auto_submitted" if auto_submitted else "submitted"

    cursor = connection.execute("""
        UPDATE admin_exam_attempts
        SET
            submitted_at = ?,
            status = ?,
            total_questions = ?,
            total_marks = ?,
            obtained_marks = ?,
            correct_answers = ?,
            wrong_answers = ?,
            unanswered = ?,
            percentage = ?,
            result_status = ?
        WHERE id = ? AND status = 'in_progress'
    """, (
        now_iso,
        final_status,
        total_questions,
        total_marks,
        obtained_marks,
        correct_answers,
        wrong_answers,
        unanswered,
        percentage,
        result_status,
        attempt_id
    ))

    return cursor.rowcount == 1


def _expire_stale_attempts(connection, exam_id=None, user_id=None):
    """Auto-submit any in-progress attempts whose expiration time has passed."""
    clauses = ["status = 'in_progress'"]
    params = []
    if exam_id is not None:
        clauses.append("exam_id = ?")
        params.append(exam_id)
    if user_id is not None:
        clauses.append("user_id = ?")
        params.append(user_id)

    rows = connection.execute(
        f"SELECT id, expires_at FROM admin_exam_attempts WHERE {' AND '.join(clauses)}",
        tuple(params)
    ).fetchall()

    now = datetime.now()
    changed = False
    for row in rows:
        try:
            expires_dt = datetime.fromisoformat(row["expires_at"])
        except (ValueError, TypeError):
            continue
        if now >= expires_dt:
            if _finalize_attempt(
                connection,
                row["id"],
                auto_submitted=True,
                submitted_at=row["expires_at"]
            ):
                changed = True

    if changed:
        connection.commit()


def _format_exam_summary(connection, exam_row, now=None):
    """Build admin exam dictionary with aggregate question and attempt stats."""
    counts = connection.execute("""
        SELECT
            COUNT(*) AS question_count,
            COALESCE(SUM(marks), 0) AS total_marks
        FROM admin_exam_questions
        WHERE exam_id = ?
    """, (exam_row["id"],)).fetchone()

    attempt_counts = connection.execute("""
        SELECT
            COUNT(*) AS attempt_count,
            SUM(CASE WHEN status != 'in_progress' THEN 1 ELSE 0 END) AS submitted_count
        FROM admin_exam_attempts
        WHERE exam_id = ?
    """, (exam_row["id"],)).fetchone()

    return {
        "id": exam_row["id"],
        "exam_title": exam_row["exam_title"],
        "subject": exam_row["subject"],
        "description": exam_row["description"] or "",
        "difficulty": exam_row["difficulty"],
        "duration_minutes": exam_row["duration_minutes"],
        "start_time": exam_row["start_time"],
        "end_time": exam_row["end_time"],
        "status": exam_row["status"],
        "availability": _compute_exam_availability(exam_row, now=now),
        "results_published": bool(exam_row["results_published"]),
        "question_count": counts["question_count"] or 0,
        "total_marks": round(float(counts["total_marks"] or 0), 2),
        "attempt_count": attempt_counts["attempt_count"] or 0,
        "submitted_count": attempt_counts["submitted_count"] or 0,
        "created_by": exam_row["created_by"],
        "created_at": exam_row["created_at"]
    }


def create_scheduled_exam(
    exam_title,
    subject,
    difficulty,
    duration_minutes,
    start_time,
    end_time,
    created_by,
    description=""
):
    """Create a scheduled admin examination with description support."""
    connection = get_connection()
    try:
        cursor = connection.execute("""
            INSERT INTO admin_exams (
                exam_title, subject, description, difficulty,
                duration_minutes, start_time, end_time,
                status, results_published, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Draft', 0, ?)
        """, (
            exam_title,
            subject,
            description,
            difficulty,
            duration_minutes,
            start_time,
            end_time,
            created_by
        ))
        exam_id = cursor.lastrowid
        connection.commit()
        return exam_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_admin_exams():
    """Return all examinations for the admin dashboard."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection)
        rows = connection.execute(
            "SELECT * FROM admin_exams ORDER BY id DESC"
        ).fetchall()
        now = datetime.now()
        return [_format_exam_summary(connection, row, now=now) for row in rows]
    finally:
        connection.close()


def get_admin_exam_by_id(exam_id):
    """Return full examination details and questions for admins."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return None

        question_rows = connection.execute(
            "SELECT * FROM admin_exam_questions WHERE exam_id = ? ORDER BY id ASC",
            (exam_id,)
        ).fetchall()

        summary = _format_exam_summary(connection, exam_row)
        summary["questions"] = [
            _format_question_row(q, include_answers=True) for q in question_rows
        ]
        return summary
    finally:
        connection.close()


def update_admin_exam(
    exam_id,
    exam_title,
    subject,
    description,
    difficulty,
    duration_minutes,
    start_time,
    end_time
):
    """Update an examination according to its current status and attempts."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return {"error": "Examination not found!", "status_code": 404}

        if exam_row["status"] == "Closed":
            return {
                "error": "Closed examinations cannot be edited.",
                "status_code": 400
            }

        attempt_count = connection.execute(
            "SELECT COUNT(*) FROM admin_exam_attempts WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()[0]

        if exam_row["status"] == "Published" and attempt_count > 0:
            # Protect active/submitted attempts: only allow title, description, and extending end_time
            if (
                subject != exam_row["subject"]
                or difficulty != exam_row["difficulty"]
                or duration_minutes != exam_row["duration_minutes"]
                or start_time != exam_row["start_time"]
            ):
                return {
                    "error": (
                        "Cannot change subject, difficulty, duration, or start time "
                        "after students have started the examination."
                    ),
                    "status_code": 400
                }
            if datetime.fromisoformat(end_time) < datetime.fromisoformat(exam_row["end_time"]):
                return {
                    "error": "Cannot shorten end time after students have started the examination.",
                    "status_code": 400
                }

        connection.execute("""
            UPDATE admin_exams
            SET
                exam_title = ?,
                subject = ?,
                description = ?,
                difficulty = ?,
                duration_minutes = ?,
                start_time = ?,
                end_time = ?
            WHERE id = ?
        """, (
            exam_title,
            subject,
            description,
            difficulty,
            duration_minutes,
            start_time,
            end_time,
            exam_id
        ))
        connection.commit()

        updated = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        return {"exam": _format_exam_summary(connection, updated)}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def delete_admin_exam(exam_id):
    """Delete an examination when permitted by its status and attempt history."""
    connection = get_connection()
    try:
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return {"error": "Examination not found!", "status_code": 404}

        if exam_row["status"] == "Published":
            return {
                "error": "Close or unpublish the examination before deleting.",
                "status_code": 400
            }

        attempt_count = connection.execute(
            "SELECT COUNT(*) FROM admin_exam_attempts WHERE exam_id = ?",
            (exam_id,)
        ).fetchone()[0]

        if attempt_count > 0:
            return {
                "error": "Cannot delete an examination that has student attempts.",
                "status_code": 400
            }

        connection.execute("DELETE FROM admin_exams WHERE id = ?", (exam_id,))
        connection.commit()
        return {"message": "Examination deleted successfully!"}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def update_admin_exam_status(exam_id, new_status):
    """Change examination availability status (Draft, Published, Closed)."""
    if new_status not in ("Draft", "Published", "Closed"):
        return {"error": "Invalid examination status!", "status_code": 400}

    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return {"error": "Examination not found!", "status_code": 404}

        if new_status == "Published":
            question_count = connection.execute(
                "SELECT COUNT(*) FROM admin_exam_questions WHERE exam_id = ?",
                (exam_id,)
            ).fetchone()[0]
            if question_count == 0:
                return {
                    "error": "Add at least one question before publishing the examination!",
                    "status_code": 400
                }

        if new_status == "Draft":
            attempt_count = connection.execute(
                "SELECT COUNT(*) FROM admin_exam_attempts WHERE exam_id = ?",
                (exam_id,)
            ).fetchone()[0]
            if attempt_count > 0:
                return {
                    "error": "Cannot revert to Draft after students have started the examination.",
                    "status_code": 400
                }

        if new_status == "Closed":
            # Auto-submit any active attempts when an exam is closed manually
            active_rows = connection.execute(
                "SELECT id FROM admin_exam_attempts WHERE exam_id = ? AND status = 'in_progress'",
                (exam_id,)
            ).fetchall()
            for row in active_rows:
                _finalize_attempt(connection, row["id"], auto_submitted=True)

        connection.execute(
            "UPDATE admin_exams SET status = ? WHERE id = ?",
            (new_status, exam_id)
        )
        connection.commit()

        updated = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        return {"exam": _format_exam_summary(connection, updated)}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def set_admin_exam_results_published(exam_id, published):
    """Publish or hide examination results for students."""
    connection = get_connection()
    try:
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return {"error": "Examination not found!", "status_code": 404}

        connection.execute(
            "UPDATE admin_exams SET results_published = ? WHERE id = ?",
            (1 if published else 0, exam_id)
        )
        connection.commit()

        updated = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        return {"exam": _format_exam_summary(connection, updated)}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _ensure_questions_editable(connection, exam_id, allow_add_during_active=False):
    """Verify whether an exam's questions may be added, edited, or removed."""
    exam_row = connection.execute(
        "SELECT * FROM admin_exams WHERE id = ?",
        (exam_id,)
    ).fetchone()
    if exam_row is None:
        return {"error": "Examination not found!", "status_code": 404}

    if exam_row["status"] == "Closed":
        return {
            "error": "Cannot modify questions of a closed examination.",
            "status_code": 400
        }

    if allow_add_during_active:
        return None

    attempt_count = connection.execute(
        "SELECT COUNT(*) FROM admin_exam_attempts WHERE exam_id = ?",
        (exam_id,)
    ).fetchone()[0]
    if attempt_count > 0:
        return {
            "error": "Cannot modify questions after students have started the examination.",
            "status_code": 400
        }

    return None


def add_admin_exam_question(
    exam_id,
    question,
    option_a,
    option_b,
    option_c,
    option_d,
    correct_answer,
    marks=1,
    explanation=""
):
    """Add an MCQ question to an admin examination (allowed while exam is Draft or Published)."""
    connection = get_connection()
    try:
        guard_error = _ensure_questions_editable(
            connection,
            exam_id,
            allow_add_during_active=True
        )
        if guard_error:
            return guard_error

        cursor = connection.execute("""
            INSERT INTO admin_exam_questions (
                exam_id, question, option_a, option_b, option_c, option_d,
                correct_answer, explanation, marks
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            exam_id,
            question,
            option_a,
            option_b,
            option_c,
            option_d,
            correct_answer,
            explanation,
            marks
        ))
        question_id = cursor.lastrowid

        # Keep in-progress attempts aligned with the newly added question
        totals = connection.execute("""
            SELECT COUNT(*) AS question_count, COALESCE(SUM(marks), 0) AS total_marks
            FROM admin_exam_questions
            WHERE exam_id = ?
        """, (exam_id,)).fetchone()
        in_progress_cursor = connection.execute("""
            UPDATE admin_exam_attempts
            SET total_questions = ?, total_marks = ?
            WHERE exam_id = ? AND status = 'in_progress'
        """, (
            totals["question_count"] or 0,
            round(float(totals["total_marks"] or 0), 2),
            exam_id
        ))
        active_attempts_updated = in_progress_cursor.rowcount

        connection.commit()

        row = connection.execute(
            "SELECT * FROM admin_exam_questions WHERE id = ?",
            (question_id,)
        ).fetchone()
        return {
            "question": _format_question_row(row, include_answers=True),
            "added_during_active_exam": active_attempts_updated > 0,
            "active_attempts_updated": active_attempts_updated
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def update_admin_exam_question(
    exam_id,
    question_id,
    question,
    option_a,
    option_b,
    option_c,
    option_d,
    correct_answer,
    marks=1,
    explanation=""
):
    """Update an existing MCQ question when allowed by exam status."""
    connection = get_connection()
    try:
        guard_error = _ensure_questions_editable(connection, exam_id)
        if guard_error:
            return guard_error

        existing = connection.execute(
            "SELECT id FROM admin_exam_questions WHERE id = ? AND exam_id = ?",
            (question_id, exam_id)
        ).fetchone()
        if existing is None:
            return {"error": "Question not found!", "status_code": 404}

        connection.execute("""
            UPDATE admin_exam_questions
            SET
                question = ?,
                option_a = ?,
                option_b = ?,
                option_c = ?,
                option_d = ?,
                correct_answer = ?,
                explanation = ?,
                marks = ?
            WHERE id = ? AND exam_id = ?
        """, (
            question,
            option_a,
            option_b,
            option_c,
            option_d,
            correct_answer,
            explanation,
            marks,
            question_id,
            exam_id
        ))
        connection.commit()

        row = connection.execute(
            "SELECT * FROM admin_exam_questions WHERE id = ?",
            (question_id,)
        ).fetchone()
        return {"question": _format_question_row(row, include_answers=True)}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def delete_admin_exam_question(exam_id, question_id):
    """Delete an MCQ question when allowed by exam status."""
    connection = get_connection()
    try:
        guard_error = _ensure_questions_editable(connection, exam_id)
        if guard_error:
            return guard_error

        cursor = connection.execute(
            "DELETE FROM admin_exam_questions WHERE id = ? AND exam_id = ?",
            (question_id, exam_id)
        )
        if cursor.rowcount == 0:
            return {"error": "Question not found!", "status_code": 404}

        connection.commit()
        return {"message": "Question deleted successfully!"}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_admin_exam_submissions(exam_id):
    """Return participating students, submissions, and aggregate stats for an exam."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return None

        rows = connection.execute("""
            SELECT
                a.*,
                u.name AS student_name,
                u.email AS student_email
            FROM admin_exam_attempts a
            JOIN users u ON a.user_id = u.id
            WHERE a.exam_id = ?
            ORDER BY a.id DESC
        """, (exam_id,)).fetchall()

        submissions = [
            {
                "attempt_id": row["id"],
                "student_id": row["user_id"],
                "student_name": row["student_name"],
                "student_email": row["student_email"],
                "started_at": row["started_at"],
                "submitted_at": row["submitted_at"],
                "status": row["status"],
                "total_questions": row["total_questions"],
                "total_marks": row["total_marks"],
                "obtained_marks": row["obtained_marks"],
                "correct_answers": row["correct_answers"],
                "wrong_answers": row["wrong_answers"],
                "unanswered": row["unanswered"],
                "percentage": row["percentage"],
                "result_status": row["result_status"]
            }
            for row in rows
        ]

        completed = [s for s in submissions if s["status"] != "in_progress"]
        passed = [s for s in completed if s["result_status"] == "Pass"]

        stats = {
            "total_participants": len(submissions),
            "submitted_count": len(completed),
            "in_progress_count": len(submissions) - len(completed),
            "average_percentage": (
                round(sum(s["percentage"] for s in completed) / len(completed), 2)
                if completed else 0
            ),
            "highest_percentage": (
                max(s["percentage"] for s in completed)
                if completed else 0
            ),
            "lowest_percentage": (
                min(s["percentage"] for s in completed)
                if completed else 0
            ),
            "pass_count": len(passed),
            "pass_rate": (
                round((len(passed) / len(completed)) * 100, 2)
                if completed else 0
            )
        }

        return {
            "exam": _format_exam_summary(connection, exam_row),
            "statistics": stats,
            "submissions": submissions
        }
    finally:
        connection.close()


def get_admin_exam_attempt_detail(exam_id, attempt_id):
    """Return full question-by-question answer details for a student's attempt."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id)
        attempt = connection.execute("""
            SELECT
                a.*,
                u.name AS student_name,
                u.email AS student_email
            FROM admin_exam_attempts a
            JOIN users u ON a.user_id = u.id
            WHERE a.id = ? AND a.exam_id = ?
        """, (attempt_id, exam_id)).fetchone()
        if attempt is None:
            return None

        questions = connection.execute(
            "SELECT * FROM admin_exam_questions WHERE exam_id = ? ORDER BY id ASC",
            (exam_id,)
        ).fetchall()
        answers = connection.execute(
            "SELECT * FROM admin_exam_answers WHERE attempt_id = ?",
            (attempt_id,)
        ).fetchall()
        answer_map = {a["question_id"]: a for a in answers}

        details = []
        for q in questions:
            ans = answer_map.get(q["id"])
            item = _format_question_row(q, include_answers=True)
            item["selected_answer"] = ans["selected_answer"] if ans else None
            item["is_correct"] = bool(ans["is_correct"]) if ans else False
            item["marks_awarded"] = ans["marks_awarded"] if ans else 0.0
            details.append(item)

        return {
            "attempt": dict(attempt),
            "answers": details
        }
    finally:
        connection.close()


def _build_student_exam_entry(connection, exam_row, user_id, now=None):
    """Build student-safe exam summary without exposing any answers."""
    now = now or datetime.now()
    counts = connection.execute("""
        SELECT
            COUNT(*) AS question_count,
            COALESCE(SUM(marks), 0) AS total_marks
        FROM admin_exam_questions
        WHERE exam_id = ?
    """, (exam_row["id"],)).fetchone()

    attempt = connection.execute("""
        SELECT * FROM admin_exam_attempts
        WHERE exam_id = ? AND user_id = ?
    """, (exam_row["id"], user_id)).fetchone()

    availability = _compute_exam_availability(exam_row, now=now)
    results_published = bool(exam_row["results_published"])

    attempt_info = None
    if attempt is not None:
        attempt_info = {
            "attempt_id": attempt["id"],
            "status": attempt["status"],
            "started_at": attempt["started_at"],
            "expires_at": attempt["expires_at"],
            "submitted_at": attempt["submitted_at"]
        }
        if attempt["status"] != "in_progress" and results_published:
            attempt_info.update({
                "obtained_marks": attempt["obtained_marks"],
                "total_marks": attempt["total_marks"],
                "percentage": attempt["percentage"],
                "result_status": attempt["result_status"]
            })

    return {
        "id": exam_row["id"],
        "exam_title": exam_row["exam_title"],
        "subject": exam_row["subject"],
        "description": exam_row["description"] or "",
        "difficulty": exam_row["difficulty"],
        "duration_minutes": exam_row["duration_minutes"],
        "start_time": exam_row["start_time"],
        "end_time": exam_row["end_time"],
        "status": exam_row["status"],
        "availability": availability,
        "results_published": results_published,
        "total_questions": counts["question_count"] or 0,
        "total_marks": round(float(counts["total_marks"] or 0), 2),
        "attempt": attempt_info
    }


def get_student_available_exams(user_id):
    """List Published and Closed examinations visible to students."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, user_id=user_id)
        rows = connection.execute("""
            SELECT * FROM admin_exams
            WHERE status IN ('Published', 'Closed')
            ORDER BY start_time DESC, id DESC
        """).fetchall()
        now = datetime.now()
        return [_build_student_exam_entry(connection, row, user_id, now=now) for row in rows]
    finally:
        connection.close()


def get_student_exam_detail(exam_id, user_id):
    """Return student-safe details for a single scheduled exam."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id, user_id=user_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ? AND status IN ('Published', 'Closed')",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return None
        return _build_student_exam_entry(connection, exam_row, user_id)
    finally:
        connection.close()


def start_or_resume_admin_exam_attempt(exam_id, user_id):
    """Start a scheduled exam attempt or resume an active in-progress attempt."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id, user_id=user_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None or exam_row["status"] == "Draft":
            return {"error": "Examination not found!", "status_code": 404}

        questions = connection.execute(
            "SELECT * FROM admin_exam_questions WHERE exam_id = ? ORDER BY id ASC",
            (exam_id,)
        ).fetchall()
        if not questions:
            return {
                "error": "This examination has no questions yet.",
                "status_code": 400
            }

        existing = connection.execute(
            "SELECT * FROM admin_exam_attempts WHERE exam_id = ? AND user_id = ?",
            (exam_id, user_id)
        ).fetchone()

        now = datetime.now()

        if existing is not None:
            if existing["status"] != "in_progress":
                return {
                    "error": "You have already submitted this examination.",
                    "status_code": 409
                }

            expires_dt = datetime.fromisoformat(existing["expires_at"])
            remaining_seconds = max(0, int((expires_dt - now).total_seconds()))
            saved_rows = connection.execute(
                "SELECT question_id, selected_answer FROM admin_exam_answers WHERE attempt_id = ?",
                (existing["id"],)
            ).fetchall()
            saved_answers = {
                str(r["question_id"]): r["selected_answer"]
                for r in saved_rows
                if r["selected_answer"] is not None
            }
            return {
                "attempt_id": existing["id"],
                "exam": _build_student_exam_entry(connection, exam_row, user_id, now=now),
                "started_at": existing["started_at"],
                "expires_at": existing["expires_at"],
                "remaining_seconds": remaining_seconds,
                "questions": [_format_question_row(q, include_answers=False) for q in questions],
                "saved_answers": saved_answers
            }

        if exam_row["status"] != "Published":
            return {
                "error": "This examination is no longer accepting new attempts.",
                "status_code": 400
            }

        start_dt = datetime.fromisoformat(exam_row["start_time"])
        end_dt = datetime.fromisoformat(exam_row["end_time"])

        if now < start_dt:
            return {
                "error": "This examination has not started yet.",
                "status_code": 400
            }
        if now >= end_dt:
            return {
                "error": "The scheduled time window for this examination has ended.",
                "status_code": 400
            }

        duration_end = now + timedelta(minutes=int(exam_row["duration_minutes"]))
        expires_dt = min(duration_end, end_dt)
        started_iso = now.isoformat(timespec="seconds")
        expires_iso = expires_dt.isoformat(timespec="seconds")
        total_marks = round(sum(float(q["marks"]) for q in questions), 2)

        cursor = connection.execute("""
            INSERT INTO admin_exam_attempts (
                exam_id, user_id, started_at, expires_at,
                status, total_questions, total_marks
            )
            VALUES (?, ?, ?, ?, 'in_progress', ?, ?)
        """, (
            exam_id,
            user_id,
            started_iso,
            expires_iso,
            len(questions),
            total_marks
        ))
        attempt_id = cursor.lastrowid
        connection.commit()

        remaining_seconds = max(0, int((expires_dt - now).total_seconds()))
        return {
            "attempt_id": attempt_id,
            "exam": _build_student_exam_entry(connection, exam_row, user_id, now=now),
            "started_at": started_iso,
            "expires_at": expires_iso,
            "remaining_seconds": remaining_seconds,
            "questions": [_format_question_row(q, include_answers=False) for q in questions],
            "saved_answers": {}
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def save_admin_exam_answer(exam_id, user_id, question_id, selected_answer):
    """Save or update a student's selected option for a single question."""
    if selected_answer is not None and selected_answer not in ("A", "B", "C", "D"):
        return {"error": "Invalid answer option!", "status_code": 400}

    connection = get_connection()
    try:
        attempt = connection.execute(
            "SELECT * FROM admin_exam_attempts WHERE exam_id = ? AND user_id = ?",
            (exam_id, user_id)
        ).fetchone()
        if attempt is None:
            return {"error": "Active exam attempt not found!", "status_code": 404}
        if attempt["status"] != "in_progress":
            return {"error": "Examination has already been submitted!", "status_code": 400}

        now = datetime.now()
        expires_dt = datetime.fromisoformat(attempt["expires_at"])
        if now > expires_dt + timedelta(seconds=5):
            _finalize_attempt(
                connection,
                attempt["id"],
                auto_submitted=True,
                submitted_at=attempt["expires_at"]
            )
            connection.commit()
            return {"error": "Examination time has expired!", "status_code": 400}

        question = connection.execute(
            "SELECT id FROM admin_exam_questions WHERE id = ? AND exam_id = ?",
            (question_id, exam_id)
        ).fetchone()
        if question is None:
            return {"error": "Question does not belong to this examination!", "status_code": 404}

        now_iso = now.isoformat(timespec="seconds")
        connection.execute("""
            INSERT INTO admin_exam_answers (
                attempt_id, question_id, selected_answer, is_correct, marks_awarded, updated_at
            )
            VALUES (?, ?, ?, 0, 0, ?)
            ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                selected_answer = excluded.selected_answer,
                updated_at = excluded.updated_at
        """, (attempt["id"], question_id, selected_answer, now_iso))
        connection.commit()

        return {
            "question_id": question_id,
            "selected_answer": selected_answer
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _format_student_result_payload(connection, exam_row, attempt_row):
    """Build student-facing result payload, hiding answers/scores until published."""
    results_published = bool(exam_row["results_published"])
    base = {
        "exam_id": exam_row["id"],
        "exam_title": exam_row["exam_title"],
        "subject": exam_row["subject"],
        "description": exam_row["description"] or "",
        "difficulty": exam_row["difficulty"],
        "attempt_id": attempt_row["id"],
        "status": attempt_row["status"],
        "started_at": attempt_row["started_at"],
        "submitted_at": attempt_row["submitted_at"],
        "total_questions": attempt_row["total_questions"],
        "total_marks": attempt_row["total_marks"],
        "results_published": results_published
    }

    if not results_published:
        base["message"] = (
            "Examination submitted! Results will be visible once published by the administrator."
        )
        return base

    questions = connection.execute(
        "SELECT * FROM admin_exam_questions WHERE exam_id = ? ORDER BY id ASC",
        (exam_row["id"],)
    ).fetchall()
    answers = connection.execute(
        "SELECT * FROM admin_exam_answers WHERE attempt_id = ?",
        (attempt_row["id"],)
    ).fetchall()
    answer_map = {a["question_id"]: a for a in answers}

    review = []
    for q in questions:
        ans = answer_map.get(q["id"])
        item = _format_question_row(q, include_answers=True)
        item["selected_answer"] = ans["selected_answer"] if ans else None
        item["is_correct"] = bool(ans["is_correct"]) if ans else False
        item["marks_awarded"] = ans["marks_awarded"] if ans else 0.0
        review.append(item)

    base.update({
        "obtained_marks": attempt_row["obtained_marks"],
        "correct_answers": attempt_row["correct_answers"],
        "wrong_answers": attempt_row["wrong_answers"],
        "unanswered": attempt_row["unanswered"],
        "percentage": attempt_row["percentage"],
        "result_status": attempt_row["result_status"],
        "question_review": review
    })
    return base


def submit_admin_exam_attempt(exam_id, user_id, answers=None, auto_submitted=False):
    """Submit an active exam attempt, optionally applying a final answer map."""
    connection = get_connection()
    try:
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return {"error": "Examination not found!", "status_code": 404}

        attempt = connection.execute(
            "SELECT * FROM admin_exam_attempts WHERE exam_id = ? AND user_id = ?",
            (exam_id, user_id)
        ).fetchone()
        if attempt is None:
            return {"error": "Active exam attempt not found!", "status_code": 404}

        if attempt["status"] != "in_progress":
            return {"error": "Examination already submitted!", "status_code": 409}

        if isinstance(answers, dict):
            valid_q_ids = {
                row["id"]
                for row in connection.execute(
                    "SELECT id FROM admin_exam_questions WHERE exam_id = ?",
                    (exam_id,)
                ).fetchall()
            }
            now_iso = datetime.now().isoformat(timespec="seconds")
            for q_id_raw, selected in answers.items():
                try:
                    q_id = int(q_id_raw)
                except (ValueError, TypeError):
                    return {"error": "Invalid question ID in answers!", "status_code": 400}
                if q_id not in valid_q_ids:
                    return {"error": "Question does not belong to this examination!", "status_code": 400}
                if selected is not None and selected not in ("A", "B", "C", "D"):
                    return {"error": "Invalid answer option!", "status_code": 400}

                connection.execute("""
                    INSERT INTO admin_exam_answers (
                        attempt_id, question_id, selected_answer, is_correct, marks_awarded, updated_at
                    )
                    VALUES (?, ?, ?, 0, 0, ?)
                    ON CONFLICT(attempt_id, question_id) DO UPDATE SET
                        selected_answer = excluded.selected_answer,
                        updated_at = excluded.updated_at
                """, (attempt["id"], q_id, selected, now_iso))

        now = datetime.now()
        expires_dt = datetime.fromisoformat(attempt["expires_at"])
        was_auto = bool(auto_submitted) or (now >= expires_dt)

        finalized = _finalize_attempt(
            connection,
            attempt["id"],
            auto_submitted=was_auto
        )
        if not finalized:
            connection.rollback()
            return {"error": "Examination already submitted!", "status_code": 409}

        connection.commit()

        updated_attempt = connection.execute(
            "SELECT * FROM admin_exam_attempts WHERE id = ?",
            (attempt["id"],)
        ).fetchone()
        return _format_student_result_payload(connection, exam_row, updated_attempt)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_student_exam_result(exam_id, user_id):
    """Return a student's submitted exam result (respecting publication state)."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id, user_id=user_id)
        exam_row = connection.execute(
            "SELECT * FROM admin_exams WHERE id = ?",
            (exam_id,)
        ).fetchone()
        if exam_row is None:
            return {"error": "Examination not found!", "status_code": 404}

        attempt = connection.execute(
            "SELECT * FROM admin_exam_attempts WHERE exam_id = ? AND user_id = ?",
            (exam_id, user_id)
        ).fetchone()
        if attempt is None:
            return {"error": "No submission found for this examination!", "status_code": 404}
        if attempt["status"] == "in_progress":
            return {"error": "Examination has not been submitted yet!", "status_code": 400}

        return _format_student_result_payload(connection, exam_row, attempt)
    finally:
        connection.close()


def get_student_scheduled_exam_history(user_id):
    """List a student's completed scheduled examinations."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, user_id=user_id)
        rows = connection.execute("""
            SELECT
                a.*,
                e.exam_title,
                e.subject,
                e.description,
                e.difficulty,
                e.results_published
            FROM admin_exam_attempts a
            JOIN admin_exams e ON a.exam_id = e.id
            WHERE a.user_id = ? AND a.status != 'in_progress'
            ORDER BY a.submitted_at DESC, a.id DESC
        """, (user_id,)).fetchall()

        history = []
        for row in rows:
            published = bool(row["results_published"])
            entry = {
                "attempt_id": row["id"],
                "exam_id": row["exam_id"],
                "exam_title": row["exam_title"],
                "subject": row["subject"],
                "difficulty": row["difficulty"],
                "status": row["status"],
                "submitted_at": row["submitted_at"],
                "total_questions": row["total_questions"],
                "total_marks": row["total_marks"],
                "results_published": published
            }
            if published:
                entry.update({
                    "obtained_marks": row["obtained_marks"],
                    "percentage": row["percentage"],
                    "result_status": row["result_status"]
                })
            history.append(entry)

        return history
    finally:
        connection.close()


# ---------------------------------
# ADMIN AUDIT LOGS
# ---------------------------------

def create_admin_audit_logs_table():
    """Create the admin_audit_logs table if it does not exist."""
    connection = get_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS admin_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER,
                actor_name TEXT,
                actor_email TEXT,
                action TEXT NOT NULL,
                target_user_id INTEGER,
                target_email TEXT,
                details TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (actor_id)
                    REFERENCES users(id)
                    ON DELETE SET NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_audit_logs_created
            ON admin_audit_logs(created_at)
        """)
        connection.commit()
    finally:
        connection.close()


def log_admin_audit(actor_id, action, target_user_id=None, target_email=None, details=""):
    """Record an administrative action in the audit log."""
    connection = get_connection()
    try:
        actor_name = None
        actor_email = None
        if actor_id is not None:
            actor = connection.execute(
                "SELECT name, email FROM users WHERE id = ?",
                (actor_id,)
            ).fetchone()
            if actor:
                actor_name = actor["name"]
                actor_email = actor["email"]

        connection.execute("""
            INSERT INTO admin_audit_logs (
                actor_id, actor_name, actor_email,
                action, target_user_id, target_email, details
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            actor_id,
            actor_name,
            actor_email,
            action,
            target_user_id,
            target_email,
            details
        ))
        connection.commit()
    finally:
        connection.close()


def get_admin_audit_logs(limit=100):
    """Retrieve recent admin audit log entries."""
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT *
            FROM admin_audit_logs
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


# ---------------------------------
# COURSES MANAGEMENT
# ---------------------------------

def create_courses_table():
    """Create the courses table if it does not exist."""
    connection = get_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                instructor TEXT NOT NULL DEFAULT '',
                level TEXT NOT NULL DEFAULT 'Beginner'
                    CHECK(level IN ('Beginner', 'Intermediate', 'Advanced')),
                duration TEXT NOT NULL DEFAULT '',
                material_filename TEXT DEFAULT NULL,
                resource_url TEXT NOT NULL DEFAULT '',
                is_published INTEGER NOT NULL DEFAULT 1,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (created_by)
                    REFERENCES users(id)
                    ON DELETE SET NULL
            )
        """)
        connection.commit()
    finally:
        connection.close()


def create_course(
    title,
    category,
    description="",
    instructor="",
    level="Beginner",
    duration="",
    material_filename=None,
    resource_url="",
    is_published=True,
    created_by=None
):
    """Insert a new course record and return the created row."""
    connection = get_connection()
    try:
        cursor = connection.execute("""
            INSERT INTO courses (
                title, category, description, instructor, level,
                duration, material_filename, resource_url, is_published, created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            title,
            category,
            description,
            instructor,
            level,
            duration,
            material_filename,
            resource_url,
            1 if is_published else 0,
            created_by
        ))
        course_id = cursor.lastrowid
        connection.commit()
        row = connection.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return dict(row) if row else None
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_all_courses(published_only=False):
    """Retrieve uploaded courses (all for admin, published-only for students)."""
    connection = get_connection()
    try:
        query = """
            SELECT c.*, u.name AS uploaded_by_name
            FROM courses c
            LEFT JOIN users u ON c.created_by = u.id
        """
        if published_only:
            query += " WHERE c.is_published = 1"
        query += " ORDER BY c.id DESC"
        rows = connection.execute(query).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_course_by_id(course_id):
    """Fetch a single course by ID."""
    connection = get_connection()
    try:
        row = connection.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def toggle_course_published(course_id, is_published):
    """Publish or unpublish a course."""
    connection = get_connection()
    try:
        cursor = connection.execute(
            "UPDATE courses SET is_published = ? WHERE id = ?",
            (1 if is_published else 0, course_id)
        )
        connection.commit()
        if cursor.rowcount == 0:
            return None
        row = connection.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def delete_course(course_id):
    """Delete a course and return its stored filename (if any) for cleanup."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT material_filename FROM courses WHERE id = ?",
            (course_id,)
        ).fetchone()
        if row is None:
            return {"error": "Course not found!"}
        filename = row["material_filename"]
        connection.execute("DELETE FROM courses WHERE id = ?", (course_id,))
        connection.commit()
        return {"deleted": True, "material_filename": filename}
    finally:
        connection.close()


def get_student_active_exam_questions(exam_id, user_id):
    """Return latest questions for a student's active in-progress exam attempt (no answers)."""
    connection = get_connection()
    try:
        _expire_stale_attempts(connection, exam_id=exam_id, user_id=user_id)
        attempt = connection.execute(
            "SELECT * FROM admin_exam_attempts WHERE exam_id = ? AND user_id = ?",
            (exam_id, user_id)
        ).fetchone()
        if attempt is None:
            return {"error": "Active exam attempt not found!", "status_code": 404}
        if attempt["status"] != "in_progress":
            return {"error": "Examination has already been submitted!", "status_code": 409}

        questions = connection.execute(
            "SELECT * FROM admin_exam_questions WHERE exam_id = ? ORDER BY id ASC",
            (exam_id,)
        ).fetchall()
        saved_rows = connection.execute(
            "SELECT question_id, selected_answer FROM admin_exam_answers WHERE attempt_id = ?",
            (attempt["id"],)
        ).fetchall()
        saved_answers = {
            str(r["question_id"]): r["selected_answer"]
            for r in saved_rows
            if r["selected_answer"] is not None
        }
        now = datetime.now()
        expires_dt = datetime.fromisoformat(attempt["expires_at"])
        remaining_seconds = max(0, int((expires_dt - now).total_seconds()))
        return {
            "attempt_id": attempt["id"],
            "remaining_seconds": remaining_seconds,
            "total_questions": len(questions),
            "total_marks": round(sum(float(q["marks"]) for q in questions), 2),
            "questions": [_format_question_row(q, include_answers=False) for q in questions],
            "saved_answers": saved_answers
        }
    finally:
        connection.close()


# ---------------------------------
# LOGIN EMAIL OTP DATABASE HELPERS
# ---------------------------------

def create_login_otps_table():
    """Create the login_otps table for two-step email OTP verification."""
    connection = get_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS login_otps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                email TEXT NOT NULL,
                otp_hash TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_login_otps_user
            ON login_otps(user_id)
        """)
        connection.commit()
        print("Login OTPs table initialized successfully!")
    finally:
        connection.close()


def create_login_otp_record(user_id, email, otp_hash, created_at, expires_at):
    """Insert a new hashed login OTP record and return its ID."""
    connection = get_connection()
    try:
        cursor = connection.execute("""
            INSERT INTO login_otps (user_id, email, otp_hash, attempts, used, created_at, expires_at)
            VALUES (?, ?, ?, 0, 0, ?, ?)
        """, (user_id, email, otp_hash, created_at, expires_at))
        otp_id = cursor.lastrowid
        connection.commit()
        return otp_id
    finally:
        connection.close()


def get_login_otp_by_id(otp_id):
    """Fetch a login OTP record by ID."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT * FROM login_otps WHERE id = ?",
            (otp_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def get_latest_login_otp(user_id):
    """Fetch the most recent login OTP record for a user."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT * FROM login_otps WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def increment_login_otp_attempts(otp_id):
    """Increment failed verification attempts and return the updated count."""
    connection = get_connection()
    try:
        connection.execute(
            "UPDATE login_otps SET attempts = attempts + 1 WHERE id = ?",
            (otp_id,)
        )
        connection.commit()
        row = connection.execute(
            "SELECT attempts FROM login_otps WHERE id = ?",
            (otp_id,)
        ).fetchone()
        return row["attempts"] if row else 0
    finally:
        connection.close()


def invalidate_user_login_otps(user_id):
    """Mark all existing unused OTPs for a user as used."""
    connection = get_connection()
    try:
        connection.execute(
            "UPDATE login_otps SET used = 1 WHERE user_id = ? AND used = 0",
            (user_id,)
        )
        connection.commit()
    finally:
        connection.close()


def mark_user_otp_verified(user_id):
    """Mark a user as having completed their first-time Email OTP verification."""
    connection = get_connection()
    try:
        connection.execute(
            "UPDATE users SET otp_verified = 1 WHERE id = ?",
            (user_id,)
        )
        connection.commit()
    finally:
        connection.close()


def mark_login_otp_used(otp_id):
    """Atomically mark a login OTP as used; returns True if it was previously unused."""
    connection = get_connection()
    try:
        cursor = connection.execute(
            "UPDATE login_otps SET used = 1 WHERE id = ? AND used = 0",
            (otp_id,)
        )
        connection.commit()
        return cursor.rowcount == 1
    finally:
        connection.close()


def get_user_profile(user_id):
    """Fetch profile details for any user by ID (excluding password)."""
    connection = get_connection()
    try:
        row = connection.execute("""
            SELECT
                id, name, email, role, admin_role, is_active, created_at,
                phone, student_id_number, department, date_of_birth,
                gender, city, address, bio, profile_picture
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()
        if row is None:
            return None
        profile = dict(row)
        pic = (profile.get("profile_picture") or "").strip()
        profile["profile_picture_url"] = f"/profile-pictures/{pic}" if pic else None
        return profile
    finally:
        connection.close()


def update_user_profile(
    user_id,
    name,
    phone="",
    student_id_number="",
    department="",
    date_of_birth="",
    gender="",
    city="",
    address="",
    bio=""
):
    """Update editable profile fields for a user and return the updated profile."""
    connection = get_connection()
    try:
        cursor = connection.execute("""
            UPDATE users
            SET
                name = ?,
                phone = ?,
                student_id_number = ?,
                department = ?,
                date_of_birth = ?,
                gender = ?,
                city = ?,
                address = ?,
                bio = ?
            WHERE id = ?
        """, (
            name,
            phone,
            student_id_number,
            department,
            date_of_birth,
            gender,
            city,
            address,
            bio,
            user_id
        ))
        connection.commit()
        if cursor.rowcount == 0:
            return None
    finally:
        connection.close()
    return get_user_profile(user_id)


def update_user_profile_picture(user_id, filename):
    """Set or clear a user's stored profile picture filename, returning the previous filename."""
    connection = get_connection()
    try:
        row = connection.execute(
            "SELECT profile_picture FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()
        if row is None:
            return {"error": "User not found!"}
        old_filename = (row["profile_picture"] or "").strip()
        connection.execute(
            "UPDATE users SET profile_picture = ? WHERE id = ?",
            (filename or "", user_id)
        )
        connection.commit()
        return {"old_filename": old_filename, "new_filename": filename or ""}
    finally:
        connection.close()


def create_user_login_activity_table():
    """Create the user_login_activity table for daily login heatmap tracking."""
    connection = get_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_login_activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                login_date TEXT NOT NULL,
                login_count INTEGER NOT NULL DEFAULT 1,
                last_login_at TEXT NOT NULL,
                UNIQUE(user_id, login_date),
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_login_activity_user_date
            ON user_login_activity(user_id, login_date)
        """)
        connection.commit()
        print("User login activity table initialized successfully!")
    finally:
        connection.close()


def record_user_login_activity(user_id, now=None):
    """Increment the daily login count for a user."""
    now = now or datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    now_iso = now.isoformat(timespec="seconds")
    connection = get_connection()
    try:
        connection.execute("""
            INSERT INTO user_login_activity (user_id, login_date, login_count, last_login_at)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(user_id, login_date) DO UPDATE SET
                login_count = login_count + 1,
                last_login_at = excluded.last_login_at
        """, (user_id, today_str, now_iso))
        connection.commit()
    finally:
        connection.close()


def get_user_login_activity(user_id, days=365):
    """Return GitHub-style daily login activity heatmap data and streak metrics."""
    days = max(7, min(366, int(days)))
    today = datetime.now().date()
    start_date = today - timedelta(days=days - 1)
    start_str = start_date.isoformat()
    today_str = today.isoformat()

    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT login_date, login_count, last_login_at
            FROM user_login_activity
            WHERE user_id = ? AND login_date >= ? AND login_date <= ?
            ORDER BY login_date ASC
        """, (user_id, start_str, today_str)).fetchall()
    finally:
        connection.close()

    count_map = {row["login_date"]: int(row["login_count"] or 0) for row in rows}

    # Build continuous day list from start_date to today
    max_count = max(count_map.values(), default=0)
    day_entries = []
    total_logins = 0
    active_days = 0
    longest_streak = 0
    running_streak = 0

    for offset in range(days):
        d = start_date + timedelta(days=offset)
        d_str = d.isoformat()
        count = count_map.get(d_str, 0)
        total_logins += count
        if count > 0:
            active_days += 1
            running_streak += 1
            if running_streak > longest_streak:
                longest_streak = running_streak
        else:
            running_streak = 0

        if count == 0:
            level = 0
        elif count == 1:
            level = 1
        elif count == 2:
            level = 2
        elif count <= 4 or (max_count > 4 and count < max_count):
            level = 3
        else:
            level = 4

        day_entries.append({
            "date": d_str,
            "count": count,
            "level": level
        })

    # Compute current streak ending today (or yesterday if today hasn't been logged yet)
    current_streak = 0
    cursor_date = today if count_map.get(today_str, 0) > 0 else (today - timedelta(days=1))
    while count_map.get(cursor_date.isoformat(), 0) > 0:
        current_streak += 1
        cursor_date -= timedelta(days=1)

    return {
        "range_days": days,
        "start_date": start_str,
        "end_date": today_str,
        "total_logins": total_logins,
        "active_days": active_days,
        "today_logins": count_map.get(today_str, 0),
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "days": day_entries
    }


def _classify_performance_grade(avg_score, total_count):
    """Map an average percentage score to a readable performance rating."""
    if total_count == 0:
        return "No Exams Yet"
    if avg_score >= 85:
        return "Excellent"
    if avg_score >= 75:
        return "Very Good"
    if avg_score >= 60:
        return "Good"
    if avg_score >= 40:
        return "Average"
    return "Needs Improvement"


def get_student_performance_summary(user_id):
    """Return combined AI practice + published scheduled exam performance and platform average."""
    connection = get_connection()
    try:
        # AI practice quizzes for this student
        ai_rows = connection.execute("""
            SELECT topic, percentage, status, created_at
            FROM quiz_results
            WHERE user_id = ?
            ORDER BY id ASC
        """, (user_id,)).fetchall()

        # Published scheduled exam attempts for this student (unpublished scores stay hidden)
        sched_rows = connection.execute("""
            SELECT
                e.subject AS topic,
                e.exam_title AS label,
                a.percentage,
                a.result_status AS status,
                COALESCE(a.submitted_at, a.started_at) AS created_at
            FROM admin_exam_attempts a
            JOIN admin_exams e ON a.exam_id = e.id
            WHERE a.user_id = ?
              AND a.status != 'in_progress'
              AND e.results_published = 1
            ORDER BY a.id ASC
        """, (user_id,)).fetchall()

        # Total submitted scheduled exams (including pending results) for attempt count display
        total_sched_submitted = connection.execute("""
            SELECT COUNT(*)
            FROM admin_exam_attempts
            WHERE user_id = ? AND status != 'in_progress'
        """, (user_id,)).fetchone()[0]

        # Platform-wide average (aggregate only — no other student's data leaked)
        platform_ai = connection.execute("""
            SELECT COUNT(*) AS cnt, COALESCE(SUM(percentage), 0) AS total
            FROM quiz_results
        """).fetchone()
        platform_sched = connection.execute("""
            SELECT COUNT(*) AS cnt, COALESCE(SUM(a.percentage), 0) AS total
            FROM admin_exam_attempts a
            JOIN admin_exams e ON a.exam_id = e.id
            WHERE a.status != 'in_progress' AND e.results_published = 1
        """).fetchone()

        platform_count = (platform_ai["cnt"] or 0) + (platform_sched["cnt"] or 0)
        platform_sum = float(platform_ai["total"] or 0) + float(platform_sched["total"] or 0)
        class_average = round(platform_sum / platform_count, 2) if platform_count > 0 else 0.0

        ai_scores = [float(r["percentage"] or 0) for r in ai_rows]
        sched_scores = [float(r["percentage"] or 0) for r in sched_rows]
        all_scores = ai_scores + sched_scores

        ai_avg = round(sum(ai_scores) / len(ai_scores), 2) if ai_scores else 0.0
        sched_avg = round(sum(sched_scores) / len(sched_scores), 2) if sched_scores else 0.0
        overall_avg = round(sum(all_scores) / len(all_scores), 2) if all_scores else 0.0
        highest_score = round(max(all_scores), 2) if all_scores else 0.0
        lowest_score = round(min(all_scores), 2) if all_scores else 0.0

        # Build recent trend (up to last 8 scored exams combined chronologically)
        combined = []
        for r in ai_rows:
            combined.append({
                "label": r["topic"],
                "type": "AI Practice",
                "percentage": round(float(r["percentage"] or 0), 2),
                "status": r["status"],
                "date": r["created_at"] or ""
            })
        for r in sched_rows:
            combined.append({
                "label": r["label"] or r["topic"],
                "type": "Scheduled",
                "percentage": round(float(r["percentage"] or 0), 2),
                "status": r["status"],
                "date": r["created_at"] or ""
            })
        combined.sort(key=lambda item: item["date"])
        recent_trend = combined[-8:]

        # Topic/subject breakdown
        topic_buckets = {}
        for r in ai_rows:
            t = (r["topic"] or "General").strip()
            topic_buckets.setdefault(t, []).append(float(r["percentage"] or 0))
        for r in sched_rows:
            t = (r["topic"] or "General").strip()
            topic_buckets.setdefault(t, []).append(float(r["percentage"] or 0))

        topic_breakdown = sorted(
            [
                {
                    "topic": topic,
                    "attempts": len(scores),
                    "average": round(sum(scores) / len(scores), 2)
                }
                for topic, scores in topic_buckets.items()
            ],
            key=lambda x: x["average"],
            reverse=True
        )[:6]

        passed_count = sum(
            1 for r in list(ai_rows) + list(sched_rows)
            if (r["status"] or "") == "Pass"
        )
        pass_rate = round((passed_count / len(all_scores)) * 100, 1) if all_scores else 0.0
        delta_vs_class = round(overall_avg - class_average, 2) if all_scores and platform_count > 0 else 0.0

        return {
            "overall_average": overall_avg,
            "highest_score": highest_score,
            "lowest_score": lowest_score,
            "total_scored": len(all_scores),
            "total_attempted": len(ai_rows) + int(total_sched_submitted),
            "ai_count": len(ai_rows),
            "ai_average": ai_avg,
            "scheduled_count": len(sched_rows),
            "scheduled_submitted_count": int(total_sched_submitted),
            "scheduled_average": sched_avg,
            "pass_rate": pass_rate,
            "performance_grade": _classify_performance_grade(overall_avg, len(all_scores)),
            "class_average": class_average,
            "delta_vs_class": delta_vs_class,
            "strongest_topic": topic_breakdown[0] if topic_breakdown else None,
            "weakest_topic": topic_breakdown[-1] if topic_breakdown else None,
            "topic_breakdown": topic_breakdown,
            "recent_trend": recent_trend
        }
    finally:
        connection.close()


if __name__ == "__main__":
    create_users_table()
    create_quiz_results_table()
    create_quiz_sessions_table()
    create_admin_exam_tables()
    create_admin_audit_logs_table()
    create_courses_table()
    create_login_otps_table()
    create_user_login_activity_table()
