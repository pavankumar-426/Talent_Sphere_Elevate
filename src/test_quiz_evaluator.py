
from src.quiz_evaluator import evaluate_quiz

# Sample questions
questions = [
    {"correct_answer": "A"},
    {"correct_answer": "B"},
    {"correct_answer": "C"},
    {"correct_answer": "D"},
    {"correct_answer": "A"}
]

# Student's submitted answers
user_answers = {
    "1": "A",
    "2": "B",
    "3": "A",
    "4": "D",
    "5": "A"
}

# Evaluate the quiz
result = evaluate_quiz(questions, user_answers)

print("\nTALENT SPHERE ELEVATE")
print("QUIZ EVALUATION SYSTEM")
print("------------------------------")

print("Total Questions:", result["total_questions"])
print("Correct Answers:", result["correct_answers"])
print("Wrong Answers:", result["wrong_answers"])
print("Score:", result["score"])
print("Percentage:", result["percentage"], "%")
print("Status:", result["status"])

print("\nDETAILED RESULTS")

for item in result["results"]:
    print(
        f"Question {item['question_number']}: "
        f"Your Answer = {item['user_answer']}, "
        f"Correct Answer = {item['correct_answer']}, "
        f"Correct = {item['is_correct']}"
    )
