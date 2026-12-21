import os
import re
import secrets
from dotenv import load_dotenv
from pathlib import Path
from flask import Flask, request, jsonify, session, render_template, redirect, url_for, send_from_directory
from werkzeug.utils import secure_filename

from datetime import datetime

from src.database import (
    create_users_table,
    create_quiz_sessions_table,
    create_quiz_results_table,
    create_quiz_session,
    complete_quiz_session,
    get_quiz_results,
    get_student_dashboard_stats,
    get_admin_dashboard_stats,
    get_student_performance_details,
    create_admin_exam,
    create_admin_exam_tables,
    create_scheduled_exam,
    get_admin_exams,
    get_admin_exam_by_id,
    update_admin_exam,
    delete_admin_exam,
    update_admin_exam_status,
    set_admin_exam_results_published,
    add_admin_exam_question,
    update_admin_exam_question,
    delete_admin_exam_question,
    get_admin_exam_submissions,
    get_admin_exam_attempt_detail,
    get_student_available_exams,
    get_student_exam_detail,
    get_student_active_exam_questions,
    start_or_resume_admin_exam_attempt,
    save_admin_exam_answer,
    submit_admin_exam_attempt,
    get_student_exam_result,
    get_student_scheduled_exam_history,
    create_admin_audit_logs_table,
    get_admin_audit_logs,
    create_courses_table,
    create_course,
    get_all_courses,
    get_course_by_id,
    toggle_course_published,
    delete_course,
    create_login_otps_table,
    mark_user_otp_verified,
    create_user_login_activity_table,
    record_user_login_activity,
    get_user_login_activity,
    get_student_performance_summary,
    get_user_profile,
    update_user_profile,
    update_user_profile_picture
)

from src.authentication import (
    register_user,
    login_user,
    get_user_by_id_for_session,
    is_admin,
    get_all_users,
    deactivate_user,
    activate_user,
    is_user_active,
    ADMIN_ROLES,
    ROLE_DEFAULT_PERMISSIONS,
    ensure_initial_super_admin,
    get_admin_profile,
    is_super_admin,
    has_permission,
    get_all_admins,
    create_admin_account,
    update_admin_account,
    set_admin_active_status,
    reset_admin_password,
    delete_admin_account
)

from src.question_generator import (
    generate_questions,
    prepare_questions_for_student
)

from src.chatbot import chat_with_documents

from src.otp_service import (
    issue_login_otp,
    verify_login_otp
)


# ---------------------------------
# 1. Create Flask Application
# ---------------------------------

app = Flask(__name__)

load_dotenv(override=True)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "talent-sphere-development-key")


# ---------------------------------
# 2. Validate User Session
# ---------------------------------

def validate_session():

    user_id = session.get("user_id")

    if user_id is None:
        return False

    if not is_user_active(user_id):
        session.clear()
        return False

    return True


# ---------------------------------
# 3. Home Route
# ---------------------------------

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register-page")
def register_page():
    return render_template("register.html")

@app.route("/login-page")
def login_page():
    return render_template("login.html")

@app.route("/student-dashboard-page")
def student_dashboard_page():

    if "user_id" not in session:
        return render_template("login.html")

    if not validate_session():
        return redirect(url_for("login_page"))

    return render_template("student_dashboard.html")

@app.route("/exam-page")
def exam_page():

    if "user_id" not in session:
        return render_template("login.html")

    if not validate_session():
        return redirect(url_for("login_page"))

    return render_template("exam.html")

@app.route("/admin-dashboard-page")
def admin_dashboard_page():

    if not validate_session():
        return render_template("login.html")

    if not is_admin(session["user_id"]):
        return "Access denied! Admins only.", 403

    return render_template("admin_dashboard.html")


# ---------------------------------
# Admin: Student Performance Page
# ---------------------------------

@app.route("/admin/student-performance-page/<int:student_id>")
def student_performance_page(student_id):

    if not validate_session():
        return render_template("login.html")

    if not is_admin(session["user_id"]):
        return "Access denied! Admins only.", 403

    details = get_student_performance_details(student_id)

    if details is None:
        return "Student not found!", 404


    if not has_permission(session["user_id"], "view_analytics"):
        return "Access denied! Analytics permission required.", 403


    return render_template(
        "student_performance.html",
        student_id=student_id
    )

# ---------------------------------
# 4. User Registration API
# ---------------------------------

@app.route("/register", methods=["POST"])
def register():

    data = request.get_json(silent=True) or {}

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")

    if not name or not email or not password:
        return jsonify({
            "message": "All fields are required!"
        }), 400

    result = register_user(name, email, password)

    if result == "Registration successful!":
        return jsonify({
            "message": result
        }), 201

    return jsonify({
        "message": result
    }), 409


# ---------------------------------
# 5. User Login API (Two-Step Email OTP)
# ---------------------------------

def _complete_login_session(user_payload):
    session.clear()
    session["user_id"] = user_payload["id"]
    session["name"] = user_payload["name"]
    session["role"] = user_payload["role"]
    if user_payload.get("admin_role"):
        session["admin_role"] = user_payload["admin_role"]
    record_user_login_activity(user_payload["id"])


