# Catalog to Reels Autopilot

> Turn any store catalog (`mock.shop` or CSV) into verified vertical **9:16 social video reels (10–15s)** using class-based typed agents, a **LangGraph parallel DAG**, hard atomic video-credit budgeting, 3D studio motion graphics, real product-accuracy drift detection, and multi-tenant isolation — on a **\$0 free stack**.

---

## Video Tutorial & Preview

<video src="./docs/intro.mp4" controls width="100%">
  Your browser does not support embedded video playback. <a href="./docs/intro.mp4">Watch or download the video tutorial</a>.
</video>

> Fallback link: [Watch / Download `docs/intro.mp4`](./docs/intro.mp4)

---

## Setup & Run After Cloning

### Prerequisites
- **Option A (Local):** Linux/macOS (or WSL2), Python `3.11+`, internet access (for `mock.shop`, `edge-tts`, and optional free APIs). `uv` and `ffmpeg` are auto-handled by `./start.sh` / `imageio-ffmpeg`.
- **Option B (Docker):** Docker & Docker Compose.

### 1. Clone the repository
```bash
git clone <your-repo-url>
cd agentic_ai_task
```

### 2. Optional: configure free API keys
The app works out-of-the-box with **zero API keys** (copies `.env.example` → `.env` automatically on first run). To enable Groq LLM/Whisper, Gemini Vision Critic, or higher Hugging Face ZeroGPU priority:
```bash
cp .env.example .env
# Edit .env and add any optional free keys (never commit .env)
```

### 3. Start the app (pick one)

**Local (one command):**
```bash
./start.sh
```
*(Or with `make`: `make dev` / `make run`.)*

**Docker Compose:**
```bash
docker compose up --build -d
```
*(Or with `make`: `make up` / `make logs` / `make down`.)*

### 4. Open & use
1. Visit **http://127.0.0.1:8000**.
2. Sign in with either demo brand below (the SQLite databases in `data/` are created automatically on first boot).
3. Go to **Catalog & Picks** → click **Import from mock.shop** (or upload a CSV) → click **Generate 5 Reels**.
4. Track progress on **Live Dashboard**, review/redo shots/download MP4s in **Review Queue**, and inspect logs in **AI Audit & Ledger**.

### Demo Brand Logins (Strictly Isolated Tenants)
| Brand | Email | Password |
|---|---|---|
| **Apex Studio** | `apex@demo.local` | `apex-demo-123` |
| **Luma Goods** | `luma@demo.local` | `luma-demo-123` |

---

## Architecture Diagram

```mermaid
flowchart TD
    UI["Web App SPA (HTML/CSS/JS)\nDashboard · Catalog · Review Queue · Audit Log"] --> API["FastAPI Modular Routers (app/api/*)\nSigned HttpOnly Cookie Auth (brand_id from session only)"]
    API --> SVC["Services Layer (app/services/*)\nCatalog · Media · Batch Repo · Shot Runner · Assembly"]
    SVC --> LG["LangGraph Parallel DAG (app/graph/*)\nSend() fan-out/fan-in + SqliteSaver checkpointer"]
    LG --> AG["OOP Agents (BaseAgent)\nPlanner · Director · Budget · Critic"]
    SVC --> DB[("SQLite WAL\ndata/autopilot.db + langgraph_checkpoints.db")]
    SVC --> FS[("Tenant-Isolated Files\ndata/brands/{brand_id}/...")]
    AG --> PRV["Pluggable $0 Providers\nGroq · Gemini · OpenRouter · HF ZeroGPU · edge-tts · Whisper · Music"]
    SVC --> VID["3D Video Engine\n3D Tilt · Light Rays · Motes · Sheen · FFmpeg Assembler"]
```

---

## LangGraph Parallel DAG Flow

```mermaid
graph TD
    START([__start__]) --> planner(planner_node)
    planner -. "Send() x N" .-> director(director_node)
    director --> budget(budget_node)
    budget -. "Send() x N" .-> reel_worker(reel_worker_node)
    reel_worker --> finalize(finalize_node)
    finalize --> END([__end__])
```

