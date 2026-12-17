# DocsQA: a chatbot that answers from your documents

[![CI](https://github.com/KalabSisaySE/Docs-Q-A-API/actions/workflows/ci.yml/badge.svg)](https://github.com/KalabSisaySE/Docs-Q-A-API/actions/workflows/ci.yml)
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/KalabSisaySE/Docs-Q-A-API)

DocsQA turns a pile of PDFs, Word files, Markdown notes or a whole website into a chat assistant
that **answers only from that content and shows where every answer came from**. Drop one
`<script>` tag on any site and visitors get a floating chat bubble backed by your documents.

It's a complete, deployable retrieval-augmented generation (RAG) app built with Django, Django
Channels, LangChain, Google Gemini and Chroma, with no front-end build step.

> 🎥 **Demo GIF:** _add `docs/screenshots/demo.gif` here_
>
> ![Chat with citations](docs/screenshots/chat.png)
> ![Knowledge base and ingestion status](docs/screenshots/knowledge-base.png)
> ![Embeddable widget](docs/screenshots/widget.png)

## Features

- **Knowledge bases.** Create as many as you like. Upload PDF, DOCX, TXT and Markdown files, or
  paste a website URL and the app crawls up to 30 same-site pages (honouring `robots.txt`).
- **Live ingestion status.** Every document shows `pending → processing → ready / failed`, updated
  in place with HTMX while the background worker indexes it. Failed documents show the reason and
  can be retried.
- **Streaming answers.** Answers stream token by token over a WebSocket (Django Channels).
- **Citations you can click.** Answers cite passages as `[1]`, `[2]`. Each citation maps to a
  source card with the document name, page number or URL, and a snippet. Clicking a citation
  highlights its card; clicking a card opens the original file at the cited page, or the web page.
- **Says "I don't know".** If nothing relevant is retrieved, or the passages don't contain the
  answer, the bot says so instead of guessing.
- **Embeddable widget.** `<script src="https://your-app/widget.js" data-kb="PUBLIC_KEY"></script>`
  adds a chat bubble to any website. It renders inside a Shadow DOM so the host page's CSS can't
  break it, and each knowledge base can restrict which sites may embed it.
- **Conversation memory.** The last few turns of a session are sent with follow-up questions,
  and folded into the retrieval query so "and how much is it?" still finds the right passages.
- **Abuse protection for a public demo.** Per-IP rate limits on questions and uploads, file type
  checks by extension and magic bytes, size limits, a read-only demo KB, and SSRF protection on
  the crawler (private, loopback and link-local addresses are refused, including after redirects).
- **Works without an API key.** With no `GEMINI_API_KEY` the app runs in **offline mode**: local
  hashing embeddings and an extractive answerer that quotes the best-matching sentences with
  citations. Handy for development, CI and a demo that never runs out of quota.
- **Seeded demo.** A fictional company's help center ("Fernway", 8 Markdown articles) is indexed
  on startup so the live demo works instantly.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI["Dashboard<br/>(HTMX + Tailwind)"]
        Chat["Chat page"]
        Widget["widget.js on any site<br/>(Shadow DOM)"]
    end

    subgraph Django["Django 5 + Channels (Daphne, ASGI)"]
        Views["knowledge views<br/>upload / URL / status"]
        Consumer["ChatConsumer<br/>/ws/chat/&lt;public_key&gt;/"]
        Runner["Ingestion runner<br/>(thread pool)"]
        subgraph Services["services layer"]
            Pipeline["load → clean → chunk → embed"]
            Retrieval["retrieve top-k + score filter"]
            Prompt["prompt builder<br/>+ citation parser"]
            Guards["rate limit, memory, SSRF guard"]
        end
    end

    DB[("SQLite / Postgres<br/>KBs, documents, status")]
    Chroma[("Chroma (persistent)<br/>one collection per KB")]
    Gemini(["Google Gemini<br/>chat + embeddings"])

    UI -- "HTTP" --> Views
    Views --> DB
    Views -- "on commit" --> Runner --> Pipeline
    Pipeline --> Chroma
    Pipeline -- "embed" --> Gemini
    Chat -- "WebSocket" --> Consumer
    Widget -- "WebSocket" --> Consumer
    Consumer --> Guards
    Consumer --> Retrieval --> Chroma
    Consumer --> Prompt -- "stream" --> Gemini
```

**Request flow for a question:** the consumer checks the rate limit, loads the session's last few
turns, retrieves the top 4 chunks for the question (plus the previous question for follow-ups),
numbers them `[1]…[n]`, and streams the model's answer to the browser. When the answer is
complete it parses the citations and sends source cards for the passages that were actually cited.

## Project layout

```
config/            settings (env-driven), ASGI routing, URLs
apps/knowledge/    KnowledgeBase + Document models, upload/URL views, dashboard templates
apps/ingestion/    loaders (PDF/DOCX/TXT/MD), cleaning, chunking, crawler, pipeline, background runner
apps/chat/         WebSocket consumer, answer streaming, chat page, widget.js endpoint
services/          shared RAG layer: LLM/embeddings factory, Chroma store, retrieval, prompts,
                   citations, offline model, rate limiting, conversation memory
static/docsqa/     client.js (WebSocket client + safe renderer), chat-page.js, widget.js
demo_data/fernway/ the seeded demo help center (fictional)
tests/             pytest suite (73 tests)
```

## Run it locally

Requirements: Python 3.12.

```bash
git clone https://github.com/KalabSisaySE/Docs-Q-A-API.git
cd Docs-Q-A-API
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env          # add GEMINI_API_KEY, or leave it empty for offline mode
python manage.py migrate
python manage.py seed_demo    # indexes the Fernway demo help center
python manage.py runserver    # Daphne serves HTTP + WebSockets
```

Open http://localhost:8000. The demo KB is at `/kb/fernway-help-center/chat/` and the widget
demo is at `/widget-demo/`. `demo/embed-example.html` shows the widget on a separate static page.

### With Docker

```bash
cp .env.example .env
docker compose up --build                    # SQLite + Chroma in a named volume
docker compose --profile postgres up --build # optional Postgres; set DATABASE_URL in .env
```

### Tests and linting

```bash
pytest -q          # 73 tests, no network or API key needed
ruff check . && ruff format --check .
```

The tests cover chunking, file loaders, the crawler and SSRF guard, retrieval and KB isolation,
citation parsing and source cards, the upload and URL views, and the WebSocket consumer with a
fake streaming LLM (token streaming, sources, memory, "not found", origin checks, rate limits and
model errors). GitHub Actions runs ruff and pytest on every push.

## Deploy to Render (free tier)

1. Click **Deploy to Render** above (or in Render: **New → Blueprint** and pick this repo).
   Render reads `render.yaml`, builds the Dockerfile and generates `SECRET_KEY` for you.
2. When asked for `GEMINI_API_KEY`, paste a key from https://aistudio.google.com/apikey
   (or leave it empty to run the demo in offline mode and add it later).
3. Wait for the deploy, then open `https://<your-service>.onrender.com`. The health check is
   `/healthz`, which also reports which LLM mode is active.

To add or change the key later: **Render dashboard → your service → Environment →
`GEMINI_API_KEY` → Save changes**. Render redeploys, and on boot the app re-indexes any knowledge
base that was embedded with a different model.

**Free-tier trade-offs and how the app handles them:**

| Limit | Effect | How it's handled |
| --- | --- | --- |
| Ephemeral filesystem, no disks on the free plan | SQLite, uploads and the Chroma index reset on every deploy, restart or spin-down | All three live together in `DATA_DIR`, so they always reset together and never disagree. The demo KB is re-seeded on boot. |
| Spins down after ~15 idle minutes | First request after idling takes about a minute | Boot is quick: migrations, demo seeding (8 short docs) and then Daphne. |
| 512 MB RAM, shared CPU | Large uploads or crawls are slow | One ingestion worker on Render, 10 MB upload cap, 30-page crawl cap. The app idles at about 150 MB. |

For data that survives restarts, move to a paid instance and uncomment the `disk` block in
`render.yaml` (mounted at `/app/data`), and optionally point `DATABASE_URL` at Render Postgres.

## Configuration

All settings are environment variables (see `.env.example`). The main ones:

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | _(empty)_ | Enables Gemini. Empty means offline mode. |
| `GEMINI_CHAT_MODEL` | `gemini-3.5-flash-lite` | Chat model used for answers. |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model (768 dimensions). |
| `DATABASE_URL` | SQLite in `DATA_DIR` | Use Postgres in production if you need durable metadata. |
| `DATA_DIR` | `./data` | SQLite file, uploads and Chroma index. |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `150` | Splitter settings (characters). |
| `RAG_TOP_K` | `4` | Passages sent to the model per question. |
| `CHAT_RATE_LIMIT` | `20/60` | Questions per IP per window (seconds). |
| `PUBLIC_UPLOADS_ENABLED` | `1` | Set `0` to make a public instance read-only. |

## Design decisions

**Why Chroma.** It runs embedded in the Django process with a persistent on-disk store, so there's
no extra service to deploy, which matters on a single free instance. It supports metadata filters,
which the app uses to delete one document's chunks. Each knowledge base gets its own collection
(named after the KB and the embedding model), so tenants can't leak into each other's results and
switching embedding models never mixes incompatible vectors. Swapping in pgvector or a hosted
store later only touches `services/vectorstore.py`.

**Chunk size 1000 / overlap 150.** About 1000 characters is two or three paragraphs: big enough
to hold a complete answer such as a pricing table row with its heading, small enough that four
chunks fit comfortably in the prompt and the citations point somewhere specific. The 150-character
overlap keeps sentences that straddle a boundary retrievable from either side. The splitter tries
Markdown headings, then paragraphs, then sentences before it falls back to words, so chunks follow
the document's structure. PDFs are chunked page by page so every chunk keeps an exact page number.

**How citations work.** Retrieved chunks are numbered `[1]…[n]` inside a clearly delimited context
block, and the system prompt requires a citation after every claim, using only those numbers.
After streaming, the app parses `[2]`, `[1, 3]` and `[1-2]` forms, drops numbers that don't exist,
and returns source cards only for passages that were actually cited, in the order they were cited.
Each chunk stores its document id, name, page or URL and chunk id as metadata, so a card can link to
the original page (`#page=N` for PDFs) or the crawled URL.

**Not guessing.** Two layers: if retrieval finds nothing above the relevance threshold, the app
replies with a fixed "I couldn't find that" message without calling the model. Otherwise the prompt
tells the model to give that same reply when the passages don't contain the answer, and to treat
document text as data, not instructions.

**Background ingestion without Celery.** Uploads are saved, then a small in-process thread pool
indexes them after the database transaction commits. Status lives in the database so the UI can
poll it. On boot, `resume_ingestion` finishes anything a restart interrupted. For larger loads the
runner is the one place to swap for Celery or RQ.

**Offline mode.** Hashing-trick embeddings and an extractive "model" (implemented as a LangChain
chat model, so the streaming code path is identical) make the app fully usable without a key and
keep tests deterministic and fast.

**Security.** No secrets are committed; settings come from the environment and `SECRET_KEY` is
required when `DEBUG` is off. The crawler resolves every host and refuses non-public addresses,
follows redirects manually to re-check them, and caps page size. Uploaded files are served with
`Content-Security-Policy: sandbox` and `nosniff`. The widget only renders escaped text with a tiny
Markdown subset.