@app.route("/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    email = data.get("email")
    password = data.get("password")

    if not email or not password:
        return jsonify({
            "message": "Email and password are required!"
        }), 400

    result = login_user(email, password)

    if isinstance(result, dict):
        user_payload = result["user"]

        # Skip Email OTP for returning users who already verified once
        if user_payload.get("otp_verified"):
            _complete_login_session(user_payload)
            return jsonify({
                "otp_required": False,
                "message": "Login successful!",
                "user": user_payload
            }), 200

        otp_result = issue_login_otp(
            user_id=user_payload["id"],
            email=user_payload["email"],
            name=user_payload["name"],
            enforce_cooldown=False
        )
        if "error" in otp_result:
            return jsonify({
                "message": otp_result["error"]
            }), otp_result.get("status_code", 502)

        session.clear()
        session["pending_otp_user_id"] = user_payload["id"]
        session["pending_otp_id"] = otp_result["otp_id"]
        session["pending_otp_email"] = user_payload["email"]
        session["pending_otp_name"] = user_payload["name"]

        response_body = {
            "otp_required": True,
            "message": (
                f"First-time login verification: a 6-digit code has been sent to {otp_result['masked_email']}."
                if otp_result["delivery_mode"] == "email"
                else f"SMTP is not configured. Use the development OTP code for {otp_result['masked_email']}."
            ),
            "email": otp_result["masked_email"],
            "expires_in_seconds": otp_result["expires_in_seconds"],
            "resend_cooldown_seconds": otp_result["resend_cooldown_seconds"],
            "delivery_mode": otp_result["delivery_mode"]
        }
        if otp_result.get("dev_otp"):
            response_body["dev_otp"] = otp_result["dev_otp"]

        return jsonify(response_body), 200

    return jsonify({
        "message": result
    }), 401


@app.route("/login/verify-otp", methods=["POST"])
def login_verify_otp():

    pending_user_id = session.get("pending_otp_user_id")
    pending_otp_id = session.get("pending_otp_id")

    if not pending_user_id or not pending_otp_id:
        return jsonify({
            "message": "Your login session has expired. Please enter your email and password again."
        }), 401

    data = request.get_json(silent=True) or {}
    otp_code = data.get("otp")

    if not isinstance(otp_code, str) or not otp_code.strip():
        return jsonify({
            "message": "Please enter the 6-digit OTP code!"
        }), 400

    verification = verify_login_otp(pending_otp_id, pending_user_id, otp_code)
    if "error" in verification:
        return jsonify({
            "message": verification["error"]
        }), verification.get("status_code", 401)

    user_payload = get_user_by_id_for_session(pending_user_id)
    if user_payload is None:
        session.clear()
        return jsonify({
            "message": "Account not found or has been deactivated!"
        }), 401

    mark_user_otp_verified(pending_user_id)
    user_payload["otp_verified"] = True

    _complete_login_session(user_payload)

    return jsonify({
        "message": "Login successful!",
        "user": user_payload
    }), 200


@app.route("/login/resend-otp", methods=["POST"])
def login_resend_otp():

    pending_user_id = session.get("pending_otp_user_id")
    pending_email = session.get("pending_otp_email")
    pending_name = session.get("pending_otp_name")

    if not pending_user_id or not pending_email:
        return jsonify({
            "message": "No pending login session found. Please sign in again."
        }), 401

    if not is_user_active(pending_user_id):
        session.clear()
        return jsonify({
            "message": "Account has been deactivated!"
        }), 401

    otp_result = issue_login_otp(
        user_id=pending_user_id,
        email=pending_email,
        name=pending_name,
        enforce_cooldown=True
    )
    if "error" in otp_result:
        payload = {"message": otp_result["error"]}
        if otp_result.get("retry_after") is not None:
            payload["retry_after"] = otp_result["retry_after"]
        return jsonify(payload), otp_result.get("status_code", 429)

    session["pending_otp_id"] = otp_result["otp_id"]

    response_body = {
        "message": (
            f"A new 6-digit verification code has been sent to {otp_result['masked_email']}."
            if otp_result["delivery_mode"] == "email"
            else f"A new development OTP code has been generated for {otp_result['masked_email']}."
        ),
        "email": otp_result["masked_email"],
        "expires_in_seconds": otp_result["expires_in_seconds"],
        "resend_cooldown_seconds": otp_result["resend_cooldown_seconds"],
        "delivery_mode": otp_result["delivery_mode"]
    }
    if otp_result.get("dev_otp"):
        response_body["dev_otp"] = otp_result["dev_otp"]

    return jsonify(response_body), 200


@app.route("/login/cancel-otp", methods=["POST"])
def login_cancel_otp():
    for key in ("pending_otp_user_id", "pending_otp_id", "pending_otp_email", "pending_otp_name"):
        session.pop(key, None)
    return jsonify({"message": "OTP verification canceled."}), 200


# ---------------------------------
# 6. User Dashboard
# ---------------------------------

@app.route("/dashboard")
def dashboard():

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    return jsonify({
        "message": "Welcome to your dashboard!",
        "name": session["name"],
        "role": session["role"]
    }), 200


# ---------------------------------
# 7. Admin Dashboard
# ---------------------------------

@app.route("/admin/dashboard")
def admin_dashboard():

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    return jsonify({
        "message": "Welcome to the Admin Dashboard!",
        "name": session["name"],
        "role": "admin",
        "admin_role": (get_admin_profile(session["user_id"]) or {}).get("admin_role"),
        "permissions": (get_admin_profile(session["user_id"]) or {}).get("permissions", [])
    }), 200


# ---------------------------------
# 8. Admin: View All Registered Users
# ---------------------------------

@app.route("/admin/users", methods=["GET"])
def admin_users():

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    if not has_permission(session["user_id"], "manage_users"):
        return jsonify({
            "message": "Access denied! User management permission required."
        }), 403

    users = get_all_users()

    return jsonify({
        "message": "Users retrieved successfully!",
        "total_users": len(users),
        "users": users
    }), 200


# ---------------------------------
# 9. Admin: Deactivate User
# ---------------------------------

@app.route("/admin/users/<int:user_id>/deactivate", methods=["POST"])
def admin_deactivate_user(user_id):

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    if not has_permission(session["user_id"], "manage_users"):
        return jsonify({
            "message": "Access denied! User management permission required."
        }), 403

    result = deactivate_user(user_id)

    if result == "User deactivated successfully!":
        return jsonify({
            "message": result
        }), 200

    return jsonify({
        "message": result
    }), 400


# ---------------------------------
# 10. Admin: Activate User
# ---------------------------------

@app.route("/admin/users/<int:user_id>/activate", methods=["POST"])
def admin_activate_user(user_id):

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    if not has_permission(session["user_id"], "manage_users"):
        return jsonify({
            "message": "Access denied! User management permission required."
        }), 403

    result = activate_user(user_id)

    if result == "User activated successfully!":
        return jsonify({
            "message": result
        }), 200

    return jsonify({
        "message": result
    }), 400


# ---------------------------------
# 11. Start Online Examination API
# ---------------------------------

@app.route("/exam/start", methods=["POST"])
def start_exam():

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    data = request.get_json(silent=True) or {}

    topic = data.get("topic")
    difficulty = data.get("difficulty", "Easy")
    number_of_questions = data.get("number_of_questions", 5)

    if not isinstance(topic, str) or not topic.strip():
        return jsonify({
            "message": "Please provide an exam topic!"
        }), 400

    if (
        isinstance(number_of_questions, bool)
        or not isinstance(number_of_questions, int)
        or not 1 <= number_of_questions <= 20
    ):
        return jsonify({
            "message": "Number of questions must be between 1 and 20!"
        }), 400

    if difficulty not in ["Easy", "Medium", "Hard"]:
        return jsonify({
            "message": "Invalid difficulty level!"
        }), 400

    # Generate questions using AI
    generated_data = generate_questions(
        topic=topic.strip(),
        difficulty=difficulty,
        number_of_questions=number_of_questions
    )

    if "error" in generated_data:
        return jsonify({
            "message": generated_data["error"]
        }), 400

    # Save the complete questions on the server
    exam_id = create_quiz_session(
        user_id=session["user_id"],
        topic=topic.strip(),
        difficulty=difficulty,
        questions=generated_data["questions"]
    )

    # Remove correct answers before sending questions to student
    student_questions = prepare_questions_for_student(
        generated_data["questions"]
    )

    return jsonify({
        "message": "Examination started successfully!",
        "exam_id": exam_id,
        "topic": topic.strip(),
        "difficulty": difficulty,
        "total_questions": len(student_questions),
        "questions": student_questions
    }), 201


# ---------------------------------
# 12. Submit Examination API
# ---------------------------------

@app.route("/exam/<int:exam_id>/submit", methods=["POST"])
def submit_exam(exam_id):

    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    data = request.get_json(silent=True) or {}
    user_answers = data.get("answers")

    if not isinstance(user_answers, dict):
        return jsonify({
            "message": "Please provide your answers!"
        }), 400

    # Validate answer numbers and option labels
    for question_number, answer in user_answers.items():

        if question_number not in [str(i) for i in range(1, 21)]:
            return jsonify({
                "message": "Invalid question number!"
            }), 400

        if answer not in ["A", "B", "C", "D"]:
            return jsonify({
                "message": "Invalid answer option!"
            }), 400

    result = complete_quiz_session(
        session_id=exam_id,
        user_id=session["user_id"],
        user_answers=user_answers
    )

    if "error" in result:
        return jsonify({
            "message": result["error"]
        }), 400

    return jsonify({
        "message": "Exam submitted successfully!",
        "topic": result["topic"],
        "difficulty": result["difficulty"],
        "result": result["result"]
    }), 200


# ---------------------------------
# 13. Examination History API
# ---------------------------------

@app.route("/exam/history", methods=["GET"])
def exam_history():

    # Check student login
    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    # Get results belonging only to the logged-in student
    results = get_quiz_results(session["user_id"])

    return jsonify({
        "message": "Exam history retrieved successfully!",
        "total_exams": len(results),
        "exam_history": results
    }), 200


# ---------------------------------
# 14. Student Dashboard API
# ---------------------------------

@app.route("/student/dashboard", methods=["GET"])
def student_dashboard():

    # Check student login
    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    user_id = session["user_id"]

    # Get student information
    profile = get_user_profile(user_id) or {}
    user = {
        "id": user_id,
        "name": profile.get("name") or session["name"],
        "email": profile.get("email", ""),
        "role": session["role"],
        "phone": profile.get("phone", ""),
        "student_id_number": profile.get("student_id_number", ""),
        "department": profile.get("department", ""),
        "profile_picture_url": profile.get("profile_picture_url")
    }

    # Get exam statistics, combined performance summary, and daily login activity
    stats = get_student_dashboard_stats(user_id)
    performance_summary = get_student_performance_summary(user_id)
    login_activity = get_user_login_activity(user_id, days=365)

    # Get previous exam results
    recent_results = get_quiz_results(user_id)

    return jsonify({
        "message": "Student dashboard retrieved successfully!",
        "student": user,
        "statistics": stats,
        "performance_summary": performance_summary,
        "login_activity": login_activity,
        "recent_exams": recent_results[:5]
    }), 200


@app.route("/student/login-activity", methods=["GET"])
def student_login_activity():
    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    raw_days = request.args.get("days", "365")
    try:
        days = max(7, min(366, int(raw_days)))
    except ValueError:
        days = 365

    activity = get_user_login_activity(session["user_id"], days=days)
    return jsonify({
        "message": "Login activity retrieved successfully!",
        "login_activity": activity
    }), 200


# ---------------------------------
# 15. Admin Dashboard Statistics API
# ---------------------------------

@app.route("/admin/dashboard/stats", methods=["GET"])
def admin_dashboard_stats():

    # Check whether the user is logged in
    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    # Only admins can view platform-wide statistics
    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    # Retrieve overall platform statistics from the database
    if not has_permission(session["user_id"], "view_analytics"):
        return jsonify({
            "message": "Access denied! Analytics permission required."
        }), 403

    stats = get_admin_dashboard_stats()

    return jsonify({
        "message": "Admin dashboard statistics retrieved successfully!",
        "statistics": stats
    }), 200


# ---------------------------------
# Admin: Individual Student Performance API
# ---------------------------------

@app.route("/admin/students/<int:student_id>/performance", methods=["GET"])
def admin_student_performance(student_id):

    # Check admin login
    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    # Only admins can access student details
    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    if not has_permission(session["user_id"], "view_analytics"):
        return jsonify({
            "message": "Access denied! Analytics permission required."
        }), 403

    # Retrieve individual student performance
    details = get_student_performance_details(student_id)

    if details is None:
        return jsonify({
            "message": "Student not found!"
        }), 404

    pic = (details["student"].get("profile_picture") or "").strip()
    details["student"]["profile_picture_url"] = f"/profile-pictures/{pic}" if pic else None

    return jsonify({
        "message": "Student performance retrieved successfully!",
        "performance": details
    }), 200

# ---------------------------------
# 16. User Logout API
# ---------------------------------

@app.route("/logout", methods=["POST"])
def logout():

    if "user_id" not in session:
        return jsonify({
            "message": "You are not logged in!"
        }), 401

    session.clear()

    return jsonify({
        "message": "Logout successful!"
    }), 200


# ---------------------------------
# ADMIN: CREATE EXAMINATION API
# ---------------------------------

@app.route("/admin/exams/create", methods=["POST"])
def admin_create_exam():

    # 1. Check admin login
    if not validate_session():
        return jsonify({
            "message": "Please login first!"
        }), 401

    # 2. Check admin permission
    if not is_admin(session["user_id"]):
        return jsonify({
            "message": "Access denied! Admins only."
        }), 403

    if not has_permission(session["user_id"], "manage_exams"):
        return jsonify({
            "message": "Access denied! Exam management permission required."
        }), 403

    # 3. Get request data
    data = request.get_json(silent=True) or {}

    exam_title = data.get("exam_title")
    subject = data.get("subject")
    description = data.get("description", "")
    exam_date = data.get("exam_date")
    difficulty = data.get("difficulty")
    duration = data.get("duration_minutes")
    start_time = data.get("start_time")
    end_time = data.get("end_time")

    # 4. Validate required fields
    if not all([
        isinstance(exam_title, str) and exam_title.strip(),
        isinstance(subject, str) and subject.strip(),
        isinstance(difficulty, str),
        start_time,
        end_time
    ]):
        return jsonify({
            "message": "Please provide all required exam details!"
        }), 400

    # 5. Validate difficulty
    if difficulty not in ["Easy", "Medium", "Hard"]:
        return jsonify({
            "message": "Invalid difficulty level!"
        }), 400

    # 6. Validate duration
    if (
        isinstance(duration, bool)
        or not isinstance(duration, int)
        or not 1 <= duration <= 600
    ):
        return jsonify({
            "message": "Duration must be between 1 and 600 minutes!"
        }), 400

    # 7. Validate examination schedule
    try:

        if isinstance(exam_date, str) and exam_date.strip():
            if isinstance(start_time, str) and "T" not in start_time:
                start_time = f"{exam_date.strip()}T{start_time.strip()}"
            if isinstance(end_time, str) and "T" not in end_time:
                end_time = f"{exam_date.strip()}T{end_time.strip()}"

        start_datetime = datetime.fromisoformat(start_time)
        end_datetime = datetime.fromisoformat(end_time)

        if start_datetime >= end_datetime:
            return jsonify({
                "message": "End time must be after start time!"
            }), 400

    except (ValueError, TypeError):
        return jsonify({
            "message": "Invalid examination date or time!"
        }), 400

    # 7b. Validate optional inline custom questions sent during exam creation
    raw_questions = data.get("questions", [])
    parsed_questions = []
    if raw_questions is not None:
        if not isinstance(raw_questions, list):
            return jsonify({
                "message": "Questions must be a list!"
            }), 400
        for idx, q_item in enumerate(raw_questions, start=1):
            if not isinstance(q_item, dict):
                return jsonify({
                    "message": f"Custom question {idx} is invalid!"
                }), 400
            parsed_q, q_err = _parse_question_payload(q_item)
            if q_err:
                err_resp, err_code = q_err
                err_msg = (err_resp.get_json() or {}).get("message", "Invalid question!")
                return jsonify({
                    "message": f"Custom question {idx}: {err_msg}"
                }), err_code
            parsed_questions.append(parsed_q)

    # 8. Create examination in database
    try:

        exam_id = create_scheduled_exam(
            description=description.strip() if isinstance(description, str) else "",
            exam_title=exam_title.strip(),
            subject=subject.strip(),
            difficulty=difficulty,
            duration_minutes=duration,
            start_time=start_time,
            end_time=end_time,
            created_by=session["user_id"]
        )

        questions_added = 0
        for parsed_q in parsed_questions:
            add_res = add_admin_exam_question(exam_id=exam_id, **parsed_q)
            if "error" not in add_res:
                questions_added += 1

        return jsonify({
            "message": (
                f"Examination created successfully with {questions_added} custom question(s)!"
                if questions_added > 0
                else "Examination created successfully!"
            ),
            "exam_id": exam_id,
            "exam_title": exam_title.strip(),
            "subject": subject.strip(),
            "difficulty": difficulty,
            "duration_minutes": duration,
            "start_time": start_time,
            "end_time": end_time,
            "status": "Draft",
            "questions_added": questions_added,
            "description": description.strip() if isinstance(description, str) else ""
        }), 201

    except Exception as error:

        print("Admin exam creation error:", error)

        return jsonify({
            "message": "Unable to create examination!"
        }), 500
# ---------------------------------
# RUN FLASK APPLICATION
# ---------------------------------

# ---------------------------------
# SCHEDULED ONLINE EXAMINATION SYSTEM
# ---------------------------------

def _require_admin():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401
    if not is_admin(session["user_id"]):
        return jsonify({"message": "Access denied! Admins only."}), 403
    if not has_permission(session["user_id"], "manage_exams"):
        return jsonify({"message": "Access denied! Exam management permission required."}), 403
    return None


def _require_super_admin():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401
    if not is_super_admin(session["user_id"]):
        return jsonify({"message": "Access denied! Super Admins only."}), 403
    return None


def _require_student():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401
    if is_admin(session["user_id"]):
        return jsonify({"message": "Access denied! Students only."}), 403
    return None


def _parse_exam_payload(data):
    exam_title = data.get("exam_title")
    subject = data.get("subject")
    description = data.get("description", "")
    difficulty = data.get("difficulty")
    duration = data.get("duration_minutes")
    exam_date = data.get("exam_date")
    start_time = data.get("start_time")
    end_time = data.get("end_time")

    if not all([
        isinstance(exam_title, str) and exam_title.strip(),
        isinstance(subject, str) and subject.strip(),
        isinstance(difficulty, str),
        isinstance(start_time, str) and start_time.strip(),
        isinstance(end_time, str) and end_time.strip()
    ]):
        return None, (jsonify({"message": "Please provide all required exam details!"}), 400)

    if difficulty not in ["Easy", "Medium", "Hard"]:
        return None, (jsonify({"message": "Invalid difficulty level!"}), 400)

    if (
        isinstance(duration, bool)
        or not isinstance(duration, int)
        or not 1 <= duration <= 600
    ):
        return None, (jsonify({"message": "Duration must be between 1 and 600 minutes!"}), 400)

    start_str = start_time.strip()
    end_str = end_time.strip()
    if isinstance(exam_date, str) and exam_date.strip():
        date_str = exam_date.strip()
        if "T" not in start_str:
            start_str = f"{date_str}T{start_str}"
        if "T" not in end_str:
            end_str = f"{date_str}T{end_str}"

    try:
        start_dt = datetime.fromisoformat(start_str)
        end_dt = datetime.fromisoformat(end_str)
        if start_dt >= end_dt:
            return None, (jsonify({"message": "End time must be after start time!"}), 400)
    except (ValueError, TypeError):
        return None, (jsonify({"message": "Invalid examination date or time!"}), 400)

    return {
        "exam_title": exam_title.strip(),
        "subject": subject.strip(),
        "description": description.strip() if isinstance(description, str) else "",
        "difficulty": difficulty,
        "duration_minutes": duration,
        "start_time": start_str,
        "end_time": end_str
    }, None


def _parse_question_payload(data):
    question = data.get("question")
    options = data.get("options")
    if isinstance(options, dict):
        option_a = options.get("A")
        option_b = options.get("B")
        option_c = options.get("C")
        option_d = options.get("D")
    else:
        option_a = data.get("option_a")
        option_b = data.get("option_b")
        option_c = data.get("option_c")
        option_d = data.get("option_d")

    correct_answer = data.get("correct_answer")
    explanation = data.get("explanation", "")
    marks = data.get("marks", 1)

    if not all(
        isinstance(val, str) and val.strip()
        for val in (question, option_a, option_b, option_c, option_d)
    ):
        return None, (jsonify({"message": "Question and all four options are required!"}), 400)

    if correct_answer not in ["A", "B", "C", "D"]:
        return None, (jsonify({"message": "Correct answer must be A, B, C, or D!"}), 400)

    if isinstance(marks, bool) or not isinstance(marks, (int, float)) or marks <= 0 or marks > 100:
        return None, (jsonify({"message": "Marks must be a positive number up to 100!"}), 400)

    return {
        "question": question.strip(),
        "option_a": option_a.strip(),
        "option_b": option_b.strip(),
        "option_c": option_c.strip(),
        "option_d": option_d.strip(),
        "correct_answer": correct_answer,
        "marks": round(float(marks), 2),
        "explanation": explanation.strip() if isinstance(explanation, str) else ""
    }, None


# --- Admin Exam Management APIs ---

@app.route("/admin/exams", methods=["GET"])
def admin_list_exams():
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    exams = get_admin_exams()
    return jsonify({
        "message": "Examinations retrieved successfully!",
        "exams": exams
    }), 200


@app.route("/admin/exams/<int:exam_id>", methods=["GET"])
def admin_get_exam(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    exam = get_admin_exam_by_id(exam_id)
    if exam is None:
        return jsonify({"message": "Examination not found!"}), 404

    return jsonify({
        "message": "Examination details retrieved successfully!",
        "exam": exam
    }), 200


@app.route("/admin/exams/<int:exam_id>", methods=["PUT"])
def admin_edit_exam(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    parsed, err = _parse_exam_payload(data)
    if err:
        return err

    result = update_admin_exam(exam_id=exam_id, **parsed)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Examination updated successfully!",
        "exam": result["exam"]
    }), 200


@app.route("/admin/exams/<int:exam_id>", methods=["DELETE"])
def admin_remove_exam(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    result = delete_admin_exam(exam_id)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({"message": result["message"]}), 200


@app.route("/admin/exams/<int:exam_id>/status", methods=["POST"])
def admin_change_exam_status(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    result = update_admin_exam_status(exam_id, new_status)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": f"Examination status updated to {new_status}!",
        "exam": result["exam"]
    }), 200


@app.route("/admin/exams/<int:exam_id>/results-publication", methods=["POST"])
def admin_toggle_results_publication(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    published = data.get("published")
    if not isinstance(published, bool):
        return jsonify({"message": "Please provide boolean 'published' value!"}), 400

    result = set_admin_exam_results_published(exam_id, published)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Results published to students!" if published else "Results hidden from students!",
        "exam": result["exam"]
    }), 200


