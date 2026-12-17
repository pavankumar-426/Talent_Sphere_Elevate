
from pathlib import Path

from src.document_processor import process_pdf
from src.embeddings import generate_embeddings
from src.vector_store import store_embeddings, inspect_documents
from src.chatbot import chat_with_documents


def start_chatbot():

    # Step 1: Create conversation memory
    chat_history = []

    print("\n===================================")
    print("     TALENT SPHERE ELEVATE")
    print("===================================")

    # Step 2: Find PDF documents
    pdf_folder = Path("documents")
    pdf_files = sorted(pdf_folder.glob("*.pdf"))

    if not pdf_files:
        print("\nNo PDF documents found!")
        return

    print("\nAvailable PDF documents:")

    for index, pdf in enumerate(pdf_files, start=1):
        print(f"{index}. {pdf.name}")

    # Step 3: Process all PDF documents
    for pdf in pdf_files:

        print(f"\nProcessing: {pdf.name}")

        result = process_pdf(str(pdf))

        embeddings = generate_embeddings(result["chunks"])

        store_embeddings(
            result["chunks"],
            embeddings,
            document_name=pdf.stem
        )

    print("\nAll documents processed successfully!")


    print("\n===================================")
    print("Your AI document assistant is ready!")
    print("Type 'exit' to stop the chatbot.")
    print("===================================")

    # Step 5: Start conversation
    while True:

        question = input("\nYou: ").strip()

        if question.lower() == "exit":
            print("AI: Thank you for using Talent Sphere Elevate!")
            break

        if not question:
            print("AI: Please enter a question.")
            continue

        # Step 6: Generate AI answer
        try:
            result = chat_with_documents(question, chat_history)

            print("\nAI:", result["answer"])

            # Display source documents
            print("\nSource Documents:")

            if result["sources"]:
                for source in result["sources"]:
                    print("-", source)
            else:
                print("- No source information available")

            # Step 7: Save conversation
            chat_history.append({
                "role": "user",
                "content": question
            })

            chat_history.append({
                "role": "assistant",
                "content": result["answer"]
            })

        except Exception as error:
            print("\nError:", error)


if __name__ == "__main__":
    start_chatbot()
