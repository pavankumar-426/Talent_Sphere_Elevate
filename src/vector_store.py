from pathlib import Path
import chromadb

CHROMA_DB_PATH = Path(__file__).resolve().parent.parent / "chroma_db"

# Create a persistent ChromaDB client
client = chromadb.PersistentClient(path=str(CHROMA_DB_PATH))

# Get the existing collection or create it if it doesn't exist
collection = client.get_or_create_collection(
    name="talent_sphere_documents"
)


def store_embeddings(chunks, embeddings, document_name="document"):

    # Remove stale chunks if the same document is re-indexed with fewer chunks
    collection.delete(where={"source": document_name})

    if not chunks:
        print(f"No chunks to store for {document_name}.")
        return

    for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):

        # Create a unique ID for each document chunk
        document_id = f"{document_name}_chunk_{i}"
        vector = embedding.tolist() if hasattr(embedding, "tolist") else list(embedding)

        collection.upsert(
            ids=[document_id],
            documents=[chunk],
            embeddings=[vector],
            metadatas=[{"source": document_name}]
        )

    print(f"{document_name} stored successfully!")


def inspect_documents():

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
