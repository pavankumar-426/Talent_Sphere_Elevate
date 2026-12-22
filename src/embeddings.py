_model = None


def get_embedding_model():
    """Lazily initialize and cache ChromaDB's ONNX all-MiniLM-L6-v2 embedder."""
    global _model

    if _model is None:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        _model = ONNXMiniLM_L6_V2()

    return _model


def generate_embeddings(chunks):
    """Convert text chunks into 384-dimensional numerical vectors using ONNX."""
    if not chunks:
        return []

    return get_embedding_model()(list(chunks))
