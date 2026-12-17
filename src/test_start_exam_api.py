import requests

# Create a session to preserve login cookies
client = requests.Session()

# Login as an existing student
login_response = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "flask_test@example.com",
        "password": "Flask@123"
    }
)

print("LOGIN STATUS:", login_response.status_code)
print(login_response.json())

if login_response.status_code == 200:

    # Start an examination
    exam_response = client.post(
        "http://127.0.0.1:5000/exam/start",
        json={
            "topic": "DBMS",
            "difficulty": "Easy",
            "number_of_questions": 5
        }
    )

    print("\nEXAM STATUS:", exam_response.status_code)
    print(exam_response.json())

else:
    print("Login failed. Exam test skipped.")