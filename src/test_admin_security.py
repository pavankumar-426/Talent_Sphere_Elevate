
import requests

client = requests.Session()

login_response = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "flask_test@example.com",
        "password": "Flask@123"
    }
)

print("STUDENT LOGIN STATUS:", login_response.status_code)

if login_response.status_code == 200:

    response = client.get(
        "http://127.0.0.1:5000/admin/dashboard/stats"
    )

    print("ADMIN ACCESS STATUS:", response.status_code)
    print("RESPONSE:", response.json())

else:
    print("Student login failed.")
