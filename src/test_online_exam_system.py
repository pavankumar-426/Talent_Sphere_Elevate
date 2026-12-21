import os
import tempfile
from datetime import datetime, timedelta

import src.database as db


def run_tests():
    with tempfile.TemporaryDirectory() as tmpdir:
        db.DATABASE_NAME = os.path.join(tmpdir, "test_talent_sphere.db")

        import app as app_module

        app_module.initialize_database()
        flask_app = app_module.app
        flask_app.config["TESTING"] = True

        from src.authentication import register_user, promote_to_admin

        # Create admin and two students
        assert register_user("Admin User", "admin_test@example.com", "Admin@123") == "Registration successful!"
        conn = db.get_connection()
        admin_user_id = conn.execute(
            "SELECT id FROM users WHERE LOWER(email) = LOWER(?)",
            ("admin_test@example.com",)
        ).fetchone()["id"]
        conn.close()
        assert promote_to_admin(admin_user_id) == "User promoted to admin successfully!"
        assert register_user("Student One", "student1@example.com", "Student@123") == "Registration successful!"
        assert register_user("Student Two", "student2@example.com", "Student@123") == "Registration successful!"

        admin_client = flask_app.test_client()
        student_client = flask_app.test_client()
        student2_client = flask_app.test_client()

        def login_with_otp(client, email, password):
            step1 = client.post("/login", json={"email": email, "password": password})
            assert step1.status_code == 200, step1.get_json()
            step1_data = step1.get_json()
            assert step1_data["otp_required"] is True
            assert "dev_otp" in step1_data, "Expected dev_otp in test environment without SMTP"
            # Before OTP verification, protected routes must remain unauthorized
            assert client.get("/dashboard").status_code == 401
            otp_code = step1_data["dev_otp"]
            step2 = client.post("/login/verify-otp", json={"otp": otp_code})
            assert step2.status_code == 200, step2.get_json()
            return otp_code

        # Verify wrong OTP is rejected and valid OTP completes login
        s1 = admin_client.post("/login", json={"email": "admin_test@example.com", "password": "Admin@123"})
        assert s1.status_code == 200
        assert admin_client.get("/admin/dashboard").status_code == 401
        real_admin_otp = s1.get_json()["dev_otp"]
        wrong_otp = "000000" if real_admin_otp != "000000" else "999999"
        assert admin_client.post("/login/verify-otp", json={"otp": wrong_otp}).status_code == 401
        assert admin_client.post("/login/verify-otp", json={"otp": real_admin_otp}).status_code == 200
        # Replay of used OTP must fail
        assert admin_client.post("/login/verify-otp", json={"otp": real_admin_otp}).status_code == 401

        login_with_otp(student_client, "student1@example.com", "Student@123")
        login_with_otp(student2_client, "student2@example.com", "Student@123")

        # RBAC checks: student cannot create/list admin exams
        assert student_client.get("/admin/exams").status_code == 403
        assert student_client.post("/admin/exams/create", json={}).status_code == 403

        # Admin creates a scheduled exam active now
        now = datetime.now()
        exam_date = now.strftime("%Y-%m-%d")
        start_time = (now - timedelta(minutes=10)).isoformat(timespec="seconds")
        end_time = (now + timedelta(minutes=60)).isoformat(timespec="seconds")

        create_res = admin_client.post("/admin/exams/create", json={
            "exam_title": "DBMS Unit Test",
            "subject": "DBMS",
            "description": "Covers normalization and SQL",
            "difficulty": "Medium",
            "duration_minutes": 30,
            "exam_date": exam_date,
            "start_time": start_time,
            "end_time": end_time
        })
        assert create_res.status_code == 201, create_res.get_json()
        exam_id = create_res.get_json()["exam_id"]

        # Cannot publish exam with 0 questions
        pub_empty = admin_client.post(f"/admin/exams/{exam_id}/status", json={"status": "Published"})
        assert pub_empty.status_code == 400

        # Add two questions manually
        q1_res = admin_client.post(f"/admin/exams/{exam_id}/questions", json={
            "question": "What does SQL stand for?",
            "options": {
                "A": "Structured Query Language",
                "B": "Simple Query List",
                "C": "Sequential Query Logic",
                "D": "Standard Question Language"
            },
            "correct_answer": "A",
            "marks": 2,
            "explanation": "SQL stands for Structured Query Language."
        })
        assert q1_res.status_code == 201
        q1_id = q1_res.get_json()["question"]["id"]

        q2_res = admin_client.post(f"/admin/exams/{exam_id}/questions", json={
            "question": "Which normal form removes transitive dependency?",
            "options": {
                "A": "1NF",
                "B": "2NF",
                "C": "3NF",
                "D": "UNF"
            },
            "correct_answer": "C",
            "marks": 3
        })
        assert q2_res.status_code == 201
        q2_id = q2_res.get_json()["question"]["id"]

        # Student cannot see Draft exams
        assert len(student_client.get("/student/exams").get_json()["exams"]) == 0

        # Publish exam
        assert admin_client.post(f"/admin/exams/{exam_id}/status", json={"status": "Published"}).status_code == 200

        # Student sees exam details & total_marks == 5, without any correct_answer leaked
        list_res = student_client.get("/student/exams").get_json()
        assert len(list_res["exams"]) == 1
        assert list_res["exams"][0]["total_marks"] == 5.0
        assert list_res["exams"][0]["availability"] == "Active"

        # Student starts exam; correct_answer and explanation must NOT be present
        start_res = student_client.post(f"/student/exams/{exam_id}/start")
        assert start_res.status_code == 200
        start_data = start_res.get_json()
        assert len(start_data["questions"]) == 2
        for q in start_data["questions"]:
            assert "correct_answer" not in q
            assert "explanation" not in q

        # Save and change answer for q1
        assert student_client.post(f"/student/exams/{exam_id}/answer", json={"question_id": q1_id, "selected_answer": "B"}).status_code == 200
        assert student_client.post(f"/student/exams/{exam_id}/answer", json={"question_id": q1_id, "selected_answer": "A"}).status_code == 200

        # Admin adds a custom question LIVE during the active examination window
        q3_res = admin_client.post(f"/admin/exams/{exam_id}/questions", json={
            "question": "Which SQL clause filters grouped records?",
            "options": {
                "A": "WHERE",
                "B": "HAVING",
                "C": "ORDER BY",
                "D": "GROUP BY"
            },
            "correct_answer": "B",
            "marks": 5
        })
        assert q3_res.status_code == 201, q3_res.get_json()
        assert q3_res.get_json()["added_during_active_exam"] is True
        assert q3_res.get_json()["active_attempts_updated"] == 1
        q3_id = q3_res.get_json()["question"]["id"]

        # Active student fetches live questions and sees q3 without answer leaked
        live_q_res = student_client.get(f"/student/exams/{exam_id}/questions")
        assert live_q_res.status_code == 200, live_q_res.get_json()
        live_questions = live_q_res.get_json()["questions"]
        assert len(live_questions) == 3
        for q in live_questions:
            assert "correct_answer" not in q
            assert "explanation" not in q

        # Resume returns saved answer + all 3 questions
        resume_data = student_client.post(f"/student/exams/{exam_id}/start").get_json()
        assert resume_data["saved_answers"][str(q1_id)] == "A"
        assert len(resume_data["questions"]) == 3

        # Submit exam (q1=A correct [2], q2=B wrong [0], q3=B correct [5] => 7/10 = 70%)
        submit_res = student_client.post(f"/student/exams/{exam_id}/submit", json={
            "answers": {str(q1_id): "A", str(q2_id): "B", str(q3_id): "B"}
        })
        assert submit_res.status_code == 200
        submit_payload = submit_res.get_json()["result"]
        assert submit_payload["results_published"] is False
        assert "obtained_marks" not in submit_payload
        assert "question_review" not in submit_payload

        # Prevent duplicate submission
        dup_res = student_client.post(f"/student/exams/{exam_id}/submit", json={"answers": {}})
        assert dup_res.status_code == 409

        # Admin views submissions & stats regardless of publication
        subs = admin_client.get(f"/admin/exams/{exam_id}/submissions").get_json()
        assert subs["statistics"]["submitted_count"] == 1
        assert subs["submissions"][0]["obtained_marks"] == 7.0
        assert subs["submissions"][0]["percentage"] == 70.0
        assert subs["submissions"][0]["result_status"] == "Pass"

        # Admin cannot edit/delete existing questions or delete exam once attempts exist
        assert admin_client.delete(f"/admin/exams/{exam_id}/questions/{q1_id}").status_code == 400
        assert admin_client.delete(f"/admin/exams/{exam_id}").status_code == 400

        # Admin publishes results
        assert admin_client.post(f"/admin/exams/{exam_id}/results-publication", json={"published": True}).status_code == 200

        # Student now views full result & answer review
        res_data = student_client.get(f"/student/exams/{exam_id}/result").get_json()["result"]
        assert res_data["results_published"] is True
        assert res_data["obtained_marks"] == 7.0
        assert res_data["percentage"] == 70.0
        assert res_data["question_review"][0]["correct_answer"] == "A"
        assert res_data["question_review"][1]["correct_answer"] == "C"
        assert res_data["question_review"][2]["correct_answer"] == "B"

        # Test creating an exam with inline custom questions in a single request
        inline_create_res = admin_client.post("/admin/exams/create", json={
            "exam_title": "Inline Custom Q Exam",
            "subject": "Python",
            "difficulty": "Easy",
            "duration_minutes": 15,
            "exam_date": exam_date,
            "start_time": start_time,
            "end_time": end_time,
            "questions": [
                {
                    "question": "Which keyword defines a function in Python?",
                    "options": {"A": "func", "B": "def", "C": "fn", "D": "lambda"},
                    "correct_answer": "B",
                    "marks": 2
                }
            ]
        })
        assert inline_create_res.status_code == 201, inline_create_res.get_json()
        assert inline_create_res.get_json()["questions_added"] == 1
        inline_exam_id = inline_create_res.get_json()["exam_id"]
        inline_exam = admin_client.get(f"/admin/exams/{inline_exam_id}").get_json()["exam"]
        assert inline_exam["question_count"] == 1

        # Existing routes still work
        assert admin_client.get("/admin/dashboard/stats").status_code == 200
        assert student_client.get("/student/dashboard").status_code == 200
        assert student2_client.get("/exam/history").status_code == 200

        print("All Online Examination System integration tests passed!")


if __name__ == "__main__":
    run_tests()