@app.route("/admin/exams/<int:exam_id>/questions", methods=["POST"])
def admin_add_question(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    parsed, err = _parse_question_payload(data)
    if err:
        return err

    result = add_admin_exam_question(exam_id=exam_id, **parsed)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    active_updated = result.get("active_attempts_updated", 0)
    message = (
        f"Custom question added live! {active_updated} active student attempt(s) updated."
        if active_updated > 0
        else "Question added successfully!"
    )
    return jsonify({
        "message": message,
        "question": result["question"],
        "added_during_active_exam": bool(result.get("added_during_active_exam")),
        "active_attempts_updated": active_updated
    }), 201


@app.route("/admin/exams/<int:exam_id>/questions/<int:question_id>", methods=["PUT"])
def admin_edit_question(exam_id, question_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    parsed, err = _parse_question_payload(data)
    if err:
        return err

    result = update_admin_exam_question(
        exam_id=exam_id,
        question_id=question_id,
        **parsed
    )
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Question updated successfully!",
        "question": result["question"]
    }), 200


@app.route("/admin/exams/<int:exam_id>/questions/<int:question_id>", methods=["DELETE"])
def admin_remove_question(exam_id, question_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    result = delete_admin_exam_question(exam_id, question_id)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({"message": result["message"]}), 200


@app.route("/admin/exams/<int:exam_id>/submissions", methods=["GET"])
def admin_exam_submissions(exam_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    data = get_admin_exam_submissions(exam_id)
    if data is None:
        return jsonify({"message": "Examination not found!"}), 404

    return jsonify({
        "message": "Submissions retrieved successfully!",
        **data
    }), 200


@app.route("/admin/exams/<int:exam_id>/submissions/<int:attempt_id>", methods=["GET"])
def admin_exam_attempt_detail(exam_id, attempt_id):
    auth_error = _require_admin()
    if auth_error:
        return auth_error

    detail = get_admin_exam_attempt_detail(exam_id, attempt_id)
    if detail is None:
        return jsonify({"message": "Submission not found!"}), 404

    return jsonify({
        "message": "Submission details retrieved successfully!",
        **detail
    }), 200


# --- Student Scheduled Examination Routes & APIs ---

@app.route("/scheduled-exam-page/<int:exam_id>")
def scheduled_exam_page(exam_id):
    if not validate_session():
        return redirect(url_for("login_page"))
    if is_admin(session["user_id"]):
        return "Access denied! Students only.", 403
    return render_template("scheduled_exam.html", exam_id=exam_id)


@app.route("/student/exams", methods=["GET"])
def student_list_exams():
    auth_error = _require_student()
    if auth_error:
        return auth_error

    exams = get_student_available_exams(session["user_id"])
    return jsonify({
        "message": "Scheduled examinations retrieved successfully!",
        "exams": exams
    }), 200


@app.route("/student/exams/<int:exam_id>", methods=["GET"])
def student_exam_details(exam_id):
    auth_error = _require_student()
    if auth_error:
        return auth_error

    exam = get_student_exam_detail(exam_id, session["user_id"])
    if exam is None:
        return jsonify({"message": "Examination not found!"}), 404

    return jsonify({
        "message": "Examination details retrieved successfully!",
        "exam": exam
    }), 200


@app.route("/student/exams/<int:exam_id>/start", methods=["POST"])
def student_start_scheduled_exam(exam_id):
    auth_error = _require_student()
    if auth_error:
        return auth_error

    result = start_or_resume_admin_exam_attempt(exam_id, session["user_id"])
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Examination ready!",
        **result
    }), 200


