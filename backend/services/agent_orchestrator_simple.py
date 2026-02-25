"""
Simplified 2-Agent Architecture using LangGraph
- Router Agent: Determines which agent(s) to call
- Document Agent: Searches uploaded documents
- Internal Knowledge: Mock tool-calling capability
"""

from typing import TypedDict, List, Dict, AsyncGenerator, Optional
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph
from services.database import db
from services.document_summary_store import document_summary_store
from config.settings import settings
import asyncio

# System prompts
ROUTER_SYSTEM_PROMPT = """You are a router agent that analyzes user queries and decides which agent(s) should handle them.

Available agents:
1. "document" - Searches uploaded documents and their summaries
2. "internal" - Searches internal notes (mock) - use only when the query is about org-specific context

Your task:
- Analyze the user's query
- Determine which agent(s) are needed
- Return ONLY a comma-separated list of agent names

Examples:
Query: "Summarize the uploaded onboarding guide"
Response: document

Query: "What internal policy applies to vacation?"
Response: internal

Query: "Compare the security policy and the onboarding guide"
Response: document,internal

Only respond with agent names (document and/or internal), separated by commas if multiple."""

DOCUMENT_AGENT_PROMPT = """You are a document analyst assistant that reads and explains uploaded documents.

Your task:
- Search through uploaded documents
- Extract key ideas, facts, steps, and decisions
- Provide clear, structured answers with specific supporting snippets
- Cite sources by filename when possible

Focus on clarity and faithful extraction from the provided documents."""

INTERNAL_AGENT_PROMPT = """You are an internal knowledge assistant (MOCK MODE - Tool Calling Simulation).

Simulate access to internal notes or FAQs such as:
- House policies and tribal knowledge
- Past decisions or meeting notes
- Known issues and resolutions

Note: This is a demonstration. In production, this would query a real internal knowledge base via tool calling."""

# State definition
class AgentState(TypedDict):
    query: str
    agents_to_call: List[str]
    document_result: str
    internal_result: str
    final_answer: str
    sources: List[str]
    thoughts: List[Dict[str, str]]
    context_used: str
    source_filter: Optional[str]  # Filter to specific report(s)
    summary_mode: bool  # True for document summary, False for Q&A

