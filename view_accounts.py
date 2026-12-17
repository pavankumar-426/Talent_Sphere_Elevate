
import sqlite3

DATABASE_NAME = "talent_sphere.db"

connection = sqlite3.connect(DATABASE_NAME)
connection.row_factory = sqlite3.Row

try:
    accounts = connection.execute("""
        SELECT id, name, email, role, is_active, created_at
        FROM users
        ORDER BY id
    """).fetchall()

    print("\n========== TALENT SPHERE ACCOUNTS ==========\n")

    if not accounts:
        print("No accounts found.")

    for account in accounts:
        account = dict(account)

        role = account["role"].upper()
        status = "Active" if account["is_active"] == 1 else "Inactive"

        print("--------------------------------------------")
        print("ID:", account["id"])
        print("Name:", account["name"])
        print("Email:", account["email"])
        print("Role:", role)
        print("Status:", status)
        print("Created:", account["created_at"])

    print("\n============================================")

finally:
    connection.close()
