"""
JSON-Driven Test Runner for LangGraph Multi-Agent System
Tests are defined in test_cases.json with minimal structure:
[
  {
    "question": "...",
    "keywords": [...]
  }
]
"""

import json
import sys
import os
import shutil
from pathlib import Path
from typing import Dict, List, Any
from colorama import Fore, Style, init

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from services.agent_orchestrator_simple import SimpleLangGraphOrchestrator
from services.database import DatabaseService
from config.settings import settings

# Initialize colorama for colored output
init(autoreset=True)


class TestValidator:
    """Validates test results against keywords"""
    
    @staticmethod
    def validate_keywords(result: Dict[str, Any], keywords: List[str]) -> tuple[bool, str, List[str]]:
        """
        Validate if answer contains any of the keywords
        Returns: (passed, message, found_keywords)
        """
        if not keywords:
            return True, "No keywords to validate", []
        
        answer = result.get("answer", "").lower()
        found_keywords = [kw for kw in keywords if kw.lower() in answer]
        
        passed = len(found_keywords) > 0
        if passed:
            message = f"Found {len(found_keywords)}/{len(keywords)} keywords: {', '.join(found_keywords[:3])}"
        else:
            message = f"No keywords found (expected: {', '.join(keywords[:3])})"
        
        return passed, message, found_keywords


