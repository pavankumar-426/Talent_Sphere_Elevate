
from src.authentication import get_all_users

users = get_all_users()

print("\nREGISTERED USERS")
print("----------------")

for user in users:
    print("ID:", user["id"])
    print("Name:", user["name"])
    print("Email:", user["email"])
    print("Role:", user["role"])
    print("----------------")
