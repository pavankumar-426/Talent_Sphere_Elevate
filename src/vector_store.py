
from pathlib import Path

CHROMA_DB_PATH = Path(__file__).resolve().parent.parent / "chroma_db"

_client = None
_collection = None


def get_collection():
    """Lazily initialize and cache the ChromaDB collection."""
    global _client, _collection

    if _collection is None:
        import chromadb

        _client = chromadb.PersistentClient(
            path=str(CHROMA_DB_PATH)
        )

        _collection = _client.get_or_create_collection(
            name="talent_sphere_documents"
        )

    return _collection


def store_embeddings(chunks, embeddings, document_name="document"):

    collection = get_collection()

    collection.delete(where={"source": document_name})

    if not chunks:
        print(f"No chunks to store for {document_name}.")
        return

    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):

        document_id = f"{document_name}_chunk_{i}"

        vector = (
            embedding.tolist()
            if hasattr(embedding, "tolist")
            else list(embedding)
        )

        collection.upsert(
            ids=[document_id],
            documents=[chunk],
            embeddings=[vector],
            metadatas=[{"source": document_name}]
        )

    print(f"{document_name} stored successfully!")


def inspect_documents():

    collection = get_collection()

    results = collection.get(
        include=["metadatas", "documents"]
    )

    print("\nDATABASE RECORDS")
    print("----------------")

    for document_id, metadata in zip(
        results["ids"],
        results["metadatas"]
    ):
        print("ID:", document_id)
        print("Metadata:", metadata)
        print("----------------")