@app.route("/student/exams/<int:exam_id>/questions", methods=["GET"])
def student_active_exam_questions(exam_id):
    auth_error = _require_student()
    if auth_error:
        return auth_error

    result = get_student_active_exam_questions(exam_id, session["user_id"])
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Active examination questions retrieved!",
        **result
    }), 200


@app.route("/student/exams/<int:exam_id>/answer", methods=["POST"])
def student_save_scheduled_answer(exam_id):
    auth_error = _require_student()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    question_id = data.get("question_id")
    selected_answer = data.get("selected_answer")

    if isinstance(question_id, bool) or not isinstance(question_id, int):
        return jsonify({"message": "Valid question_id is required!"}), 400

    result = save_admin_exam_answer(
        exam_id=exam_id,
        user_id=session["user_id"],
        question_id=question_id,
        selected_answer=selected_answer
    )
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Answer saved!",
        **result
    }), 200


@app.route("/student/exams/<int:exam_id>/submit", methods=["POST"])
def student_submit_scheduled_exam(exam_id):
    auth_error = _require_student()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    answers = data.get("answers")
    auto_submitted = bool(data.get("auto_submitted", False))

    if answers is not None and not isinstance(answers, dict):
        return jsonify({"message": "Answers must be a JSON object!"}), 400

    result = submit_admin_exam_attempt(
        exam_id=exam_id,
        user_id=session["user_id"],
        answers=answers,
        auto_submitted=auto_submitted
    )
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": result.get("message", "Examination submitted successfully!"),
        "result": result
    }), 200


