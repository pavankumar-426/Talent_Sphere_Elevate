
import requests
from getpass import getpass

client = requests.Session()

password = input("Enter your admin password: ")

# Admin login
login_response = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "pavan_new@example.com",
        "password": password
    }
)

print("\nLOGIN STATUS:", login_response.status_code)

if login_response.status_code == 200:

    # Get all users
    response = client.get(
        "http://127.0.0.1:5000/admin/users"
    )

    print("\nUSER MANAGEMENT STATUS:", response.status_code)
    print("\nUSER LIST:")
    print(response.json())

else:
    print("Admin login failed.")
    print(login_response.json())
