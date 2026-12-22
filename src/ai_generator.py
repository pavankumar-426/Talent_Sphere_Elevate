import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv(override=True)

_client = None


def get_groq_client():
    """Return a lazily initialized Groq client."""
    global _client

    if _client is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        from groq import Groq

        _client = Groq(api_key=api_key)

    return _client


def generate_answer(question, context, chat_history=None):

    # Start with the system instructions
    messages = [
        {
            "role": "system",
            "content": """
            You are Talent Sphere Elevate, an AI-powered learning assistant.

            Answer questions using the provided document context
            and previous conversation when relevant.

            If the required information is not available,
            clearly say that it is not available.
            """
        }
    ]

    # Add previous conversation
    if chat_history:
        messages.extend(chat_history)

    # Add the current question and document context
    messages.append({
        "role": "user",
        "content": f"""
        Document Context:
        {context}

        User Question:
        {question}
        """
    })

    # Generate AI response
    response = get_groq_client().chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages
    )

    return response.choices[0].message.content