@app.route("/student/exams/<int:exam_id>/result", methods=["GET"])
def student_scheduled_exam_result(exam_id):
    auth_error = _require_student()
    if auth_error:
        return auth_error

    result = get_student_exam_result(exam_id, session["user_id"])
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Examination result retrieved successfully!",
        "result": result
    }), 200


@app.route("/student/scheduled-exam-history", methods=["GET"])
def student_scheduled_exam_history():
    auth_error = _require_student()
    if auth_error:
        return auth_error

    history = get_student_scheduled_exam_history(session["user_id"])
    return jsonify({
        "message": "Scheduled exam history retrieved successfully!",
        "history": history
    }), 200


# ---------------------------------
# SUPER ADMIN: ADMIN ACCOUNT MANAGEMENT & AUDIT LOGS
# ---------------------------------

@app.route("/admin/admins", methods=["GET"])
def admin_list_admins():
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    admins = get_all_admins()
    return jsonify({
        "message": "Admin accounts retrieved successfully!",
        "admins": admins,
        "available_roles": list(ADMIN_ROLES),
        "role_default_permissions": ROLE_DEFAULT_PERMISSIONS
    }), 200


@app.route("/admin/admins", methods=["POST"])
def admin_create_admin():
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    admin_role = data.get("admin_role")
    permissions = data.get("permissions")

    if not all([
        isinstance(name, str) and name.strip(),
        isinstance(email, str) and email.strip(),
        isinstance(password, str),
        isinstance(admin_role, str)
    ]):
        return jsonify({
            "message": "Name, email, password, and admin role are required!"
        }), 400

    result = create_admin_account(
        actor_id=session["user_id"],
        name=name.strip(),
        email=email.strip().lower(),
        password=password,
        admin_role=admin_role,
        permissions=permissions
    )
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Admin account created successfully!",
        "admin": result["admin"]
    }), 201


