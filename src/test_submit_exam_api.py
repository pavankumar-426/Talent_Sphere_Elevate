import requests

client = requests.Session()

# Login
login_response = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "flask_test@example.com",
        "password": "Flask@123"
    }
)

print("LOGIN STATUS:", login_response.status_code)

if login_response.status_code == 200:

    # Submit answers for existing exam session ID 2
    submit_response = client.post(
        "http://127.0.0.1:5000/exam/2/submit",
        json={
            "answers": {
                "1": "A",
                "2": "B",
                "3": "C",
                "4": "A",
                "5": "D"
            }
        }
    )

    print("\nSUBMISSION STATUS:", submit_response.status_code)
    print(submit_response.json())

else:
    print("Login failed. Submission test skipped.")