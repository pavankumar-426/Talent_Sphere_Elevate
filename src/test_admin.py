from src.authentication import promote_to_admin, is_admin

user_id = 2

# Promote user to admin
result = promote_to_admin(user_id)
print(result)

# Verify admin role
if is_admin(user_id):
    print("Admin access granted!")
else:
    print("Normal user access!")