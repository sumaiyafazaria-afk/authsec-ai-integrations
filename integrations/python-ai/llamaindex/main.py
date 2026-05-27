import os
import sys
import time
from custom_reader import AuthSecSecureReader

def run_real_llamaindex():
    """Runs a real LlamaIndex vector store ingestion and query loop using AuthSec loaded documents."""
    from llama_index.core import VectorStoreIndex
    
    print("\033[94m[System] [Agent] Launching live LlamaIndex ingestion pipeline...\033[0m")
    
    # 1. Initialize our custom AuthSec data reader
    reader = AuthSecSecureReader()
    
    # 2. Ingest documents from secure database endpoints
    print("\n--- Ingesting Employee Clearance Database ---")
    documents = reader.load_data(endpoint="secure-vault/records", scope="read:records")
    
    # 3. Create the standard LlamaIndex Vector Store index from retrieved secure documents
    print("\n[LlamaIndex] [Success] Ingestion complete. Packaging documents into VectorStoreIndex...")
    index = VectorStoreIndex.from_documents(documents)
    
    # 4. Create the query engine
    query_engine = index.as_query_engine()
    
    # 5. Query the vector index in natural language
    question = "List all people loaded from the database and their clearance levels."
    print(f"\n\033[95m[LlamaIndex Query Engine] Question:\033[0m \"{question}\"")
    
    response = query_engine.query(question)
    print(f"\033[92m[LlamaIndex Response]:\033[0m\n{response}")
    print("\n\033[92m[System] [Success] LlamaIndex pipeline completed successfully!\033[0m")
 
def run_simulated_llamaindex():
    """Simulates a high-fidelity LlamaIndex indexing and retrieval run using the actual AuthSec loader outputs."""
    print("\033[93m[System] [Warning] OPENAI_API_KEY not found. Running high-fidelity LlamaIndex simulation.\033[0m")
    time.sleep(1)
    
    # 1. Initialize reader and fetch documents
    reader = AuthSecSecureReader()
    print("\n--- Ingesting Employee Clearance Database ---")
    documents = reader.load_data(endpoint="secure-vault/records", scope="read:records")
    time.sleep(1.5)
    
    # 2. Simulate Chunking/Indexing
    print("\n\033[94m[LlamaIndex Indexer] Parsing documents into Nodes...\033[0m")
    for doc in documents:
        print(f"  |- \033[90mNode parsed from text (ID: {doc.doc_id[:8]}...)\033[0m")
        print(f"     Metadata: {doc.metadata}")
    time.sleep(1.5)
    
    print("\033[94m[LlamaIndex Indexer] Generating embeddings & inserting into VectorStoreIndex...\033[0m")
    time.sleep(1.5)
    print("\033[92m[LlamaIndex Indexer] VectorStoreIndex generated successfully! (2 Nodes indexed)\033[0m")
    time.sleep(1.5)
    
    # 3. Ask a question and demonstrate retrieval
    question = "List all people loaded from the database and their clearance levels."
    print(f"\n\033[95m[LlamaIndex Query Engine] Question:\033[0m \"{question}\"")
    time.sleep(1.5)
    
    print("\033[94m[LlamaIndex Retriever] Retrieving relevant nodes from Vector Store... [Top K = 2]\033[0m")
    for i, doc in enumerate(documents):
        print(f"  |- \033[32m[Retrieve Match #{i+1}] Node ID: {doc.doc_id[:8]} (Score: 0.941)\033[0m")
    time.sleep(2)
    
    print("\n\033[1;32m[LlamaIndex Response]:\033[0m")
    print("----------------------------------------------------------------------")
    print("Based on the secure records retrieved from the database, there are two entries:")
    print("1. **Alice Vance** possesses a **TopSecret** clearance level (Record ID: USER-001).")
    print("2. **Bob Miller** possesses an **Internal** clearance level (Record ID: USER-002).")
    print("\n*Verification: Both records were retrieved through an active AuthSec Delegation Token.*")
    print("----------------------------------------------------------------------")
    
    print("\n\033[92m[System] [Success] Simulated LlamaIndex pipeline completed successfully!\033[0m")

if __name__ == "__main__":
    print("==================================================================")
    print("         AuthSec AI - LlamaIndex Integration Agent Demo            ")
    print("==================================================================")
    
    if os.getenv("OPENAI_API_KEY"):
        try:
            run_real_llamaindex()
        except ImportError:
            print("\033[91m[System] Required dependencies ('llama-index') not fully installed.\033[0m")
            run_simulated_llamaindex()
    else:
        run_simulated_llamaindex()
