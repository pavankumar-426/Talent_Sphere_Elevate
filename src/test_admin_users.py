
import requests

client = requests.Session()

base_url = "http://127.0.0.1:5000"


# ---------------------------------
# 1. Login as Admin
# ---------------------------------

admin_data = {
    "email": "pavan_new@example.com",
    "password": "NewTest@123"
}

response = client.post(
    f"{base_url}/login",
    json=admin_data
)

print("\nADMIN LOGIN")
print("Status:", response.status_code)
print(response.json())


# ---------------------------------
# 2. Access Admin Users API
# ---------------------------------

response = client.get(
    f"{base_url}/admin/users"
)

print("\nADMIN USERS API")
print("Status:", response.status_code)
print(response.json())


# ---------------------------------
# 3. Logout Admin
# ---------------------------------

client.post(f"{base_url}/logout")


# ---------------------------------
# 4. Login as Normal User
# ---------------------------------

user_data = {
    "email": "flask_test@example.com",
    "password": "Flask@123"
}

response = client.post(
    f"{base_url}/login",
    json=user_data
)

print("\nNORMAL USER LOGIN")
print("Status:", response.status_code)
print(response.json())


# ---------------------------------
# 5. Try Accessing Admin Users API
# ---------------------------------

response = client.get(
    f"{base_url}/admin/users"
)

print("\nNORMAL USER ACCESS TEST")
print("Status:", response.status_code)
print(response.json())
