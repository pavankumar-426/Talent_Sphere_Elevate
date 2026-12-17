from src.question_generator import prepare_questions_for_student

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

student_questions = prepare_questions_for_student(sample_questions)

print("Student Questions:")
print(student_questions)

print("\nAnswer Protection Test:")

for question in student_questions:
    print("Correct answer hidden:",
          "correct_answer" not in question)

    print("Explanation hidden:",
          "explanation" not in question)