@app.route("/admin/admins/<int:admin_id>", methods=["PUT"])
def admin_update_admin(admin_id):
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    name = data.get("name")
    email = data.get("email")
    admin_role = data.get("admin_role")
    permissions = data.get("permissions")

    if not all([
        isinstance(name, str) and name.strip(),
        isinstance(email, str) and email.strip(),
        isinstance(admin_role, str)
    ]):
        return jsonify({
            "message": "Name, email, and admin role are required!"
        }), 400

    result = update_admin_account(
        actor_id=session["user_id"],
        target_admin_id=admin_id,
        name=name.strip(),
        email=email.strip().lower(),
        admin_role=admin_role,
        permissions=permissions
    )
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Admin account updated successfully!",
        "admin": result["admin"]
    }), 200


@app.route("/admin/admins/<int:admin_id>/activate", methods=["POST"])
def admin_activate_admin(admin_id):
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    result = set_admin_active_status(session["user_id"], admin_id, True)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Admin account activated successfully!",
        "admin": result["admin"]
    }), 200


@app.route("/admin/admins/<int:admin_id>/deactivate", methods=["POST"])
def admin_deactivate_admin(admin_id):
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    result = set_admin_active_status(session["user_id"], admin_id, False)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({
        "message": "Admin account deactivated successfully!",
        "admin": result["admin"]
    }), 200


@app.route("/admin/admins/<int:admin_id>/reset-password", methods=["POST"])
def admin_reset_password_api(admin_id):
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    new_password = data.get("new_password")

    result = reset_admin_password(
        actor_id=session["user_id"],
        target_admin_id=admin_id,
        new_password=new_password
    )
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({"message": result["message"]}), 200


@app.route("/admin/admins/<int:admin_id>", methods=["DELETE"])
def admin_delete_admin(admin_id):
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    result = delete_admin_account(session["user_id"], admin_id)
    if "error" in result:
        return jsonify({"message": result["error"]}), result.get("status_code", 400)

    return jsonify({"message": result["message"]}), 200


@app.route("/admin/audit-logs", methods=["GET"])
def admin_audit_logs_api():
    auth_error = _require_super_admin()
    if auth_error:
        return auth_error

    logs = get_admin_audit_logs(limit=100)
    return jsonify({
        "message": "Audit logs retrieved successfully!",
        "logs": logs
    }), 200


# ---------------------------------
# COURSES UPLOAD & CATALOG APIs
# ---------------------------------

COURSE_UPLOAD_FOLDER = Path(__file__).resolve().parent / "uploads" / "courses"
ALLOWED_COURSE_EXTENSIONS = {"pdf", "txt", "md", "doc", "docx", "ppt", "pptx", "zip", "mp4"}


def _allowed_course_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_COURSE_EXTENSIONS


def _require_course_admin():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401
    if not is_admin(session["user_id"]):
        return jsonify({"message": "Access denied! Admins only."}), 403
    if not (is_super_admin(session["user_id"]) or has_permission(session["user_id"], "manage_exams")):
        return jsonify({"message": "Access denied! Course/Exam management permission required."}), 403
    return None


@app.route("/admin/courses", methods=["GET"])
def admin_list_courses():
    auth_error = _require_course_admin()
    if auth_error:
        return auth_error

    courses = get_all_courses(published_only=False)
    return jsonify({
        "message": "Courses retrieved successfully!",
        "courses": courses
    }), 200


