
from src.question_generator import generate_questions

print("\nTALENT SPHERE ELEVATE")
print("STRUCTURED AI QUESTION GENERATOR")
print("--------------------------------")

result = generate_questions(
    topic="DBMS",
    difficulty="Easy",
    number_of_questions=5
)

if "error" in result:

    print("\nERROR:", result["error"])

else:

    print("\nTopic:", result["topic"])
    print("Difficulty:", result["difficulty"])
    print("Total Questions:", result["total_questions"])

    for index, question in enumerate(result["questions"], start=1):

        print(f"\nQUESTION {index}")
        print(question["question"])

        for key, value in question["options"].items():
            print(f"{key}. {value}")

        print("Correct Answer:", question["correct_answer"])
        print("Explanation:", question["explanation"])
        print("--------------------------------")
