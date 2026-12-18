# CodeAudit AI — AI-Assisted Codebase Debugger, Syntax Auditor & Rectifier

**CodeAudit AI** is a full-stack static code analysis, semantic codebase Q&A, and automated code rectification platform for **C/C++**, **Python**, and polyglot repositories (**Java, TypeScript, JavaScript, Go, Rust, SQL, JSON, HTML/CSS**, and any UTF-8 text source).

It combines **deterministic Abstract Syntax Tree (AST) parsing** (`tree-sitter-cpp` & Python `ast`), **semantic vector retrieval** (`FastEmbed` + `FAISS`), and **context-aware LLM rectification** (`LangChain` + `Groq`), wrapped in a **FastAPI + SQLAlchemy + Supabase** backend and a **React + TypeScript + Tailwind CSS** DevSecOps workbench UI.

---

## Key Capabilities

- **Multi-Source Ingestion:** Audit a built-in benchmark (`sample_repos/root_mind_exemplar`), upload multi-file bundles from your browser, paste code snippets in any language, shallow-clone public HTTPS GitHub repositories, or scan local directories.
- **Deterministic AST & Polyglot Rule Engine:**
  - **C/C++ (`tree-sitter-cpp`):** Detects raw `new`/`malloc` memory leaks without cleanup (`MEM001`), heap allocations leaked on early `return` paths (`MEM002`), unsynchronized multi-threaded mutations (`RACE001`), header `using namespace` pollution (`CPP001`), unsafe C string functions (`CPP002`), and C-style casts (`CPP003`).
  - **Python (`ast`):** Detects unsynchronized `threading.Thread` global mutations (`RACE002`), mutable default arguments (`PY001`), bare `except:` clauses (`PY002`), `== None` comparisons (`PY003`), unused imports (`PY004`), and syntax errors (`SYN001`).
  - **All Other Languages & Configs:** Flags invalid JSON (`JSON001`), hardcoded secrets/API keys (`SEC001`), `eval`/`exec` (`SEC002`), SQL concatenation/interpolation (`SEC003`), DOM XSS sinks (`JS001`), leftover `console.log`/`debugger` (`JS002`), legacy `var` (`JS003`), empty `catch` blocks (`GEN001`), and `TODO`/`FIXME` markers (`GEN002`).
- **AST-Aligned Semantic RAG (`FastEmbed` + `FAISS`):** Chunks repositories along function and class AST boundaries (`BAAI/bge-small-en-v1.5` via ONNX FastEmbed with deterministic offline fallback) and automatically rebuilds missing FAISS caches from stored PostgreSQL/SQLite file snapshots.
- **Context-Aware AI Patching & Full-File Rectification:**
  - **Issue & Diff Inspector:** Generates root-cause explanations and unified diffs via LangChain + Groq (with automatic `/openai/v1/models` active-model discovery), re-parses proposed patches via AST to verify syntax and rule clearance, and applies fixes in 1 click.
  - **Full File Editor & Rectifier:** Rectifies all minor and major mistakes across an entire file via AI or manual edits, re-audits immediately to verify **0 remaining issues**, saves back to disk for local scans, and exports verified clean `.zip` archives.
- **Domain-Scoped AI Assistants:** Includes **Codebase Semantic Q&A** (with clickable `file:line` citations) and **AuditBot** (floating platform & debugging assistant strictly scoped to CodeAudit AI and software engineering).
- **Multi-Theme DevSecOps Console:** Interactive Before-vs-Rectified landing console with 3 persisted themes (**Emerald**, **Ivory**, **Copper**) and optional **Supabase Auth** + **Demo Mode**.

---

## System Architecture

```text
+-------------------------------------------------------------------+
|  Frontend (Vercel) — React 18 + TypeScript + Vite + Tailwind CSS  |
|  Console Intro · Workbench · File Editor · Diff Viewer · AuditBot |
+---------------------------------+---------------------------------+
                                  | REST + Optional Supabase JWT
                                  v
+-------------------------------------------------------------------+
|  Backend API (Render Docker) — Python 3.11 + FastAPI + Uvicorn    |
|                                                                   |
|  1. Ingestion Engine   ──► Local / GitHub Clone / Upload / Paste  |
|  2. AST & Rule Engine  ──► tree-sitter-cpp + Python ast + Polyglot|
|  3. Semantic Vector DB ──► AST Chunker -> FastEmbed -> FAISS      |
|  4. AI Rectification   ──► LangChain + Groq -> AST Re-Verify      |
|  5. Persistence ORM    ──► SQLAlchemy 2.0 (psycopg v3 / SQLite)   |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  Supabase Cloud — PostgreSQL (Session Pooler) + Authentication    |
+-------------------------------------------------------------------+
```