@app.route("/admin/courses", methods=["POST"])
def admin_upload_course():
    auth_error = _require_course_admin()
    if auth_error:
        return auth_error

    if request.content_type and "multipart/form-data" in request.content_type:
        form = request.form
        title = form.get("title")
        category = form.get("category")
        description = form.get("description", "")
        instructor = form.get("instructor", "")
        level = form.get("level", "Beginner")
        duration = form.get("duration", "")
        resource_url = form.get("resource_url", "")
        raw_pub = form.get("is_published", "true")
        is_published = str(raw_pub).lower() in ("true", "1", "yes", "on")
        uploaded_file = request.files.get("file")
    else:
        data = request.get_json(silent=True) or {}
        title = data.get("title")
        category = data.get("category")
        description = data.get("description", "")
        instructor = data.get("instructor", "")
        level = data.get("level", "Beginner")
        duration = data.get("duration", "")
        resource_url = data.get("resource_url", "")
        is_published = bool(data.get("is_published", True))
        uploaded_file = None

    if not isinstance(title, str) or not title.strip() or not isinstance(category, str) or not category.strip():
        return jsonify({"message": "Course title and category are required!"}), 400

    if level not in ("Beginner", "Intermediate", "Advanced"):
        return jsonify({"message": "Invalid course level!"}), 400

    clean_url = resource_url.strip() if isinstance(resource_url, str) else ""
    if clean_url and not (clean_url.startswith("http://") or clean_url.startswith("https://")):
        return jsonify({"message": "Resource URL must start with http:// or https://"}), 400

    stored_filename = None
    if uploaded_file and uploaded_file.filename:
        if not _allowed_course_file(uploaded_file.filename):
            return jsonify({
                "message": "Unsupported file type! Allowed: PDF, TXT, MD, DOC, DOCX, PPT, PPTX, ZIP, MP4."
            }), 400
        COURSE_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
        safe_name = secure_filename(uploaded_file.filename)
        timestamp_prefix = datetime.now().strftime("%Y%m%d%H%M%S")
        stored_filename = f"{timestamp_prefix}_{safe_name}"
        uploaded_file.save(str(COURSE_UPLOAD_FOLDER / stored_filename))

    course = create_course(
        title=title.strip(),
        category=category.strip(),
        description=description.strip() if isinstance(description, str) else "",
        instructor=instructor.strip() if isinstance(instructor, str) else "",
        level=level,
        duration=duration.strip() if isinstance(duration, str) else "",
        material_filename=stored_filename,
        resource_url=clean_url,
        is_published=is_published,
        created_by=session["user_id"]
    )

    return jsonify({
        "message": "Course uploaded successfully!",
        "course": course
    }), 201


@app.route("/admin/courses/<int:course_id>/toggle-publish", methods=["POST"])
def admin_toggle_course_publish(course_id):
    auth_error = _require_course_admin()
    if auth_error:
        return auth_error

    data = request.get_json(silent=True) or {}
    published = data.get("is_published")
    if not isinstance(published, bool):
        return jsonify({"message": "Boolean is_published flag is required!"}), 400

    updated = toggle_course_published(course_id, published)
    if updated is None:
        return jsonify({"message": "Course not found!"}), 404

    return jsonify({
        "message": "Course published!" if published else "Course moved to draft!",
        "course": updated
    }), 200


@app.route("/admin/courses/<int:course_id>", methods=["DELETE"])
def admin_remove_course(course_id):
    auth_error = _require_course_admin()
    if auth_error:
        return auth_error

    result = delete_course(course_id)
    if "error" in result:
        return jsonify({"message": result["error"]}), 404

    filename = result.get("material_filename")
    if filename:
        file_path = COURSE_UPLOAD_FOLDER / filename
        if file_path.exists():
            file_path.unlink()

    return jsonify({"message": "Course deleted successfully!"}), 200


@app.route("/student/courses", methods=["GET"])
def student_list_courses():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    courses = get_all_courses(published_only=True)
    return jsonify({
        "message": "Courses retrieved successfully!",
        "courses": courses
    }), 200


@app.route("/courses/<int:course_id>/download", methods=["GET"])
def download_course_material(course_id):
    if not validate_session():
        return redirect(url_for("login_page"))

    course = get_course_by_id(course_id)
    if course is None or not course.get("material_filename"):
        return "Course material not found!", 404

    if not course["is_published"] and not is_admin(session["user_id"]):
        return "Access denied!", 403

    return send_from_directory(
        str(COURSE_UPLOAD_FOLDER),
        course["material_filename"],
        as_attachment=True
    )


# ---------------------------------
# STUDENT PROFILE & AVATAR APIs
# ---------------------------------

PROFILE_UPLOAD_FOLDER = Path(__file__).resolve().parent / "uploads" / "profiles"
ALLOWED_PROFILE_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
MAX_PROFILE_IMAGE_BYTES = 5 * 1024 * 1024


def _allowed_profile_image(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_PROFILE_IMAGE_EXTENSIONS
    )


@app.route("/student-profile-page")
def student_profile_page():
    if not validate_session():
        return redirect(url_for("login_page"))
    return render_template("student_profile.html")


@app.route("/student/profile", methods=["GET"])
def get_student_profile_api():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    user_id = session["user_id"]
    profile = get_user_profile(user_id)
    if profile is None:
        return jsonify({"message": "User not found!"}), 404

    stats = get_student_dashboard_stats(user_id)
    return jsonify({
        "message": "Profile retrieved successfully!",
        "profile": profile,
        "statistics": stats
    }), 200


