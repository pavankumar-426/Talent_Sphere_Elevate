import requests

client = requests.Session()

# Student login
login_response = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "flask_test@example.com",
        "password": "Flask@123"
    }
)

print("LOGIN STATUS:", login_response.status_code)

if login_response.status_code == 200:

    # Retrieve exam history
    history_response = client.get(
        "http://127.0.0.1:5000/exam/history"
    )

    print("\nHISTORY STATUS:", history_response.status_code)
    print(history_response.json())

else:
    print("Login failed. History test skipped.")