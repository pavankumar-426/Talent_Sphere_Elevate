
import requests

# Create a session to preserve login cookies
client = requests.Session()

base_url = "http://127.0.0.1:5000"


# 1. Login as admin
login_data = {
    "email": "pavan_new@example.com",
    "password": "NewTest@123"
}

response = client.post(
    f"{base_url}/login",
    json=login_data
)

print("\nLOGIN RESULT")
print(response.status_code)
print(response.json())


# 2. Access user dashboard
response = client.get(f"{base_url}/dashboard")

print("\nUSER DASHBOARD")
print(response.status_code)
print(response.json())


# 3. Access admin dashboard
response = client.get(f"{base_url}/admin/dashboard")

print("\nADMIN DASHBOARD")
print(response.status_code)
print(response.json())


# 4. Logout
response = client.post(f"{base_url}/logout")

print("\nLOGOUT RESULT")
print(response.status_code)
print(response.json())


# 5. Try dashboard after logout
response = client.get(f"{base_url}/dashboard")

print("\nDASHBOARD AFTER LOGOUT")
print(response.status_code)
print(response.json())
