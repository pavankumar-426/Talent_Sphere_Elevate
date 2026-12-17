from src.authentication import is_admin

user_id = 2

if is_admin(user_id):
    print("Admin access granted!")
else:
    print("Normal user access!")