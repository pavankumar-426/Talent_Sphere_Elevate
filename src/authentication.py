import json
import os
import re
import sqlite3
from getpass import getpass

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from src.database import get_connection, log_admin_audit


ADMIN_ROLES = ("super_admin", "exam_admin", "user_admin")

ALL_ADMIN_PERMISSIONS = (
    "manage_admins",
    "manage_exams",
    "manage_users",
    "view_analytics",
    "view_audit_logs"
)

ROLE_DEFAULT_PERMISSIONS = {
    "super_admin": [
        "manage_admins",
        "manage_exams",
        "manage_users",
        "view_analytics",
        "view_audit_logs"
    ],
    "exam_admin": [
        "manage_exams",
        "view_analytics"
    ],
    "user_admin": [
        "manage_users",
        "view_analytics"
    ]
}


# ---------------------------------
# 1. Password Hashing
# ---------------------------------

def hash_password(password):

    return generate_password_hash(password)


# ---------------------------------
# 2. Password Verification
# ---------------------------------

def verify_password(password, hashed_password):

    return check_password_hash(hashed_password, password)


# ---------------------------------
# Role & Permission Helpers
# ---------------------------------

def _normalize_permissions(admin_role, permissions=None):
    """Validate and normalize permissions for an admin role."""
    if admin_role == "super_admin":
        return list(ROLE_DEFAULT_PERMISSIONS["super_admin"])

    if permissions is None:
        return list(ROLE_DEFAULT_PERMISSIONS[admin_role])

    if not isinstance(permissions, list):
        return None

    restricted = {"manage_admins", "view_audit_logs"}
    cleaned = []
    for perm in permissions:
        if not isinstance(perm, str) or perm not in ALL_ADMIN_PERMISSIONS:
            return None
        if perm in restricted:
            return None
        if perm not in cleaned:
            cleaned.append(perm)

    return cleaned


def _resolve_admin_metadata(user_row):
    """Return (admin_role, permissions_list) for an admin user row."""
    if not user_row or user_row["role"] != "admin":
        return None, []

    admin_role = user_row["admin_role"] if "admin_role" in user_row.keys() else None
    if admin_role not in ADMIN_ROLES:
        admin_role = "exam_admin"

    if admin_role == "super_admin":
        return "super_admin", list(ROLE_DEFAULT_PERMISSIONS["super_admin"])

    raw_perms = user_row["permissions"] if "permissions" in user_row.keys() else None
    if raw_perms:
        try:
            parsed = json.loads(raw_perms)
            if isinstance(parsed, list):
                valid = [
                    p for p in parsed
                    if p in ALL_ADMIN_PERMISSIONS and p not in ("manage_admins", "view_audit_logs")
                ]
                return admin_role, valid
        except (json.JSONDecodeError, TypeError):
            pass

    return admin_role, list(ROLE_DEFAULT_PERMISSIONS[admin_role])


