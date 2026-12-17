from src.pdf_reader import extract_text
from src.text_chunker import split_text


def process_pdf(pdf_path):

    # Extract text from PDF
    text = extract_text(pdf_path)

    # Divide text into chunks
    chunks = split_text(text)

    # Return processed information
    return {
        "total_characters": len(text),
        "total_chunks": len(chunks),
        "chunks": chunks
    }