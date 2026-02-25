"""
Document Summary Store - Stores comprehensive summaries of entire documents
separate from RAG chunks to enable complete document understanding
"""

import json
from pathlib import Path
from typing import Dict, Optional, List
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import ChatOpenAI
from config.settings import settings


class DocumentSummaryStore:
    """Stores and manages comprehensive document summaries"""

    def __init__(self):
        self.summary_dir = Path(settings.DATA_DIR) / "document_summaries"
        self.summary_dir.mkdir(parents=True, exist_ok=True)
        self.summary_file = self.summary_dir / "summaries.json"
        self.summaries: Dict[str, Dict] = self._load_summaries()
        print(
            f"Document Summary Store initialized with {len(self.summaries)} summaries"
        )

    def _load_summaries(self) -> Dict[str, Dict]:
        """Load existing summaries from disk"""
        if self.summary_file.exists():
            try:
                with open(self.summary_file, "r") as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error loading summaries: {e}")
                return {}
        return {}

    def _save_summaries(self):
        """Save summaries to disk"""
        try:
            with open(self.summary_file, "w") as f:
                json.dump(self.summaries, f, indent=2)
            print(f"Saved {len(self.summaries)} document summaries")
        except Exception as e:
            print(f"Error saving summaries: {e}")

    async def generate_and_store_summary(self, file_path: str, filename: str) -> Dict:
        """
        Generate a comprehensive summary of the entire document and store it.
        This processes the FULL document, not just chunks.
        """
        print(f"Generating comprehensive summary for: {filename}")

        try:
            # Load the entire PDF
            loader = PyPDFLoader(file_path)
            documents = loader.load()

            # Combine all pages into full text
            full_text = "\n\n".join([doc.page_content for doc in documents])

            # For very long documents, we'll need to split and summarize in stages
            # Then create a final consolidated summary
            if len(full_text) > 100000:  # ~25k tokens
                summary = await self._hierarchical_summary(full_text, filename)
            else:
                summary = await self._direct_summary(full_text, filename)

            # Store the summary
            self.summaries[filename] = {
                "filename": filename,
                "page_count": len(documents),
                "char_count": len(full_text),
                "summary": summary,
                "sections": await self._extract_sections(full_text),
            }

            self._save_summaries()
            print(f"Stored comprehensive summary for {filename}")

            return self.summaries[filename]

        except Exception as e:
            print(f"Error generating summary for {filename}: {e}")
            return {
                "filename": filename,
                "error": str(e),
                "summary": "Error generating summary",
            }

    async def _direct_summary(self, text: str, filename: str) -> str:
        """Generate a direct comprehensive summary for shorter documents"""
        llm = ChatOpenAI(
            model="gpt-3.5-turbo", temperature=0.3, api_key=settings.OPENAI_API_KEY
        )

        prompt = f"""You are analyzing a document: "{filename}"

    Please provide a COMPREHENSIVE summary of this entire document. Your summary should include:

    1. **Document Type & Purpose**: What kind of document this is and why it exists
    2. **Main Ideas**: The primary arguments, instructions, or takeaways
    3. **Actions/Procedures**: Steps, checklists, or decisions the reader should follow
    4. **Constraints & Risks**: Important cautions, assumptions, or prerequisites
    5. **Data & References**: Key numbers, dates, links, or identifiers
    6. **Notable Highlights**: Any statements worth quoting or recalling later

    Be thorough and specific. This summary will be used when someone asks for a complete document overview.

    FULL DOCUMENT TEXT:
    {text[:50000]}  # Limit to first 50k chars if needed

    Provide a detailed, well-structured summary:"""

        try:
            response = await llm.ainvoke(prompt)
            return response.content
        except Exception as e:
            print(f"Error in direct summary: {e}")
            return "Error generating summary"

    async def _hierarchical_summary(self, text: str, filename: str) -> str:
        """Generate summary for very long documents using map-reduce approach"""
        print(f"Using hierarchical summarization for large document: {filename}")

        llm = ChatOpenAI(
            model="gpt-3.5-turbo", temperature=0.3, api_key=settings.OPENAI_API_KEY
        )

        # Split into large chunks
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=40000, chunk_overlap=2000  # ~10k tokens
        )

        chunks = splitter.split_text(text)
        print(f"Split document into {len(chunks)} large chunks for summarization")

        # Summarize each chunk
        chunk_summaries = []
        for i, chunk in enumerate(chunks[:10]):  # Limit to 10 chunks max
            prompt = f"""Summarize this section (part {i+1}/{min(len(chunks), 10)}) of the document "{filename}".
Focus on key points, recommendations, and insights:

{chunk}

Summary:"""
            try:
                response = await llm.ainvoke(prompt)
                chunk_summaries.append(response.content)
            except Exception as e:
                print(f"Error summarizing chunk {i}: {e}")
                chunk_summaries.append(f"[Section {i+1}]: Error summarizing")

        # Consolidate summaries
        consolidated_prompt = f"""You have summaries of different sections of the document "{filename}".
Create a COMPREHENSIVE final summary that integrates all sections:

SECTION SUMMARIES:
{chr(10).join([f"Section {i+1}: {s}" for i, s in enumerate(chunk_summaries)])}

Provide a detailed, unified summary covering:
- Document type and source
- Main thesis and key arguments
- Investment recommendations
- Market outlook and trends
- Risk factors
- Time horizons
- Key data points and metrics
- Notable insights

COMPREHENSIVE SUMMARY:"""

        try:
            response = await llm.ainvoke(consolidated_prompt)
            return response.content
        except Exception as e:
            print(f"Error in consolidated summary: {e}")
            return "\n\n".join(chunk_summaries)

    async def _extract_sections(self, text: str) -> List[str]:
        """Extract major section headings/topics from the document"""
        # Simple heuristic: look for lines that look like headings
        lines = text.split("\n")
        sections = []

        for line in lines[:200]:  # Check first 200 lines
            line = line.strip()
            # Look for lines that are likely headings
            if (
                line
                and len(line) < 100
                and (
                    line.isupper()
                    or line.endswith(":")
                    or any(
                        keyword in line.lower()
                        for keyword in [
                            "outlook",
                            "recommendation",
                            "strategy",
                            "view",
                            "analysis",
                            "summary",
                            "overview",
                            "key points",
                        ]
                    )
                )
            ):
                sections.append(line)

        return sections[:10]  # Return top 10

    def get_summary(self, filename: str) -> Optional[Dict]:
        """Retrieve stored summary for a document"""
        return self.summaries.get(filename)

    def clear(self) -> int:
        """Clear all stored summaries"""
        count = len(self.summaries)
        self.summaries = {}
        self._save_summaries()
        print(f"Cleared {count} document summaries")
        return count

    def get_all_summaries(self) -> Dict[str, Dict]:
        """Get all stored summaries"""
        return self.summaries

    def has_summary(self, filename: str) -> bool:
        """Check if summary exists for a document"""
        return filename in self.summaries

    def delete_summary(self, filename: str):
        """Delete a summary"""
        if filename in self.summaries:
            del self.summaries[filename]
            self._save_summaries()
            print(f"Deleted summary for {filename}")

document_summary_store = DocumentSummaryStore()
