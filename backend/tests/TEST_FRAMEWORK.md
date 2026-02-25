# Test Framework Guide

## What Is This?

A testing system that verifies the AI assistant gives correct answers about financial reports.

**Think of it as a quiz for the AI** - we ask questions and check the answers.

---

## How to Run Tests

### Quick Start (3 Steps)

1. **Navigate to tests folder:**
   ```bash
   cd backend/tests
   ```

2. **Set your OpenAI API key:**
   ```bash
   export OPENAI_API_KEY='your-api-key-here'
   ```

3. **Run tests:**
   ```bash
   python test.py
   ```

### Run Specific Tests

```bash
# Run single test
python test.py --test 5

# Run range of tests
python test.py --start 0 --end 10

# Run all tests (default)
python test.py
```

---

## Understanding the Output

### Example Test Result

```
================================================================================
Test #2
Question: What are the equity recommendations in the Citi multi-asset report?
Expected Keywords: equity, stock, sector, recommendation, market

✓ Found 4/5 keywords: equity, sector, recommendation, market

Answer Preview:
Citi recommends overweight on equities with a target allocation of 35%...

Sources (2):
  • 250901 Citi multi-asset.pdf

✓ TEST PASSED
```

**Key Elements:**
- ✓ = Test passed
- ✗ = Test failed
- **Keywords** = Expected words in the answer
- **Sources** = Documents the AI referenced

### Final Summary

```
TEST SUMMARY
Total Tests: 22
Passed: 20
Failed: 2
Pass Rate: 90.9%
```

---

## How Tests Work

1. **Question Asked** → Example: "What are the equity recommendations in the Citi multi-asset report?"
2. **AI Searches** → Looks through uploaded financial reports
3. **Answer Checked** → Validates keywords, sources, and length
4. **Result** → Pass ✓ or Fail ✗

### What Gets Checked
- ✓ Contains expected keywords
- ✓ Cites source documents
- ✓ Answer length is adequate
- ✓ Relevant information included

---

## Test Files

### `test.py`
Main test runner. **Don't edit this file.**

### `test_cases.json`
Defines all test questions. **Edit this to add/modify tests.**

Example test case:
```json
{
  "question": "What are the equity recommendations in the Citi multi-asset report?",
  "keywords": ["equity", "stock", "sector", "recommendation", "market"]
}
```

---

## Adding New Tests

Edit `test_cases.json` and add:

```json
{
  "question": "Your question here?",
  "keywords": ["word1", "word2", "word3"]
}
```

No code changes needed!

---

## Troubleshooting

### All Tests Fail?
Check:
1. ✓ OpenAI API key set correctly
2. ✓ PDFs uploaded to `backend/data/documents/`
3. ✓ FAISS index exists (auto-created on first upload)

### Single Test Fails?
- Missing expected keywords → AI didn't find relevant info
- No sources → AI didn't search documents properly
- Too short → Answer incomplete

---

## Test Environment

```
tests/
├── test.py              # Test runner
├── test_cases.json      # Test definitions
├── TEST_FRAMEWORK.md    # This guide
└── data/                # Isolated test data
    ├── documents/       # Test PDFs
    ├── faiss_index/     # Search index
    └── document_summaries/  # Cached summaries
```

**Important:** Tests run in isolated environment (separate from all).

---

## Key Points to Remember

✓ Tests validate AI accuracy  
✓ Run from `backend/tests` directory  
✓ upload the files in teh data directory It will automatically do faiss_index and summary.  
✓ Need OpenAI API key set  
✓ Edit `test_cases.json` to add tests  
✓ No code changes required for new tests  
✓ Pass rate shows overall system quality

---

**Quick Command Reference:**
```bash
# Basic usage
python test.py

# Single test
python test.py --test 5

# Test range
python test.py --start 0 --end 10

# Save output
python test.py 2>&1 | tee results.log
```
