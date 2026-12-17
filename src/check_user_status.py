
from src.database import get_connection

connection = get_connection()

columns = connection.execute(
    "PRAGMA table_info(users)"
).fetchall()

print("\nUSERS TABLE COLUMNS")
print("-------------------")

for column in columns:
    print(column["name"])

connection.close()
