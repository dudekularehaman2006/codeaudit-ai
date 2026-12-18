# CodeAudit AI — AI-Assisted Codebase Debugger & Syntax Auditor

Automated static code auditor and context-aware AI debugger for **C++** and **Python** repositories. Combines deterministic **AST parsing** (`ast` + `tree-sitter-cpp`) with **FAISS semantic vector retrieval** and **LangChain + Groq** patch generation, served through a **FastAPI + SQLAlchemy + Supabase** backend and a **React + TypeScript** workbench UI.

---

## Architecture

```text
[ React + TypeScript UI (Vercel) ]
               │  REST + Supabase JWT
               ▼
[ FastAPI Backend (Docker: Hugging Face Spaces / Render / Railway) ]
   ├── AST Parsers: Python `ast` + C++ `tree-sitter-cpp`
   ├── Static Auditor: Memory Leaks, Race Conditions, Anti-Patterns
   ├── Semantic RAG: AST-boundary chunking -> FastEmbed -> FAISS index
   ├── LangChain + Groq API: Explanations, Patches & AST Re-Verification
   └── SQLAlchemy ORM ──► [ Supabase PostgreSQL & Auth ]
```

---

## Local Quickstart

### 1. Backend (Python 3.11+)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Edit backend\.env and add your GROQ_API_KEY
uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```powershell
pytest
```

### 2. Frontend (React + TypeScript)
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```
Open `http://localhost:5173` and click **Demo: Root Mind Exemplar** to scan the built-in C++ & Python sample repository.

---

## Cloud Deployment Guide (Vercel + Docker Backend + Supabase)

### Step 1: Supabase (Database & Auth)
1. Create a free project on [supabase.com](https://supabase.com).
2. Open **SQL Editor** and run [`supabase/schema.sql`](supabase/schema.sql).
3. Copy from **Project Settings**:
   - `SUPABASE_URL` and `SUPABASE_ANON_KEY` (API settings)
   - `SUPABASE_JWT_SECRET` (JWT settings)
   - `DATABASE_URL` (Database connection string — Transaction/Session pooler URI)

### Step 2: Backend Docker Container (Hugging Face Spaces / Render / Railway)
Deploy `backend/Dockerfile` from the repository root (note: `backend/Dockerfile` copies both `backend/` and `sample_repos/`):
- **Recommended free host:** Hugging Face Spaces (Docker SDK, 16GB free RAM, exposes port `7860`) or Render / Railway.
- Set Environment Variables:
  - `GROQ_API_KEY`
  - `DATABASE_URL` (your Supabase Postgres URI)
  - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`
  - `DEMO_MODE=true` (allows instant portfolio demos without mandatory login)
  - `CORS_ORIGINS=http://localhost:5173,https://*.vercel.app`

### Step 3: Frontend on Vercel
1. Push this repo to GitHub and import it on [vercel.com](https://vercel.com).
2. Set **Root Directory** to `frontend`.
3. Add Environment Variables:
   - `VITE_API_URL` = your live backend URL (no trailing slash)
   - `VITE_SUPABASE_URL` = your Supabase project URL
   - `VITE_SUPABASE_ANON_KEY` = your Supabase anon key
4. Click **Deploy** — your live portfolio link is ready!
