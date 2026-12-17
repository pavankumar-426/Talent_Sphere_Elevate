from src.authentication import login_user

result = login_user(
    "pavan_new@example.com",
    "NewTest@123"
)

print("\nLOGIN TEST")
print("----------")

if isinstance(result, dict):
    print(result["message"])
    print("Welcome,", result["user"]["name"])
    print("Role:", result["user"]["role"])
else:
    print(result)