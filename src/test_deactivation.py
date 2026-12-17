
import requests

client = requests.Session()

base_url = "http://127.0.0.1:5000"


# 1. Login as Admin
admin_data = {
    "email": "pavan_new@example.com",
    "password": "NewTest@123"
}

response = client.post(
    f"{base_url}/login",
    json=admin_data
)

print("\nADMIN LOGIN")
print(response.status_code)
print(response.json())


# 2. Deactivate User ID 3
response = client.post(
    f"{base_url}/admin/users/3/deactivate"
)

print("\nDEACTIVATE USER")
print(response.status_code)
print(response.json())


# 3. Try Login as Deactivated User
user_data = {
    "email": "flask_test@example.com",
    "password": "Flask@123"
}

response = requests.post(
    f"{base_url}/login",
    json=user_data
)

print("\nDEACTIVATED USER LOGIN")
print(response.status_code)
print(response.json())


# 4. Check All Users
response = client.get(
    f"{base_url}/admin/users"
)

print("\nUPDATED USER LIST")
print(response.status_code)
print(response.json())


# 5. Reactivate User ID 3
response = client.post(
    f"{base_url}/admin/users/3/activate"
)

print("\nACTIVATE USER")
print(response.status_code)
print(response.json())
