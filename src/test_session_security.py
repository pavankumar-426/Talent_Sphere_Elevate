
import requests

base_url = "http://127.0.0.1:5000"

# 1. Normal user login
user_client = requests.Session()

user_data = {
    "email": "flask_test@example.com",
    "password": "Flask@123"
}

response = user_client.post(
    f"{base_url}/login",
    json=user_data
)

print("\n1. USER LOGIN")
print(response.status_code)
print(response.json())


# 2. Check user dashboard before deactivation
response = user_client.get(
    f"{base_url}/dashboard"
)

print("\n2. DASHBOARD BEFORE DEACTIVATION")
print(response.status_code)
print(response.json())


# 3. Admin deactivates user ID 3
admin_client = requests.Session()

admin_data = {
    "email": "pavan_new@example.com",
    "password": "NewTest@123"
}

admin_client.post(
    f"{base_url}/login",
    json=admin_data
)

response = admin_client.post(
    f"{base_url}/admin/users/3/deactivate"
)

print("\n3. ADMIN DEACTIVATES USER")
print(response.status_code)
print(response.json())


# 4. Existing user tries dashboard access
response = user_client.get(
    f"{base_url}/dashboard"
)

print("\n4. EXISTING SESSION AFTER DEACTIVATION")
print(response.status_code)
print(response.json())


# 5. Admin reactivates user
response = admin_client.post(
    f"{base_url}/admin/users/3/activate"
)

print("\n5. ADMIN REACTIVATES USER")
print(response.status_code)
print(response.json())


# 6. User tries dashboard again
response = user_client.get(
    f"{base_url}/dashboard"
)

print("\n6. DASHBOARD AFTER REACTIVATION")
print(response.status_code)
print(response.json())