@app.route("/student/profile", methods=["PUT"])
def update_student_profile_api():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip() if isinstance(data.get("name"), str) else ""
    phone = (data.get("phone") or "").strip() if isinstance(data.get("phone"), str) else ""
    student_id_number = (
        (data.get("student_id_number") or "").strip()
        if isinstance(data.get("student_id_number"), str) else ""
    )
    department = (
        (data.get("department") or "").strip()
        if isinstance(data.get("department"), str) else ""
    )
    date_of_birth = (
        (data.get("date_of_birth") or "").strip()
        if isinstance(data.get("date_of_birth"), str) else ""
    )
    gender = (data.get("gender") or "").strip() if isinstance(data.get("gender"), str) else ""
    city = (data.get("city") or "").strip() if isinstance(data.get("city"), str) else ""
    address = (data.get("address") or "").strip() if isinstance(data.get("address"), str) else ""
    bio = (data.get("bio") or "").strip() if isinstance(data.get("bio"), str) else ""

    if not name or len(name) < 2 or len(name) > 100:
        return jsonify({"message": "Full name must be between 2 and 100 characters!"}), 400

    if phone and not re.match(r"^[0-9+\-\s()]{7,20}$", phone):
        return jsonify({"message": "Please enter a valid phone number!"}), 400

    if date_of_birth:
        try:
            datetime.strptime(date_of_birth, "%Y-%m-%d")
        except ValueError:
            return jsonify({"message": "Date of birth must be in YYYY-MM-DD format!"}), 400

    allowed_genders = {"", "Male", "Female", "Other", "Prefer not to say"}
    if gender not in allowed_genders:
        return jsonify({"message": "Invalid gender selection!"}), 400

    if len(bio) > 500:
        return jsonify({"message": "Bio must be 500 characters or fewer!"}), 400

    updated = update_user_profile(
        user_id=session["user_id"],
        name=name,
        phone=phone,
        student_id_number=student_id_number[:50],
        department=department[:80],
        date_of_birth=date_of_birth,
        gender=gender,
        city=city[:80],
        address=address[:250],
        bio=bio
    )
    if updated is None:
        return jsonify({"message": "User not found!"}), 404

    session["name"] = updated["name"]
    return jsonify({
        "message": "Profile updated successfully!",
        "profile": updated
    }), 200


@app.route("/student/profile/picture", methods=["POST"])
def upload_profile_picture_api():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    uploaded_file = request.files.get("profile_picture") or request.files.get("file")
    if not uploaded_file or not uploaded_file.filename:
        return jsonify({"message": "Please select an image file to upload!"}), 400

    if not _allowed_profile_image(uploaded_file.filename):
        return jsonify({
            "message": "Unsupported image format! Allowed: PNG, JPG, JPEG, WEBP, GIF."
        }), 400

    # Check file size without trusting Content-Length header alone
    uploaded_file.stream.seek(0, os.SEEK_END)
    file_size = uploaded_file.stream.tell()
    uploaded_file.stream.seek(0)
    if file_size == 0:
        return jsonify({"message": "The selected image file is empty!"}), 400
    if file_size > MAX_PROFILE_IMAGE_BYTES:
        return jsonify({"message": "Profile picture must be 5 MB or smaller!"}), 400

    PROFILE_UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    ext = uploaded_file.filename.rsplit(".", 1)[1].lower()
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    token = secrets.token_hex(4)
    stored_filename = secure_filename(f"user_{session['user_id']}_{timestamp}_{token}.{ext}")
    uploaded_file.save(str(PROFILE_UPLOAD_FOLDER / stored_filename))

    result = update_user_profile_picture(session["user_id"], stored_filename)
    if "error" in result:
        saved_path = PROFILE_UPLOAD_FOLDER / stored_filename
        if saved_path.exists():
            saved_path.unlink()
        return jsonify({"message": result["error"]}), 404

    old_filename = result.get("old_filename")
    if old_filename and old_filename != stored_filename:
        old_path = PROFILE_UPLOAD_FOLDER / secure_filename(old_filename)
        if old_path.exists():
            old_path.unlink()

    profile = get_user_profile(session["user_id"])
    return jsonify({
        "message": "Profile picture updated successfully!",
        "profile_picture_url": profile["profile_picture_url"],
        "profile": profile
    }), 200


@app.route("/student/profile/picture", methods=["DELETE"])
def delete_profile_picture_api():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    result = update_user_profile_picture(session["user_id"], "")
    if "error" in result:
        return jsonify({"message": result["error"]}), 404

    old_filename = result.get("old_filename")
    if old_filename:
        old_path = PROFILE_UPLOAD_FOLDER / secure_filename(old_filename)
        if old_path.exists():
            old_path.unlink()

    return jsonify({
        "message": "Profile picture removed!",
        "profile": get_user_profile(session["user_id"])
    }), 200


@app.route("/profile-pictures/<filename>", methods=["GET"])
def serve_profile_picture(filename):
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    safe_name = secure_filename(filename)
    if not safe_name or not _allowed_profile_image(safe_name):
        return "Not found!", 404

    file_path = PROFILE_UPLOAD_FOLDER / safe_name
    if not file_path.exists():
        return "Not found!", 404

    return send_from_directory(str(PROFILE_UPLOAD_FOLDER), safe_name)


# ---------------------------------
# AI STUDY ASSISTANT CHATBOT API
# ---------------------------------

@app.route("/api/chat", methods=["POST"])
def ai_chatbot_api():
    if not validate_session():
        return jsonify({"message": "Please login first!"}), 401

    data = request.get_json(silent=True) or {}
    message = data.get("message")
    raw_history = data.get("history", [])

    if not isinstance(message, str) or not message.strip():
        return jsonify({"message": "Please enter a question for the AI assistant!"}), 400

    clean_message = message.strip()
    if len(clean_message) > 1000:
        return jsonify({"message": "Message is too long (maximum 1000 characters)."}), 400

    # Sanitize chat history (keep last 6 turns, only user/assistant string content)
    sanitized_history = []
    if isinstance(raw_history, list):
        for entry in raw_history[-6:]:
            if not isinstance(entry, dict):
                continue
            role = entry.get("role")
            content = entry.get("content")
            if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                sanitized_history.append({
                    "role": role,
                    "content": content.strip()[:1200]
                })

    try:
        result = chat_with_documents(clean_message, chat_history=sanitized_history)
        return jsonify({
            "message": "Response generated successfully!",
            "answer": result.get("answer") or "I could not generate a response right now.",
            "sources": result.get("sources") or []
        }), 200
    except Exception as exc:
        print("AI Chatbot Error:", exc)
        return jsonify({
            "message": "AI Study Assistant is temporarily unavailable. Please verify your GROQ_API_KEY and try again."
        }), 503


def initialize_database():
    create_users_table()
    create_quiz_sessions_table()
    create_quiz_results_table()
    create_admin_exam_tables()
    create_admin_audit_logs_table()
    create_courses_table()
    create_login_otps_table()
    create_user_login_activity_table()
    ensure_initial_super_admin()


initialize_database()

if __name__ == "__main__":

    create_users_table()
    create_quiz_sessions_table()
    create_quiz_results_table()
    create_admin_exam_tables()
    create_admin_audit_logs_table()
    create_courses_table()
    create_login_otps_table()
    create_user_login_activity_table()
    ensure_initial_super_admin()



    print("All database tables initialized successfully!")

    app.run(debug=True)