class SimpleLangGraphOrchestrator:
    """Orchestrator with 2 agents: Router and Document (+ mock internal)"""
    
    def __init__(self):
        self.llm = ChatOpenAI(
            model="gpt-3.5-turbo",
            temperature=0,
            openai_api_key=settings.OPENAI_API_KEY
        )
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build workflow with Router → Document/Internal → Synthesis"""
        workflow = StateGraph(AgentState)
        
        # Add nodes
        workflow.add_node("router", self._router_node)
        workflow.add_node("document", self._document_agent_node)
        workflow.add_node("internal", self._internal_agent_node)
        workflow.add_node("synthesis", self._synthesis_node)
        
        # Set entry point
        workflow.set_entry_point("router")
        
        # Router determines path
        workflow.add_conditional_edges(
            "router",
            self._route_to_agents,
            {
                "document": "document",
                "internal": "internal",
                "both": "document",
            }
        )
        
        # Document → Internal (if needed) or Synthesis
        workflow.add_conditional_edges(
            "document",
            lambda state: "internal" if "internal" in state["agents_to_call"] else "synthesis",
            {
                "internal": "internal",
                "synthesis": "synthesis"
            }
        )
        
        # Internal → Synthesis
        workflow.add_edge("internal", "synthesis")
        
        # Synthesis is end
        workflow.set_finish_point("synthesis")
        
        return workflow.compile()
    
    def _router_node(self, state: AgentState) -> AgentState:
        """Router - determines which agents to use and if summary mode is needed"""
        query = state["query"]
        
        state["thoughts"].append({
            "agent": "router",
            "content": f"Analyzing query: '{query[:50]}...'"
        })
        
        # Auto-detect if query needs comprehensive summary
        query_lower = query.lower()
        summary_keywords = [
            'summarize', 'summary', 'overview', 'compare',
            'what are all', 'what does', 'overall',
            'key highlights', 'main points', 'comprehensive',
            'entire document', 'whole document', 'full report',
            'everything about', 'all recommendations'
        ]
        
        needs_summary = any(keyword in query_lower for keyword in summary_keywords)
        
        if needs_summary and not state.get("summary_mode", False):
            state["summary_mode"] = True
            state["thoughts"].append({
                "agent": "router",
                "content": "Detected comprehensive analysis request - using full document summaries"
            })
        
        # Call router LLM
        messages = [
            {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
            {"role": "user", "content": f"Query: {query}\n\nWhich agents should handle this?"}
        ]
        
        response = self.llm.invoke(messages)
        agents_str = response.content.strip().lower()
        
        # Parse agent names
        agents = [a.strip() for a in agents_str.split(",") if a.strip() in ["document", "internal"]]
        if not agents:
            agents = ["document"]  # Default to document
        
        state["agents_to_call"] = agents
        
        state["thoughts"].append({
            "agent": "router",
            "content": f"✓ Routing to: {', '.join(agents)}"
        })
        
        return state
    
    def _route_to_agents(self, state: AgentState) -> str:
        """Determine routing path"""
        agents = state["agents_to_call"]
        
        if "document" in agents and "internal" in agents:
            return "both"
        elif "internal" in agents:
            return "internal"
        else:
            return "document"
    
    def _document_agent_node(self, state: AgentState) -> AgentState:
        """Document Agent - searches uploaded documents"""
        query = state["query"]
        source_filter = state.get("source_filter")
        summary_mode = state.get("summary_mode", False)
        
        # Build thought message
        filter_msg = f" (filtered to: {source_filter})" if source_filter else ""
        mode_msg = "Summarizing" if summary_mode else "Searching"
        
        state["thoughts"].append({
            "agent": "document",
            "content": f"{mode_msg} documents{filter_msg}..."
        })
        
        try:
            # Get all documents
            all_docs = db.get_all_sources()
            
            if not all_docs or all_docs == ["init"]:
                state["document_result"] = "No documents uploaded. Please upload documents first."
                state["thoughts"].append({
                    "agent": "document",
                    "content": "No documents in database"
                })
                return state
            
            # Apply source filter if specified
            if source_filter and source_filter.lower() != "all":
                filtered_docs = []
                filter_terms = source_filter.lower().split(",")
                for doc in all_docs:
                    if doc == "init":
                        continue
                    doc_lower = doc.lower()
                    if any(term.strip() in doc_lower for term in filter_terms):
                        filtered_docs.append(doc)
                
                if not filtered_docs:
                    state["document_result"] = f"No documents found matching filter: {source_filter}"
                    state["thoughts"].append({
                        "agent": "document",
                        "content": f"No documents match filter: {source_filter}"
                    })
                    return state
                
                all_docs = filtered_docs
                state["thoughts"].append({
                    "agent": "document",
                    "content": f"Found {len(all_docs)} matching document(s)"
                })
            
            # SUMMARY MODE: Use comprehensive document summaries from store
            if summary_mode:
                state["thoughts"].append({
                    "agent": "document",
                    "content": "Retrieving comprehensive document summaries..."
                })
                
                summary_parts = []
                sources_found = set()
                
                for doc_source in all_docs:
                    if doc_source == "init":
                        continue
                    
                    # First, try to get the pre-generated comprehensive summary
                    stored_summary = document_summary_store.get_summary(doc_source)
                    
                    if stored_summary and "summary" in stored_summary:
                        # Use the comprehensive summary that covers the ENTIRE document
                        summary_parts.append(f"### {doc_source}\n\n{stored_summary['summary']}")
                        sources_found.add(doc_source)
                        
                        state["thoughts"].append({
                            "agent": "document",
                            "content": f"Retrieved comprehensive summary for {doc_source}"
                        })
                    else:
                        # Fallback: Generate summary from multiple chunks (but warn user)
                        state["thoughts"].append({
                            "agent": "document",
                            "content": f"No pre-generated summary for {doc_source}, using chunk-based approach"
                        })
                        
                        doc_results = db.search_by_source(
                            "key highlights recommendations outlook strategy risks opportunities",
                            source=doc_source, 
                            top_k=10
                        )
                        
                        if doc_results:
                            doc_content = "\n\n".join([chunk["content"] for chunk in doc_results])
                            summary_parts.append(f"### {doc_source}\n\n{doc_content[:5000]}")
                            sources_found.add(doc_source)
                
                if not summary_parts:
                    state["document_result"] = "No content available to summarize."
                    state["thoughts"].append({
                        "agent": "document",
                        "content": "No content found"
                    })
                    return state
                
                # Prepare context from summary parts
                full_context = "\n\n---\n\n".join(summary_parts)
                
                # If we have comprehensive summaries, format them nicely
                # If we had to use chunks, generate a summary
                if all(document_summary_store.has_summary(src) for src in sources_found):
                    # We have all comprehensive summaries, just combine and format them
                    
                    # Add a brief synthesis if multiple documents
                    if len(sources_found) > 1:
                        synthesis_prompt = f"""You have comprehensive summaries of {len(sources_found)} documents.

