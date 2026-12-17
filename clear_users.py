
import sqlite3

DATABASE_NAME = "talent_sphere.db"

connection = sqlite3.connect(DATABASE_NAME)

try:
    confirm = input(
        "Are you sure you want to delete ALL student and admin accounts? (yes/no): "
    )

    if confirm.lower() == "yes":
        cursor = connection.cursor()

        cursor.execute("SELECT COUNT(*) FROM users")
        count = cursor.fetchone()[0]

        cursor.execute("DELETE FROM users")
        connection.commit()

        print(f"Successfully deleted {count} accounts.")
    else:
        print("Operation cancelled.")

except sqlite3.Error as error:
    connection.rollback()
    print("Database error:", error)

finally:
    connection.close()
