# YojanaBot - Production to Deployment

YojanaBot is a multilingual web chatbot that helps rural citizens discover government welfare schemes using a profile intake flow + RAG matching.

## Architecture Implemented

- User channel: Dynamic web chat interface
- Orchestrator: FastAPI backend with stage-based flow
- Conversation engine: collects missing profile fields one-by-one
- Profile extractor: structured profile fields persisted in SQLite
- RAG pipeline: ChromaDB + sentence-transformer embeddings over scheme markdown docs
- LLM layer: Gemini integration (optional, key-based) with deterministic fallback
- Persistence: SQLite tables for sessions, history, profile, and matched schemes

## Tech Stack (Only Necessary Tools)

- Python, FastAPI
- SQLite for structured data
- ChromaDB for vector retrieval
- sentence-transformers for embeddings
- Docker + docker-compose for deployment

## 1) Setup

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
copy .env.example .env
```

## 2) Data Ingestion

```bash
python scripts/ingest_schemes.py
```

## 3) Run Locally

Backend (serves API + web chat):
```bash
uvicorn app.api:app --reload --host 0.0.0.0 --port 8000
```

Open:
`http://localhost:8000`

Streamlit UI:
```bash
streamlit run streamlit_app.py
```

## 4) API Endpoints

- `GET /health`
- `GET /` (dynamic web chat UI)
- `POST /chat`
- `GET /session/{session_id}`

## 5) Production Phase Checklist

- Add `GEMINI_API_KEY` in `.env` for advanced generation.
- Extend `data/schemes/*.md` to 15-20 curated schemes.
- Tune eligibility scoring in `app/rag.py`.
- Add stronger input validation and rate limiting for hardened production.
- Enable logging/monitoring on host (Render/Railway/Fly.io).

## 6) Deployment Phase

### Option A: Docker Compose (single VM)

```bash
docker compose up --build
```

- Web UI + Backend: `http://localhost:8000`

### Option B: Render/Railway

Backend service command:
```bash
uvicorn app.api:app --host 0.0.0.0 --port $PORT
```

Set env vars:
- `DATABASE_PATH=./yojanabot.db`
- `CHROMA_PATH=./chroma_store`
- `SCHEMES_PATH=./data/schemes`
- `GEMINI_API_KEY=...`

## 7) Run Tests

```bash
pytest -q
```

## Notes

This MVP intentionally avoids unnecessary tools such as workflow orchestrators, heavy multi-agent frameworks, cloud databases, or MCP servers.
