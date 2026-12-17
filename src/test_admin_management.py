import os
import tempfile

import src.database as db


def run_tests():
    with tempfile.TemporaryDirectory() as tmpdir:
        db.DATABASE_NAME = os.path.join(tmpdir, "test_admin_mgmt.db")
        os.environ["SUPER_ADMIN_NAME"] = "Root Super Admin"
        os.environ["SUPER_ADMIN_EMAIL"] = "superadmin@example.com"
        os.environ["SUPER_ADMIN_PASSWORD"] = "Super@1234"

        import app as app_module

        app_module.initialize_database()
        flask_app = app_module.app
        flask_app.config["TESTING"] = True

        from src.authentication import register_user

        assert register_user("Normal Student", "student@example.com", "Student@123") == "Registration successful!"

        super_client = flask_app.test_client()
        student_client = flask_app.test_client()
        exam_admin_client = flask_app.test_client()
        user_admin_client = flask_app.test_client()

        # Login Super Admin & Student
        super_login = super_client.post("/login", json={
            "email": "superadmin@example.com",
            "password": "Super@1234"
        })
        assert super_login.status_code == 200
        assert super_login.get_json()["user"]["admin_role"] == "super_admin"

        assert student_client.post("/login", json={
            "email": "student@example.com",
            "password": "Student@123"
        }).status_code == 200

        # Student blocked from Admin Management & Admin APIs
        assert student_client.get("/admin/admins").status_code == 403
        assert student_client.post("/admin/admins", json={}).status_code == 403
        assert student_client.get("/admin/audit-logs").status_code == 403
        assert student_client.get("/admin/users").status_code == 403

        # Super Admin creates Exam Admin and User Admin
        exam_res = super_client.post("/admin/admins", json={
            "name": "Exam Manager",
            "email": "examadmin@example.com",
            "password": "ExamAdmin@123",
            "admin_role": "exam_admin"
        })
        assert exam_res.status_code == 201, exam_res.get_json()
        exam_admin_id = exam_res.get_json()["admin"]["id"]

        user_res = super_client.post("/admin/admins", json={
            "name": "User Manager",
            "email": "useradmin@example.com",
            "password": "UserAdmin@123",
            "admin_role": "user_admin"
        })
        assert user_res.status_code == 201, user_res.get_json()
        user_admin_id = user_res.get_json()["admin"]["id"]

        # Login Exam Admin and User Admin via standard /login
        assert exam_admin_client.post("/login", json={
            "email": "examadmin@example.com",
            "password": "ExamAdmin@123"
        }).status_code == 200
        assert user_admin_client.post("/login", json={
            "email": "useradmin@example.com",
            "password": "UserAdmin@123"
        }).status_code == 200

        # Regular Admins cannot access Admin Management or create Super Admins
        assert exam_admin_client.get("/admin/admins").status_code == 403
        assert exam_admin_client.post("/admin/admins", json={
            "name": "Fake Super",
            "email": "fakesuper@example.com",
            "password": "Password@123",
            "admin_role": "super_admin"
        }).status_code == 403
        assert user_admin_client.get("/admin/audit-logs").status_code == 403

        # Role-specific permissions enforced
        assert exam_admin_client.get("/admin/exams").status_code == 200
        assert exam_admin_client.get("/admin/users").status_code == 403
        assert user_admin_client.get("/admin/users").status_code == 200
        assert user_admin_client.get("/admin/exams").status_code == 403

        # Super Admin edits Exam Admin details & permissions
        edit_res = super_client.put(f"/admin/admins/{exam_admin_id}", json={
            "name": "Lead Exam Manager",
            "email": "examadmin@example.com",
            "admin_role": "exam_admin",
            "permissions": ["manage_exams", "view_analytics"]
        })
        assert edit_res.status_code == 200
        assert edit_res.get_json()["admin"]["name"] == "Lead Exam Manager"

        # Super Admin deactivates User Admin; active session is immediately invalidated
        assert super_client.post(f"/admin/admins/{user_admin_id}/deactivate").status_code == 200
        assert user_admin_client.get("/admin/users").status_code == 401

        # Super Admin reactivates User Admin & resets password
        assert super_client.post(f"/admin/admins/{user_admin_id}/activate").status_code == 200
        assert super_client.post(f"/admin/admins/{user_admin_id}/reset-password", json={
            "new_password": "NewUserAdmin@999"
        }).status_code == 200

        # Old password rejected, new password works
        assert user_admin_client.post("/login", json={
            "email": "useradmin@example.com",
            "password": "UserAdmin@123"
        }).status_code == 401
        assert user_admin_client.post("/login", json={
            "email": "useradmin@example.com",
            "password": "NewUserAdmin@999"
        }).status_code == 200

        # Super Admin self-protection
        super_id = super_login.get_json()["user"]["id"]
        assert super_client.post(f"/admin/admins/{super_id}/deactivate").status_code == 400
        assert super_client.delete(f"/admin/admins/{super_id}").status_code == 400

        # Super Admin deletes User Admin
        assert super_client.delete(f"/admin/admins/{user_admin_id}").status_code == 200

        # Audit logs recorded all events
        logs = super_client.get("/admin/audit-logs").get_json()["logs"]
        actions = {entry["action"] for entry in logs}
        for expected in (
            "SUPER_ADMIN_INITIALIZED",
            "ADMIN_CREATED",
            "ADMIN_UPDATED",
            "ADMIN_DEACTIVATED",
            "ADMIN_ACTIVATED",
            "ADMIN_PASSWORD_RESET",
            "ADMIN_DELETED"
        ):
            assert expected in actions, f"Missing audit log action: {expected}"

        print("All Admin Account Management authorization and CRUD tests passed!")


if __name__ == "__main__":
    run_tests()
