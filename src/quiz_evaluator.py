
def evaluate_quiz(questions, user_answers):

    total_questions = len(questions)
    correct_answers = 0
    wrong_answers = 0

    results = []

    for index, question in enumerate(questions):

        correct_answer = question["correct_answer"]

        user_answer = user_answers.get(str(index + 1))

        is_correct = user_answer == correct_answer

        if is_correct:
            correct_answers += 1
        else:
            wrong_answers += 1

        results.append({
            "question_number": index + 1,
            "user_answer": user_answer,
            "correct_answer": correct_answer,
            "is_correct": is_correct
        })

    percentage = (
        (correct_answers / total_questions) * 100
        if total_questions > 0 else 0
    )

    return {
        "total_questions": total_questions,
        "correct_answers": correct_answers,
        "wrong_answers": wrong_answers,
        "score": correct_answers,
        "percentage": round(percentage, 2),
        "status": "Pass" if percentage >= 40 else "Fail",
        "results": results
    }