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

        # Create admin (id=1) and two students (id=2, id=3)
        assert register_user("Admin User", "admin_test@example.com", "Admin@123") == "Registration successful!"
        assert promote_to_admin(1) == "User promoted to admin successfully!"
        assert register_user("Student One", "student1@example.com", "Student@123") == "Registration successful!"
        assert register_user("Student Two", "student2@example.com", "Student@123") == "Registration successful!"

        admin_client = flask_app.test_client()
        student_client = flask_app.test_client()
        student2_client = flask_app.test_client()

        # Login admin and students
        assert admin_client.post("/login", json={"email": "admin_test@example.com", "password": "Admin@123"}).status_code == 200
        assert student_client.post("/login", json={"email": "student1@example.com", "password": "Student@123"}).status_code == 200
        assert student2_client.post("/login", json={"email": "student2@example.com", "password": "Student@123"}).status_code == 200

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

        # Resume returns saved answer
        resume_data = student_client.post(f"/student/exams/{exam_id}/start").get_json()
        assert resume_data["saved_answers"][str(q1_id)] == "A"

        # Submit exam (q1=A correct [2], q2=B wrong [0])
        submit_res = student_client.post(f"/student/exams/{exam_id}/submit", json={
            "answers": {str(q1_id): "A", str(q2_id): "B"}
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
        assert subs["submissions"][0]["obtained_marks"] == 2.0
        assert subs["submissions"][0]["percentage"] == 40.0
        assert subs["submissions"][0]["result_status"] == "Pass"

        # Admin cannot edit questions or delete exam once attempts exist
        assert admin_client.delete(f"/admin/exams/{exam_id}/questions/{q1_id}").status_code == 400
        assert admin_client.delete(f"/admin/exams/{exam_id}").status_code == 400

        # Admin publishes results
        assert admin_client.post(f"/admin/exams/{exam_id}/results-publication", json={"published": True}).status_code == 200

        # Student now views full result & answer review
        res_data = student_client.get(f"/student/exams/{exam_id}/result").get_json()["result"]
        assert res_data["results_published"] is True
        assert res_data["obtained_marks"] == 2.0
        assert res_data["percentage"] == 40.0
        assert res_data["question_review"][0]["correct_answer"] == "A"
        assert res_data["question_review"][1]["correct_answer"] == "C"

        # Existing routes still work
        assert admin_client.get("/admin/dashboard/stats").status_code == 200
        assert student_client.get("/student/dashboard").status_code == 200
        assert student2_client.get("/exam/history").status_code == 200

        print("All Online Examination System integration tests passed!")


if __name__ == "__main__":
    run_tests()
