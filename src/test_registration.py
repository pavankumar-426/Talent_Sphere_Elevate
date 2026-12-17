
from src.authentication import register_user
from src.database import create_users_table

create_users_table()

result = register_user(
    "Pavan",
    "pavan_new@example.com",
    "NewTest@123"
)

print(result)
