import os
from src.database import get_connection
from src.authentication import hash_password

email = "pavan_new@example.com"

new_password = os.environ.get("ADMIN_NEW_PASSWORD", "")
confirm_password = os.environ.get("ADMIN_CONFIRM_PASSWORD", "")

if not new_password:
    print("Password cannot be empty!")

elif new_password != confirm_password:
    print("Passwords do not match!")

else:
    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            UPDATE users
            SET password = ?
            WHERE email = ? AND role = 'admin'
            """,
            (hash_password(new_password), email)
        )

        conn.commit()

        print("Admin password reset successfully!"
              if cursor.rowcount == 1 else "Admin account not found!")

    finally:
        conn.close()