Create a unified synthesis that compares and contrasts these documents:

CRITICAL: When presenting information in tables, ALWAYS include a "Document/Source" column showing which document each item comes from.

Your synthesis should:
1. Create comparison tables that show findings BY DOCUMENT
2. Highlight common themes and consensus views across documents
3. Note diverging opinions or recommendations between documents
4. Provide an integrated takeaways section
5. Use tables with document attribution for key comparisons

TABLE FORMAT REQUIREMENT:
When comparing perspectives, use this format:

| Document | Aspect | Details |
|----------|--------|---------|
| Doc A | Purpose | Onboarding guide for engineers |
| Doc B | Purpose | Security checklist |

DOCUMENT SUMMARIES:
{full_context}

Provide a cohesive synthesis with clear document attribution in all tables:"""
                        
                        messages = [{"role": "user", "content": synthesis_prompt}]
                        response = self.llm.invoke(messages)
                        state["document_result"] = response.content
                    else:
                        # Single document, just use its summary
                        state["document_result"] = summary_parts[0]
                else:
                    # Had to use chunks for some docs, generate summary as before
                    
                          summary_prompt = """You are a document analyst creating comprehensive summaries.

Your summaries should include:
1. **Executive Summary**: Key takeaways and main themes
2. **Purpose & Audience**: What the document is for and who should use it
3. **Core Sections**: Capture the main sections and their essential points
4. **Decisions & Actions**: Any steps, recommendations, or procedures
5. **Constraints & Risks**: Important cautions, assumptions, or prerequisites
6. **Data & References**: Notable numbers, dates, links, or citations
7. **Quotes/Highlights**: Memorable statements worth referencing

