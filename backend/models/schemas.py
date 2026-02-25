from pydantic import BaseModel
from typing import List, Optional

class ChatRequest(BaseModel):
    """User's chat request"""
    message: str
    stream: bool = False  # Enable streaming
    source_filter: Optional[str] = None  # Filter to specific report(s)
    summary_mode: bool = False  # Generate document summary instead of Q&A

class AgentThought(BaseModel):
    """Agent thought/step during processing"""
    agent: str
    content: str

class ChatResponse(BaseModel):
    """Response with answer and sources"""
    answer: str
    sources: List[str] = []
    context_used: str = ""
    thoughts: List[AgentThought] = []  # Agent reasoning steps

class UploadResponse(BaseModel):
    """Upload result"""
    success: bool
    filename: str
    chunks_created: int
