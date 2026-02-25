# Document Detailer

Document Detailer is a lightweight document understanding tool. Upload PDFs, generate long-form summaries, and ask focused questions with streaming answers and source attribution.

## What it does

- Upload one or many PDFs and index them locally with FAISS.
- Generate comprehensive document-level summaries for full-context Q&A.
- Chat with a “document detailer” assistant with streaming thought updates.
- Filter questions to specific documents or run cross-document comparisons.
- Clear cached files and indexes in one click.

## Stack

- **Backend:** FastAPI, FAISS, sentence-transformers embeddings, LangGraph orchestration.
- **Frontend:** React + Vite with SSE streaming for live thoughts/answers.

## Run locally

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Using the app

1. Start the backend, then the frontend.
2. Upload PDFs from the top bar. They are stored under `backend/data/documents` and indexed into FAISS.
3. Ask questions or request summaries. Use the document filter to target specific uploads.
4. Toggle “Compare” or “Summarize” modes for broader prompts; answers stream with visible reasoning steps.
5. Use “Clear Cache” to remove PDFs, the FAISS index, and stored summaries.

## Deploying to Vercel

Vercel can host the React frontend. The FastAPI backend should run separately (e.g., Render, Railway, Azure Container Apps, Fly.io) and expose a public HTTPS URL.

1. In `frontend/src/services/api.ts`, set `API_URL` to your deployed backend URL.
2. From `frontend/`, run `npm install` then `npm run build`.
3. `vercel deploy` (or connect the repo in Vercel) and point the build output to `dist/` with the `npm run build` command.
4. Add an env var (if desired) like `VITE_API_URL=https://your-backend.example.com` and read it in `api.ts`.

## Notes

- All data stays on disk by default; no external vector DB is required.
- The backend uses local sentence-transformers embeddings; OpenAI is only needed for summarization/Q&A prompts if you configure the key in `backend/config/settings.py`.
- Do not commit secrets. Provide `OPENAI_API_KEY` via environment variables when deploying.
