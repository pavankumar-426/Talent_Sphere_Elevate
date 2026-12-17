from src.database import get_quiz_session

# Correct student ID
session_data = get_quiz_session(
    session_id=1,
    user_id=3
)

print("Correct student access:", session_data is not None)

# Different student ID
wrong_student = get_quiz_session(
    session_id=1,
    user_id=999
)

print("Wrong student access:", wrong_student is not None)