- **Fan-out / Fan-in:** `planner` selects 5 products → `Send()` runs 5 `director` nodes in parallel → `budget` fan-in barrier scores all 15 shots together → `Send()` runs 5 `reel_worker` branches in parallel → `finalize` barrier completes the batch.
- **Hard budget safety:** LangGraph reducers merge *after* parallel nodes finish, so atomic budget reservation (`BEGIN IMMEDIATE` in `LedgerMixin`) runs **inside** `reel_worker` *before* any I2V call.
- **Bounded Critic retry:** If `CriticAgent` detects drift on attempt 1, `shot_runner` retries once with `seed + 101`; if it still drifts, it refunds the reserved budget and flags `needs_person` (never a silent pass).

---

## Engineering Rules & Proof Suite

```bash
uv run python scripts/run_proofs.py      # or: make proofs
uv run python scripts/prove_critic.py    # or: make critic
uv run python scripts/generate_demo.py   # or: make demo
```

Saved proof artifacts:
- `outputs/test_proofs_report.txt` — Rules 1–7 + single-shot redo pytest output (**8/8 passed**)
- `outputs/critic_proof/critic_proof.json` — Rule 6 structured verdict JSON
- `outputs/critic_proof/pass/critic_comparison.jpg` — Faithful clip vs real product photo (`PASS`)
- `outputs/critic_proof/drift_attempt_1/critic_comparison.jpg` — Drifted clip (`FAIL -> RETRY`)
- `outputs/critic_proof/drift_attempt_2/critic_comparison.jpg` — Still drifted (`NEEDS A PERSON`)

| Rule | Guarantee | Verified By |
|---|---|---|
| **1. Brand isolation** | `brand_id` strictly from HMAC-signed `HttpOnly` cookie; tenant-scoped SQL & `assert_in_brand_dir()` path guard | `tests/test_brand_isolation.py` |
| **2. Idempotency** | `UNIQUE(brand_id, idempotency_key)` + deterministic catalog hash prevents duplicate jobs/AI calls | `tests/test_idempotency.py` |
| **3. Hard budget under concurrency** | Atomic SQLite `BEGIN IMMEDIATE` `RESERVE → COMMIT / REFUND` in `budget_ledger` | `tests/test_budget_concurrency.py` |
| **4. Crash mid-batch & resume** | SQLite shot checkpoints + LangGraph `SqliteSaver`; completed clips keep exact original mtimes | `tests/test_crash_resume.py` |
| **5. 429 / provider failure fallback** | Capped exponential backoff + jitter + `Retry-After`, explicit fallback & budget refund | `tests/test_retry_fallback.py` |
| **6. Critic catches drift** | HSV color + translation-tolerant Canny edge + DCT pHash + optional Vision LLM | `tests/test_critic_drift.py` + `scripts/prove_critic.py` |
| **7. Audit log & secrets hygiene** | Every AI call logged in `ai_calls`; `.env` gitignored; `.env.example` only | `tests/test_audit_and_secrets.py` |
| **Redo one shot** | Commenting on one shot re-renders only that shot; other 2 clips keep original mtimes | `tests/test_redo_one_shot.py` |
| **LangGraph DAG** | Verifies compiled parallel DAG nodes & Mermaid export | `tests/test_langgraph_dag.py` |

---

## Free Stack (\$0 Cost) & Optional Free Keys

