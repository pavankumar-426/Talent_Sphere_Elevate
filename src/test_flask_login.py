
import requests

url = "http://127.0.0.1:5000/login"

login_data = {
    "email": "flask_test@example.com",
    "password": "Flask@123"
}

response = requests.post(url, json=login_data)

print("Status Code:", response.status_code)
print("Response:", response.json())
