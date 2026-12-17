import json

from src.search_engine import search_documents
from src.ai_generator import generate_answer


def generate_questions(topic, difficulty="Easy", number_of_questions=5):

    # 1. Validate input
    if difficulty not in ["Easy", "Medium", "Hard"]:
        return {"error": "Invalid difficulty level!"}

    if (
        isinstance(number_of_questions, bool)
        or not isinstance(number_of_questions, int)
        or not 1 <= number_of_questions <= 20
    ):
        return {"error": "Number of questions must be between 1 and 20!"}

    # 2. Search relevant document content
    search_results = search_documents(
        topic,
        results_count=8
    )

    # 3. Combine retrieved content
    context = "\n\n".join(
        result["content"]
        for result in search_results
    )

    if not context.strip():
        return {"error": "No relevant document content found!"}

    # 4. Prepare AI instructions
    prompt = f"""
    Generate exactly {number_of_questions} multiple-choice questions.

    Topic: {topic}
    Difficulty: {difficulty}

    Requirements:
    1. Generate questions only from the supplied document.
    2. Each question must have exactly four options.
    3. Use option labels A, B, C and D.
    4. Only one option must be correct.
    5. Provide a short explanation.
    6. Do not repeat questions.
    7. Return valid JSON only.
    8. Do not include Markdown or code fences.

    Use exactly this JSON structure:

    {{
        "questions": [
            {{
                "question": "Question text",
                "options": {{
                    "A": "Option A",
                    "B": "Option B",
                    "C": "Option C",
                    "D": "Option D"
                }},
                "correct_answer": "A",
                "explanation": "Short explanation"
            }}
        ]
    }}
    """

    # 5. Generate response using Groq AI
    try:
        response = generate_answer(
            prompt,
            context
        )
    except Exception:
        return {"error": "Unable to generate questions from AI service!"}

    # 6. Convert AI response into Python dictionary
    try:
        start = response.find("{")
        end = response.rfind("}")

        if start == -1 or end == -1:
            return {"error": "AI did not return valid JSON!"}

        json_text = response[start:end + 1]

        data = json.loads(json_text)

        # 7. Validate generated questions
        questions = data.get("questions")

        if not isinstance(questions, list):
            return {"error": "Invalid question format!"}

        if len(questions) != number_of_questions:
            return {
                "error": "AI generated an unexpected number of questions!"
            }

        for question in questions:

            if not isinstance(question, dict):
                return {"error": "Invalid question structure!"}

            if not all(
                key in question
                for key in [
                    "question",
                    "options",
                    "correct_answer",
                    "explanation"
                ]
            ):
                return {"error": "Missing question fields!"}

            options = question["options"]

            if not isinstance(options, dict):
                return {"error": "Invalid options format!"}

            if set(options.keys()) != {"A", "B", "C", "D"}:
                return {"error": "Each question must have four options!"}

            if question["correct_answer"] not in options:
                return {"error": "Invalid correct answer!"}

        # 8. Return structured question data
        return {
            "topic": topic,
            "difficulty": difficulty,
            "total_questions": len(questions),
            "questions": questions
        }

    except (json.JSONDecodeError, TypeError, AttributeError):
        return {"error": "Unable to process AI response!"}


def prepare_questions_for_student(questions):

    student_questions = []

    for question in questions:

        student_questions.append({
            "question": question["question"],
            "options": question["options"]
        })

    return student_questions