| Role | Default (Zero Keys) | Optional Free Key (`.env`) | Notes |
|---|---|---|---|
| **Catalog** | Shopify `mock.shop` GraphQL / CSV | Any store CSV | No key needed |
| **Image-to-Video** | `Lightricks/ltx-video-distilled` → `multimodalart/wan2-1-fast` (2s) | `HF_TOKEN` | Raises ZeroGPU priority & daily quota |
| **Text Agents** | Deterministic local scorer / storyboard | `GROQ_API_KEY` (`openai/gpt-oss-120b`) · `OPENROUTER_API_KEY` (`google/gemma-4-31b-it:free`) | Groq routed first (~1.8s) |
| **Vision Critic** | Local CV (HSV + Canny + pHash) | `GEMINI_API_KEY` (`gemini-flash-latest`) | Cross-checks side-by-side diff sheet |
| **Voice-Over** | `edge-tts` (`en-US-AriaNeural`) | `ELEVENLABS_API_KEY` | Neural voice + word boundaries |
| **Word Captions** | `edge-tts` word timings → ASS burn-in | `GROQ_API_KEY` (`whisper-large-v3-turbo`) | Active-word highlight captions |
| **Music Bed** | Synthesized royalty-free stereo WAV (`numpy`) | — | 112 BPM ducked under VO |
| **Video & Storage** | Bundled `imageio-ffmpeg` + SQLite WAL | Postgres + S3/R2 | Local works out-of-the-box |

### Where Are the Databases?
Both SQLite files are auto-created under `data/` (gitignored):
- `data/autopilot.db` — app tables (`brands`, `users`, `products`, `batches`, `reels`, `shots`, `budget_ledger`, `provider_quotas`, `ai_calls`)
- `data/langgraph_checkpoints.db` — LangGraph `SqliteSaver` checkpoints

---

## Project Layout

```
├── Makefile                     # dev, run, up, down, logs, test, proofs, critic, demo, reset
├── Dockerfile / docker-compose.yml / .dockerignore
├── start.sh                     # One-command local launcher
├── .env.example                 # Template (no secrets committed)
├── app/
│   ├── main.py                  # FastAPI app factory & router mounting
│   ├── core/                    # config, schema, database, ledger, quotas, auth, models
│   ├── api/                     # deps, auth_routes, catalog_routes, batch_routes, reel_routes, media_routes
│   ├── services/                # catalog, media, batch_repo, shot_runner, reel_assembly, orchestrator
│   ├── graph/                   # LangGraph parallel DAG (state, nodes, builder, runner)
│   ├── agents/                  # BaseAgent + PlannerAgent, DirectorAgent, BudgetAgent, CriticAgent
│   ├── providers/               # audit, llm_clients, llm, i2v_spaces, i2v, tts, whisper_provider, ass_writer, music
│   ├── video/                   # ffmpeg_util, visual_fx, overlays, motion_helpers, motion, assembler
│   └── static/                  # Zero-build dark-studio SPA (index.html, styles.css, app.js)
├── scripts/                     # generate_demo.py, prove_critic.py, run_proofs.py
├── tests/                       # 9 pytest modules proving Rules 1–7, redo-one-shot & LangGraph DAG
└── outputs/                     # Deliverable 5 reels, critic proof sheets & test report
```

---

## What I'd Do Next (Honest Roadmap)

1. **Durable Distributed Queue:** Replace daemon threads with Postgres `FOR UPDATE SKIP LOCKED` workers (or Redis/Celery/Temporal) with heartbeats and automatic crash recovery on boot.
2. **Product Segmentation (`rembg` / SAM2):** Cut out products cleanly before 3D compositing and Critic comparisons so products float seamlessly over studio rays with zero card box.
3. **Object Storage & Signed URLs:** Store media in Cloudflare R2 / S3 with tenant-scoped signed URLs and lifecycle cleanup.
4. **Durable LangGraph HITL (`interrupt()`):** Pause batches durably at the Review Queue node across restarts and resume via `Command(resume=...)`.
5. **Evaluation Harness:** Build a labeled golden dataset of 30+ real I2V clips to tune Critic thresholds and benchmark CV-only vs Vision-LLM precision/recall.
6. **Beat-Synced Editing & Observability:** Align cuts to music BPM transients, add custom brand kits, export OpenTelemetry spans, and alert on `needs_person` or 429 spikes.
