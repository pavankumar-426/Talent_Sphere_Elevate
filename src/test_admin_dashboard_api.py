
import requests

client = requests.Session()

password = input("Enter your admin password: ")
login_response = client.post(
    "http://127.0.0.1:5000/login",
    json={
        "email": "pavan_new@example.com",
        "password": password
    }
)

print("\nADMIN LOGIN STATUS:", login_response.status_code)

if login_response.status_code == 200:

    print("Admin login successful!")

    response = client.get(
        "http://127.0.0.1:5000/admin/dashboard/stats"
    )

    print("\nADMIN DASHBOARD STATUS:", response.status_code)
    print("\nRESPONSE:")
    print(response.json())

else:
    print("Admin login failed.")
    print(login_response.json())