---

## How It Works End-to-End

1. **Ingest & Parse:** Files are filtered (skipping binaries, `.git`, `node_modules`, `.venv`, `build`, `dist`) and routed by extension to `cpp_parser.py` (`tree-sitter-cpp`), `python_parser.py` (`ast`), or the polyglot line-symbol parser.
2. **Static Audit:** Every parsed file runs through `memory_rules.py`, `race_rules.py`, `antipatterns.py`, and `universal_rules.py`, persisting `AuditScan`, `RepoFile`, and `Finding` records via SQLAlchemy ORM.
3. **Vector Indexing:** Symbols are chunked along AST boundaries and embedded into a normalized `faiss.IndexFlatIP` cosine-similarity index under `.audit_cache/<scan_id>/`.
4. **AI Rectification & Verification:** When generating a patch or rectifying a full file, FastAPI retrieves related cross-file chunks from FAISS, calls Groq via LangChain, and **re-parses the updated code** through the AST/static auditor to verify `0` remaining errors (`is_verified` / `is_resolved`).
5. **Save & Export:** Updated files are saved in PostgreSQL/SQLite, can be written back to local disk (`POST /api/scans/{scan_id}/save-disk`), or streamed as a clean project ZIP (`GET /api/scans/{scan_id}/download`).

---

## Project Structure

```text
codeaudit-ai/
├── backend/
│   ├── Dockerfile                    # Production Python 3.11-slim container (git + uvicorn)
│   ├── requirements.txt              # FastAPI, SQLAlchemy, psycopg, tree-sitter, LangChain, Groq, FAISS, FastEmbed
│   ├── .env.example                  # Backend environment template
│   ├── pytest.ini
│   ├── app/
│   │   ├── main.py                   # FastAPI entrypoint, CORS regex, lifespan DB init, global error handler
│   │   ├── config.py                 # Pydantic settings & postgres:// -> postgresql:// normalization
│   │   ├── auth/supabase_auth.py     # Supabase Bearer JWT verification + Demo Mode fallback
│   │   ├── db/
│   │   │   ├── database.py           # SQLAlchemy engine, session generator & additive schema migration
│   │   │   └── models.py             # ORM tables: AuditScan, RepoFile, Finding, ChatMessage
│   │   ├── parser/
│   │   │   ├── base.py               # ParsedSymbol & ParsedFile dataclasses
│   │   │   ├── python_parser.py      # Native Python `ast` symbol & syntax error extractor
│   │   │   └── cpp_parser.py         # `tree-sitter-cpp` AST walker & symbol extractor
│   │   ├── auditor/
│   │   │   ├── base.py               # FindingItem dataclass
│   │   │   ├── memory_rules.py       # C++ raw allocation & early-return leak rules (MEM001-002)
│   │   │   ├── race_rules.py         # C++ & Python thread race condition rules (RACE001-002)
│   │   │   ├── antipatterns.py       # Python & C++ anti-pattern rules (PY001-004, CPP001-003)
│   │   │   ├── universal_rules.py    # Polyglot syntax, secret, SQLi, XSS & hygiene rules
│   │   │   └── engine.py             # File discovery, parser routing & rule orchestration
│   │   ├── rag/
│   │   │   ├── chunker.py            # AST-boundary symbol chunker
│   │   │   └── vector_store.py       # FastEmbed + FAISS index builder, searcher & auto-rebuilder
│   │   ├── llm/
│   │   │   └── groq_service.py       # LangChain + Groq chains, active model fallback & AST verification
│   │   └── api/
│   │       ├── schemas.py            # Pydantic v2 request/response contracts
│   │       └── routes.py             # REST endpoints for scans, uploads, fixes, rectify, ZIP & AuditBot
│   └── tests/
│       ├── test_auditor.py           # AST & polyglot auditor unit tests
│       └── test_api.py               # End-to-end API, upload, edit/re-audit, ZIP & AuditBot tests
├── frontend/
│   ├── vercel.json                   # Vercel SPA fallback rewrite rules
│   ├── .env.example                  # Frontend Vite environment template
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   ├── index.html
│   └── src/
│       ├── App.tsx                   # Top-level state, theme switcher & view router
│       ├── index.css                 # Emerald, Ivory & Copper CSS variable themes
│       ├── types.ts                  # TypeScript interfaces matching FastAPI schemas
│       ├── lib/supabase.ts           # Supabase JS SDK client
│       ├── api/client.ts             # Typed REST API client with JWT injection
│       └── components/
│           ├── TopBar.tsx            # Console navigation, theme switcher, actions & ZIP export
│           ├── LandingHero.tsx       # Interactive multi-language console intro & rules matrix
│           ├── SummaryStats.tsx      # Audit KPI metrics strip
│           ├── FindingsPanel.tsx     # Filterable Issues list & File Health Explorer
│           ├── PatchViewer.tsx       # Issue Diff Inspector & Full File Rectifier/Editor
│           ├── CodebaseChat.tsx      # Semantic FAISS + Groq codebase Q&A
│           ├── ScannerModal.tsx      # Upload, Paste, GitHub URL, Local Folder & Sample modal
│           ├── AuthModal.tsx         # Supabase Auth sign-in/sign-up modal
│           ├── AuditBotWidget.tsx    # Floating AuditBot assistant drawer
│           └── StructuredMessage.tsx # Markdown heading, bullet, numbered step & code renderer
├── sample_repos/
│   └── root_mind_exemplar/           # Built-in C++ & Python benchmark repo with intentional bugs
├── supabase/
│   └── schema.sql                    # PostgreSQL DDL for Supabase SQL Editor
└── README.md
```

