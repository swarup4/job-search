# JobPilot

**A personal, single-user job-search co-pilot. Generation runs on a local model; you approve every
change to your resume and press every Submit button yourself.**

JobPilot pulls job postings from company career pages and from pages you capture in the browser,
scores each one against your profile, tailors your resume with only the keywords you approve, and
fills application forms in your own browser session.

> ⚠️ **Personal project.** Built for one person on one machine. Everything binds to `127.0.0.1`;
> nothing here is meant to be exposed publicly.

---

## Table of Contents

- [Current state](#current-state)
- [Features](#features)
- [Architecture](#architecture)
- [What leaves your machine](#what-leaves-your-machine)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Usage](#usage)
- [Project Structure](#project-structure)
- [Tests](#tests)
- [Documentation](#documentation)
- [Roadmap](#roadmap)
- [Design Principles](#design-principles)
- [License](#license)

---

## Current state

*Updated 2026-12-28.* The application works end to end. Most AI steps are fixed sequences in plain
Python. Three are small agents, where the local model chooses the next step inside a hard limit: job
search, follow-ups and company research. There is no LangGraph, and nothing runs on a schedule yet.

| Area | Status |
|---|---|
| **Dashboard** (`app/web`) | **Built and wired.** 17 screens on the live API — pipeline board, search, unprocessed, process jobs, shortlist, job details, keyword selection, tailored resume preview, interview prep, applications, insights, companies, resume, my details, settings, login, signup. No screen reads a fixture |
| **REST API** (`server`) | **Built.** 17 modules, 104 endpoints, 22 collections, Beanie over MongoDB. JWT auth on every route except signup, login and refresh |
| **AI tier** (`ai`) | **Built.** A FastAPI server on `:8001` and a Taskiq worker. The worker does discovery, processing, analysis, scoring and follow-up drafts as background runs that stream progress over server-sent events; tailoring, capture, interview prep and answer suggestions are plain requests |
| **Job discovery** | **Workday, Oracle, Greenhouse, Lever, SuccessFactors, Zwayam, Avature, BeeSite, Atlassian and job sitemaps.** 307 companies in the seed list (174 enabled, 129 Capture only), read from their public feeds with no LLM, or by **Agent search**, which tries other titles when your targets find too little. The **Open search** switch in Settings also searches companies outside the list, on Workday and Greenhouse, up to 50 new jobs a run. More platforms are in roadmap Phase 12. Only Workday jobs are checked for expiry |
| **Matching** | **Built.** Each posting is read once into a brief, the profile once into a skill inventory, and a score is one comparison between them. Every "you have this" is traced to a line of your profile |
| **RAG** | **Built.** Profile chunks embedded by Voyage (`voyage-4-lite`) and searched by exact cosine in the server, used for near-miss hints |
| **Resume** | **Built.** One LaTeX template rendered from your profile; `.tex` and PDF download; a tailored `.tex` per job using only the keywords you ticked |
| **Chrome extension** (`app/extension`) | **Built.** Fills Workday, Greenhouse, Lever and LinkedIn Easy Apply forms, highlights every field it touched, attaches the tailored resume, and captures any career page into a job. A field it cannot answer may get a stored answer as a suggestion, which you accept or ignore |
| **Agents** | **Three built:** job search, follow-ups, company research for interview prep |
| **MCP server** | **Built.** Eleven read-only tools over your own data, for Claude Code |
| **Daily schedule** | **Not built.** You start every run yourself (`P3-07`) |
| **Evaluation** | **Runner built; model cost measured, accuracy not.** A labelled set of real postings was left out (roadmap Phase 10) |
| **Not yet tried on real data** | Agent search, a full run with Open search on, interview prep, and attaching the tailored resume on a live form |
| **Tests** | 881 in `ai/`, 490 in `server/`, 597 in `app/web`, 285 in `app/extension`, all passing |

---

## Features

**Working today**

- 🔍 **Career-page discovery** — pulls postings straight from Workday, Oracle, Greenhouse, Lever, SuccessFactors, Zwayam, Avature, BeeSite and Atlassian career sites, and sites with a job sitemap, filtered by your
  saved target roles, skills and locations before anything is written. robots.txt is checked on
  every request
- 📥 **One-click capture** — the extension saves the page you are looking at; the AI tier reads it
  into a job, refusing any title, company or figure that is not on the page
- 🎯 **Match scoring with evidence** — requirements extracted from the posting, compared against
  your profile, each "present" backed by a quote from it. Risk flags (seniority, years, location)
  are shown, never selectable
- 💡 **Near-miss hints** — when the posting says "agentic orchestration" and your profile says
  "LangGraph multi-agent pipeline", the keyword stays Missing but you are told you may already have it
- ✅ **Keyword selection** — nothing is pre-checked. Only what you tick can reach the resume, and the
  server refuses a resume built on anything else
- 📄 **Tailored resume** — the model only decides *where* a ticked keyword goes; a rewrite that adds
  any word beyond the keyword and plain connectives is declined. `.tex` and PDF download
- 🧩 **Form autofill** — fills known fields from your profile and answer bank, outlines every filled
  field green and every unanswered one amber, and never submits. On a tailored job, skills and role
  descriptions come from that job's resume
- 📊 **Pipeline** — Kanban board, shortlist, Applications and Insights screens, per account
- 🤖 **Agent search** — when your targets find too few jobs, the local model tries the other titles
  companies use, up to four searches
- ✉️ **Follow-up drafts** — for applications that have gone quiet, a message to copy and send
  yourself. The app has no way to send it
- 🎤 **Interview prep** — questions with answers for one round at a time, built when you ask and
  deleted when you mark it complete. Technical and design questions come from published GitHub
  lists where one covers the skill, or from web pages when you set a Tavily key, with a link to
  the source. Questions candidates reported at that company are added too, from a GitHub list and
  from Glassdoor. The local model writes the rest unchecked, so verify them

**Planned** — see the [roadmap](05-Roadmap-Backlog.md): a daily schedule, a measured
evaluation baseline, and the career sites still missing from the company list (Zwayam, Avature,
Eightfold and a few single-company sites). Indeed, Google search, Naukri and Google Sheets sync were
dropped.

---

## Architecture

Four processes and one database:

```
   app/web (:3000)            app/extension
        │      │                    │      │
        │      └─────── HTTP ───────┼──────┼──▶  ai (:8001)
        │                           │      │      tailoring · interview prep · capture · answers
        │                           │      │           │ Redis
        │                           │      │           ▼
        │                           │      │      Taskiq worker
        │                           │      │      discovery · process · analysis
        │                           │      │      scoring · follow-up drafts
        └──────────── HTTP ─────────┴──────┴──▶  server (:8000)  ──▶  MongoDB
                                                    ▲                (any MongoDB)
                         ai and the worker ── HTTP ─┘
```

| Service | Runs | Owns |
|---|---|---|
| `app/web` | Next.js dashboard | nothing — a pure client |
| `server` | FastAPI REST API | **the database** — every collection |
| `ai` | FastAPI server: starts runs, streams their progress, answers the quick AI requests | no database; no login of its own |
| `ai` worker | Taskiq over Redis: does the background runs | same as `ai` |

- **`server` is the only process with a database connection.** `ai` reads and writes everything
  through `server`'s REST API (`ai/mcp_servers/jobpilot_api/client.py`), acting with the signed-in
  user's forwarded token. It holds no database URI; its only secrets are the Voyage key and an optional Tavily key.
- **One store.** Structural data, job-description text and profile chunks with their vectors all
  live in one MongoDB database, and any MongoDB will do. Vector search is an exact cosine over
  one user's chunks, computed in the server, so it needs no search index and no hosted cluster.
  *This replaced the Atlas `$vectorSearch` indexes on 2026-11-18 (roadmap Phase 13).*
- **The tiers never import each other.** They talk over HTTP only.
- **Background runs stream.** `POST /api/runs/{discovery|enrichment|analysis|scoring|followup}/start`
  begins a run, one of each kind at a time; `GET …/events` streams its progress as server-sent events, replaying from the start so a
  late page can join.

### How a job flows through it

```
discovery (job feeds) ────┐
capture (extension)  ─────┴─▶ job + description ─▶ analyze: details · tech stack
                                                         │
                                                         ▼
                              score: brief × skill inventory ─▶ Present / Missing / risks
                                                         │
                                                         ▼
                              ⚠ you tick keywords ─▶ tailor .tex ─▶ ⚠ you review ─▶ extension fills
                                                                                    ─▶ ⚠ you submit
```

---

## What leaves your machine

| | Where it goes |
|---|---|
| Every LLM call — parsing, extraction, scoring, tailoring | **local Ollama** by default (`LLM_BASE_URL`) |
| Text sent to be embedded: profile chunks, requirement labels, screening questions (never answers), resume bullets | **Voyage's API** (`api.voyageai.com`) |
| Your data at rest | the MongoDB that `MONGODB_URI` names — this machine by default |
| Career-page requests, including the titles and skills **Agent search** picks | the companies' own public job feeds |
| Open search's monthly look for companies: the public address lists of Workday and Greenhouse, the same for everyone | **Common Crawl** (nothing about you is sent) |
| Company research for an interview pack: the company's name, as a page title | **Wikipedia** |
| Published interview questions: whole lists, the same ones for every job, fetched at most once a week | **GitHub** (nothing about you or the job is sent) |
| Interview questions for a skill those lists do not cover: the skill's name; and questions candidates reported on Glassdoor: the company's name. Only if you set `TAVILY_API_KEY` | **Tavily** web search |

Generation never leaves the machine: `LLM_BASE_URL` is refused at startup unless it is local.
Embedding text does — it goes to Voyage, from `ai/rag/embeddings.py` only. The guardrail suite
(`ai/tests/test_guardrails.py`) fails if a hosted model endpoint appears anywhere, or Voyage is
named outside that file and the AI tier's config.

---

## Tech Stack

| Layer | Choice |
|---|---|
| Generation | [Ollama](https://ollama.com/) over its OpenAI-compatible API, called through [LangChain](https://docs.langchain.com/) in `ai/config/llm.py`; default `qwen3.5:9b`. Every call is schema-constrained (`strict` JSON Schema) and validated with Pydantic |
| Embeddings | Voyage's hosted API through the `voyageai` SDK, `voyage-4-lite`, 1024 dimensions |
| Database | [MongoDB](https://www.mongodb.com/) via [Beanie](https://beanie-odm.dev/) 2 / pymongo async; any MongoDB, Community Server included |
| Backend | [FastAPI](https://fastapi.tiangolo.com/) ×2 (`server`, `ai`), Python 3.12, [uv](https://docs.astral.sh/uv/) |
| Auth | argon2 password hashes, JWT access + refresh tokens |
| Frontend | [Next.js](https://nextjs.org/) App Router (JavaScript), Redux, axios, Formik + Yup |
| UI | [Tailwind CSS](https://tailwindcss.com/) + [shadcn/ui](https://ui.shadcn.com/), one SCSS stylesheet |
| Scraping | `httpx` with a robots.txt-checking fetcher; `markdownify` for JDs |
| Resume | `{{TOKEN}}` substitution into the one `.tex` template; **pdflatex** for PDF |
| Extension | Chrome Manifest V3, TypeScript, esbuild, `turndown` |
| Queue | [Taskiq](https://taskiq-python.github.io/) over local Redis (`ai/config/broker.py`): the worker for every background run |
| MCP | FastMCP, a read-only server for Claude Code |

---

## Getting Started

### Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js 18+ and npm
- [Redis](https://redis.io/docs/latest/operate/oss_and_stack/install/) on this machine, on its
  default port (or set `REDIS_URL` in `ai/.env`) — the background-run queue
- MongoDB — [Community Server](https://www.mongodb.com/try/download/community) on this machine
  is enough
- [Ollama](https://ollama.com/download) with the chat model pulled:
  ```bash
  ollama pull qwen3.5:9b
  ```
  Set the model's context window (`num_ctx` in its Modelfile) to match `LLM_NUM_CTX`, default
  16384 — Ollama ignores a per-request size on its OpenAI endpoint
- A [Voyage](https://www.voyageai.com/) API key, as `VOYAGE_API_KEY` in `ai/.env`, for embeddings
- Google Chrome, for the extension
- *Optional:* `pdflatex`, for the `.pdf` download. Without it that button shows an install message
  and everything else works. On macOS:
  ```bash
  brew install --cask basictex
  sudo /Library/TeX/texbin/tlmgr update --self
  sudo /Library/TeX/texbin/tlmgr install fontawesome5 helvetic titlesec enumitem
  ```
  No restart is needed. Troubleshooting is in [docs/07](docs/07-PDF-Setup-macOS.md)

### Install (once)

Each tier has its own virtual environment. Deactivate any active venv first or `uv` installs into
it. Re-run `uv sync` / `npm install` only when `pyproject.toml` or `package.json` changes.

```bash
cd server && cp .env.example .env && uv sync     # set MONGODB_URI and JWT_SECRET in .env
cd ai && cp .env.example .env && uv sync         # set VOYAGE_API_KEY in .env
cd app/web && npm install
cd app/extension && npm install && npm run build
```

### Run (every day)

One terminal each. `server` and `ai` restart themselves when a `.py` file changes, like
`npm run dev` does for the dashboard.

```bash
# Terminal 1: server, start this first (http://127.0.0.1:8000/docs)
cd server && source .venv/bin/activate
python main.py

# Terminal 2: ai (http://127.0.0.1:8001/docs)
cd ai && source .venv/bin/activate
python main.py

# Terminal 3: the Taskiq worker
cd ai && source .venv/bin/activate
taskiq worker worker:broker --workers 1

# Terminal 4: dashboard (http://localhost:3000)
cd app/web && npm run dev
```

Keep the word `source`: running `.venv/bin/activate` on its own fails with "permission denied".
Run `deactivate` before switching a terminal to the other tier.

Terminal 3 is the worker. Discovery, Analyze, Refresh (scoring), Process and Draft follow-ups all run in
it, outside the `ai` API, so a reload of `ai` leaves a run going. The worker does not reload
itself: restart it after changing agent code. With no worker running, a run fails after 30
seconds with a message saying so.

Then load the extension: `chrome://extensions` → **Developer mode** → **Load unpacked** →
`app/extension/dist`, and sign in from its popup.

### One-time data setup

```bash
cd server
.venv/bin/python seed_career_sources.py    # the 307 companies; adds only new names
.venv/bin/python import_templates.py       # the resume template; re-run after editing it
```

Open the dashboard, sign up (signup signs you in), and fill in **My Details** — that profile is
what every score and every tailored resume is built from.

### Back up and restore

Your data lives only in your own MongoDB, so take a backup now and then:

```bash
cd server
.venv/bin/python backup.py                                   # writes backup/jobpilot-<time>.zip
.venv/bin/python backup.py --restore ../backup/FILE.zip      # dry run: lists what it would replace
.venv/bin/python backup.py --restore ../backup/FILE.zip --apply
```

A restore replaces each collection in the file and leaves the rest alone. `backup/` is
git-ignored.

---

## Configuration

Values below are the defaults in code; an absent `.env` boots against them.

**`server/.env`**

| Key | Default | |
|---|---|---|
| `MONGODB_URI` | `mongodb://127.0.0.1:27017` | any MongoDB |
| `MONGODB_DB_NAME` | `jobpilot` | |
| `JWT_SECRET` | — | **required**, at least 32 bytes; the server refuses to start without one. `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_TTL_MINUTES` / `JWT_REFRESH_TTL_DAYS` / `JWT_RUN_TTL_HOURS` | 60 / 30 / 8 | the run token lets a background run outlive the login token |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | keep loopback |
| `PDFLATEX_BIN` / `PDFLATEX_TIMEOUT_SECONDS` | `pdflatex` | |
| `LOG_LEVEL` | | |

**`ai/.env`**

| Key | Default | |
|---|---|---|
| `JOBPILOT_API_URL` | `http://127.0.0.1:8000/api` | the server |
| `AI_HOST` / `AI_PORT` | `127.0.0.1` / `8001` | |
| `LLM_BASE_URL` | `http://localhost:11434/v1` | Ollama's OpenAI-compatible endpoint |
| `LLM_MODEL` | `qwen3.5:9b` | |
| `LLM_NUM_CTX` | `16384` | must match the model's `num_ctx` |
| `LLM_DISABLE_THINKING` | off | turn on for Qwen3-family models |
| `LLM_TIMEOUT` / `LLM_ATTEMPTS` | `240` / `3` | seconds per call, raised for long replies; one try plus two schema-repair retries |
| `MATCH_LLM_*`, `BRIEF_LLM_*`, `INVENTORY_LLM_*` | fall back to `LLM_*` | give scoring, posting briefs or the skill inventory their own model |
| `VOYAGE_API_KEY` | — | required for analysis, scoring, answer suggestions and cuts |
| `TAVILY_API_KEY` | — | optional: searches the web for interview questions on skills the GitHub lists do not cover, and for questions reported on Glassdoor at the company; one credit per skill and per company per week. Without it the local model writes the uncovered skills |
| `VOYAGE_EMBED_MODEL` / `VOYAGE_EMBED_DIMS` | `voyage-4-lite` / `1024` | a reply of another size is refused. Changing the model re-embeds the profile on the next run |
| `EMBED_TIMEOUT` / `EMBED_ATTEMPTS` | `120` / `3` | total tries; only rate limits, a busy service and timeouts are retried |
| `NEAR_MISS_THRESHOLD` | `0.45` | read on `voyage-4-lite`; `python -m rag.embeddings` prints a reading. Re-measure if the model changes |
| `ANSWER_MATCH_THRESHOLD` | `0.35` | read on `voyage-4-lite`; a recall filter, the model makes the pick |
| `SCORING_MAX_JOBS` | `50` | how many jobs one scoring run takes |
| `SCRAPE_*` | | User-Agent, per-host concurrency, page caps, fallback filters |
| `TAILORED_DIR` | | where tailored `.tex` files are written |

**`app/web/.env.local`**

```bash
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api
NEXT_PUBLIC_AI_URL=http://127.0.0.1:8001/api
```

> Changing `VOYAGE_EMBED_MODEL` invalidates every stored vector, and the code handles it: each chunk
> records the model that embedded it, a search only looks at chunks from its own model, and the
> next scoring run embeds the rest again. `NEAR_MISS_THRESHOLD` does not carry over — measure it
> for the new model.

---

## Usage

1. **My Details** — enter your experience, skills, education and certifications. Saving re-cuts
   your profile into retrieval chunks.
2. **Settings** — save your target roles, skills and locations, and **Run discovery**
   (optionally "up to N new"). If it finds too little, press **Agent search**. The companies it reads
   are on the **Companies** page: add one by pasting its careers address, test it, edit it,
   or switch it off.
3. **Capture** — on any other career page, open the extension popup and press **Capture**.
4. **Analyze / Refresh** — scores every unscored job; progress appears as toasts.
5. **Job details → Keywords** — review Present, Missing and risk flags; tick the Missing keywords
   you can honestly claim. Nothing is ticked for you.
6. **Preview** — review the tailored `.tex` diff, download `.tex` or PDF.
7. **Apply** — open the application in Chrome, press **Fill this form**, answer anything outlined
   amber, check the attached resume, and submit it yourself. If the page refuses the file, attach it
   by hand.
8. **Pipeline / Applications / Insights** — track where each application stands. When one has gone
   quiet, **Draft follow-ups** writes a message; send it from your own mail, then press **I sent it**.
9. **Interview Prep** — open it from a staged or later application, pick the tab for your round and
   prepare it. **Mark as complete** deletes the questions.

### Your data in Claude Code (MCP)

`ai/mcp_servers/jobpilot_api/server.py` is an MCP server over your own jobs, matches,
applications and resumes, with eleven tools: `job_search`, `job_get`, `match_get`, `shortlist`,
`applications`, `status`, `profile_get`, `templates_list`, `resume_render`, `resume_get` and
`resume_pdf`. It signs in with a **personal access token**: read-only, revocable, and shown only
once, so no tool can change your JobPilot data. `resume_pdf` saves the compiled PDF under
`~/Downloads/jobpilot` (set `JOBPILOT_PDF_DIR` to change it) and returns the path.

1. In the dashboard, open **Settings → API tokens → New token**, name it, and copy the token.
   It is shown only once.
2. Export it in the shell you start Claude Code from: `export JOBPILOT_PAT=jp_pat_…`
3. Start Claude Code in the repo root. The project's `.mcp.json` registers the `jobpilot` server;
   approve it when asked, and check it with `/mcp`.

Revoke a token from the same panel. Its next call fails with 401.

---

## Project Structure

```
job-search/
├── app/
│   ├── web/src/
│   │   ├── app/            App Router — routes and screens, incl. login/ signup/ jobs/[id]/{keywords,preview,interview}
│   │   ├── component/      app components + ui/ primitives
│   │   ├── layout/         AppShell · Sidebar · Topbar
│   │   ├── services/       one file per API resource; screens import "@/services"
│   │   ├── lib/            the axios instances and ApiError
│   │   ├── hooks/ util/ routes/ store/
│   │   └── style/          globals.scss — the only stylesheet
│   └── extension/src/
│       ├── content.ts  background.ts  popup/       thin entrypoints
│       ├── features/       fieldFill · ats (workday, greenhouse, lever, linkedin) · capture
│       │                   · jobContext · answerBank · panel
│       └── shared/
│
├── server/                 REST API — the only process with a database connection
│   ├── main.py             mounts each module's router, CORS, error handler
│   ├── modules/<name>/     __init__ (public interface) · router · service · models
│   │                       account · profile · preference · template · resume · resume_chunk
│   │                       tailored_profile
│   │                       skill_inventory · job · job_description · career_source · match
│   │                       application · llm_usage · progress · step · status · error_log
│   ├── config/             settings, database, auth deps
│   ├── seed_career_sources.py  import_templates.py  backup.py   run by hand
│   └── tests/
│
├── ai/                     the AI tier — no database, no credentials
│   ├── main.py             mounts each api module at /api/{PREFIX}
│   ├── api/                discovery · enrichment · analysis · scoring · followup · tailoring
│   │                       interview · capture · answers · companies · settings
│   ├── worker.py           the Taskiq worker's entrypoint
│   ├── agents/             discovery · followup · research (the model picks the next step)
│   │                       parsing · analysis · matching · inventory · tailoring · cuts · interview
│   │                       answers · evidence · gates · cleaning · question_bank (published lists)
│   ├── rag/                embeddings (Voyage) · indexing · retrieval
│   ├── sources/            career-page scraping: http (robots-checked fetcher) · base · run · expiry · detect
│   │                       feed · jobpage · workday · oracle · greenhouse · lever · sitemap · successfactors · zwayam · avature · beesite · atlassian
│   ├── mcp_servers/jobpilot_api/   HTTP client for the server's API, and the read-only MCP server
│   ├── config/             llm (the one LLM client and its roles) · errors · paths · error_log
│   └── tests/
│
├── templates/              resume.tex, the one resume design, with {{TOKEN}} placeholders
├── docs/                   06, 10 data model · 07 PDF setup · 08 career pages · 09 diagrams · 11 Windows
└── 01-PRD … 05-Roadmap     planning documents
```

---

## Tests

```bash
cd server && .venv/bin/python -m pytest      # 490 tests, against a throwaway jobpilot_test database
cd ai && .venv/bin/python -m pytest          # 948 tests, model and API faked
cd ai && .venv/bin/python -m pytest -m llm   # 7 tests against the real local model
cd app/web && npm test                       # 601 tests
cd app/extension && npm test                 # 285 tests
cd app/extension && npm run typecheck
```

The server suite needs a running local `mongod`. `ai/tests/test_guardrails.py` scans every tier's
source for the invariants: no hosted LLM endpoint, secrets server-side only, loopback binds, no
form submission anywhere in the extension, and no imports across tiers or module internals.

---

## Documentation

| Doc | Contents |
|---|---|
| [01 — Product Requirements](01-PRD-Product-Requirements-Document.md) | Vision, problem, goals, scope, success metrics |
| [02 — Software Requirements](02-SRS-Software-Requirements-Specification.md) | Functional and non-functional requirements |
| [03 — Architecture & System Design](03-Architecture-System-Design.md) | Component design, data architecture, sequence flows |
| [04 — UI/UX Wireframes & User Flows](04-UIUX-Wireframes-User-Flows.md) | Screens and end-to-end flows |
| [05 — Roadmap](05-Roadmap-Backlog.md) | Eighteen phases — every task, its id and its status |
| [06 — Data Model / ER](docs/06-Data-Model-ER.md) | ER diagram, every collection's fields and indexes |
| [07 — PDF Setup (macOS)](docs/07-PDF-Setup-macOS.md) | Installing pdflatex for the `.pdf` download |
| [08 — Career-page scraping](docs/08-Career-Page-Scraping.md) | How postings are pulled from career pages, and the registry of 119 companies by platform |
| [09 — System design diagrams](docs/09-System-Design-Diagrams.html) | Architecture, feature map and every flow, interactive. Open it in a browser |
| [10 — Data model, interactive](docs/10-Data-Model-ER.html) | The same data model as 06, to filter and zoom |
| [11 — Local setup (Windows)](docs/11-Local-Setup-Windows.md) | This setup on Windows |

> **The planning documents (01–04) predate several decisions** and are wrong on them:
> authentication was built (PRD §4 and SRS §42 rule it out); PDF compilation was built (SRS FR-4.4
> says `.tex` only); there is one database rather than a local-plus-Atlas split; agents reach data
> through `server`'s REST API rather than the MongoDB MCP Server (SRS FR-8.1); templating is
> `{{TOKEN}}` substitution, not Jinja2.

---

## Roadmap

**Make the whole application work end to end first, then make it intelligent.** Every task, its id
and its status live in one place — **[05-Roadmap-Backlog.md](05-Roadmap-Backlog.md)** — and are not
copied here, because a copy is a second roadmap that goes stale.

| Phase | Delivers | State |
|---|---|---|
| 1 | Sign in, and the profile everything hangs off | ✅ |
| 2 | A resume built from that profile, downloadable | ✅ |
| 3 | Real jobs in the system, searchable and shortlistable | 🚧 only the daily schedule is open |
| 4 | Tracking what you applied to, and the preferences driving it | ✅ |
| 5 | A resume rectified against a specific job | ✅ |
| 6 | Retrieval over your own resume | ✅ |
| 7 | A read-only MCP server for Claude Code | ✅ |
| 8 | LangGraph agents under a supervisor, with approval interrupts | ⛔ left out; the job search agent is a plain loop |
| 9 | Form autofill in your own browser session | ✅ |
| 10 | Evaluation, budget and guardrail tests | 🚧 built; the baseline run is open, accuracy is not measured |
| 11 | What only real daily use reveals | 🚧 follow-up drafts built; the rest needs daily use |
| 12 | Postings pulled straight from company career pages, in eleven stages | 🚧 six kinds of site built; 8 listed companies pending |
| 13 | A local, open-source stack | 🚧 built, not measured |
| 14 | Every model call inside a fixed budget | 🚧 built; cost measured, accuracy not |
| 15 | Features a new tester needs | ✅ |
| 16 | Ready for a few people, each on their own machine | ✅ |
| 17 | Filters before the match; resume checks, outcomes and agents after it | 🚧 built; interview prep not yet run on a real job |
| 18 | Saved step records and live progress | ✅ |

---

## Design Principles

- **No fabrication.** Only keywords you explicitly tick reach the tailored resume, and the server
  refuses anything else. Every model answer that quotes a source is checked against that source
  before it is used; retrieval finds what you already have and is never permission to claim more.
- **No auto-submit.** The extension fills and highlights. It has no code path that submits a form,
  clicks a submit control or dispatches a submit event.
- **A human at every consequential step.** Keyword selection and application review are gates you
  answer, not steps that run past you.
- **Generation is local.** Every LLM call goes to Ollama by default, on open-weights models. Text
  to be embedded goes to Voyage — see [What leaves your machine](#what-leaves-your-machine).
- **Localhost only.** `server` and `ai` bind `127.0.0.1`; CORS admits the dashboard and the
  extension.
- **One database, one owner.** Only `server` connects to MongoDB; `ai` holds no URI and works
  through the API with your forwarded token.
- **Real browser session for applying.** The extension works inside your own logged-in session
  rather than an automated browser.
- **Single user, with real accounts.** Built for one person, but with argon2-hashed accounts and JWT
  sessions, and every record keyed to its owner.

## License

Personal project — no license granted for reuse. All rights reserved.
