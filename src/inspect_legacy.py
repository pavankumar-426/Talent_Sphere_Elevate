
from src.vector_store import get_collection

# Initialize ChromaDB only when this script runs
collection = get_collection()

# Old resume record IDs
old_ids = [
    "resume_chunk_0",
    "resume_chunk_1",
    "resume_chunk_2",
    "resume_chunk_3"
]

# Update metadata only
collection.update(
    ids=old_ids,
    metadatas=[
        {"source": "sample"},
        {"source": "sample"},
        {"source": "sample"},
        {"source": "sample"}
    ]
)

print("Old resume records updated successfully!")

# Verify the changes
results = collection.get(
    ids=old_ids,
    include=["metadatas"]
)

for record_id, metadata in zip(
    results["ids"],
    results["metadatas"]
):
    print(record_id, ":", metadata)
