import os
from pathlib import Path
from typing import List, Dict
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from config.settings import settings
from services.document_summary_store import document_summary_store

class DatabaseService:
    """Simple FAISS vector store for document storage and retrieval"""
    
    def __init__(self):
        print("Initializing database service...")
        
        # Local embeddings (no API needed)
        self.embeddings = HuggingFaceEmbeddings(
            model_name=settings.EMBEDDING_MODEL,
            model_kwargs={'device': 'cpu'}
        )
        
        # Text splitter
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP
        )
        
        # Load or create FAISS index
        self.vector_store = self._load_faiss()
        print("Database service ready")
    
    def _load_faiss(self):
        """Load existing FAISS index or create new one"""
        index_file = Path(settings.FAISS_INDEX_PATH) / "index.faiss"
        
        if index_file.exists():
            try:
                print("Loading existing FAISS index...")
                return FAISS.load_local(
                    settings.FAISS_INDEX_PATH,
                    self.embeddings,
                    allow_dangerous_deserialization=True
                )
            except Exception as e:
                print(f"Error loading FAISS index: {e}")
                print("Creating new FAISS index...")
                # Create empty index with a dummy document
                from langchain_core.documents import Document
                dummy = Document(page_content="init", metadata={"source": "init"})
                return FAISS.from_documents([dummy], self.embeddings)
        else:
            print("Creating new FAISS index...")
            # Create empty index with a dummy document
            from langchain_core.documents import Document
            dummy = Document(page_content="init", metadata={"source": "init"})
            return FAISS.from_documents([dummy], self.embeddings)
    
    def _save_faiss(self):
        """Save FAISS index to disk"""
        self.vector_store.save_local(settings.FAISS_INDEX_PATH)
        print("FAISS index saved")
    
    async def upload_pdf(self, file_path: str, filename: str) -> int:
        """Upload and index a PDF file"""
        print(f"Processing PDF: {filename}")
        
        # Load PDF
        loader = PyPDFLoader(file_path)
        documents = loader.load()
        
        # Split into chunks
        chunks = self.splitter.split_documents(documents)
        
        # Add filename to metadata
        for chunk in chunks:
            chunk.metadata["source"] = filename
        
        # Add to FAISS (uses cosine similarity by default)
        self.vector_store.add_documents(chunks)
        self._save_faiss()
        
        print(f"Indexed {len(chunks)} chunks from {filename}")
        
        # Generate and store comprehensive document summary
        print(f"Generating comprehensive summary for {filename}...")
        await document_summary_store.generate_and_store_summary(file_path, filename)
        
        return len(chunks)
    
    async def search(self, query: str, top_k: int = 3) -> List[Dict]:
        """Search using cosine similarity"""
        print(f"Searching for: {query}")
        
        # FAISS similarity search with scores
        results = self.vector_store.similarity_search_with_score(query, k=top_k)
        
        search_results = []
        for doc, score in results:
            if doc.metadata.get("source") != "init":  # Skip dummy doc
                search_results.append({
                    "content": doc.page_content,
                    "source": doc.metadata.get("source", "unknown"),
                    "score": float(score)
                })
        
        return search_results
    
    async def get_context(self, query: str, top_k: int = 3) -> str:
        """Get relevant context as a string"""
        results = await self.search(query, top_k)
        
        if not results:
            return "No relevant information found."
        
        # Combine top results
        context = "\n\n".join([
            f"From {r['source']}:\n{r['content']}"
            for r in results
        ])
        
        return context

    def get_all_sources(self) -> List[str]:
        """Get all unique document sources in the database"""
        try:
            # Get all documents from the vector store
            all_docs = self.vector_store.docstore._dict.values()
            
            # Extract unique sources
            sources = set()
            for doc in all_docs:
                source = doc.metadata.get("source", "")
                if source and source != "init":  # Skip dummy doc
                    sources.add(source)
            
            return list(sources)
        except Exception as e:
            print(f"Error getting all sources: {e}")
            return []
    
    def search_by_source(self, query: str, source: str, top_k: int = 3) -> List[Dict]:
        """Search for query but only within a specific source document"""
        print(f"Searching in {source} for: {query}")
        
        try:
            # Get many more results to ensure we have enough from this source
            results = self.vector_store.similarity_search_with_score(query, k=100)
            
            # Filter to only include results from the specified source
            filtered_results = []
            for doc, score in results:
                if doc.metadata.get("source") == source:
                    filtered_results.append({
                        "content": doc.page_content,
                        "source": source,
                        "score": float(score)
                    })
                    
                    # Stop once we have enough results from this source
                    if len(filtered_results) >= top_k:
                        break
            
            # If we didn't get enough results with the query, get ANY chunks from this source
            if len(filtered_results) < top_k:
                print(f"Only found {len(filtered_results)} relevant chunks in {source}, getting more...")
                all_results = self.vector_store.similarity_search_with_score("", k=200)
                for doc, score in all_results:
                    if doc.metadata.get("source") == source and doc not in [r["content"] for r in filtered_results]:
                        filtered_results.append({
                            "content": doc.page_content,
                            "source": source,
                            "score": float(score)
                        })
                        if len(filtered_results) >= top_k:
                            break
            
            print(f"Retrieved {len(filtered_results)} chunks from {source}")
            return filtered_results
        except Exception as e:
            print(f"Error searching by source {source}: {e}")
            return []
    
    def clear_cache(self) -> Dict[str, int]:
        """Clear all uploaded files and indexes"""
        print("Clearing cache...")
        
        files_deleted = 0
        
        try:
            # Delete all PDF files from documents directory
            documents_path = Path(settings.DOCUMENTS_PATH)
            if documents_path.exists():
                for file in documents_path.glob("*.pdf"):
                    file.unlink()
                    files_deleted += 1
                    print(f"Deleted: {file.name}")
            
            # Delete FAISS index
            index_path = Path(settings.FAISS_INDEX_PATH)
            if index_path.exists():
                import shutil
                shutil.rmtree(index_path)
                print("Deleted FAISS index")
            
            # Recreate empty FAISS index
            index_path.mkdir(parents=True, exist_ok=True)
            from langchain_core.documents import Document
            dummy = Document(page_content="init", metadata={"source": "init"})
            self.vector_store = FAISS.from_documents([dummy], self.embeddings)
            self._save_faiss()
            
            # Clear document summaries
            summaries_deleted = document_summary_store.clear()
            
            print(f"Cache cleared: {files_deleted} files, {summaries_deleted} summaries")
            return {
                "files_deleted": files_deleted,
                "summaries_deleted": summaries_deleted
            }
            
        except Exception as e:
            print(f"Error clearing cache: {e}")
            raise e

db = DatabaseService()
