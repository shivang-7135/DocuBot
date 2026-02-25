from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import uvicorn
import shutil
from pathlib import Path
import json
import os

# Set environment variables to suppress warnings
os.environ["TOKENIZERS_PARALLELISM"] = "false"

from models.schemas import ChatRequest, ChatResponse, UploadResponse, AgentThought
from services.database import db
from services.agent_orchestrator_simple import agent
from config.settings import settings

# Initialize FastAPI app
app = FastAPI(
    title="Document Detailer",
    version="1.0.0",
    description="Document upload, summarization, and Q&A with FAISS + local embeddings"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Document Detailer", "version": "1.0.0"}

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "faiss_ready": db.vector_store is not None}

@app.post("/api/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)):
    """Upload and index a PDF document"""
    try:
        print(f"\n=== Upload request: {file.filename} ===")
        
        # Validate PDF
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files allowed")
        
        # Save file
        file_path = Path(settings.DOCUMENTS_PATH) / file.filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Index it
        chunks = await db.upload_pdf(str(file_path), file.filename)
        
        return UploadResponse(
            success=True,
            filename=file.filename,
            chunks_created=chunks
        )
        
    except Exception as e:
        print(f"Upload error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Chat endpoint - searches FAISS and returns answer"""
    try:
        print(f"\n=== Chat request: {request.message} ===")
        print(f"Source filter: {request.source_filter}, Summary mode: {request.summary_mode}")
        
        # Process query through agent
        result = await agent.answer_query(
            request.message,
            source_filter=request.source_filter,
            summary_mode=request.summary_mode
        )
        
        # Convert thoughts to AgentThought objects
        thoughts = []
        if "thoughts" in result:
            for thought in result["thoughts"]:
                if isinstance(thought, str):
                    # Parse thought string if needed
                    thoughts.append(AgentThought(agent="system", content=thought))
        
        return ChatResponse(
            answer=result["answer"],
            sources=result["sources"],
            context_used=result["context_used"],
            thoughts=thoughts
        )
        
    except Exception as e:
        print(f"Chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    """Streaming chat endpoint - returns SSE stream with agent thoughts and answer"""
    
    async def generate_stream():
        try:
            async for chunk in agent.answer_query_stream(
                request.message,
                source_filter=request.source_filter,
                summary_mode=request.summary_mode
            ):
                # Send as SSE format
                data = json.dumps(chunk)
                yield f"data: {data}\n\n"
        except Exception as e:
            error_data = json.dumps({"type": "error", "content": str(e)})
            yield f"data: {error_data}\n\n"
    
    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@app.get("/api/documents")
async def list_documents():
    """Get list of all uploaded documents"""
    try:
        documents_path = Path(settings.DOCUMENTS_PATH)
        documents = []
        
        if documents_path.exists():
            for pdf_file in documents_path.glob("*.pdf"):
                # Get file stats
                stat = pdf_file.stat()
                
                # Try to get chunk count from FAISS (approximate)
                sources = db.get_all_sources()
                chunks = 0
                if pdf_file.name in sources:
                    # Estimate chunks (this is approximate)
                    chunks = 50  # Default estimate
                
                documents.append({
                    "filename": pdf_file.name,
                    "chunks": chunks,
                    "size": stat.st_size,
                    "uploaded_at": stat.st_mtime
                })
        
        return {
            "success": True,
            "documents": documents,
            "count": len(documents)
        }
    except Exception as e:
        print(f"List documents error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/clear-cache")
async def clear_cache():
    """Clear all uploaded files and indexes"""
    try:
        print("\n=== Clear cache request ===")
        result = db.clear_cache()
        
        return {
            "success": True,
            "files_deleted": result["files_deleted"],
            "summaries_deleted": result["summaries_deleted"],
            "message": f"Cache cleared: {result['files_deleted']} files and {result['summaries_deleted']} summaries removed"
        }
    except Exception as e:
        print(f"Clear cache error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
