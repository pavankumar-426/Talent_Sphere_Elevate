from src.document_processor import process_pdf
from src.embeddings import generate_embeddings
from src.vector_store import store_embeddings
from src.vector_store import store_embeddings, collection

# Step 1: Process PDF
pdf_path = "documents/sample.pdf"
result = process_pdf(pdf_path)

# Step 2: Generate embeddings
embeddings = generate_embeddings(result["chunks"])

# Step 3: Store data in ChromaDB
store_embeddings(result["chunks"], embeddings)

# Step 4: Display database information
print("Total chunks:", result["total_chunks"])
print("Database records:", collection.count())
from src.search_engine import search_documents

# Step 5: Test semantic search
question = "What programming languages are mentioned in my resume?"

search_results = search_documents(question)

print("\nSEMANTIC SEARCH RESULTS")
print("-----------------------")

for i, result in enumerate(search_results, start=1):
    print(f"\nResult {i}:")
    print(result)