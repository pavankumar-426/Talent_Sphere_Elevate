from src.embeddings import generate_embeddings
from src.vector_store import collection


def search_documents(question, results_count=8):

    if results_count <= 0:
        return []

    total_records = collection.count()
    if total_records == 0:
        return []

    # Step 1: Convert question into an embedding
    question_embedding = generate_embeddings([question])

    # Step 2: Search ChromaDB
    results = collection.query(
        query_embeddings=[question_embedding[0].tolist()],
        n_results=min(results_count, total_records),
        include=["documents", "metadatas", "distances"]
    )

    # Step 3: Prepare search results
    search_results = []

    for document, metadata, distance in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0]
    ):

        # Handle records without metadata
        if metadata is None:
            metadata = {}

        search_results.append({
            "content": document,
            "source": metadata.get("source", "Unknown"),
            "distance": distance
        })

    return search_results