class TestRunner:
    """Runs tests from JSON file"""
    
    def __init__(self, json_file: str = "test_cases.json", documents_dir: str = None):
        self.json_file = json_file
        self.orchestrator = None
        self.db = None
        self.validator = TestValidator()
        
        # Set up test-specific directories
        self.test_dir = os.path.dirname(__file__)
        self.test_data_dir = os.path.join(self.test_dir, 'data')
        self.test_documents_dir = os.path.join(self.test_data_dir, 'documents')
        self.test_faiss_dir = os.path.join(self.test_data_dir, 'faiss_index')
        self.test_summaries_dir = os.path.join(self.test_data_dir, 'document_summaries')
        
        # Source documents directory (where test PDFs are stored)
        self.source_documents_dir = documents_dir or os.path.join(self.test_dir, '..', 'data', 'documents')
        
        self.results = {
            "total": 0,
            "passed": 0,
            "failed": 0
        }
    
    def load_test_cases(self) -> List[Dict[str, Any]]:
        """Load test cases from JSON file"""
        json_path = os.path.join(os.path.dirname(__file__), self.json_file)
        with open(json_path, 'r') as f:
            return json.load(f)
    
    def setup_test_environment(self):
        """Setup isolated test environment with its own FAISS index"""
        print(f"{Fore.CYAN}Setting up isolated test environment...{Style.RESET_ALL}")
        
        # Create test data directories
        os.makedirs(self.test_documents_dir, exist_ok=True)
        os.makedirs(self.test_summaries_dir, exist_ok=True)
        
        # Override settings to use test directories
        original_data_dir = settings.DATA_DIR
        original_documents_path = settings.DOCUMENTS_PATH
        original_faiss_path = settings.FAISS_INDEX_PATH
        
        settings.DATA_DIR = self.test_data_dir
        settings.DOCUMENTS_PATH = self.test_documents_dir
        settings.FAISS_INDEX_PATH = self.test_faiss_dir
        
        print(f"{Fore.WHITE}Test data directory: {self.test_data_dir}{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Test FAISS index: {self.test_faiss_dir}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}✓ Test environment configured{Style.RESET_ALL}\n")
        
        return original_data_dir, original_documents_path, original_faiss_path
    
    def upload_documents(self):
        """Upload PDF documents to test environment (simulating frontend upload)"""
        print(f"{Fore.CYAN}Uploading documents to test environment...{Style.RESET_ALL}")
        
        # Check if source documents exist
        if not os.path.exists(self.source_documents_dir):
            print(f"{Fore.YELLOW}⚠ Source documents directory not found: {self.source_documents_dir}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}⚠ Tests will run without documents{Style.RESET_ALL}\n")
            return
        
        pdf_files = list(Path(self.source_documents_dir).glob('*.pdf'))
        
        if not pdf_files:
            print(f"{Fore.YELLOW}⚠ No PDF files found in: {self.source_documents_dir}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}⚠ Tests will run without documents{Style.RESET_ALL}\n")
            return
        
        print(f"{Fore.WHITE}Found {len(pdf_files)} PDF files to upload{Style.RESET_ALL}")
        
        # Initialize database service with test directories
        self.db = DatabaseService()
        
        # Upload each PDF (copy to test documents dir and process)
        for pdf_file in pdf_files:
            try:
                print(f"{Fore.CYAN}  • Uploading: {pdf_file.name}...{Style.RESET_ALL}", end=' ')
                
                # Copy PDF to test documents directory
                dest_path = os.path.join(self.test_documents_dir, pdf_file.name)
                shutil.copy2(pdf_file, dest_path)
                
                # Process the document using database service
                with open(dest_path, 'rb') as f:
                    file_content = f.read()
                
                # Add to FAISS index
                chunks_created = self.db.add_document(pdf_file.name, file_content)
                
                print(f"{Fore.GREEN}✓ ({chunks_created} chunks){Style.RESET_ALL}")
                
            except Exception as e:
                print(f"{Fore.RED}✗ Error: {str(e)}{Style.RESET_ALL}")
        
        print(f"{Fore.GREEN}✓ All documents uploaded and indexed{Style.RESET_ALL}\n")
    
    def initialize_orchestrator(self):
        """Initialize the LangGraph orchestrator"""
        print(f"{Fore.CYAN}Initializing LangGraph Orchestrator...{Style.RESET_ALL}")
        self.orchestrator = SimpleLangGraphOrchestrator()
        print(f"{Fore.GREEN}✓ Orchestrator initialized{Style.RESET_ALL}\n")
    
    def run_test_case(self, test_case: Dict[str, Any], index: int) -> Dict[str, Any]:
        """Run a single test case"""
        question = test_case.get("question", "")
        keywords = test_case.get("keywords", [])
        
        print(f"{Fore.YELLOW}{'='*80}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}Test #{index + 1}{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Question: {question[:100]}...{Style.RESET_ALL}" if len(question) > 100 else f"{Fore.WHITE}Question: {question}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}Expected Keywords: {', '.join(keywords[:5])}{Style.RESET_ALL}" if keywords else f"{Fore.CYAN}No keywords specified{Style.RESET_ALL}")
        print()
        
        # Run query
        try:
            result = self.orchestrator.answer_query(question)
            
            # Validate keywords
            passed, message, found_keywords = self.validator.validate_keywords(result, keywords)
            
            if passed:
                print(f"{Fore.GREEN}  ✓ {message}{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}  ✗ {message}{Style.RESET_ALL}")
            
            # Show answer preview
            answer = result.get("answer", "")
            answer_preview = answer[:200] + "..." if len(answer) > 200 else answer
            print(f"\n{Fore.MAGENTA}Answer Preview:{Style.RESET_ALL}")
            print(f"{Fore.WHITE}{answer_preview}{Style.RESET_ALL}")
            
            # Show sources
            sources = result.get("sources", [])
            if sources:
                print(f"\n{Fore.MAGENTA}Sources ({len(sources)}):{Style.RESET_ALL}")
                for source in sources[:3]:  # Show first 3 sources
                    print(f"{Fore.WHITE}  • {source}{Style.RESET_ALL}")
            
            # Show answer length
            print(f"\n{Fore.CYAN}Answer Length: {len(answer)} characters{Style.RESET_ALL}")
            
            # Update results
            self.results["total"] += 1
            if passed:
                self.results["passed"] += 1
                print(f"\n{Fore.GREEN}✓ TEST PASSED{Style.RESET_ALL}")
            else:
                self.results["failed"] += 1
                print(f"\n{Fore.RED}✗ TEST FAILED{Style.RESET_ALL}")
            
            print()
            
            return {
                "index": index,
                "question": question,
                "keywords": keywords,
                "passed": passed,
                "found_keywords": found_keywords,
                "answer_length": len(answer),
                "sources_count": len(sources),
                "result": result
            }
            
        except Exception as e:
            self.results["total"] += 1
            self.results["failed"] += 1
            
            print(f"\n{Fore.RED}✗ TEST ERROR: {str(e)}{Style.RESET_ALL}\n")
            
            return {
                "index": index,
                "question": question,
                "keywords": keywords,
                "passed": False,
                "error": str(e)
            }
    
    def print_summary(self):
        """Print test summary"""
        print(f"\n{Fore.YELLOW}{'='*80}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}TEST SUMMARY{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}{'='*80}{Style.RESET_ALL}")
        
        total = self.results["total"]
        passed = self.results["passed"]
        failed = self.results["failed"]
        pass_rate = (passed / total * 100) if total > 0 else 0
        
        print(f"\n{Fore.WHITE}Total Tests: {total}{Style.RESET_ALL}")
        print(f"{Fore.GREEN}Passed: {passed}{Style.RESET_ALL}")
        print(f"{Fore.RED}Failed: {failed}{Style.RESET_ALL}")
        
        status_color = Fore.GREEN if pass_rate == 100 else Fore.YELLOW if pass_rate >= 70 else Fore.RED
        print(f"{status_color}Pass Rate: {pass_rate:.1f}%{Style.RESET_ALL}")
        
        print(f"\n{Fore.YELLOW}{'='*80}{Style.RESET_ALL}\n")
    
    def run_all_tests(self, start_index: int = None, end_index: int = None, test_index: int = None):
        """Run all tests from JSON file"""
        # Load test cases
        test_cases = self.load_test_cases()
        
        print(f"\n{Fore.CYAN}{'='*80}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}LangGraph Multi-Agent System Tests{Style.RESET_ALL}")
        print(f"{Fore.WHITE}Total test cases: {len(test_cases)}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'='*80}{Style.RESET_ALL}\n")
        
        # Setup isolated test environment
        original_settings = self.setup_test_environment()
        
        try:
            # Upload documents to test environment
            self.upload_documents()
            
            # Initialize orchestrator
            self.initialize_orchestrator()
            
            # Filter test cases by index
            if test_index is not None:
                if 0 <= test_index < len(test_cases):
                    test_cases = [test_cases[test_index]]
                    print(f"{Fore.CYAN}Running single test #{test_index + 1}{Style.RESET_ALL}\n")
                else:
                    print(f"{Fore.RED}Invalid test index: {test_index}{Style.RESET_ALL}\n")
                    return []
            elif start_index is not None or end_index is not None:
                start = start_index if start_index is not None else 0
                end = end_index if end_index is not None else len(test_cases)
                test_cases = test_cases[start:end]
                print(f"{Fore.CYAN}Running tests from #{start + 1} to #{end}{Style.RESET_ALL}\n")
            
            # Run tests
            test_results = []
            for i, test_case in enumerate(test_cases):
                actual_index = i if test_index is None else test_index
                if start_index is not None:
                    actual_index = start_index + i
                result = self.run_test_case(test_case, actual_index)
                test_results.append(result)
            
            # Print summary
            self.print_summary()
            
            return test_results
            
        finally:
            # Restore original settings
            settings.DATA_DIR = original_settings[0]
            settings.DOCUMENTS_PATH = original_settings[1]
            settings.FAISS_INDEX_PATH = original_settings[2]


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Run JSON-driven tests for LangGraph Multi-Agent System")
    parser.add_argument("--start", type=int, help="Start index (0-based)")
    parser.add_argument("--end", type=int, help="End index (exclusive)")
    parser.add_argument("--test", type=int, help="Run a specific test by index (0-based)")
    parser.add_argument("--json", type=str, default="test_cases.json", help="Path to test cases JSON file")
    parser.add_argument("--docs", type=str, help="Path to documents directory (default: backend/tests/data/documents)")
    
    args = parser.parse_args()
    
    runner = TestRunner(json_file=args.json, documents_dir=args.docs)
    runner.run_all_tests(start_index=args.start, end_index=args.end, test_index=args.test)


if __name__ == "__main__":
    main()
