
from src.search_engine import search_documents
from src.ai_generator import generate_answer


def chat_with_documents(question, chat_history=None):

    # Step 1: Search relevant documents
    search_results = search_documents(question)

    # Step 2: Extract text from search results
    context = "\n\n".join(
        result["content"] for result in search_results
    )

    # Step 3: Generate AI answer
    answer = generate_answer(
        question,
        context,
        chat_history
    )

    # Step 4: Collect source document names
    sources = list(dict.fromkeys(
        result["source"] for result in search_results
    ))

    return {
        "answer": answer,
        "sources": sources
    }