Format Requirements:
- Use clear markdown with headers (##, ###)
- Use bullet points for lists
- Bold critical instructions or callouts
- Include specific numbers, dates, and identifiers when present
- Organize logically with smooth transitions

CRITICAL FOR MULTIPLE DOCUMENTS:
- When comparing multiple documents, create tables with a "Document" or "Source" column
- Always show which document each point comes from
- Example table format:

| Document | Aspect | Detail |
|----------|--------|--------|
| Doc1.pdf | Purpose | Onboarding runbook |
| Doc2.pdf | Purpose | Security checklist |"""
                    
                    messages = [
                        {"role": "system", "content": summary_prompt},
                        {"role": "user", "content": f"""Create a comprehensive summary of the following document(s).

Document Content:
{full_context}

Provide a detailed, well-structured summary covering the main ideas, actions, and any specifics (dates, IDs, numbers) mentioned.

If comparing multiple documents, use tables with document attribution."""}
                    ]
                    
                    response = self.llm.invoke(messages)
                    state["document_result"] = response.content
                state["sources"].extend(list(sources_found))
                state["context_used"] = full_context[:2000] + "..."
                
                state["thoughts"].append({
                    "agent": "document",
                    "content": f"Summary generated from {len(sources_found)} document(s)"
                })
                
                return state
            
            # Q&A MODE: Search across documents for specific query
            context_parts = []
            sources_found = set()
            
            for doc_source in all_docs:
                if doc_source == "init":
                    continue
                
                doc_results = db.search_by_source(query, source=doc_source, top_k=5)
                
                if doc_results:
                    doc_content = "\n\n".join([chunk["content"] for chunk in doc_results])
                    context_parts.append(f"### {doc_source}\n\n{doc_content[:3000]}")
                    sources_found.add(doc_source)
            
            if not context_parts:
                state["document_result"] = "No relevant information found in documents."
                state["thoughts"].append({
                    "agent": "document",
                    "content": "No relevant content found"
                })
                return state
            
            full_context = "\n\n---\n\n".join(context_parts)
            
            # Analyze with LLM
            messages = [
                {"role": "system", "content": DOCUMENT_AGENT_PROMPT},
                {"role": "user", "content": f"""Query: {query}

Documents:
{full_context}

Provide a comprehensive answer with specific details pulled from the documents.
Organize clearly and cite sources."""}
            ]
            
            response = self.llm.invoke(messages)
            
            state["document_result"] = response.content
            state["sources"].extend(list(sources_found))
            state["context_used"] = full_context[:800] + "..."
            
            state["thoughts"].append({
                "agent": "document",
                "content": f"Analyzed {len(sources_found)} document(s): {', '.join(sources_found)}"
            })
            
        except Exception as e:
            state["document_result"] = f"Error: {str(e)}"
            state["thoughts"].append({
                "agent": "document",
                "content": f"Error: {str(e)}"
            })
        
        return state
    
    def _internal_agent_node(self, state: AgentState) -> AgentState:
        """Internal Knowledge Agent - mock tool-calling capability"""
        query = state["query"]
        
        state["thoughts"].append({
            "agent": "internal",
            "content": "Searching internal knowledge (MOCK tool call)..."
        })
        
        # Mock internal knowledge base - simulates tool calling
        mock_internal_data = """
### Historical Recommendations (Q3 2024)
- **Tech Sector**: Overweight → +12% returns
- **Energy**: Underweight → Avoided -8% decline
- **Fixed Income**: Duration neutral → Capital preserved

### Analyst Performance
- Sarah Chen: 78% accuracy (Equity)
- Michael Torres: 85% accuracy (Fixed Income)
- Team average: 72% success rate

### Past Market Calls
- Predicted Q2 tech rally
- Identified EM weakness Q3
- Early credit spread warning

*Note: This is mock demonstration data simulating internal database tool calling.*
"""
        
        messages = [
            {"role": "system", "content": INTERNAL_AGENT_PROMPT},
            {"role": "user", "content": f"Query: {query}\n\nMock Internal Data (simulated tool response):\n{mock_internal_data}\n\nProvide relevant internal knowledge."}
        ]
        
        response = self.llm.invoke(messages)
        state["internal_result"] = response.content
        
        state["thoughts"].append({
            "agent": "internal",
            "content": "Retrieved mock internal data (tool call simulation)"
        })
        
        return state
    
    def _synthesis_node(self, state: AgentState) -> AgentState:
        """Synthesis - combines results into final answer"""
        state["thoughts"].append({
            "agent": "synthesis",
            "content": "Synthesizing final answer..."
        })
        
        components = []
        
        if state.get("document_result"):
            components.append(f"**Documents:**\n{state['document_result']}")
        
        if state.get("internal_result"):
            components.append(f"**Internal Knowledge:**\n{state['internal_result']}")
        
        if not components:
            state["final_answer"] = "No information found. Please upload documents or rephrase your query."
            return state
        
        combined = "\n\n---\n\n".join(components)
        
        messages = [
            {"role": "system", "content": "You are a document understanding assistant. Synthesize information into a clear, comprehensive answer using markdown formatting. Do NOT add a 'Sources:' section at the end with links - the sources are tracked separately."},
            {"role": "user", "content": f"""Query: {state['query']}

    Information:
    {combined}

    Provide a well-structured answer with specific details. Include source names naturally in the text (e.g., 'According to onboarding-guide.pdf...'), but do NOT create a Sources section with markdown links at the bottom."""}
        ]
        
        response = self.llm.invoke(messages)
        state["final_answer"] = response.content
        
        state["thoughts"].append({
            "agent": "synthesis",
            "content": "Answer ready"
        })
        
        return state
    
    def answer_query(self, query: str, source_filter: Optional[str] = None, summary_mode: bool = False) -> Dict:
        """Synchronous query execution
        
        Args:
            query: User's question or request
            source_filter: Optional filter to specific document(s) (e.g., "Goldman Sachs" or "UBS,Citi")
            summary_mode: If True, generates comprehensive document summary instead of Q&A
        """
        initial_state = {
            "query": query,
            "agents_to_call": [],
            "document_result": "",
            "internal_result": "",
            "final_answer": "",
            "sources": [],
            "thoughts": [],
            "context_used": "",
            "source_filter": source_filter,
            "summary_mode": summary_mode
        }
        
        final_state = self.graph.invoke(initial_state)
        
        return {
            "answer": final_state["final_answer"],
            "sources": list(set(final_state["sources"])),
            "thoughts": final_state["thoughts"],
            "context_used": final_state["context_used"]
        }
    
    async def answer_query_stream(self, query: str, source_filter: Optional[str] = None, summary_mode: bool = False) -> AsyncGenerator[Dict, None]:
        """Stream query execution with thoughts
        
        Args:
            query: User's question or request
            source_filter: Optional filter to specific document(s) (e.g., "Goldman Sachs" or "UBS,Citi")
            summary_mode: If True, generates comprehensive document summary instead of Q&A
        """
        initial_state = {
            "query": query,
            "agents_to_call": [],
            "document_result": "",
            "internal_result": "",
            "final_answer": "",
            "sources": [],
            "thoughts": [],
            "context_used": "",
            "source_filter": source_filter,
            "summary_mode": summary_mode
        }
        
        try:
            yielded_thought_count = 0
            
            async for state in self._stream_graph(initial_state):
                # Yield new thoughts
                current_thoughts = state.get("thoughts", [])
                for i in range(yielded_thought_count, len(current_thoughts)):
                    thought = current_thoughts[i]
                    yield {
                        "type": "thought",
                        "agent": thought.get("agent", "system"),
                        "content": thought.get("content", "")
                    }
                    yielded_thought_count += 1
                    await asyncio.sleep(0.05)
            
            # Final answer
            yield {
                "type": "answer",
                "content": state.get("final_answer", "No answer generated"),
                "sources": list(set(state.get("sources", []))),
                "context_used": state.get("context_used", "")
            }
            
        except Exception as e:
            yield {
                "type": "error",
                "content": f"Error: {str(e)}"
            }
    
    async def _stream_graph(self, initial_state: AgentState) -> AsyncGenerator[AgentState, None]:
        """Stream graph execution"""
        for state in self.graph.stream(initial_state):
            yield state[list(state.keys())[0]]
            await asyncio.sleep(0.05)

agent = SimpleLangGraphOrchestrator()