---

## REST API Reference

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Readiness probe reporting Demo Mode and Groq key status |
| `POST` | `/api/scans` | Run audit on `sample`, `github` HTTPS URL, or `local` directory |
| `POST` | `/api/scans/upload` | Audit uploaded files or pasted source code of any language |
| `GET` | `/api/scans` | List recent audit scans |
| `GET` | `/api/scans/{scan_id}` | Fetch scan summary, findings, file snapshots, and chat history |
| `DELETE` | `/api/scans/{scan_id}` | Delete scan records and FAISS cache |
| `POST` | `/api/findings/{finding_id}/fix` | Generate Groq explanation, unified diff, and AST verification |
| `POST` | `/api/findings/{finding_id}/apply` | Apply generated patch to file and re-audit |
| `PUT` | `/api/scans/{scan_id}/files` | Save manual file edits and re-audit immediately |
| `POST` | `/api/scans/{scan_id}/files/rectify` | Rectify all minor & major mistakes in a file via AI and re-audit |
| `POST` | `/api/scans/{scan_id}/save-disk` | Write rectified files back to disk (`local` scans only) |
| `GET` | `/api/scans/{scan_id}/download` | Download a `.zip` archive of all current/rectified project files |
| `POST` | `/api/scans/{scan_id}/chat` | Ask natural-language codebase questions via FAISS + Groq |
| `POST` | `/api/assistant` | Floating AuditBot endpoint for platform help & repo debugging |

---

## Local Development Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** and **npm**
- **Git** (for cloning public GitHub repositories)
- A **Groq API Key** from [console.groq.com](https://console.groq.com) (optional for static AST scanning; required for AI fixes, rectification & chat)

### 1. Start the Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
# Add your GROQ_API_KEY in backend\.env
pytest
uvicorn app.main:app --reload --port 8000
```

### 2. Start the Frontend
```powershell
cd frontend
npm install
copy .env.example .env
npm run build
npm run dev
```

Open **`http://localhost:5173`** in your browser and click **Run Sample** to audit `root_mind_exemplar`.

---

## Production Deployment (Supabase + Render Docker + Vercel)

### 1. Supabase (PostgreSQL & Auth)
1. Create a free project at [supabase.com](https://supabase.com).
2. Run [`supabase/schema.sql`](supabase/schema.sql) in the **SQL Editor**.
3. Copy your **Session Pooler** `DATABASE_URL`, **Project URL** (`SUPABASE_URL`), and **Publishable / Anon Key** (`SUPABASE_ANON_KEY`).

### 2. Render (Backend Docker Container)
1. Create a new **Web Service** on [render.com](https://render.com) connected to your GitHub repo.
2. Set **Language** to `Docker` and **Dockerfile Path** to `backend/Dockerfile` (repository root as build context).
3. Add environment variables:
   - `GROQ_API_KEY`
   - `GROQ_MODEL=openai/gpt-oss-120b`
   - `DATABASE_URL` *(Supabase Session Pooler URI)*
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `DEMO_MODE=true`
   - `CORS_ORIGINS=http://localhost:5173,https://*.vercel.app`

### 3. Vercel (Frontend)
1. Import the GitHub repository on [vercel.com](https://vercel.com).
2. Set **Root Directory** to `frontend` and **Framework Preset** to `Vite`.
3. Add environment variables:
   - `VITE_API_URL` *(your live Render URL, without a trailing slash)*
   - `VITE_SUPABASE_URL`
   - `VITE_SUPABASE_ANON_KEY`
4. Deploy — `frontend/vercel.json` handles SPA client routing automatically.
