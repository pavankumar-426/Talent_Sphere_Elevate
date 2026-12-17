
import requests

url = "http://127.0.0.1:5000/register"

user_data = {
    "name": "Test User",
    "email": "flask_test@example.com",
    "password": "Flask@123"
}

response = requests.post(url, json=user_data)

print("Status Code:", response.status_code)
print("Response:", response.json())
