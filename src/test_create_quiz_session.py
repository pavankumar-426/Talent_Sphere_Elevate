from src.database import create_quiz_session

sample_questions = [
    {
        "question": "What does DBMS stand for?",
        "options": {
            "A": "Database Management System",
            "B": "Data Backup Management System",
            "C": "Digital Base Management System",
            "D": "Database Monitoring Software"
        },
        "correct_answer": "A",
        "explanation": "DBMS stands for Database Management System."
    }
]

session_id = create_quiz_session(
    user_id=3,
    topic="DBMS",
    difficulty="Easy",
    questions=sample_questions
)

print("Created Exam Session ID:", session_id)