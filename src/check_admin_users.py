
from getpass import getpass
from werkzeug.security import generate_password_hash
from src.database import get_connection

email = "pavan_new@example.com"

new_password = getpass("Enter your new admin password: ")
confirm_password = getpass("Confirm your new admin password: ")

if len(new_password) < 8:
    print("Password must contain at least 8 characters.")

elif new_password != confirm_password:
    print("Passwords do not match.")

else:
    connection = get_connection()

    cursor = connection.execute("""
        UPDATE users
        SET password = ?
        WHERE email = ? AND role = 'admin'
    """, (generate_password_hash(new_password), email))

    connection.commit()

    if cursor.rowcount == 1:
        print("Admin password updated successfully!")
    else:
        print("Admin account not found!")

    connection.close()
