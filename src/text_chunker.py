def _split_long_paragraph(paragraph, chunk_size, overlap):
    """Split a single long paragraph into overlapping chunks bounded by chunk_size."""
    step = max(1, chunk_size - overlap)
    return [
        paragraph[i:i + chunk_size].strip()
        for i in range(0, len(paragraph), step)
        if paragraph[i:i + chunk_size].strip()
    ]


def split_text(text, chunk_size=500, overlap=50):
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        overlap = 0

    chunks = []

    # Split text using paragraphs
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]

    current_chunk = ""

    for paragraph in paragraphs:
        if len(paragraph) > chunk_size:
            if current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = ""
            chunks.extend(_split_long_paragraph(paragraph, chunk_size, overlap))
            continue

        separator = "\n" if current_chunk else ""
        if len(current_chunk) + len(separator) + len(paragraph) <= chunk_size:
            current_chunk += separator + paragraph
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())

            # Carry trailing overlap into the next chunk when it still fits
            tail = current_chunk[-overlap:].lstrip() if overlap and current_chunk else ""
            if tail and len(tail) + 1 + len(paragraph) <= chunk_size:
                current_chunk = tail + "\n" + paragraph
            else:
                current_chunk = paragraph

    if current_chunk:
        chunks.append(current_chunk.strip())

    return chunks
