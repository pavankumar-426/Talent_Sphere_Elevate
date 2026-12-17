from sentence_transformers import SentenceTransformer

_model = None


def get_embedding_model():
    """Lazily load and cache the sentence-transformer embedding model."""
    global _model

    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")

    return _model


def generate_embeddings(chunks):

    # Convert text chunks into numerical vectors
    embeddings = get_embedding_model().encode(chunks)

    return embeddings