def _count_active_super_admins(connection, exclude_user_id=None):
    """Count active Super Admin accounts, optionally excluding one user ID."""
    if exclude_user_id is None:
        row = connection.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE role = 'admin' AND admin_role = 'super_admin' AND is_active = 1
        """).fetchone()
    else:
        row = connection.execute("""
            SELECT COUNT(*)
            FROM users
            WHERE role = 'admin' AND admin_role = 'super_admin' AND is_active = 1 AND id != ?
        """, (exclude_user_id,)).fetchone()
    return row[0] if row else 0


_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email):
    """Strip and lowercase an email address, returning empty string if invalid type."""
    if not isinstance(email, str):
        return ""
    return email.strip().lower()


def _is_valid_email(email):
    """Validate basic email syntax and reject consecutive dots."""
    return bool(email and ".." not in email and _EMAIL_PATTERN.match(email))


def _email_exists(connection, clean_email, exclude_user_id=None):
    """Check case-insensitively whether an email is already registered to any user/admin."""
    if exclude_user_id is None:
        row = connection.execute(
            "SELECT id FROM users WHERE LOWER(email) = LOWER(?) LIMIT 1",
            (clean_email,)
        ).fetchone()
    else:
        row = connection.execute(
            "SELECT id FROM users WHERE LOWER(email) = LOWER(?) AND id != ? LIMIT 1",
            (clean_email, exclude_user_id)
        ).fetchone()
    return row is not None


# ---------------------------------
# 3. User Registration (Students Only)
# ---------------------------------

def register_user(name, email, password):

    clean_name = name.strip() if isinstance(name, str) else ""
    clean_email = _normalize_email(email)

    if not clean_name or not clean_email or not password:
        return "All fields are required!"

    if not _is_valid_email(clean_email):
        return "Registration failed: Please enter a valid email address!"

    connection = get_connection()

    try:
        if _email_exists(connection, clean_email):
            return "Registration failed: Email already exists!"

        hashed_password = hash_password(password)

        connection.execute(
            """
            INSERT INTO users (name, email, password)
            VALUES (?, ?, ?)
            """,
            (clean_name, clean_email, hashed_password)
        )

        connection.commit()

        return "Registration successful!"

    except sqlite3.IntegrityError:

        return "Registration failed: Email already exists!"

    finally:

        connection.close()


# ---------------------------------
# 4. User Login
# ---------------------------------

def login_user(email, password):

    connection = get_connection()

    try:

        clean_email = (email or "").strip()
        user = connection.execute(
            "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
            (clean_email,)
        ).fetchone()

        if user is None:

            return "Login failed: User not found!"

        # Check whether account is active
        if user["is_active"] == 0:

            return "Login failed: Account is deactivated!"

        # Verify password
        if verify_password(password, user["password"]):

            user_payload = {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"]
            }

            if user["role"] == "admin":
                admin_role, perms = _resolve_admin_metadata(user)
                user_payload["admin_role"] = admin_role
                user_payload["permissions"] = perms

            return {
                "message": "Login successful!",
                "user": user_payload
            }

        return "Login failed: Incorrect password!"

    finally:

        connection.close()


def get_user_by_id_for_session(user_id):
    """Fetch an active user's session payload by ID, or None if missing/inactive."""
    connection = get_connection()
    try:
        user = connection.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()
        if user is None or user["is_active"] == 0:
            return None

        user_payload = {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
        pic = (user["profile_picture"] or "").strip() if "profile_picture" in user.keys() else ""
        if pic:
            user_payload["profile_picture_url"] = f"/profile-pictures/{pic}"
        if user["role"] == "admin":
            admin_role, perms = _resolve_admin_metadata(user)
            user_payload["admin_role"] = admin_role
            user_payload["permissions"] = perms
        return user_payload
    finally:
        connection.close()


# ---------------------------------
# 5. Get All Registered Users
# ---------------------------------

def get_all_users():

    connection = get_connection()

    try:

        users = connection.execute(
            """
            SELECT id, name, email, role, admin_role, is_active, created_at,
                   phone, student_id_number, department, profile_picture
            FROM users
            ORDER BY id
            """
        ).fetchall()

        result = []
        for user in users:
            item = dict(user)
            pic = (item.get("profile_picture") or "").strip()
            item["profile_picture_url"] = f"/profile-pictures/{pic}" if pic else None
            result.append(item)
        return result

    finally:

        connection.close()


# ---------------------------------
# 6. Initial Super Admin Setup
# ---------------------------------

def ensure_initial_super_admin():
    """Ensure an initial Super Admin account exists via env config or legacy admin upgrade."""
    connection = get_connection()
    try:
        env_email = (os.getenv("SUPER_ADMIN_EMAIL") or "").strip().lower()
        env_password = os.getenv("SUPER_ADMIN_PASSWORD") or ""
        env_name = (os.getenv("SUPER_ADMIN_NAME") or "Super Admin").strip() or "Super Admin"
        perms_json = json.dumps(ROLE_DEFAULT_PERMISSIONS["super_admin"])

        if env_email and env_password:
            existing_target = connection.execute("""
                SELECT id, role, admin_role FROM users
                WHERE LOWER(email) = LOWER(?)
                LIMIT 1
            """, (env_email,)).fetchone()
            if (
                existing_target is not None
                and existing_target["role"] == "admin"
                and existing_target["admin_role"] == "super_admin"
            ):
                return existing_target["id"]

            connection.close()
            assign_super_admin(env_name, env_email, env_password)
            connection = get_connection()
            created = connection.execute(
                "SELECT id FROM users WHERE LOWER(email) = LOWER(?) LIMIT 1",
                (env_email,)
            ).fetchone()
            return created["id"] if created else None

        existing_super = connection.execute("""
            SELECT id FROM users
            WHERE role = 'admin' AND admin_role = 'super_admin'
            LIMIT 1
        """).fetchone()
        if existing_super is not None:
            return existing_super["id"]

        # Migrate the earliest legacy role='admin' account if one already exists
        legacy_admin = connection.execute("""
            SELECT id, email FROM users
            WHERE role = 'admin'
            ORDER BY id ASC
            LIMIT 1
        """).fetchone()

        if legacy_admin is not None:
            connection.execute("""
                UPDATE users
                SET admin_role = 'super_admin', permissions = ?, is_active = 1
                WHERE id = ?
            """, (perms_json, legacy_admin["id"]))
            connection.commit()
            log_admin_audit(
                actor_id=legacy_admin["id"],
                action="SUPER_ADMIN_INITIALIZED",
                target_user_id=legacy_admin["id"],
                target_email=legacy_admin["email"],
                details="Existing primary admin account upgraded to Super Admin."
            )
            return legacy_admin["id"]

        return None
    finally:
        connection.close()


# ---------------------------------
# 7. Promote User to Admin & Role Checks
# ---------------------------------

def promote_to_admin(user_id, admin_role="super_admin"):

    if admin_role not in ADMIN_ROLES:
        return "Invalid admin role!"

    connection = get_connection()

    try:
        perms_json = json.dumps(ROLE_DEFAULT_PERMISSIONS[admin_role])
        cursor = connection.execute(
            """
            UPDATE users
            SET role = 'admin', admin_role = ?, permissions = ?
            WHERE id = ?
            """,
            (admin_role, perms_json, user_id)
        )

        connection.commit()

        if cursor.rowcount == 0:
            return "User not found!"

        return "User promoted to admin successfully!"

    finally:
        connection.close()


def is_admin(user_id):

    connection = get_connection()

    try:
        user = connection.execute(
            """
            SELECT role
            FROM users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

        if user and user["role"] == "admin":
            return True

        return False

    finally:
        connection.close()


def get_admin_profile(user_id):
    """Return full admin role and permissions profile for a user ID."""
    connection = get_connection()
    try:
        user = connection.execute(
            """
            SELECT id, name, email, role, admin_role, permissions, is_active, created_at
            FROM users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()
        if user is None or user["role"] != "admin":
            return None

        admin_role, perms = _resolve_admin_metadata(user)
        return {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "admin_role": admin_role,
            "permissions": perms,
            "is_active": user["is_active"],
            "created_at": user["created_at"]
        }
    finally:
        connection.close()


def is_super_admin(user_id):
    """Return True if user is an active Super Admin."""
    profile = get_admin_profile(user_id)
    return bool(
        profile
        and profile["is_active"] == 1
        and profile["admin_role"] == "super_admin"
    )


def has_permission(user_id, permission):
    """Check whether an active admin user holds a specific permission."""
    profile = get_admin_profile(user_id)
    if not profile or profile["is_active"] != 1:
        return False
    if profile["admin_role"] == "super_admin":
        return True
    return permission in profile["permissions"]


# ---------------------------------
# 8. Student Account Status Management
# ---------------------------------

def deactivate_user(user_id):

    connection = get_connection()

    try:

        cursor = connection.execute(
            """
            UPDATE users
            SET is_active = 0
            WHERE id = ? AND role != 'admin'
            """,
            (user_id,)
        )

        connection.commit()

        if cursor.rowcount == 0:

            return "User not found or cannot deactivate admin!"

        return "User deactivated successfully!"

    finally:

        connection.close()


def activate_user(user_id):

    connection = get_connection()

    try:

        cursor = connection.execute(
            """
            UPDATE users
            SET is_active = 1
            WHERE id = ? AND role != 'admin'
            """,
            (user_id,)
        )

        connection.commit()

        if cursor.rowcount == 0:

            return "User not found or cannot activate admin!"

        return "User activated successfully!"

    finally:

        connection.close()


def is_user_active(user_id):
    connection = get_connection()

    try:
        user = connection.execute(
            """
            SELECT is_active
            FROM users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

        if user and user["is_active"] == 1:
            return True

        return False

    finally:
        connection.close()


# ---------------------------------
# 9. Admin Account Management (Super Admin Only)
# ---------------------------------

def get_all_admins():
    """Return all admin accounts with resolved roles and permissions."""
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT id, name, email, role, admin_role, permissions, is_active, created_at
            FROM users
            WHERE role = 'admin'
            ORDER BY id ASC
        """).fetchall()

        admins = []
        for row in rows:
            admin_role, perms = _resolve_admin_metadata(row)
            admins.append({
                "id": row["id"],
                "name": row["name"],
                "email": row["email"],
                "role": row["role"],
                "admin_role": admin_role,
                "permissions": perms,
                "is_active": row["is_active"],
                "created_at": row["created_at"]
            })
        return admins
    finally:
        connection.close()


def create_admin_account(actor_id, name, email, password, admin_role, permissions=None):
    """Create a new admin account (authorized Super Admin only)."""
    if not is_super_admin(actor_id):
        return {"error": "Access denied! Super Admins only.", "status_code": 403}

    if admin_role not in ADMIN_ROLES:
        return {"error": "Invalid admin role!", "status_code": 400}

    if not isinstance(password, str) or len(password) < 8:
        return {"error": "Password must be at least 8 characters long!", "status_code": 400}

    normalized_perms = _normalize_permissions(admin_role, permissions)
    if normalized_perms is None:
        return {"error": "Invalid permissions specified for role!", "status_code": 400}

    clean_name = name.strip() if isinstance(name, str) else ""
    clean_email = _normalize_email(email)
    if not clean_name or not _is_valid_email(clean_email):
        return {"error": "Please provide a valid name and email address!", "status_code": 400}

    connection = get_connection()
    try:
        if _email_exists(connection, clean_email):
            return {"error": "An account with this email already exists!", "status_code": 409}

        hashed_password = hash_password(password)
        cursor = connection.execute("""
            INSERT INTO users (name, email, password, role, admin_role, permissions, is_active)
            VALUES (?, ?, ?, 'admin', ?, ?, 1)
        """, (
            clean_name,
            clean_email,
            hashed_password,
            admin_role,
            json.dumps(normalized_perms)
        ))
        new_id = cursor.lastrowid
        connection.commit()

        log_admin_audit(
            actor_id=actor_id,
            action="ADMIN_CREATED",
            target_user_id=new_id,
            target_email=clean_email,
            details=f"Role: {admin_role}; Permissions: {', '.join(normalized_perms)}"
        )

        created = get_admin_profile(new_id)
        return {"admin": created}
    except sqlite3.IntegrityError:
        return {"error": "An account with this email already exists!", "status_code": 409}
    finally:
        connection.close()


def update_admin_account(actor_id, target_admin_id, name, email, admin_role, permissions=None):
    """Update admin details, role, and permissions (Super Admin only)."""
    if not is_super_admin(actor_id):
        return {"error": "Access denied! Super Admins only.", "status_code": 403}

    if admin_role not in ADMIN_ROLES:
        return {"error": "Invalid admin role!", "status_code": 400}

    normalized_perms = _normalize_permissions(admin_role, permissions)
    if normalized_perms is None:
        return {"error": "Invalid permissions specified for role!", "status_code": 400}

    clean_name = name.strip() if isinstance(name, str) else ""
    clean_email = _normalize_email(email)
    if not clean_name or not _is_valid_email(clean_email):
        return {"error": "Please provide a valid name and email address!", "status_code": 400}

    connection = get_connection()
    try:
        target = connection.execute(
            "SELECT * FROM users WHERE id = ? AND role = 'admin'",
            (target_admin_id,)
        ).fetchone()
        if target is None:
            return {"error": "Admin account not found!", "status_code": 404}

        if _email_exists(connection, clean_email, exclude_user_id=target_admin_id):
            return {"error": "An account with this email already exists!", "status_code": 409}

        old_role, old_perms = _resolve_admin_metadata(target)

        if actor_id == target_admin_id and admin_role != "super_admin":
            return {
                "error": "You cannot demote your own Super Admin account!",
                "status_code": 400
            }

        if old_role == "super_admin" and admin_role != "super_admin":
            if _count_active_super_admins(connection, exclude_user_id=target_admin_id) == 0:
                return {
                    "error": "Cannot demote the last active Super Admin account!",
                    "status_code": 400
                }

        connection.execute("""
            UPDATE users
            SET name = ?, email = ?, admin_role = ?, permissions = ?
            WHERE id = ? AND role = 'admin'
        """, (
            clean_name,
            clean_email,
            admin_role,
            json.dumps(normalized_perms),
            target_admin_id
        ))
        connection.commit()

        action = (
            "ADMIN_ROLE_UPDATED"
            if (old_role != admin_role or set(old_perms) != set(normalized_perms))
            else "ADMIN_UPDATED"
        )
        log_admin_audit(
            actor_id=actor_id,
            action=action,
            target_user_id=target_admin_id,
            target_email=clean_email,
            details=f"Name: {clean_name}; Role: {old_role} -> {admin_role}; Permissions: {', '.join(normalized_perms)}"
        )

        return {"admin": get_admin_profile(target_admin_id)}
    except sqlite3.IntegrityError:
        return {"error": "An account with this email already exists!", "status_code": 409}
    finally:
        connection.close()


def set_admin_active_status(actor_id, target_admin_id, active):
    """Activate or deactivate an admin account (Super Admin only)."""
    if not is_super_admin(actor_id):
        return {"error": "Access denied! Super Admins only.", "status_code": 403}

    if actor_id == target_admin_id and not active:
        return {"error": "You cannot deactivate your own account!", "status_code": 400}

    connection = get_connection()
    try:
        target = connection.execute(
            "SELECT * FROM users WHERE id = ? AND role = 'admin'",
            (target_admin_id,)
        ).fetchone()
        if target is None:
            return {"error": "Admin account not found!", "status_code": 404}

        target_role, _ = _resolve_admin_metadata(target)
        if not active and target_role == "super_admin":
            if _count_active_super_admins(connection, exclude_user_id=target_admin_id) == 0:
                return {
                    "error": "Cannot deactivate the last active Super Admin account!",
                    "status_code": 400
                }

        connection.execute(
            "UPDATE users SET is_active = ? WHERE id = ? AND role = 'admin'",
            (1 if active else 0, target_admin_id)
        )
        connection.commit()

        log_admin_audit(
            actor_id=actor_id,
            action="ADMIN_ACTIVATED" if active else "ADMIN_DEACTIVATED",
            target_user_id=target_admin_id,
            target_email=target["email"],
            details=f"Admin account {'activated' if active else 'deactivated'}."
        )

        return {"admin": get_admin_profile(target_admin_id)}
    finally:
        connection.close()


def reset_admin_password(actor_id, target_admin_id, new_password):
    """Securely reset an admin account password (Super Admin only)."""
    if not is_super_admin(actor_id):
        return {"error": "Access denied! Super Admins only.", "status_code": 403}

    if not isinstance(new_password, str) or len(new_password) < 8:
        return {"error": "New password must be at least 8 characters long!", "status_code": 400}

    connection = get_connection()
    try:
        target = connection.execute(
            "SELECT id, email FROM users WHERE id = ? AND role = 'admin'",
            (target_admin_id,)
        ).fetchone()
        if target is None:
            return {"error": "Admin account not found!", "status_code": 404}

        connection.execute(
            "UPDATE users SET password = ? WHERE id = ? AND role = 'admin'",
            (hash_password(new_password), target_admin_id)
        )
        connection.commit()

        log_admin_audit(
            actor_id=actor_id,
            action="ADMIN_PASSWORD_RESET",
            target_user_id=target_admin_id,
            target_email=target["email"],
            details="Admin password was reset by Super Admin."
        )

        return {"message": "Admin password reset successfully!"}
    finally:
        connection.close()


def delete_admin_account(actor_id, target_admin_id):
    """Delete an admin account when permitted (Super Admin only)."""
    if not is_super_admin(actor_id):
        return {"error": "Access denied! Super Admins only.", "status_code": 403}

    if actor_id == target_admin_id:
        return {"error": "You cannot delete your own account!", "status_code": 400}

    connection = get_connection()
    try:
        target = connection.execute(
            "SELECT * FROM users WHERE id = ? AND role = 'admin'",
            (target_admin_id,)
        ).fetchone()
        if target is None:
            return {"error": "Admin account not found!", "status_code": 404}

        target_role, _ = _resolve_admin_metadata(target)
        if target_role == "super_admin":
            if _count_active_super_admins(connection, exclude_user_id=target_admin_id) == 0:
                return {
                    "error": "Cannot delete the last active Super Admin account!",
                    "status_code": 400
                }

        exam_count = connection.execute(
            "SELECT COUNT(*) FROM admin_exams WHERE created_by = ?",
            (target_admin_id,)
        ).fetchone()[0]
        if exam_count > 0:
            return {
                "error": (
                    "Cannot delete an admin who has created examinations. "
                    "Deactivate the account instead."
                ),
                "status_code": 400
            }

        target_email = target["email"]
        connection.execute(
            "DELETE FROM users WHERE id = ? AND role = 'admin'",
            (target_admin_id,)
        )
        connection.commit()

        log_admin_audit(
            actor_id=actor_id,
            action="ADMIN_DELETED",
            target_user_id=target_admin_id,
            target_email=target_email,
            details=f"Deleted admin account ({target_role})."
        )

        return {"message": "Admin account deleted successfully!"}
    finally:
        connection.close()


def assign_super_admin(name, email, password):
    """Assign or create a Super Admin account with hashed password for setup."""
    from src.database import create_users_table, create_admin_audit_logs_table

    create_users_table()
    create_admin_audit_logs_table()

    clean_name = name.strip()
    clean_email = email.strip().lower()
    if not clean_name or not clean_email or not password:
        return "Name, email, and password are required!"

    connection = get_connection()
    try:
        perms_json = json.dumps(ROLE_DEFAULT_PERMISSIONS["super_admin"])
        hashed = hash_password(password)
        existing = connection.execute(
            "SELECT id FROM users WHERE email = ?",
            (clean_email,)
        ).fetchone()

        if existing is not None:
            user_id = existing["id"]
            connection.execute("""
                UPDATE users
                SET name = ?, password = ?, role = 'admin', admin_role = 'super_admin',
                    permissions = ?, is_active = 1
                WHERE id = ?
            """, (clean_name, hashed, perms_json, user_id))
        else:
            cursor = connection.execute("""
                INSERT INTO users (name, email, password, role, admin_role, permissions, is_active)
                VALUES (?, ?, ?, 'admin', 'super_admin', ?, 1)
            """, (clean_name, clean_email, hashed, perms_json))
            user_id = cursor.lastrowid

        connection.commit()
        log_admin_audit(
            actor_id=user_id,
            action="SUPER_ADMIN_INITIALIZED",
            target_user_id=user_id,
            target_email=clean_email,
            details="Super Admin assigned via setup helper."
        )
        return f"Super Admin assigned successfully for {clean_email}!"
    finally:
        connection.close()


def create_initial_super_admin_cli():
    """Interactive CLI helper to create the initial Super Admin account securely."""
    print("=== Talent Sphere Elevate: Initial Super Admin Setup ===")
    name = input("Super Admin Name: ").strip()
    email = input("Super Admin Email: ").strip()
    password = getpass("Super Admin Password (min 8 chars): ")
    confirm = getpass("Confirm Password: ")

    if not name or not email:
        print("Name and email are required.")
        return
    if len(password) < 8:
        print("Password must be at least 8 characters.")
        return
    if password != confirm:
        print("Passwords do not match.")
        return

    connection = get_connection()
    try:
        perms_json = json.dumps(ROLE_DEFAULT_PERMISSIONS["super_admin"])
        cursor = connection.execute("""
            INSERT INTO users (name, email, password, role, admin_role, permissions, is_active)
            VALUES (?, ?, ?, 'admin', 'super_admin', ?, 1)
        """, (name, email, hash_password(password), perms_json))
        new_id = cursor.lastrowid
        connection.commit()
        log_admin_audit(
            actor_id=new_id,
            action="SUPER_ADMIN_INITIALIZED",
            target_user_id=new_id,
            target_email=email,
            details="Initial Super Admin created via CLI setup."
        )
        print("Initial Super Admin created successfully!")
    except sqlite3.IntegrityError:
        print("An account with this email already exists.")
    finally:
        connection.close()


if __name__ == "__main__":
    create_initial_super_admin_cli()
