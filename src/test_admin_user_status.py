
import requests

client = requests.Session()

password = input("Enter your admin password: ")

# Admin login
login = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "pavan_new@example.com",
        "password": password
    }
)

print("ADMIN LOGIN STATUS:", login.status_code)

if login.status_code == 200:

    # Deactivate student ID 1
    deactivate = client.post(
        "http://127.0.0.1:5000/admin/users/1/deactivate"
    )
    print("\nDEACTIVATE STATUS:", deactivate.status_code)
    print(deactivate.json())

    # Activate student ID 1 again
    activate = client.post(
        "http://127.0.0.1:5000/admin/users/1/activate"
    )
    print("\nACTIVATE STATUS:", activate.status_code)
    print(activate.json())

    # Verify final account status
    users = client.get(
        "http://127.0.0.1:5000/admin/users"
    )

    if users.status_code == 200:
        for user in users.json()["users"]:
            if user["id"] == 1:
                print("\nFINAL STUDENT STATUS:", user["is_active"])

else:
    print("Admin login failed.")
