
from src.database import get_quiz_results

print("\nTALENT SPHERE ELEVATE")
print("STUDENT QUIZ HISTORY")
print("------------------------------")

results = get_quiz_results(user_id=3)

if results:

    for result in results:

        print("\nQuiz ID:", result["id"])
        print("Topic:", result["topic"])
        print("Difficulty:", result["difficulty"])
        print("Total Questions:", result["total_questions"])
        print("Correct Answers:", result["correct_answers"])
        print("Wrong Answers:", result["wrong_answers"])
        print("Score:", result["score"])
        print("Percentage:", result["percentage"], "%")
        print("Status:", result["status"])
        print("Date:", result["created_at"])

else:
    print("No quiz results found!")
