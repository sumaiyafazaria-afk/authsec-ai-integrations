import json
from typing import List
from authsec_helper import AuthSecClient

try:
    from llama_index.core.readers.base import BaseReader
    from llama_index.core.schema import Document
except ImportError:
    # Safe mock fallback classes for demonstration and local simulations when llama-index is not installed
    class BaseReader:
        pass
    class Document:
        def __init__(self, text, metadata=None):
            self.text = text
            self.metadata = metadata or {}
            self.doc_id = "mock_doc_id_12345"

class AuthSecSecureReader(BaseReader):
    """
    Custom LlamaIndex Reader that ingests data from AuthSec-protected APIs.
    Authenticates dynamically, fetches restricted records, and returns them as Document objects.
    """
    def __init__(self, authsec_client: AuthSecClient = None):
        self.client = authsec_client or AuthSecClient()

    def load_data(self, endpoint: str, scope: str) -> List[Document]:
        """
        Loads document data from a secure endpoint.
        
        Args:
            endpoint: Protected resource API path (e.g. 'secure-vault/metrics')
            scope: Access scope required (e.g. 'read:metrics')
        """
        print(f"\n\033[95m[LlamaIndex Loader] Initializing custom ingest from endpoint: '{endpoint}' with scope: '{scope}'\033[0m")
        
        try:
            # Step 1: Request delegation token directly from AuthSec
            delegation_token = self.client.get_delegation_token()
            
            # Step 2: Fetch protected dataset
            response = self.client.request_secure_api(
                endpoint=endpoint,
                token=delegation_token,
                method="GET"
            )
            
            if response.get("status") != "success":
                raise ValueError(f"Failed to fetch from secure vault: {response.get('message')}")
            
            payload = response.get("data")
            documents = []
            
            # Step 4: Parse the payload into standard LlamaIndex Documents with metadata
            if isinstance(payload, list):
                for index, item in enumerate(payload):
                    text_content = f"Record ID: {item.get('id', 'N/A')}\nSubject: {item.get('name', 'N/A')}\nClearance level: {item.get('clearance', 'N/A')}"
                    metadata = {
                        "source_endpoint": endpoint,
                        "ingestion_auth": "AuthSec AI Verified",
                        "record_index": index,
                        "clearance_required": item.get('clearance', 'Internal')
                    }
                    doc = Document(text=text_content, metadata=metadata)
                    documents.append(doc)
            elif isinstance(payload, dict):
                text_content = json.dumps(payload, indent=2)
                metadata = {
                    "source_endpoint": endpoint,
                    "ingestion_auth": "AuthSec AI Verified",
                    "confidentiality": payload.get("confidentiality_level", "RESTRICTED")
                }
                doc = Document(text=text_content, metadata=metadata)
                documents.append(doc)
            
            print(f"\033[92m[LlamaIndex Loader] Successfully ingested {len(documents)} document(s) from secure storage!\033[0m")
            return documents
            
        except Exception as e:
            print(f"\033[91m[LlamaIndex Loader] ❌ Ingestion failure: {e}\033[0m")
            # Return a warning document to prevent pipeline breakdown in demonstration
            return [Document(
                text=f"ERROR: Ingestion failed due to authorization layer failure: {e}",
                metadata={"source_endpoint": endpoint, "status": "failed"}
            )]
