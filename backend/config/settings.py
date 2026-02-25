import os
from pathlib import Path

class Settings:
    """Simple configuration"""
    
    # Paths
    DATA_DIR = "./data"
    FAISS_INDEX_PATH = "./data/faiss_index"
    DOCUMENTS_PATH = "./data/documents"
    
    # Embedding model (runs locally, no API key needed)
    EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
    OPENAI_API_KEY="your-openai-api-key-here"
    # Chunk settings
    CHUNK_SIZE = 1000
    CHUNK_OVERLAP = 200

settings = Settings()

# Create directories
Path(settings.DATA_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.FAISS_INDEX_PATH).mkdir(parents=True, exist_ok=True)
Path(settings.DOCUMENTS_PATH).mkdir(parents=True, exist_ok=True)
Path(settings.DATA_DIR + "/document_summaries").mkdir(parents=True, exist_ok=True)
