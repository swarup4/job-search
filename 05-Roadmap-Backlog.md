# Project Roadmap

| | |
|---|---|
| **Product** | JobPilot — Agentic AI Job Search Platform |
| **Owner** | Swarup Saha |
| **Status** | v2.2 — **the one roadmap.** Eighteen phases, application first then agents. The full path works: find, score, tailor, autofill, track. Generation is local; embeddings use Voyage. Open: measuring, more job sources, the daily schedule |
| **Updated** | 2026-12-27 — checked against the code: 6 tasks marked done, 25 closed as superseded or left out (17 more were closed, then reopened to cover the whole company list), stale notes on embeddings, the graph and the counts corrected. Earlier dates are on the tasks themselves |
| **Also** | [docs/08](docs/08-Career-Page-Scraping.md) is the company registry behind Phase 12 — reference data, not a plan |

---

## 1. The approach

**Make the whole application work end to end first, then make it intelligent.** Phases 1–4 build a
product a person can use by hand. Phase 5 adds the first LLM, called straight from the API. Phases
6–11 turn that into the agentic system: retrieval, tools, agents, the extension, and the evals that
prove it behaves. Phase 12 pulls postings from career pages. Phases 13–16 came later: run on a
local open-source stack, fit every model call into a budget, add the features a new tester needs,
then make it ready for a few people to run on their own machines. Phase 17 fills in what surrounds the match: filters before
it, resume checks after it, and outcomes once you have applied. Phase 18 saves the state of every AI step.

The order is deliberate. An agent writing into a half-built app cannot be judged, and a broken
pipeline is far harder to debug with an LLM in the middle of it — so the plumbing is finished before
anything starts reasoning. **Phase numbers are not the order of work** — see the next section.

### Order of work

What is open, in the order to do it (2026-12-27). Everything else open sits in its phase.

1. **Use it for real** (`P11-01`), and fix what breaks. Not yet run on real data: the job search
   agent (`P8-01`), interview prep (`P17-20`, `P17-21`), and the extension's tailored resume on a
   live form (`P9-05`).
2. **Measure the cost** (Phase 10). `P10-11` score about 50 real postings for a baseline of tokens
   and time per step. Accuracy is not measured: the labelled set (`P10-02`) and the near-miss
   measurement (`P10-10`) were left out on 2026-12-29.
3. **Cover the whole company list** (Phase 12, decided 2026-12-27). The Companies page
   (`P12-48`, `P12-38`, `P12-49`, `P12-39`, `P12-50`, `P12-51`) is built. Next are the platforms left
   in [the eleven stages](#the-eleven-stages), for the 8 companies still pending.
4. **The daily run** (`P3-07`): discovery and follow-up drafts on a schedule.

### Decisions that shape the AI work

- **D1 Local only** (changed 2026-12-10). The app runs on the user's own machine; there is no
  server.
- **D2 The privacy promise stands as it is for now.** Each person's data stays on their own
  machine, so no policy work is planned. *Since 2026-12-12 Voyage receives profile chunks,
  requirement labels, screening questions and resume bullets; the README lists all that leaves.*
- **D3 At most five people** (changed 2026-12-10), each running their own copy locally and
  creating their own account through signup. No invites, no billing, no public Chrome Web Store
  listing.
- **D4 LangGraph stays, kept small.** *(Dropped 2026-12-27; see D8.)* A fixed pipeline graph with two approval interrupts
  (Phase 8), built to a context budget: adding it must not make any model call larger.
- **D5 No chat for now** (2026-11-16). The resume chat, its router, tools a model would choose
  from, and reranking are parked (§23). Nothing else depended on them. *Reopened 2026-12-27 for
  three small bounded loops only: job search, follow-up drafts and company research.*
- **D6 Open source only**, because this is a community project (2026-11-16). Generation and
  embeddings run on Ollama with open-weights models; no hosted model or paid API. *Changed
  2026-12-12 for embeddings, which use Voyage's hosted API. Generation stays local and open.
  Tavily web search is optional, off without a key.*
- **D7 No Atlas cluster** (2026-11-16). Vector search is plain code in the server, so any MongoDB
  works.
- **D8 Phase 8 is optional** (2026-11-29). The app works end to end without a graph, and the
  reference framework (`ai-job-search`) shows the value is in features, not orchestration.
  Taken up only as a portfolio piece. *Left out 2026-12-27, `P8-05` with it.*

### Open decisions

1. ~~**The generation model.** The default is `qwen3.5:9b`. It must be open-weights under a licence
   D6 accepts, honour a strict JSON schema, and fit the machine's memory. Every score and baseline
   is tied to it, so settle it before `P10-11`.~~ *Settled 2026-12-02: `qwen3.5:9b` stays. The
   `P10-11` baseline is taken on it.*
2. ~~**MongoDB's licence.**~~ *Settled 2026-12-10: not a concern. The app has one user, so
   SSPL's terms never apply; MongoDB stays.*
3. ~~**A `LICENSE` file** for the repository.~~ *Dropped 2026-12-10 with its task: the app has
   one user and is not distributed.*
4. ~~**Personal data in the repository** (`P16-01`): before Phase 16, or now?~~ *Settled
   2026-12-10: now. The repository is public and the other users clone it.*
5. ~~**Whether the `latex` MCP server (`P7-02`) is still wanted.**~~ *Settled 2026-11-28: yes,
   for Claude Code, as four tools on `jobpilot` rather than a server of its own. The graph
   (Phase 8) still calls the server's render and compile directly.*

| Phase | Name | Delivers | State |
|---|---|---|---|
| [1](#2-phase-1--authentication--profile) | Authentication & Profile | Sign in, and the profile everything hangs off | ✅ done |
| [2](#3-phase-2--resume-generation--download) | Resume generation & download | A resume built from that profile, downloadable | ✅ done; `.tex` and PDF both download |
| [3](#4-phase-3--job-scraping-search--shortlist) | Job scraping, search & shortlist | Real jobs in the system, searchable and shortlistable | 🚧 capture, analysis, Search, Shortlist and Job details live; the daily schedule open |
| [4](#5-phase-4--applications--settings) | Applications & Settings | Tracking what you applied to, and the preferences driving it | ✅ done |
| [5](#6-phase-5--llm-integration--resume-rectification) | LLM integration & resume rectification | A resume rectified against a specific job | ✅ done; generation on a local Ollama model since 2026-11-18 |
| [6](#7-phase-6--rag--retrieval) | RAG & retrieval | Retrieval over your own resume | ✅ done; exact cosine in the server, Voyage embeddings, no reranker |
| [7](#8-phase-7--mcp-tool-servers) | MCP tool servers | The tool servers agents reach the world through | ✅ done; `jobpilot_api` MCP server with resume tools, personal tokens and their Settings panel |
| [8](#9-phase-8--agents--orchestration) | Agents & orchestration | A fixed LangGraph pipeline with approval interrupts | ⛔ graph left out; a job search agent exists as a plain loop, not yet run on real boards |
| [9](#10-phase-9--application-agent--chrome-extension) | Application agent & Chrome extension | Form autofill in your own browser session | ✅ fills, attaches the tailored resume and captures; the application agent is on hold |
| [10](#11-phase-10--eval-guardrails--observability) | Eval, guardrails & observability | Evaluation runner, budget tests, guardrail tests | 🚧 runner and budget tests built; CI green; the baseline run is open, labelled accuracy left out |
| [11](#12-phase-11--daily-use--polish) | Daily use & polish | What only real daily use reveals | 🚧 follow-up drafts built; the rest needs daily use |
| [12](#13-phase-12--career-page-scraping) | Career-page scraping | Postings pulled straight from company career pages | 🚧 Workday live; Oracle, Greenhouse, Lever, SuccessFactors, the sitemap adapter and the Companies page built; 8 listed companies pending |
| [13](#14-phase-13--local-open-source-stack) | Local open-source stack | Everything on one machine, open-source parts only | 🚧 built; the near-miss threshold stays provisional (`P13-05`); embeddings moved to Voyage |
| [14](#15-phase-14--context-engineering) | Context engineering | Every model call within a fixed budget | 🚧 built; cost measured, accuracy not measured |
| [15](#16-phase-15--features-on-the-same-contract) | Features on the same contract | A growing answer bank | ✅ done 2026-12-10 |
| [16](#17-phase-16--a-few-local-users) | A few local users | The app ready for up to five people, each on their own machine | ✅ done 2026-12-10; the fresh-clone check not yet run |
| [17](#18-phase-17--before-and-after-the-match) | Before and after the match | Gates before scoring, resume checks before sending, outcomes after applying | 🚧 done, except that the interview prep page has not run on a real job |
| [18](#19-phase-18--step-records--live-progress) | Step records & live progress | A saved record of every AI step, pushed to the page | ✅ done 2026-12-07; runs moved to a Taskiq worker on 2026-12-23 |

**How to read a phase.** Each is split into **API**, **UI** and, where relevant, infrastructure and
guardrail tasks — so you can see at a glance that a phase's backend is done while its screens are
not, which is the usual state here.

| Mark | Meaning |
|---|---|
| ✅ | Built and manually exercised |
| 🟡 | Partial — some artefacts exist, story incomplete |
| ⬜ | Not started |
| ⛔ | Superseded or left out — will not be built as written |
| ⚪ | Optional — built only if its condition is met (see the phase) |

**Priority** (2026-11-29) is the colour *after* an open task's id; the mark *before* it is
its status. `🟡 P15-03 🟠` is a partly built task of high priority.

| Priority | Meaning |
|---|---|
| 🔴 | Do now — urgent and quick |
| 🟠 | Important — the product's core value; the next few weeks |
| 🟡 | Nice to have — when time allows |
| ⚪ | Optional — only if its condition comes up (Phase 8, Phase 16, paid or risky sources) |

A checked **UI** box means the screen is built; it does **not** mean it talks to the API. Where a
screen exists but still reads a JSON fixture, the wiring is listed as its own unchecked task.

Each task appears once, under the phase that delivers it, and carries an id: `P1-06` is the sixth
task of Phase 1, counting through that phase's **API**, **UI** and other sections in order.
Cross-cutting tasks (§20) use `CC-`. The id is for referring to a task in a commit message or a
conversation — nothing outside this document generates or validates them. A task moved here from
another plan keeps its old id beside the new one — *(was `OS-07`)* — so old commit messages still
trace.

**Add new tasks at the end of their section** rather than inserting them mid-list. Numbering is
positional, so an insert renumbers every task below it and any id you wrote down elsewhere goes
stale. The ids are intentionally coarse for the same reason: a phase, and a position in it.

---

## 2. Phase 1 — Authentication & Profile
✅ **done.** The account you sign in as, and the resume material hanging off it. Everything else in
the product is keyed by `userId`, so this comes first.

**API**
- ✅ `P1-01` `accounts` collection: argon2 password hashes, unique index on email
- ✅ `P1-02` Signup and login both issue a JWT; signup signs you straight in, no second call.
  Signup takes name, email and password and nothing else — role and picture are set
  later from My Details
- ✅ `P1-03` `account` module: signup, login, refresh, read one account, partial update
- ✅ `P1-04` Profile split into five collections keyed by `userId` — `profile`,
  `work_experience`, `education`, `skills`, `certifications`
- ✅ `P1-05` Name and email live on `accounts` only. The `profile` collection held a second
  copy of both; it now starts at `headline`, and the renderer reads the two off the
  account. Saving them is `PATCH /account/updateAccount`, same as `role`
- ✅ `P1-06` **Server-side enforcement.** Every endpoint outside signup/login/refresh requires a
  bearer token, and **no URL carries a user id any more** — one `verify_token` dependency
  reads it from the token and hands it to the route. Reading another user's data is not
  refused, it is unreachable: there is nowhere to name them
- ✅ `P1-07` **Every collection is keyed by `userId`** except `templates`, which is global:
  `jobs`, `job_descriptions`, `matches`, `resumes`, `applications` and `answer_bank` each carry
  the owning account, and every query filters on it. Another user's id reads as 404, never 403 —
  the caller has no business learning the row exists
- ✅ `P1-08` Dedup is per user. `jobs.dedup_hash` was globally unique, so the second person to
  find a posting would have been handed the first person's row; it is now unique per
  `(userId, dedup_hash)`. Same for `answer_bank.key`
- ✅ `P1-09` Retired the duplicate `user` module. It was dead weight and a liability — plaintext
  passwords, its own signup, and a `GET /api/user` that returned every row. The `users`
  collection is left in Mongo, simply no longer mapped
- ✅ `P1-10` Dropped `GET /api/account`, which listed every account to any caller. Nothing used it
- ✅ `P1-11` Token refresh and expiry. Access token keeps its 60-minute TTL and gains `typ`;
  a 30-day refresh token is spent and replaced on each `POST /account/refresh`, so a
  session in daily use never signs in again and an idle one still expires

**UI**
- ✅ `P1-12` Login and Signup screens, wired to `/api/account` for real
- ✅ `P1-13` Session in `sessionStorage`, mirrored into Redux, restored on refresh
- ✅ `P1-14` Route guard: every dashboard page redirects to `/login` without a session
- ✅ `P1-15` Bearer token attached to every API call; a 401 clears the session
- ✅ `P1-16` A 401 refreshes once and replays the call before giving up on the session —
  one refresh shared across the several calls a screen fires together
- ✅ `P1-17` My Details screen built, with Formik/Yup validation on every field
- ✅ `P1-18` **My Details is wired to the profile API.** The screen loads from
  `getAccount` plus the five profile endpoints on mount, and one Save persists all of it:
  name and role to `PATCH /account/updateAccount`, the rest to the profile endpoints,
  creating the profile row on first save. Entries added in the browser pick up their
  server ids from the response, so a second save updates instead of duplicating. Email is
  read-only — it is the login key. The retrieval panel beside it went live with `P6-07`

**Multi-account** — *found 2026-11-10 when the launch plan (doc 10) read the code for a second
tester; built in PR #58*
- ✅ `P1-19` *(was `MA-01`)* `matches` unique per `(userId, jobId)`. It was unique on `jobId`
  alone, while jobs are shared, so a second user's score for the same job was refused.
  *The old indexes were dropped from the live database 2026-12-27 and the script removed*
- ✅ `P1-20` *(was `MA-02`)* `resumes` unique per `(userId, jobId, version)`; both users started
  at version 1 and collided
- ✅ `P1-21` *(was `MA-03`)* Two-account tests: both score and tailor the same job, and neither
  sees the other's match, resume, chunks or inventory. *`server/tests/test_multi_account.py`,
  written, not run — `P13-06`*
  *2026-12-27: they pass, run with the server suite since `P13-06`*
- ✅ `P1-22` *(was `MA-04`)* The skill-inventory build lock is per profile, not one for every user

---

## 3. Phase 2 — Resume generation & download
✅ **done.** Turn the profile into a document you can send. No LLM in
this phase — it is templating, not intelligence.

**API**
- ✅ `P2-01` `templates` collection: `.tex` source, token list, preview path, archive flag
- ✅ `P2-02` Upload endpoint with token validation, rejecting templates nothing can fill
- ✅ `P2-03` Style inference from the `.tex` itself (contact, skills, experience, columns)
- ✅ `P2-04` Render the signed-in user's profile into a template: `GET /template/render/{templateId}`
- ✅ `P2-05` `template` module: upload, list, read source, update, preview image. *Upload, preview
  images and style inference (`P2-01`, `P2-02`, `P2-03`) removed 2026-12-27: there is one template,
  stored by `import_templates.py`*
- ⛔ `P2-06` Jinja2 wrapper over `base_resume.tex` (custom `\VAR{}`/`\BLOCK{}`
  delimiters). *Superseded: the `template` module renders `{{TOKEN}}` placeholders out of
  uploaded `.tex` files instead. There is no `jinja2` dependency, `base_resume.tex` carries
  no `\VAR{}` or `\BLOCK{}` markers — only comments describing them — and nothing reads it*
- ✅ `P2-07` Download the generated `.tex`. The Resume screen offers it straight from the render;
  `GET /template/download/{templateId}` serves the same source as a file, so a caller outside the
  browser does not have to unescape it out of JSON. *That endpoint, `getTemplate`, `updateTemplate`
  and the loop syntax removed 2026-12-27: nothing called them*
- ✅ `P2-08` **PDF compilation and download.** `GET /resume/base/pdf` compiles the *stored* `.tex`
  with pdflatex and returns `application/pdf` — stored rather than re-rendered, so the PDF is the
  document on screen. `modules/resume/compile.py` runs it in a temp dir with `-no-shell-escape`
  (a template is LaTeX the server runs), `-halt-on-error` and a 30s timeout, surfaces the real
  LaTeX error on failure, and answers 503 with an install hint where no TeX engine exists. Setup:
  `docs/07-PDF-Setup-macOS.md`. **This contradicts FR-4.4 and invariant 5, which still say `.tex`
  only — both now need amending**
- ✅ `P2-13` `base_resumes` collection — one default resume per user: the chosen template and
  the `.tex` it produced, stored verbatim. `GET`/`PUT /resume/base`

**UI**
- ✅ `P2-09` Resume Preview screen built: Preview / Diff / Source tabs
- ✅ `P2-10` Point the Resume Preview screen at a real render instead of `resume.json`.
  *2026-09-28:* the page reads `GET /api/resume/getResume/{jobId}` and a **Tailor resume**
  button calls `POST /api/tailoring/{jobId}` on the AI tier (`ai/api/tailoring.py`), which runs
  `agents/tailoring.tailor` in the request — one model call, no background run. Opening the page
  never tailors. The tailored `.tex` is now stored on the `resumes` row (`tex`), because `changes`
  are line numbers and Regenerate rewrites the base resume they would otherwise point into. A
  selection changed since the last run shows **Re-tailor**; no default resume answers 409 with
  a pointer to the Resume screen. The bottom button is **Go to Applications** — storing the
  resume already staged the row. `resume.json` deleted. 3 tests in `test_no_fabrication.py`,
  9 in `ai/tests/`
- ✅ `P2-11` Template picker in the dashboard — preview image per template, on the Resume screen.
  *Removed 2026-12-25: there is one template now, `templates/resume.tex`, after the user's own
  resume. `import_templates.py` stores it and archives every other. `/resume` shows the stored
  resume (`P2-16`'s screen) and creates it when there is none; `/resume/preview` is gone*
- ✅ `P2-14` **Resume screen** (`/resume`): pick a template, see your own details rendered into
  it, submit it as the default resume. The preview parses the rendered `.tex` in the browser
  (`util/texResume.js`), so the page and the stored document are the same string
- ✅ `P2-15` **`Template2_BoldHeaderBand` had two contact links hardcoded in its `.tex`**
  (your own LinkedIn and GitHub), printed after `{{CONTACT}}`. Every
  user rendering that template got them. *2026-11-16: removed from the file in `templates/`.
  2026-12-02: removed from the stored copy ("Bold Header Band") too — re-running
  `import_templates.py` would not have done it, since it skips a name already imported. The
  links were the only difference from the file; tokens and style unchanged. Rendered and
  compiled under `pdflatex`: the only links left are the ones in the user's own profile*
- ✅ `P2-16` **Resume review screen** (`/resume/preview`): where submitting lands. Shows the
  stored resume, and **Regenerate** re-renders the same template from My Details and saves it —
  the stored `.tex` is a snapshot and does not follow later profile edits
- ⛔ `P2-17` **Rectification chat panel** on the review screen — laid out, deliberately inert.
  The composer, the suggested prompts and Send are disabled behind the usual "not connected"
  footer; wiring it is adding the call, not rebuilding the panel. Needs the `ai` tier (Phase 5)
  *2026-12-27: superseded: the panel is gone from the screen, and the chat it was for is parked
  (D5)*

- ✅ `P2-18` **Blue label bars for the skills section.** Each My details skill group is one row:
  its name in the blue column, its items in the light one, exactly as stored. In
  `templates/resume.tex` (`\skillrow`) and in the preview. *Compiled 2026-12-27 under
  TeX Live 2026 and compared with the preview; that run also found the section headings had never
  compiled (`\MakeUppercase` was upper-casing the colour name)*

**Verification**
- ✅ `P2-12` **A rendered `.tex` compiles under a TeX engine.** Verified 2026-09-17 on BasicTeX /
  TeX Live 2026: **all six** templates rendered from a real `getProfile` payload through
  `service.render` and compiled with pdflatex, 70–78 KB each. Setup and the package list:
  `docs/07-PDF-Setup-macOS.md`. The unfilled `templates/Template*/` files still cannot compile
  directly, and never could: the `_` in `{{FULL_NAME}}` is math-mode-only, so `render` has to
  run first

**PDF compilation was promoted** from the v1 stretch list: "generate and download" is hollow if the
output is a `.tex` the reader cannot open. Closed 2026-09-17 with pdflatex. The TeX engine is an
external prerequisite rather than a dependency — absent, the endpoint answers 503 with an install
hint. **Invariant 5 and FR-4.4 still forbid this and need amending.**

---

## 4. Phase 3 — Job scraping, search & shortlist
🚧 **two sources work end to end, and the screens read them.** Get real jobs into the system so
the screens that already exist have something to work on. Extension capture with its parse into a
`Job`, and Workday career-page scraping started from Settings
([Phase 12](#13-phase-12--career-page-scraping)), both land — 419 jobs stored. Analyze, Search,
Shortlist and Job details all run on the API. The other sources and the scheduler are still open.

**API**
- ✅ `P3-01` `job` module: create with dedup-hash check, list by status, shortlist toggle.
  *Status and the shortlist left `jobs` on 2026-09-26 — see `P4-11`…`P4-20`*
- ⛔ `P3-02` Indeed MCP connector
  *Left out 2026-12-27: Capture covers a posting found there*
- ⛔ `P3-03` Google CSE / SerpAPI search
  *Left out 2026-12-27: paid, or closed to new customers*
- ✅ `P3-04` Dedup on content hash, unique per `(userId, dedupHash)`, checked on every create:
  sha256 over `source` + `refId` where the board gives one, else title + company + location.
  The JD prose left `jobs` in the 2026-09-19 split and can no longer be part of the seed
- ⛔ `P3-05` Adapt the `linkedin-hiring-scraper` skill as a tool
  *2026-12-27: left out (§23): scraping LinkedIn breaks its terms. LinkedIn jobs come in one page
  at a time through the extension's Capture*
- ⛔ `P3-06` Naukri and company career-page sources. *Career pages are [Phase 12](#13-phase-12--career-page-scraping)
  now; this task is Naukri only*
  *Left out 2026-12-27: Capture covers a posting found there*
- ⬜ `P3-07` 🟡 Scheduled daily run *(on `P3-27`, below)*
  *2026-12-27: the queue and the scheduler exist, but no task has a schedule yet. Discovery and
  follow-up drafts (`P11-05`) both wait on this, and so does a way to sign in with no browser
  open*
- ✅ `P3-08` **`job_description` module**, renamed from `capture` on 2026-09-19. The
  `job_descriptions` collection holds the page as markdown (`jdText`), the HTML the job page
  renders (`htmlString`) and the `embedding` behind search, plus `url`, `pageTitle`, `region`,
  `links`, `textLength`, `contentHash`, `status` and a nullable `jobId`. `POST`/`GET
  /job-description`, `GET /job-description/{id}`, and `link` / `status` / `embedding` writes.
  Dedup copies `P3-04` — sha256 over url + text, unique per `(userId, contentHash)` — and a
  repeat returns `duplicate: true` rather than 409, because recapturing an unchanged page is
  not an error
- ✅ `P3-09` **Parse a capture into a `Job`.** `ai/agents/parsing.py` reads the stored markdown,
  writes the listing with `source: career_page`, and links the two. The model proposes and the
  page decides: a title or company not present verbatim refuses the parse, a technology the page
  never names is dropped from `requirements`, an unfindable requisition id is dropped, and a page
  that is not one posting is marked `discarded` rather than written. 9 tests in `ai/tests/`
- ✅ `P3-10` **Analyze.** `ai/agents/analysis.py` runs three isolated steps per job (HTML
  conversion was dropped on 2026-09-26 — the job page renders the stored markdown itself).
  *Reshaped 2026-11-16 by Phase 14: the posting is cleaned and guarded first (`P14-04`,
  `P14-11`), read once into a brief that carries the four details (`P14-03`), checked against
  location, work mode and minimum-experience gates in code (`P14-12`), then compared. The JD
  embedding step is gone (`P14-06`). Two model calls per posting instead of four, none hosted.
  The description below is as first built:*
  experience / salary / work mode / job type
  from the text (kept only if stated verbatim or backed by a word in the posting, and never over
  a board-supplied value), the JD embedding (Voyage), and `rectify` — whose extracted labels are
  also stored as the description's `requirements`. `POST /api/runs/analysis/start` and `GET …/events` on the AI
  tier: chosen `jobIds` or the `newest` N jobs you have no match for (`GET /match/unscored`),
  max 50, one run at a time; the dashboard polls its status only while a run it started is
  going, never on page load. `JobUpdate` gained the four detail fields. Nothing is paid for
  twice — see `P3-25`. ~1 min and ~$0.001 per job. 15 tests
- ✅ `P3-11` **Country and cities from `location`, no LLM.** `modules/job/location.py`, run by
  `create_job` — on the server rather than the AI tier as first planned, so every writer
  (discovery, capture parse, manual create) gets it and the backfill needs no token. Countries
  are the full ISO 3166 list via `pycountry` — names, official and common names, and codes as a
  whole comma part — plus board spellings ISO lacks (USA, UK, England, UAE…); Georgia and Jersey
  are never read, being US states too. The last comma part is the country, else one named
  anywhere; `;`
  splits places; a known city is found anywhere in a place (Bangalore / Bangalore Area / `IN-KA-
  BENGALURU-…` → Bengaluru), otherwise only a plain `City, Region` pair gives one. A board's own
  country wins — Workday's now travels on `Posting.country`. `country` is the posting's primary
  one; a posting across two countries keeps every city. Unreadable stays `null` / `[]`.
  `server/backfill_job_locations.py`, dry-run by default: 416 India, 2 United States, 1 empty
  location. 39 tests in `server/tests/test_location.py` built from the real spellings, 2 in
  `ai/tests/`
- ✅ `P3-12` **Tech stack once per posting.** Analysis gained a `techStack` step: the same
  verbatim-checked extraction the match uses, now tagging each item `tech` / `qualification` /
  `practice`, with the `tech` ones written to `jobs.techStack`. The match is handed that
  extraction, so a run still pays for it once. `null` means not read yet and `[]` means the
  posting names no technology, so neither is paid for twice. Analysis is now per step: a job
  with a match but no stack gets only the extraction, from the **Tech stack** panel on Job
  details. The capture parser writes its verified stack to the job too, never over one already
  read. `job_descriptions.requirements` is removed and **not** copied across — the match had
  stored every requirement, qualifications included ("3 years LLM experience");
  `server/migrate_drop_description_requirements.py`, dry-run by default. 4 new tests in
  `ai/tests/`. *Corrected: this does not save a call for a second account — its match still
  extracts, because it needs each requirement's evidence, not only the tech labels*
- ✅ `P3-13` **Experience as numbers.** `experienceMin` / `experienceMax` parsed from the verbatim
  `experienceBand` ("11-15 years" → 11 / 15, "5+ years" → 5 / null), no LLM — so the saved
  `minExperience` preference can filter on it. *2026-11-16: `modules/job/experience.py`, written
  whenever the band is; `server/backfill_job_experience.py`, dry-run by default. 30 parser
  tests pass. The two tests that write a job were not run (no MongoDB); they run with the
  server suite in `P13-06`. The scoring gate reads the numbers (`P14-12`); Search does not
  filter on them yet — that is `P3-26`*
  *2026-12-27: the tests have run since `P13-06`; the Search filter is `P3-26`*
- ✅ `P3-14` **Analysis progress over SSE, not polling.** `GET /api/runs/analysis/events` on the
  AI tier streams `job_started`, `step_started`, `step`, `job_done` and `run_done` as they
  happen, replays the run's earlier events to a late stream, resumes from `Last-Event-ID`, and
  sends a keep-alive comment every 15s. The dashboard reads it with `fetch`, not `EventSource`,
  so the bearer token stays in a header rather than the URL. A single-job Analyze toasts every
  step — blue **info** as it starts (the info tone gained its own blue tokens), green or red as
  it ends, then the score; a batch toasts each job. Discovery moved to the same stream in `P3-17`.
  3 stream tests in `ai/tests/test_analysis.py`
- ✅ `P3-15` **A well-matched job scored 0.** The diff asked for one verbatim quote per
  requirement; the model stitched fragments of several lines together with its own
  `Project:` / `Skills:` labels, the stitched string was nowhere in the profile, and every
  true "present" fell back to Missing. `Verdict.evidence` is now a list of single-line quotes
  and any one verifying is enough. Checked on the real Visa JD: 0 of 14 present → 13 of 14.
  *Still open: the check proves a quote is real, not that it supports the claim*
- ✅ `P3-16` **One API to score every unscored job, on its own model.** `POST /api/runs/scoring/start` on
  the AI tier (`ai/api/scoring.py`): a background run, one job at a time, paging `GET
  /match/unscored` until nothing is left — jobs discovered mid-run included, jobs you already
  have a match for never touched, so keyword selections survive. A job that fails is tried
  once per run, not in a loop. Starting while your run is going returns that run (200), so a
  second Refresh means "show progress"; another account gets 409. Per job it runs
  `matching.score_job` — extraction, profile diff, risks — and fills `techStack` if missing.
  Progress streams from `GET /api/runs/scoring/events`; the SSE event log is now shared with analysis
  (`ai/api/events.py`). The match step's three model calls go to a separate `MATCH` endpoint
  in `config/llm.py` — `MATCH_LLM_BASE_URL` / `_MODEL` / `_API_KEY`, each falling back to
  `LLM_*` — so scoring can run locally while parsing, details and tailoring stay hosted;
  `Match.modelName` records which scored it. The header's **Refresh** starts it on any screen,
  toasts each job scored, and a job page showing that job reloads. 7 tests in
  `ai/tests/test_api_scoring.py`. *Untried on a real local model — it must honour
  `response_format` `json_schema` with `strict: true`.* *2026-11-18: every endpoint is local
  now (`P13-04`), so the split between a local `MATCH` model and hosted ones is gone; the
  `MATCH_` / `BRIEF_` / `INVENTORY_` overrides stay, all pointing at Ollama. A run scores only
  postings relevant to your saved roles and locations, capped by `SCORING_MAX_JOBS` (default
  50), and reports `remaining` (`P14-07`)*
- ✅ `P3-17` **Every background run in one place, and none polls.** Discovery, analysis and
  scoring each have two endpoints under `/api/runs/{discovery|analysis|scoring}` on the AI
  tier — `POST /start` (answering your run instead, while it is going; another account gets
  409) and `GET /events`. There is no status endpoint: the stream replays from
  `run_started`, which carries the run, and marks what happened before it opened as
  `replay`, so opening it *is* how a page finds your latest run (404 when there is none).
  Each handler is named for its run (Swagger: "Start Discovery", "Scoring Events") —
  replacing three URLs that all ended in `run` and read as identical rows in DevTools. Discovery moved from polling onto
  the shared SSE log (`run_started`, `company_done`, `run_done`) and toasts when it ends. The
  dashboard follows all three with one hook, `useRun(kind)` — start or join, stream, collect
  results, resume from the last event, join on page load — with `useAnalysis`, `useScoringRun` and the
  discovery context left holding only their own toasts; `usePolledRun` and seven
  kind-specific service calls are gone. 2 new tests in `ai/tests/test_api_discovery.py`
- ✅ `P3-18` **Enrich: read every posting into its fields, without a match.** Scrape, then
  Enrich, then Search: a scraped job had no tech stack, work mode or experience until someone
  Analyzed it, so Search could not filter on them. `POST /api/runs/enrichment/start`, `/stop`
  and `/events` on the AI tier run `analysis.enrich` — the brief, then the techStack and
  details steps — over every live job with `processed: false`
  (`GET /api/job/unenriched`, newest first), one at a time, no cap, until none is left or you
  press Stop (it ends after the job in hand). One BRIEF call per job and no match; Analyze
  later finds the brief stored and only runs the compare, so nothing is paid for twice. Jobs
  are shared, so a posting read once is read for every account. A job with no description
  fails, is reported, and stays unread. `jobs.processed` (default `false`) is set by the
  server on the first `techStack` write and never by a client; a processed job is skipped
  with no model call. `server/backfill_job_processed.py` marked the 2 jobs read before the
  field existed. **Unprocessed** (`/unprocessed`, in the sidebar) lists
  those jobs, 50 a page, each with a **Process** button: `{jobIds}` starts a run for just that
  job, and a click while your run is going queues the job into it, ahead of the rest. A row
  shows Queued → Processing → Processed with the tech stack and details read, or the error and
  Retry. **Process all** in the header (here and on Search) takes the rest, and widens a run of
  chosen jobs rather than starting a second. *2026-12-02: 15 run tests in
  `ai/tests/test_api_enrichment.py`, 3 agent tests in `test_analysis.py`, 9 in
  `server/tests/test_unenriched.py`.*

**UI**
- ✅ `P3-19` **Capture reads the page into a job straight away.** The extension's Capture stores
  the page (`POST /job-description`, as before — so a failed model call loses nothing and a
  repeat capture is caught before anything is paid for), then calls the AI tier's new `POST
  /api/capture/{descriptionId}`, which runs the `P3-09` parser: one model call for title,
  company, location, the tech stack and now **experience and salary**, every value checked
  against the page — the details through the same `verify_details` Analyze uses. The popup
  waits and shows `Saved: <title> at <company> — N technologies`, or why the page is not a
  posting. Analyze afterwards runs only **embedding and match**: its details step now skips
  when the job's tech stack is already read (both come from reading the posting), and the
  scoring run stopped filling the tech stack, so that stays exact. No schema change. The
  extension gained host permission for port 8001 (`JOBPILOT_AI_URL`, default
  `http://127.0.0.1:8001/api`) and the AI tier admits the extension origin. 6 tests.
  *2026-11-16: the parse call now returns the brief as well (`P14-03`, `PARSE_VERSION` 2), so a
  captured page costs one model call before the compare. Whether the larger schema lowers
  parse accuracy is unmeasured*
- ✅ `P3-20` Job Search screen built (multi-field search + facets)
- ✅ `P3-21` Shortlist / Match Review screen built
- ✅ `P3-22` Job Details screen built
- ✅ `P3-23` Wire all three screens off `search.json` and onto the API. *Job details, Shortlist
  and Search all read the API as of 2026-09-27.* **Search** is `POST /api/job/search` with a JSON
  body: `keywords` (a list — each must be a whole word, or its plural, in the description or the tech stack), `company`, `location` and
  `title` (case-insensitive contains, via one `like()` helper) and `postedWithin` — plain Mongo
  conditions joined with `$and`, paged 20, newest first. Each row joins the caller's own match
  (score, risk / present / missing counts) and application (shortlisted), after paging, so the
  screen makes one request. The page starts empty and runs only on Search or Enter; the submitted
  search lives in the URL, so Back from a job reruns it and the header's search box opens it.
  Keywords is a token input, like Settings' Target roles. Dropped from the design: the
  experience band (free text, cannot be bucketed honestly) and, on 2026-09-27, must-mention
  skill, job type, work mode, source and minimum match. The designed screen was kept at
  `/design/search` for comparison until the live page matched, then deleted on 2026-09-27.
  12 tests in `server/tests/test_search.py`
- ✅ `P3-24` Analyze on the Pipeline: an **Analyze N new jobs** button (10 per click) with
  progress. The board reloads when a run ends so the scores appear. It follows the run
  through `useRun`, like discovery and scoring (`P3-17`). *The per-card Analyze / Re-analyze / Retry actions went in
  `P3-25`, and a score no longer moves a job to Reviewed — only shortlisting does (`P4-13`)*
- ✅ `P3-25` Pipeline cards cleaned up (2026-09-26): no match ring until a job is scored — a 0
  meant "not started" and read as a bad match — and the per-card Analyze action removed.
  Analysis is always a click: **Analyze this job** on the job page, shown only while the job has
  no match (Re-analyze removed), or the header's **Analyze N new jobs** batch. *Opening a job
  started its analysis for a few hours on 2026-09-26; reverted the same day.* Nothing is paid for
  twice: a run skips a job you already have a match for, keeps a JD's existing embedding (the
  description read gained `hasEmbedding`), and skips the details LLM call when all four fields
  are known
- ✅ `P3-26` 🟡 Show and filter the `P3-11`…`P3-13` fields: tech stack chips and the country on
  Job details; country and tech-stack filters on Search, beside its existing `keywords`.
  *Job details shows the tech stack chips (the `P3-12` panel). 2026-12-02: Search filters on
  tech stack (every one must be a whole entry of the job's stack, ignoring case, with
  suggestions from `GET /api/job/technologies`) and work mode, and its header carries the
  `P3-18` Enrich button. The country on Job details and the country and experience filters
  are open. `P15-02` sits beside this: a gated match
  (`match.gate`) and a posting's lines addressed to an AI (`brief.flagged`) are stored and
  shown nowhere*
  *2026-12-27: gated matches and flagged lines are shown since Phase 17, and Search's location
  filter takes a country. Only the experience filter on Search and the country on Job details are
  open*
  *2026-12-28: both are built. Search takes your years and finds jobs whose stated range fits them; a
  job that states no figure is left out. The location filter now reads `country` too, not only the
  location text*

**Infrastructure**
- ✅ `P3-27` Redis + Taskiq for scheduling. `ai/config/broker.py` holds a Redis stream broker
  (`REDIS_URL`, default local) and a scheduler that reads each task's `schedule` label. Taskiq,
  not Celery, because Celery 5.7 still runs only sync tasks and every agent here is `async def`.
  No task is scheduled yet: the daily run is `P3-07`.
  *2026-12-23: Process (`P3-18`) runs in the Taskiq worker, with its run, queue, stop flag and
  progress in Redis, so reloading `ai` no longer ends it. A run whose worker stops
  heartbeating for 30s is marked failed rather than left `running`. Discovery, analysis and
  scoring followed the same day, on one shared store (`ai/api/runs.py`); `ai/worker.py` is
  the worker's entry*
  *2026-12-28: a task's message, which carries the login token, is deleted when the worker takes
  it, so a task is never delivered twice. Every key of a run has an expiry
  (`CONFIG["queue"]["expire_hours"]`), so Redis deletes what a dead worker leaves by itself*

**Sequence that matters:** one source working end to end beats four half-built connectors. The
Indeed connector plus content-hash dedup is the smallest thing that makes the three screens real.

**Capture is the cheapest first source.** `P3-08` needs no connector, no API key and no
scheduler — the user is already on the career page, and the browser is already authenticated to
it. It also sidesteps the `FR-1.4` robots.txt question entirely, because a human opening a page
they were invited to apply through is not a crawler. What it does *not* do is scale: it is one
page per click, which is why it complements `P3-02`/`P3-03` rather than replacing them.

**Markdown, not HTML.** Storing the converted text rather than the markup was a deliberate
narrowing: a posting is ~700 characters of markdown against ~1 MB of page, `jdText` is a text
field anyway, and markdown cannot express a `<style>` or a `<script>` so the exclusion needs no
filter to maintain. The cost is that it is **one-way** — the earlier design kept raw HTML so a
better extractor could be re-run over old rows, and that is no longer possible. A capture the
converter mangles is recaptured by hand. `region` and `textLength` exist to make that visible.

### Decisions (2026-09-28)

**What a posting says is extracted once, onto the posting.** Tech stack, country, cities and the
experience range belong to the listing, not to whoever analyzed it, so they live on the shared
`jobs` row — the ER diagram was updated first. The tech stack used to be a by-product of each
user's match, stored on the description, mixed with qualifications; it is now read once per
posting, technologies only, and Search can filter on the job itself. Location and experience are parsed, not generated: the
text already holds them, and a parser that answers `null` cannot invent a country.


---

## 5. Phase 4 — Applications & Settings
✅ **the pipeline is live and per-user.** The tracking half of the product, plus the preferences
that drive discovery. Where you stand with each job lives in your `applications` row, and the
Pipeline board, Shortlist, Applications screen and badges read it. Follow-up drafts and sheet
sync are still open.

**API**
- ✅ `P4-01` `application` module: stage, record fill, status transitions, answer bank
- ✅ `P4-02` **Rebuild a preferences store for Settings.** `profile.preferences` was removed
  on 2026-09-11, so target roles, locations, company preference and discovery schedule have
  nowhere to live. *Search targets built 2026-09-26: `preference` module, `GET`/`PUT
  /api/preference`, one per account — `roles`, `locations`, `workMode`, `minExperience`; an
  unsaved account reads back the defaults. Run discovery reads it at the start of each run and
  echoes the filters it used; roles and locations filter, work mode and experience are kept for
  matching. 7 tests. Company preference and the schedule are still open*
  *2026-12-27: company preference was dropped as not needed, and the schedule is `P3-07`, so
  nothing is left here*
- ⛔ `P4-03` Follow-up draft generation on an interval. *Superseded 2026-11-29: the same task as
  `P11-05`, which is where it is tracked*
- ⛔ `P4-04` Google Sheet sync
  *Left out 2026-12-27: the Applications screen is the tracker*
- ✅ `P4-11` **`applications` becomes the per-user pipeline record.** A row exists from the
  moment you shortlist: `status` gains `shortlisted` ahead of `staged`, `resumeId` / `texPath` /
  `stagedAt` stay empty until a resume exists, `shortlistedAt` is added, and `(userId, jobId)`
  is **unique**. *No `tailored` status after all: storing a resume stages the row in the same
  call, so nothing would ever sit in it — the Tailored column reads `staged`*
- ✅ `P4-12` Shortlist endpoints: `POST /application/shortlist/{jobId}` creates the row at
  `shortlisted` (a repeat returns the existing row); `DELETE /application/shortlist/{jobId}`
  deletes it while it is still only shortlisted with no resume, and sets `withdrawn` once work
  has started. A submitted application is refused with 409 — it leaves through its own status
  transition, not the bookmark. Re-shortlisting a withdrawn row brings it back
- ✅ `P4-13` Move every per-user write off `jobs`: `match/service.py` stops setting
  `status = reviewed` (a score alone moves nothing); `resume/service.py` no longer sets the job's
  status, and `stage` moves the user's one row to `staged` — creating it when the job was never
  shortlisted — rather than inserting a second. Re-tailoring after a submit stores the resume
  version and leaves the row on the `.tex` that was sent. "Analyze N new jobs" now takes the
  newest jobs you have no match for, from the new `GET /match/unscored`
- ✅ `P4-14` Remove `status` and `shortlisted` from `Job`, `JobUpdate` and `JobRead`; replace the
  `(status, discoveredAt)` index with `discoveredAt desc`; drop the `status` / `shortlisted`
  filters from `listJobs`. `P12-36`'s archiving gets its own listing field (`closedAt`) when built
- ✅ `P4-15` Board reads: `GET /application/counts` — per status for the signed-in user, plus
  `new` = jobs with no application of theirs; New lists `jobs` excluding the user's application
  `jobId`s (`GET /application/unstarted`); every other column lists applications by status,
  joined to their jobs by id. `GET /application` takes several `status` values, for Applied's
  `applied` + `viewed`
- ✅ `P4-16` Migration `server/migrate_pipeline_to_applications.py`, dry-run by default: an
  application for each job that is shortlisted, for the existing account, then `$unset` both
  fields from `jobs`, drop `jobs.status_1_discoveredAt_-1`, and rebuild `userId_1_jobId_1` as
  unique. `reviewed` is not migrated — analysis set it, not you. *Applied to Atlas 2026-09-26:
  419 jobs unset, the old jobs index dropped, `userId_1_jobId_1` rebuilt unique. It had to run
  before the server restarted on this code — `init_beanie` refused the index until it did*
- ✅ `P4-17` Tests: shortlisting creates one row and a repeat is a no-op; a second account still
  sees the job in New; unshortlist deletes vs withdraws; tailoring an unshortlisted job upserts
  its row at `staged`; a submitted row refuses unshortlist; scoring moves nothing; unscored
  lists jobs without a match. 12 new in `server/tests/test_board.py`
- ✅ `P4-22` **The Pipeline in one read.** `GET /application/board?limit=` returns the column
  totals, the unscored count and each column's first cards, every card joined to its job and
  your match (score, review state, first risk) by `$lookup` — one aggregation per column, run
  together. `GET /application/board/{column}?skip=` pages one column for **Show more**. The
  screen went from ~31 requests on load (7 listings, 5 summary calls, a `getJob` per card) to
  one. 4 tests
- ✅ `P4-23` **The Shortlist in one read.** `GET /application/shortlist` — your shortlisted jobs,
  newest first, each with its listing and match counts joined — replacing a listing, a
  `getJob` per job and a summaries call (N + 2 requests). Job details went the same way:
  `getJobDetails` joins your match and application (3 requests → 1). 6 tests
- ✅ `P4-24` **One status API: `GET /api/status`.** Every number the dashboard shows outside a
  page's own list, in one read — `badges` (keyword choices waiting and the oldest one's job,
  shortlisted, staged, and the Applications badge's `pending`), `pipeline` (column totals),
  `jobs` (total, unscored, analyzed), `discovery` (the last run, summed from what each career
  source stored — so it survives an AI tier restart), `profile` (index counts, whether a
  default resume exists) and `serverTime`. A `status` module owning no collection reads each
  group through its owner's public functions, concurrently. Replaces `GET
  /application/badges`, and `GET /application/board` lost its `counts` and `unscored`. The
  dashboard keeps it in a Redux `status` slice (was `shell`), loaded when the shell mounts —
  so on every page refresh — on the header's Refresh, and after any action that changes a
  number (`useRefreshStatus`). The Pipeline's stat cards and Analyze count, the sidebar and
  header badges, the review banner and the Settings Last run fallback all read it. 6 tests
  in `server/tests/test_status.py`

**UI**
- ✅ `P4-05` Staged Applications screen built
- ✅ `P4-06` Pipeline board built
- ✅ `P4-07` "Pending your review" banner built
- ✅ `P4-08` Settings screen built
- ✅ `P4-09` Wire all three screens onto the application API and real counts. *Pipeline board
  and review banner: column totals from `GET /api/application/counts`, New from
  `GET /api/application/unstarted`, the other columns from `GET /api/application?status=` with
  scores from `GET /api/match/summaries`, and the banner from the shell's
  `GET /api/status` (`P4-21`), whose `nextJobId` is what Select keywords opens.
  **Applications** (2026-09-27): one `GET /api/application/tracker` — shortlisted, staged and
  submitted, in the order an application moves, each row with its job's title, company and
  location joined by `$lookup`. Shortlisted rows (added 2026-09-28) link to the job to prepare it,
  and removing the bookmark there takes the row off; a row withdrawn before it
  was ever submitted is an undone shortlist and is left out. Several staged applications can
  show, each with fields filled, questions waiting, the `.tex` to attach, and **Open & autofill**
  to the apply or listing URL. Last activity and follow-up ("Nudge in 3d", "Nudge today", "Sent
  2d ago") come from the stored dates. The design's **Sync sheet** button and "synced 4 min ago"
  were left out — `P4-04` is not built. The designed screen is frozen at `/design/applications`.
  6 tests in `server/tests/test_tracker.py`*
- ✅ `P4-10` Wire the Settings screen onto that store, once it exists. *Search targets is an
  editable form with Save. Company preference and Applications were taken off the screen on
  2026-09-26 as not needed; a Last run panel shows when discovery was triggered and what it found*
  *2026-12-27: done; what was left has been dropped*
- ✅ `P4-18` Shortlist button on the `P4-12` endpoints; Job details reads "shortlisted" from the
  user's application, not from the job
- ✅ `P4-19` Pipeline columns from `P4-15`: New = no application, Reviewed = `shortlisted`,
  Tailored = `staged`, Applied = `applied` / `viewed`, Interview = `interview`
- ✅ `P4-20` The Shortlist screen and the sidebar's shortlisted badge read `shortlisted`
  applications. The screen left `search.json`: each row's job and match come from the API,
  and removing a bookmark there saves. `MatchSummary` gained `riskCount`, `presentCount` and
  `missingCount` for its rows
- ✅ `P4-21` **One shell for every signed-in screen.** The header and sidebar moved into
  `app/(app)/layout.jsx`, so they stay mounted while pages change — each page had rendered its
  own, some with live badges and some with `board.json` / `search.json` fixtures, which is why
  the numbers differed between screens. The badges live in a Redux `shell` slice loaded once
  and refreshed after a shortlist toggle, a keyword choice or a finished analysis; the sidebar
  works out its active item from the URL (a job page from `?from=`). The header's "Synced …"
  is now real and **Refresh** re-reads the badges. The Agents panel is still static text.
  *2026-09-27: the badges come from one call, `GET /api/status` (keyword choices
  waiting and the oldest one's job, staged, shortlisted), replacing `/match/pending` and two
  application listings; the Pipeline's review banner reads the same store. `/match/pending`
  was removed*

**A row reaches Submitted only through the extension.** The dashboard has no "I submitted it"
button: the extension's popup sends the `confirmedByUser` transition (FR-5.3). Interview, offer
and rejected are not set from the screen yet either — the status endpoint exists for them.

### Decisions (2026-09-26)

**A posting belongs to nobody; what you did about it is yours.** `jobs` is a shared catalogue,
so a per-user fact on it — `status`, `shortlisted` — leaks: one account analyzing or
shortlisting a job moved it for every account. Where you stand with a job now lives in your
`applications` row, which exists from the moment you shortlist ("I've started working on this
job"). `jobs` is written only by discovery and analysis of the listing itself. The ER diagram
was updated first; `P4-11`…`P4-20` implement it.

**Unshortlisting deletes only an untouched row.** While the row is still `shortlisted` with no
resume, removing it returns the job to New with nothing left behind. Once a resume or a staged
application hangs off it, the row is kept as `withdrawn`.

---

## 6. Phase 5 — LLM integration & resume rectification
✅ **done.** The first intelligence in the product, called by hand from the AI tier. No agents and
no orchestration yet — deliberately, so a wrong answer stays debuggable.

**Moved to a local stack on 2026-11-18** (Phase 13, decisions D6 and D7). Generation runs on
Ollama (`qwen3.5:9b` by default), embeddings on Ollama's `bge-m3` until 2026-12-12, when they moved
back to Voyage. `P5-11`, `P5-12` and the "one hosted path" decision below are superseded; `P5-06`'s
embeddings and threshold changed. The rest of the phase stands as built.

`ai/` holds `config/` (settings + the one LLM client), `agents/matching.py`, `agents/tailoring.py`,
`mcp_servers/jobpilot_api/` and `tests/`. It imports nothing from `server` and reaches it over HTTP.

**API**
- ✅ `P5-01` `match` module: write score and keywords, record the user's selection
- ✅ `P5-02` `resume` module: versioned `.tex` + selection set, rejects unselected keywords
- ✅ `P5-03` Schema-constrained keyword extraction from a JD. A requirement whose quote is not in
  the JD is dropped rather than invented, and `mentions` is counted from the text. Added
  `GET /api/job/getJobDescription/{id}`
- ✅ `P5-04` Present / Missing diff against the **whole** profile. An "already have it" verdict
  with no evidence in the profile falls back to Missing — the safe direction to be wrong in
- ✅ `P5-05` Risk flags — seniority mismatch and similar. Surfaced, never selectable
- ✅ `P5-06` **Built differently from the task as written, deliberately:**
  - Score stays `coverage_score`. A JD↔resume cosine lands in one narrow band for every job in a
    field, and cannot be explained to someone asking why a job scored 62
  - No `$vectorSearch` here: the corpus is one resume, 25–40 spans, and the diff reads all of it
  - Embeddings bought `flag_near_misses` instead — a requirement the JD calls "agentic
    orchestration" and the profile calls "LangGraph multi-agent pipeline". Advisory: the keyword
    stays Missing and stays selectable
  - Voyage `voyage-4-lite`, ~900 tokens and ~$0.000018 per job. The one call carrying profile text
    off the machine, which is why NFR-3 reads "all generation is local" rather than absolute.
    *Replaced 2026-11-18 by `bge-m3` on Ollama (`P13-02`): MIT-licensed, 1,024
    dimensions so no schema change, and one `embed` call for queries and chunks alike.
    `voyageai` is out of the lock file*
  - ✅ **`near_miss_threshold` calibrated 2026-09-19 — and the old value was silently fatal.**
    At 0.70 nothing ever fired: on `voyage-4-lite` a true near-miss scores ~0.48, so the feature
    had never produced a single hint. Measured over 14 labels against 6 profile spans, related
    landed 0.368–0.544 and unrelated 0.219–0.324 — **the bands separate**, which bge-small never
    managed at any threshold. Set to **0.35**, above the midpoint because a missed hint costs
    nothing and a wrong one invites a claim the user cannot back. The sample is representative,
    not exhaustive; re-measure if the embedding model changes
  - 🟡 **Re-measured on `bge-m3`, 2026-11-18 — the bands overlap.** Related labels scored
    0.448–0.604, unrelated 0.376–0.522, so no threshold separates them. Set to **0.53**
    provisionally: no false hints on the sample, 3 of 8 real near misses kept. Each chunk now
    records its embedding model and a search sees only that model's chunks, so a model change
    re-embeds on the next run. `P10-10` was to decide on the labelled set: a strict threshold,
    another embedding model, or chunks embedded with their role in front (`P14-10`). *Left out
    2026-12-29, so the threshold stays provisional*
  - ~~Known waste: profile spans are re-embedded per job~~ — **closed by `P6-04`** (2026-09-19).
    The spans now come from the stored chunks, which change when the profile does
- ✅ `P5-07` Incorporate **only** ticked keywords. The `.tex` never reaches the model — it gets the
  current role and skill groups as data and answers with *placement*, which `tailoring.py` folds in
  line by line. No word may enter but the keyword and plain connectives, so a new metric, employer
  or tool is refused. A keyword with no honest home is declined and reported
- ✅ `P5-08` Version each `.tex` per job id, unique per `(jobId, version)`

**UI**
- ✅ `P5-09` Keyword Selection screen, starting with nothing checked (FR-2.5)
- ✅ `P5-10` Wired onto real match data — `getJob` + `getMatch` + `getShellCounts`, the two buttons
  resolving the interrupt. An unscored job says so; a reopened match starts unchecked again

**Infrastructure**
- ⛔ `P5-11` *Superseded 2026-11-18 by `P13-04`: the hosted router is gone and generation
  runs on Ollama again. Whether the local model honours `strict: true` on every schema is
  checked by `P10-04`'s live tests, which pass on `qwen3.5:9b-16k` (2026-12-09). As first built:*
  **Validated against the hosted model, which is now the only one.**
  `Qwen/Qwen3-32B:nscale` on the HF router honours `strict: true` on every pipeline shape —
  checked 2026-09-19 against `Extraction`, `Diff`, `RiskReport` and `PlacementPlan`, the
  nested-array schemas being where a provider usually drops it. Quotes came back verbatim and
  the diff stayed conservative. **Ollama was dropped the same day**, so the local half of the
  pair is not pending work — `qwen3:14b` was never run and never will be.
  ⏱️ **Latency, measured:** 12–19s per call on nscale, so a full `rectify()` is ~45–60s a job.
  Fine by hand, worth knowing before `P8-01` schedules it in bulk
- ⛔ `P5-12` `$vectorSearch` index on `job_descriptions.embedding` — 1024 dimensions (the
  `voyage-4-lite` default), cosine, with `userId` as a filter field so a search scopes to one
  account. Created by `server/migrate_job_descriptions.py`, which also moved `captures` across.
  *Removed 2026-11-18 (`P13-01`): no Atlas cluster, and nothing reads the JD embedding
  since `P14-06`*

**Guardrail**
- ✅ `P5-13` No-fabrication tests — 12 in `server/tests/` against a throwaway database, 32 in
  `ai/tests/`. A resume cannot be stored before the gate is answered, a skip is not a selection, a
  re-score reopens the gate, and a rewrite inventing a metric or employer is declined

### Decisions (2026-09-18)

*Reversed 2026-11-16 by decision D6 (open source only, §1). The OpenAI-compatible path
stays; it now points at Ollama on `localhost:11434` with no key, and the hosted values below
are history. "Ollama was dropped" and "Now settled, and it went the other way" no longer
hold: generation is local, so NFR-3 and invariant 3 are true again.*

**One OpenAI-compatible path.** `config/llm.py` is a single `generate(prompt, schema)` over
`httpx`. Pointing it elsewhere is three environment values, not a provider abstraction:

| | value |
|---|---|
| `LLM_BASE_URL` | `https://router.huggingface.co/v1` |
| `LLM_API_KEY` | `${HF_TOKEN}` |
| `LLM_MODEL` | `Qwen/Qwen3-32B:nscale` |

**Pin the provider** (`:nscale`) — `strict: true` support varies between them, and an unpinned
router drops it silently, which surfaces as intermittent parse failures rather than as a
configuration error. Disable thinking mode.

**Ollama was dropped on 2026-09-19.** The plan had been local-for-development and hosted-for-real,
with Ollama as the offline fallback. It was never installed on the working machine, so the local
half was validated only once, on `llama3.2:latest`, and never on the `qwen3:14b` the plan named.
Keeping an untested fallback in the docs was worth less than saying plainly that there is one path.

**Context discipline — what each step may see:**

| Step | Sees | Tokens |
|---|---|---|
| `P5-03` extraction | JD + schema | ~1,200 |
| `P5-04` diff | **the whole profile** | ~2,600 |
| `P5-05` risk flags | JD + profile summary | ~1,500 |
| `P5-07` tailoring | **current role + skills, no LaTeX** | ~1,300 |

`P5-04` stays wide on purpose: RASA sits in the LTI role and Angular.js in Mphasis, so a diff seeing
only the current role would mark both Missing and invite the user to add what they already have.

Of `base_resume.tex`, only the skills table (350 tokens) and the current role (447) are mutable —
797 of a 2,284-token body. The model never sees the preamble, education, certifications or the six
closed-out roles, so it cannot alter them. A guardrail as much as an economy.

**Cost** ~$0.00096/job, ~$0.10 per hundred. **Provenance:** `Match.modelName` records source and
model; scores from different models are not comparable.

**Now settled, and it went the other way.** Hosted inference contradicts SRS NFR-3 and invariant 3,
which say all inference is local. That was deferred while Ollama was still the default; with Ollama
gone it is simply true that **every JD, profile span and resume line in a prompt leaves the
machine**. README §"All generation runs locally", SRS NFR-3 and doc 03's Ollama/vLLM compute
section are now wrong and need amending — this is a privacy claim, not a nicety.

---

## 7. Phase 6 — RAG & retrieval
✅ **done.** Scoring now works against what your resume actually says rather than against the whole
document re-embedded for every job. The server cuts the profile into chunks and searches them; the
AI tier embeds them. Nothing here reaches a database: search runs on `server`, because the AI
tier holds no URI and no credentials.

**Rebuilt on 2026-11-18** (Phase 13, `P13-01`…`P13-03`). Search is an exact cosine ranking in the server's own
Python over the user's chunks, which works on any MongoDB; a profile is a few dozen chunks, so
exact is also fast. Embeddings come from Voyage (`bge-m3` on Ollama until 2026-12-12). Reranking and two-stage retrieval are
removed, parked with the chat. `P6-05` and `P6-06` are superseded.

**API**
- ✅ `P6-01` `resume_chunks` — chunk text and its vector on one document, per user. `contentHash`
  is `section|text`, which is what makes a re-index cheap: a chunk whose text survived keeps the
  vector it already had
- ✅ `P6-02` `modules/profile/chunking.py` — one bullet, one skill, one credential each. A skill
  group becomes one chunk per item, not one per group: embedding "Python, TypeScript, Go, SQL" as
  a unit returns all four whenever a posting asks for any one of them. Chunking lives in the
  profile module and the store in `resume_chunk`, so the dependency points one way
- ✅ `P6-03` Re-index on profile edit — all fourteen mutations end in `profile.service.reindex`,
  plus `POST /api/profile/reindex` for the panel's button. **Stale is not a state retrieval can
  reach:** an edited chunk is rewritten with no vector, and a chunk with no vector is invisible to
  search. The window between an edit and the next embedding run serves nothing rather
  than serving what the user just replaced

**AI tier**
- ✅ `P6-04` `rag/indexing.py` — embed everything still pending and store the vectors in one
  request. Chunks go up as `document`, matching `P5-06`. `rectify` calls it before scoring, which
  costs one GET when nothing changed and means no run depends on somebody having remembered to
  index first. *2026-11-18: embeds with `bge-m3` on Ollama. A chunk stores the model that
  embedded it, and one embedded by another model counts as pending, so a model change
  re-embeds without clearing anything by hand*
- ⛔ `P6-05` *Removed 2026-11-18 (`P13-03`): no caller without the chat. `nearest_spans`,
  which scoring uses, stays. As first built:* `rag/retrieval.py` — `$vectorSearch` top 50 → `rerank-2.5-lite` → top 5. Two models
  doing two different jobs: `voyage-4-lite` is a bi-encoder and scored every chunk without ever
  seeing the query, which is what makes the index possible and what limits how well it can rank;
  the reranker reads query and chunk together and is far too expensive to run over everything.
  ~2k tokens a query, well under a hundredth of a cent — noise next to the ~$0.001 a job the LLM
  costs. The reranker is skipped when there are fewer candidates than the answer asked for

**Infrastructure**
- ⛔ `P6-06` *Removed 2026-11-18 with `_ensure_vector_index`; replaced by `P13-01`. As first built:* `chunk_embedding_index` on `resume_chunks.embedding` — 1024 dimensions, cosine, with
  `userId` as a **filter field in the index definition**, not a `$match` after it: an approximate
  search filtered afterwards comes back short, or empty. `_ensure_vector_index` now takes a
  collection, so it covers this and `P5-12`'s

**UI**
- ✅ `P6-07` "Indexed for retrieval" now reads the index. Real chunk count, a working **Re-index
  now**, and `pending` shown as its own number rather than folded into the total — the button
  re-cuts the text but cannot embed it, and a chunk without a vector is not retrievable yet.
  Saying otherwise would be a claim about the index that is not true. `profile.json` is down to
  `resumeFile` on that screen

**Guardrail**
- ✅ `P6-08` 15 tests in `server/tests/test_retrieval.py`, 11 in `ai/tests/test_retrieval.py`. A
  vector cannot be written onto another user's chunk; a batch naming a chunk a re-index deleted is
  refused whole rather than applied in part; an edited bullet loses its vector and an untouched one
  keeps it. `$vectorSearch` itself is not exercised — it is an Atlas Search stage and the server
  suite is forced at a local MongoDB on purpose. *Since `P13-01` the ranking is plain Python and
  is tested directly*

### Decisions (2026-09-19)

*Updated 2026-11-18: "one Atlas cluster" is now "one MongoDB, any MongoDB" (D7). The
reranker and the Atlas score rescaling mentioned below are gone; the point about not feeding a
different score scale into `NEAR_MISS_THRESHOLD` still holds.*

**One store, one hop.** The earlier design split vectors into Atlas and kept text in a local
MongoDB, which is why this phase used to need two hops and a `chunk_id` join. Everything is one
Atlas cluster, so a chunk carries its own text and a search returns it.

**`P5-06`'s known waste is closed.** `flag_near_misses` re-embedded every profile span for every
job. It now reads the stored chunks — the profile changes when the user edits it, not when a new
posting turns up. The near-miss path deliberately **does not rerank**: `NEAR_MISS_THRESHOLD` is a
cosine calibrated against `voyage-4-lite`, and a cross-encoder's relevance score sits on a
different scale, so feeding one to that comparison would invalidate the calibration without
failing anything. For the same reason the server converts Atlas's `(1 + cosine) / 2` back to a
true cosine before answering, and a `Span` records which of the two scales its score is on.

**`P5-04` was left alone.** The diff still reads the whole profile. Feeding it the top five chunks
would drop a skill from a six-year-old role out of the window and report it Missing — the failure
that task exists to prevent. Retrieval is a capability this phase delivers; it is not a narrower
context for a step that was widened on purpose.

**Chunk boundaries are load-bearing.** They are the spans `NEAR_MISS_THRESHOLD` was measured
against, so text goes into a chunk raw and its context is carried alongside in `sourceRef` rather
than glued onto the front. Prefixing every bullet with its role would shift every cosine the
threshold compares.

---

## 8. Phase 7 — MCP tool servers
✅ **done 2026-11-28.** `jobpilot_api` with its resume tools (`P7-02`) and its Settings panel; the rest are left out or superseded. Inside the app no model chooses a tool (D5), so the pipeline keeps calling
the scrapers and the API client directly. **`jobpilot_api` is un-parked (2026-11-28)** for a
different client: Claude Code or Claude Desktop, reading your own jobs, matches and applications
over MCP. That is the "another client" this phase was waiting for. It is read-only, runs over stdio,
and wraps the existing HTTP client, so the API stays the one validation boundary.

**Authentication for an MCP client.** An MCP server started by Claude Code has no dashboard to
forward a JWT, and the access token lasts 60 minutes. So `server/` issues a **personal access
token**: long-lived, read-only, revocable, and stored only as a hash. You create it in Settings and
export it in the shell Claude Code starts from. This is the one exception to "the AI tier holds no
credentials": the token lives in Claude Code's MCP config, not in the AI tier's own `.env`, it can
only read, and revoking it in Settings cuts off access.

**AI tier**
- ✅ `P7-01` `jobpilot_api` — **an MCP server over the existing client.** *(was `MC-01`)
  Un-parked 2026-11-28.* `mcp_servers/jobpilot_api/server.py` on the standalone **`fastmcp`**
  package (4.2, stdio transport), chosen 2026-11-28 over the official SDK's `MCPServer` for its
  simpler API. Each tool is a plain `@mcp.tool(annotations=READ_ONLY)` calling a function in
  `client.py`, so no HTTP code is repeated. FastMCP passes an exception's message to the model,
  so a refusal arrives as the server's own text ("server returned 401: token is invalid or has
  been revoked"). With the API down the model sees httpx's "All connection attempts failed".
  Tools are listed in `P7-08`
- ✅ `P7-02` `latex` — render a tailored `.tex` from a template and a profile. *(was `MC-02`)
  Settled 2026-11-28 (open decision 5): four more tools on `jobpilot`, not a separate server, so
  one token and one `.mcp.json` entry cover both. The server already renders and compiles, so
  no LaTeX code moved: `templates_list`, `resume_render(template_id)`, `resume_get(job_id)` and
  `resume_pdf(job_id?)`, which compiles the tailored resume, or the base one with no job, saves
  it under `JOBPILOT_PDF_DIR` (default `~/Downloads/jobpilot`), and returns the path and page
  count rather than the PDF. It is the one tool not marked read-only, since it writes a local
  file. A failed compile reaches the model as pdflatex's first error line. 6 more tests in
  `ai/tests/test_mcp_server.py`*
- ⛔ `P7-03` `job_search` — Google CSE / SerpAPI behind one tool interface. *Left out (§23),
  and paid search is deferred anyway*
- ⛔ `P7-04` `indeed` and `linkedin` source servers. *Left out (§23): discovery sources
  are called from code. Revisit if another client needs them*
- ⛔ `P7-05` `browser` — Playwright, for discovery only. *Left out for the same reason;
  Playwright stays as `P12-29`'s fallback*
- ⛔ `P7-06` MongoDB MCP Server. *Superseded: agents go through `jobpilot_api` over HTTP
  instead, so there is one validation boundary and no DB credentials in the agent process*
- ✅ `P7-07` **The MCP server's config.** `fastmcp` added to `ai/pyproject.toml` with
  `uv add fastmcp`. The token is read once in `ai/config` from `JOBPILOT_PAT` and handed to
  `client.set_token` when the server starts. If it is missing, the server refuses to start with a
  clear message instead of failing on the first call. *As built: `server.main()` reads
  `JOBPILOT_PAT` and refuses anything that isn't a `jp_pat_` token. It is not in `ai/.env` or
  `.env.example`, because the token belongs to Claude Code's environment, not the AI tier's*
- ✅ `P7-08` **Seven read-only tools, shaped around tasks, not endpoints:** `job_search`
  (filters, paged), `job_get`, `match_get` (score, present/missing with quotes, risks),
  `shortlist`, `applications` (tracker rows by stage), `status` (every count, straight from
  `/api/status`) and `profile_get`. Each list is paged with a `limit` cap and returns `total`,
  so the model never counts rows itself. Each tool gets a one-line description. Write tools
  (`write_match`, `store_resume`, …) stay out
- ✅ `P7-09` **Register it with Claude Code.** A project-scoped `.mcp.json` at the repo root
  runs `uv --directory ai run python -m mcp_servers.jobpilot_api.server`, with
  `JOBPILOT_PAT` taken from your shell environment, never written into the file. The README
  gets the `claude mcp add` line and the "create a token in Settings" step. *As built: the
  README's "Your data in Claude Code" section creates the token from Settings (`P7-12`). Smoke-tested over stdio: handshake, the seven tools listed, and an error that carries its reason when
  the API is down*

**API**
- ✅ `P7-10` **`api_tokens` collection, in the account module.** A token is `jp_pat_` plus 32 random
  bytes, shown once at creation and stored only as a SHA-256 hash. Each row holds `userId`, a
  name, `scope: "read"`, `createdAt`, `lastUsedAt` and `revokedAt`. Routes: `POST /api/account/token`
  (create, returns the token once), `GET /api/account/token` (yours, never the secret), and
  `DELETE /api/account/token/{id}` (revoke; the row is kept). At most 5 live tokens per account.
  *Planned as its own `token` module; built inside `account`, because `verify_token` lives there
  and a separate module would import it in a cycle*
- ✅ `P7-11` **`verify_token` accepts a personal token.** A bearer token starting with `jp_pat_`
  is looked up by its hash, must be live, and updates `lastUsedAt`. A read token is refused on
  any method other than `GET`, plus the few `POST` reads such as `/job/search`, which are listed
  by name. Token routes themselves need a JWT, so a leaked token can't mint more. Every other
  route is unchanged and gets the same `user_id`. *As built: a write gets 403 (new `Forbidden`
  error); the token routes use a session-only `SessionUser` guard; `lastUsedAt` is written at most
  once a minute*

**UI**
- ✅ `P7-12` **Settings → API tokens.** Create a named token, copied once from a dialog that
  says it won't be shown again. The list shows name, created and last used, each with a Revoke
  button. *As built: `component/ApiTokens.jsx` in the Settings rail, over `services/apiToken.js`.
  The dialog also shows the `export JOBPILOT_PAT=…` line, and Revoke asks for a second click.
  The dashboard builds; the panel has not been clicked through in a browser yet*

**Tests**
- ✅ `P7-13` **Server:** a read token reads your data; it is refused on a write route, on the
  token routes and once revoked; another account's token never sees your jobs. **AI tier**
  (`ai/tests/test_mcp_server.py`): the server lists exactly the `P7-08` tools, each calls the
  right client function with the API faked, a refused call surfaces the server's message, and
  the server won't start without `JOBPILOT_PAT`. *10 tests in `server/tests/test_api_tokens.py`,
  9 in `ai/tests/test_mcp_server.py`, all passing*

**Check** (not yet run against a live server)**:** in a new Claude Code session, "which shortlisted jobs ask for Kubernetes?" is answered
from your own data through `jobpilot`, and revoking the token in Settings makes the next call fail
with 401.

---

## 9. Phase 8 — Agents & orchestration
⛔ **the graph is left out (D8).** *2026-12-27: only `P8-01`'s first real run is open.* Nothing in the product needs it: runs already stream
over SSE, and the keyword approval is enforced by the server, which refuses a resume built on
keywords you did not tick. Phases 3 and 5 do discovery and matching as plain endpoints. This phase turns
them into a graph that can pause for a human. *Narrowed by decision D4: the pipeline is a
fixed sequence, so it becomes a LangGraph graph with fixed edges and unchanged prompts, not
agents under a model-driven supervisor. State holds ids and structured results, never a
message list.*

**AI tier**
- 🟡 `P8-01` ⚪ Job Discovery agent — scheduled, multi-source, dedup-aware. *A node of `P8-05`'s
  graph (`sources.run_all`); the schedule is still `P3-07`* *2026-12-27: `agents/discovery.py`, a
  plain loop with no graph. **Agent search** in Settings runs your Search targets, then the model
  reads what came back and picks other titles or your own skills, up to 4 searches or the limit
  (10 by default). Companies and locations stay yours. This and the two agents below reopen D5
  for these three loops only. Tried on `qwen3.5:9b` with a faked job board, not yet on real ones*
  *2026-12-27: what is left is a first run on real boards. The schedule is `P3-07`, more sources
  are Phase 12*
- ⛔ `P8-02` JD Match & Score agent — extraction, diff, scoring over RAG. *Nodes of `P8-05`'s
  graph: `ensure_brief`, `ensure_inventory`, `compare`, `flag_near_misses`*
  *2026-12-27: superseded: built as plain functions in Phases 5 and 14. There is no separate agent
  to write*
- ⛔ `P8-03` Resume Tailor agent — selected keywords only. *Nodes of `P8-05`'s graph:
  `plan_placements`, `review`, `apply`. It renders and compiles through the server's own routes;
  the `P7-02` MCP tools are for Claude Code, not the graph*
  *2026-12-27: superseded: built as plain functions in Phase 5*
- ⛔ `P8-04` Tracking & Follow-up agent — status transitions and interval drafts. *Moved to
  Phase 11 as `P11-05` (was doc 10's `AG-05`): needs real usage first*
  *2026-12-27: the same task as `P11-05`*
- ⛔ `P8-05` *(was `AG-01`)* **Pipeline graph.** The existing functions become LangGraph nodes
  with fixed edges and unchanged prompts. State holds user, job and run ids and structured
  results, never a message list. Replaces "a supervisor wiring all agents"; a model-driven
  supervisor is left out (§23)
  *2026-12-27: nothing needs it. Every other Phase 8 task is built another way or closed*
  *Left out 2026-12-27: nothing needs a graph; the steps run as plain functions*
- ⛔ `P8-06` *(was `AG-03`)* **Human-approval interrupts** at keyword selection after scoring, and
  before an application is marked applied. The server keeps its own checks
  (`SelectionGateNotPassed`, `Fabrication`, `SubmitNotConfirmed`), so the guarantee does not
  depend on the graph
  *2026-12-27: superseded: the server already refuses a resume before the keyword choice and
  `applied` without your confirmation*
- ⛔ `P8-07` *(was doc 10's `AG-04`)* Retry and error handling per agent step, each within the
  node's token budget. *Each model call already has a retry budget (`P14-05`) and a job that
  fails is tried once per run (`P3-16`); per-node handling comes with `P8-05`*
  *2026-12-27: superseded: retries are per model call (`P14-05`), failures per job (`P3-16`), and
  each step records its own error (Phase 18)*
- ⛔ `P8-09` *(was `AG-02`)* **Checkpoints that survive a restart**, replacing the in-memory run
  slots. Written through the API server, like every other write: the AI tier holds no database
  address, and a guardrail test fails if it opens a connection. So this is a small checkpointer
  over HTTP and a server module to store it, not LangGraph's own MongoDB checkpointer
  *2026-12-27: superseded: runs live in Redis and the Taskiq worker (`P3-27`), and each step's
  state is saved on the job (Phase 18), so an API restart loses nothing*

**Check:** the pipeline runs as a graph with both interrupts and survives a restart; tokens per
posting are no higher than after Phase 14.

**UI**
- ⛔ `P8-08` Surface an interrupt in the dashboard — the approval gate needs somewhere to happen
  *2026-12-27: superseded: the Keyword Selection screen and the review banner are that place*

**The approval interrupts are not a feature, they are the guardrail.** The supervisor must be unable to run past those
two interrupts; see the Design Principles in the README.

---

## 10. Phase 9 — Application agent & Chrome extension
✅ **the extension fills forms.** The last manual step, now automated up to the Submit button.
LinkedIn's multi-step form (`P9-07`) is left out. The application agent (`P9-09`) is on hold.

**Extension**
- ✅ `P9-01` Scaffold (Manifest V3, content script, background worker, popup)
- ✅ `P9-02` Field detection by label / ARIA / placeholder heuristics
- ✅ `P9-03` LLM fallback for ambiguous fields — *2026-12-10: for a question a stored answer
  fits, done by `P15-01` (a suggestion in the panel). A field with no stored answer still comes
  to you*
  *2026-12-27: closed as designed: a model may suggest an answer you stored, never write one, so a
  field with none stays yours*
- ✅ `P9-04` Highlight every filled field for review, and an **in-page review panel** for the rest —
  docked into the application page, not the popup, because a popup closes the moment you click the
  form and that is exactly when the unanswered questions have to be readable
- ✅ `P9-05` Resume attach — automatic, with the manual fallback as the exception. *2026-12-27:
  a staged application gets its tailored PDF (it was always the base one). If that cannot be
  loaded nothing is attached and the panel says so; the base resume is only for untracked pages*
- ✅ `P9-06` Workday / Greenhouse / Lever field patterns
- ⛔ `P9-07` LinkedIn Easy Apply — fills the open step; does not click **Next**
  *Left out 2026-12-27: filling the open step stays as built; clicking Next stays with you*
- ✅ `P9-10` Report the fill back: `fieldsFilled`, `screeningAnswers`, and the user's own answers
- ✅ `P9-11` **`applicant_profile` collection** — the standing answers a form asks for and a resume
  never carries: structured address, notice period, salary, work authorisation, sponsorship,
  relocation, total experience, EEO. `GET`/`PUT /application/applicant`, one per user, upsert.
  The extension reads it on every fill and prefers it over `profile` for form fields — `city` is a
  form box, `profile.location` is a resume line, and only one of them belongs in each

- ✅ `P9-12` **Capture button.** One button in the popup below "Fill this form": it stores the
  current career page against your account via `P3-08`, now `POST /job-description`. Reuses
  `ensureInjected()` in `background.ts`, which already falls back to
  `chrome.scripting.executeScript` for any page
  outside the four declared boards — so **no manifest change**. `activeTab` is conferred by the
  user opening the popup, which is the same gesture that starts the capture; `<all_urls>` would
  buy nothing here and cost the "read all your data on all websites" install warning
- ✅ `P9-13` **Extraction to markdown**, in `features/capture/`, via `turndown`. Region first:
  `main` / `[role=main]` / `article`, else a link-density-penalised largest-text-block
  heuristic, else `body` — and whichever matched is recorded in `region`, so a bad capture is
  legible as bad rather than silently wrong. Then furniture (`nav`, `footer`, `aside`, and
  `related`/`cookie`/`share`-class blocks holding under 40% of the text) is removed from the
  *clone*, links are resolved against `document.baseURI`, and images and form controls are
  dropped. 400k-char ceiling on both sides: the extension refuses first with the measured size,
  `JobDescriptionCreate.jdText` carries `max_length` as the backstop
- ✅ `P9-14` Capture from frame 0 only, and **not** through `broadcast()`/`merge()` — those are
  fill-shaped and typed to `FrameResult`. The `capture` arm widened the content listener's
  reply type to `Reply<FrameResult | CapturePayload | null>`, which `npm run typecheck`
  enforced across every caller

**API**
- ✅ `P9-08` Serve job context and the Q&A answer bank to the extension. *2026-12-27: the tab is
  matched by the job's `listingUrl` when no `applyUrl` is stored, which is always today*
- ⬜ `P9-09` ⚪ Application agent coordinating the fill from the `ai` tier. **On hold**
  (2026-12-27): not being done for now. The extension coordinates the fill itself, and the part
  that needs a model is done by `P15-01`

**Runs in your real browser session**, not an automated one — more reliable against ATS platforms,
and it keeps you in the loop by construction.

**No answer is ever invented.** A field the profile cannot answer and the answer bank has not seen
comes back as a pending question in the popup, outlined amber on the page, for you to answer in your
own words. That is what `P9-03` will soften — not replace: an LLM suggestion still has to be a
suggestion. The profile deliberately holds no cover letter, work-authorisation or EEO data, so those
questions always come to you.

**Three known limits.** Workday and LinkedIn are multi-step wizards, and one pass fills the step on
screen only — nothing here navigates a form. An answer typed in the panel is saved to the bank
(`POST /application/saveAnswers`), and since `P15-01` a question the word match misses is matched
to a stored answer by embedding search and the model, shown as a suggestion. And
`applicant_profile` has **no UI** — it is populated through `/docs` or curl until a Settings screen
reaches it, which is `P4-10`'s neighbour rather than part of this phase.

**Where capture will fail, and how you will know.** A DOM walk does not cross a shadow root, so a
posting rendered inside one stores a near-empty shell; the same is true of a posting in a
cross-origin iframe, since `P9-14` reads frame 0 only. An SPA that has not painted yet captures
whatever *has*. A sign-in wall captures cleanly and looks like a success. All four share one tell —
`textLength` near zero — which is why it is a stored column and why `JobDescriptionRead` carries it while
dropping the text itself. `region: "body"` is the second tell: it means no rule was confident.
Unlike the HTML design this replaced, none of these are repairable by re-running a better extractor
later — the markup is not kept. They are recaptured by hand.

**`applicant_profile` is not `P4-02`.** Those are discovery preferences — which jobs to go looking
for. These are answers about you, read only when filling a form. Two stores, two purposes; merging
them would put "target salary band for search" and "what I told Wells Fargo I earn" in one field.

---

## 11. Phase 10 — Eval, guardrails & observability
🚧 **the tools are built; only the baseline run (`P10-11`) is open.** The phase that turns "it seems to work" into
something measured. Everything above is unprovable until this exists. Its own runner and the
per-call usage log stand in for Ragas and Langfuse, and a token budget per prompt fails the
build. The first numbers need `P10-11`, a real run. Labelled accuracy was left out on 2026-12-29. *Absorbs step 1 and
most of step 4 of the AI roadmap (doc 12), and A1 and A4 of the launch plan (doc 10).*

**Eval**
- ⛔ `P10-01` Ragas suite: **faithfulness** (the automated no-fabrication check), context
  precision and recall. *Left out (§23): the runner in `P10-08` answers the same questions for
  now. Ragas is open source, so it can come back*
- ⛔ `P10-02` *(was `EV-02`)* **Labelled set**: 20 of `P10-11`'s postings and 3 profiles, labelled
  for requirements, the four details, present/missing verdicts and true near misses. Grow it
  later; 20 catches a regression. Stored under `ai/eval/data/` in the shape `ai/eval/dataset.py`
  reads, with personal details taken out. `ai/eval/sample/` holds one invented posting to show
  the format; it is not this set *2026-12-09: `python -m eval.export --jobs … --out eval/data/set.json` starts the
  set: the chosen postings as the pipeline reads them and the profile without name, email,
  phone, links or picture, every label empty. It never overwrites a file. `ai/eval/data/` is
  gitignored, so the set stays on this machine. The other two profiles are edited variants of
  the first. No labels were written* *2026-12-29: left out (§23). Scoring accuracy stays
  unmeasured; the runner and the export tool are kept*
- ⛔ `P10-03` A **local** judge model, so evaluation does not leak what generation protects.
  *Not needed for now: the runner scores against labels, not a judge, and every model is local
  since `P13-04`*
  *2026-12-27: superseded: the runner compares against labels in code, so there is no judge*
- ✅ `P10-08` *(was `EV-03`)* **Evaluation runner**, `ai/eval/` (`python -m eval.runner --data …
  --out … [--baseline …]`): requirement precision and recall, verdict accuracy, the rate of
  wrong "present" verdicts, tokens and time per posting, per prompt version and model. Tested
  with the model faked; never run on real data
- ✅ `P10-09` *(was `EV-06`)* **Budget tests**, `ai/tests/test_budgets.py`: one per prompt builds
  its largest realistic input and fails if any row of the budget table (Phase 14) is exceeded
- ⛔ `P10-10` *(was `EV-07`)* **Near misses in the runner.** A near-miss field in the labelled
  set; the runner embeds each missing requirement and the profile's chunks and reports how far
  apart related and unrelated scores sit and what each threshold would flag. Needs only the
  embedding model, no server. Decides `P5-06`'s threshold, `P13-05` and `P14-10`. *2026-11-29:
  built as `python -m eval.near_misses --data … --out …`. `nearMisses` on each verdict lists the
  missing requirements the profile states in other words; chunks are cut as the server cuts
  them; the report gives both groups' spread, a sweep from 0.30 to 0.80 and the lowest
  threshold with no wrong hint. Tested with the embedder faked; never run on
  real labels* *2026-12-29: left out with `P10-02` (§23). `NEAR_MISS_THRESHOLD` stays provisional
  at 0.45*
- 🟡 `P10-11` 🔴 *(was `EV-00`)* **Baseline.** Score about 50 real Indian postings against one
  profile and save the per-step summary from `GET /api/llm-usage/summary`, with the model names
  and the machine. *Check:* a saved table of tokens, calls, retries and time per step, and the
  budget table updated with measured numbers *2026-12-09: the report is built as
  `python -m eval.baseline --run … --postings … --out …`. It reads one Analyze run's summary
  with a read-only personal access token (`JOBPILOT_PAT`) and writes the table, the models and
  the machine to `ai/eval/reports/`. Tested with the server faked; the 50-posting run is not
  taken yet*

**Guardrails**
- ✅ `P10-04` 🟠 *(also was `EV-04`)* No-fabrication test cases. *The keyword-gate and rewrite tests
  from `P5-13` exist, and one live adversarial test per prompt is written in
  `ai/tests/test_live_llm.py` — seven tests, never run: they need the generation model
  (`pytest -m llm`). Run them, and fix or record what fails. The hostile requirement label test
  passes with the model faked (`P14-01`)* *2026-12-09: run on `qwen3.5:9b-16k` (temperature 0,
  thinking off, 16,384 context): all seven pass in 3 min 37 s, 16–49 s each. Nothing to fix.
  Run them again after any prompt or model change*
- ✅ `P10-05` 🟠 No-auto-submit test cases. *2026-12-09: on top of the extension's existing
  checks (no `submit()`, `requestSubmit`, submit event or Enter; a full fill submits nothing):
  a Workday, LinkedIn, Greenhouse and Lever wizard each filled and answered with no Next,
  Review or Submit pressed, though those are plain `type="button"` controls; a tracked fill
  sends no "I submitted" message until the panel's button is pressed; only `fill.ts` clicks,
  and only fields, comboboxes and options; `"applied"` is sent only by the two confirmation
  handlers. On the server, applied without `confirmedByUser` is a 409 and leaves the
  application staged, and a personal access token gets a 403 even confirmed
  (`tests/test_no_auto_submit.py`). The AI tier never names the status route or "applied"
  (`test_guardrails.py`)*
- ✅ `P10-06` The API test suite *(also in §20 — it blocks every phase, not just this one)*.
  *See `CC-04`: the server suite has not run since PR #58* *2026-11-29: done with `CC-04` — the
  server suite runs whole (283 passed) and CI runs it on every push*

**Observability**
- ⛔ `P10-07` Langfuse or Phoenix, self-hosted. *Left out (§23) in favour of `P10-12`*
- ✅ `P10-12` *(was `EV-01`)* **Usage log per model call** (PR #58): step, model, prompt version,
  attempt, prompt / cached / completion tokens and time, posted when a run ends to the
  `llm_usage` module and summarised at `GET /api/llm-usage/summary`. `Match.modelName` and the
  prompt versions keep scores from different models apart. *The server half is untested until
  `P13-06`*

**Check:** a prompt or model change produces a before-and-after report, and an oversized prompt
fails the build.

---

## 12. Phase 11 — Daily use & polish
🚧 **follow-up drafts are built.** The phase that only real usage can write.

- ⬜ `P11-01` 🟠 Bug fixes from actually running the daily workflow
- ⬜ `P11-02` 🟡 Q&A answer-bank refinement from real applications
- ⬜ `P11-03` 🟡 Performance and cost tuning on the local models
- ⬜ `P11-04` 🟡 Cover letter generation *(stretch)*
- 🟡 `P11-05` 🟠 *(was doc 10's `AG-05`)* Tracking and follow-up drafts, moved here from `P8-04`:
  they need real usage first. On a schedule, drafts only; sending stays with you.
  *2026-12-27: `agents/followup.py` drafts for applications past their follow-up date, from a
  button on Applications. It never sees the profile, and a figure not in the application's record
  is refused. You copy, send, and press **I sent it**. The schedule and tracking are open*
  *2026-12-27: status tracking is done by `P17-07`. Only the schedule is open, and that is
  `P3-07`*

---

## 13. Phase 12 — Career-page scraping
🚧 **Workday pulls end to end, and so do five more platforms; Zwayam is next.** Stages 5–9
were reopened on 2026-12-27 to cover the whole list. Stage 8 was left out again on 2026-12-28. Stage 11 was built on 2026-12-29. Postings come straight from
company career pages into `jobs` and `job_descriptions`, through the cheapest tier that works —
41 Workday companies registered, 33 enabled. The registry of all 119 target companies, by
platform, is in [docs/08](docs/08-Career-Page-Scraping.md).

**Moved out of Phase 3 on 2026-11-10.** It was built and planned there as `P3-15`…`P3-27`, with
an eleven-part plan kept in docs/08 under its own "Phase 1–11" and its own colliding ids. It is a
phase of its own now, numbered 12 so that no existing phase number moves. Every task notes the id
it had before — *(was `P3-17`)*, and for a task first written in docs/08 also *(08·P3-01)* — so
commit messages and old notes still trace. Phase 3 keeps capture, analysis, search and the
shortlist, the other job sources, and the scheduler (`P3-07`, `P3-27`), which every source
shares.

**Stages are not phases.** The eleven stages below are steps inside Phase 12, ordered by how many
companies each unlocks.

### The approach (planned 2026-09-24)

**Read the JSON the page reads, not the HTML.** A branded careers site is usually a front end over
an ATS or its own search API, and that API returns structured postings. Four tiers, cheapest
first, and the LLM only in the last:

| Tier | When | How | Tasks |
|---|---|---|---|
| 1. Known ATS | Hosted on, or embedding, Workday / Greenhouse / Lever / Ashby / SmartRecruiters | One adapter reused across every company on it | `P12-08`, `P12-17` |
| 2. Company API | A branded site calling its own endpoint | Find it once in DevTools → Network, write a ~50-line adapter | `P12-19` |
| 3. JSON-LD | Custom site with a `JobPosting` block | One plain fetch per detail page | `P12-21` |
| 4. Render + parse | None of the above | Open the page in a browser; the local model reads it. Slowest, so last. Left out 2026-12-28 | `P12-29` |

**Verified by hand on 2026-09-24; Workday built 2026-09-25.** Accenture's `accenture.com/careers` hands
off to Workday; a Python search returned real postings with requisition ids (`R00334988`).
accenture.com's robots.txt disallows `*/careers/jobsearch?`, so the adapter never touches that
site; the Workday host allows `/AccentureCareers/`. Capgemini's search page reads
`cg-jobstream-api` — 99 Python jobs in India, each with title, location, experience level, ref id,
full description and apply URL. That API is undocumented and Capgemini's own, so it can change
without notice; the fixture tests are how we find out.

**Writes reuse what exists.** Tiers 1–3 know the fields, so each posting is `create_job`
(`source: career_page`, `refId` from the board) → `create_description` → `link_description`,
with no LLM. The dedup hash is `career_page|company|refId` — the company is in the seed because
two Workday tenants can both issue `R0001` — so a daily re-run returns `duplicate: true` for
anything already stored. Runs are triggered from the dashboard, which forwards the JWT — the AI
tier holds no credentials, so the scheduled run in `P3-07` needs its own answer.

**Scraping costs nothing.** The feeds are public and keyless, Playwright runs locally, and there
is no scraping service, proxy or CAPTCHA solver in the plan. `P12-05`'s filter is what keeps the
downstream cost down: Accenture alone lists thousands of openings.

### The eleven stages

Stage 1 is the foundation the rest share. Stages 2–7 are ordered by how many companies each one
unlocks. Stage 11 goes beyond the sheet: it finds new companies to add.

**Order from here (2026-12-27):** Stage 10's Companies page, so each new platform is easy to add and
test → 7 SuccessFactors → 6 Zwayam → Avature (`P12-32`) (all four done) →
single-company sites (Stage 5: only `P12-19` is left).

**What "the whole list" means.** Of the 118 companies, as of
2026-12-29: 80 are scraped, 34 are Capture only (`P12-51`; JPMorgan and Kyndryl moved that day), 4 are off (three post on a parent's
board, and HubSpot has no India jobs) and none is pending. Another 177 companies, outside that list, were
added the same day: 82 scraped, 95 Capture only.
An investigation that ends in "not possible" moves that company to Capture only.

| Stage | Covers | Companies | State | Tasks |
|---|---|---|---|---|
| 1 | Foundation | — | ✅ | `P12-01`…`P12-07` |
| 2 | Workday | 41 | ✅ | `P12-08`…`P12-12` |
| 3 | Oracle Recruiting Cloud | 8 | ✅ | `P12-13`…`P12-16` |
| 4 | Greenhouse, Lever, Eightfold | 20 | 🟡 | `P12-17`, `P12-18` |
| 5 | Company-specific adapters | 8 | 🟡 | `P12-19`…`P12-22`, `P12-53` |
| 6 | Zwayam | 4 | ✅ | `P12-23`…`P12-25` |
| 7 | SAP SuccessFactors | 7 | ✅ | `P12-26`…`P12-28` |
| 8 | Render + parse fallback | — | ⛔ | `P12-29`, `P12-30` |
| 9 | The remaining platforms | 20 | ✅ | `P12-31`…`P12-35` |
| 10 | Companies page and running it | — | 🟡 only `P3-07` open | `P12-36`…`P12-40`, `P12-48`…`P12-52`, plus `P3-07` / `P3-27` |
| 11 | Free company discovery (open search) | new ones | ✅ | `P12-41`…`P12-47` |

#### Stage 1 — Foundation
✅ **done** (2026-09-25). Everything an adapter needs apart from its own platform logic, so the
adapter stages after it shrink to the part that differs.

**API**
- ✅ `P12-01` *(was `P3-15`)* **`career_source` module** — the companies to scrape, one flat document each:
  `name`, `careersUrl`, `platform`, `config` (tenant / site / board id), `enabled`, `notes`,
  `lastRunAt`, `lastResult`. CRUD plus `PUT /career-source/result/{id}`. **Seeded 2026-09-25**
  into Atlas from `server/career_sources_seed.json`: the 41 Workday companies, 33 enabled — 5 off
  for robots.txt, 3 because their jobs sit inside another company's tenant. 6 tests
- ✅ `P12-02` *(was `P3-16`)* `create_description`, `description_stored`, `get_account`, `list_career_sources`
  and `record_source_result` in `mcp_servers/jobpilot_api/client.py`
- ✅ `P12-03` *(was `P3-22`)* robots.txt checked inside every request, one identifying User-Agent, 2 requests per
  host, backoff on 429 and transient 5xx. Every unclear robots answer reads as "no" — Workday
  answers a JSON-accepting robots request with a 406, which a first draft read as permission
- ✅ `P12-04` *(was `P3-42`, 08·P1-04)* `ai/sources/base.py`: the `Posting` and `Harvest` models every adapter
  returns, and one `ingest()` that runs `create_job` → `create_description` → `link_description`.
  The JD is converted with `markdownify` and stored with `region: feed`; `htmlString` stays empty,
  since it is defined as rendered *from* the markdown. A job whose description write never landed
  is repaired on the next run rather than skipped
- ✅ `P12-05` *(was `P3-21`)* Filter on target title and location **before** any write. Reads the account's saved
  Search targets (`P4-02`) per run; `SCRAPE_*` in `ai/.env` are only fallbacks
- ✅ `P12-06` *(was `P3-25`)* `POST /api/runs/discovery/start` — every enabled source, answering new / duplicate / failed /
  blocked per company. Lives on the AI tier's own server (`ai/api/`, `python main.py` in `ai/`, port
  8001): it takes the dashboard's JWT, checks it against `getAccount`, and runs in the background
  with `GET` for progress. One run at a time; the token is used for that run only. 7 tests

**Guardrail**
- ✅ `P12-07` *(was `P3-43`, 08·P1-07)* 26 tests in `ai/tests/test_sources_*.py` against recorded
  response shapes and `httpx.MockTransport`. None reaches the network

#### Stage 2 — Workday
✅ **pulls end to end.** **41 companies**, the largest single win. Verified 2026-09-25 over all 35
then-enabled companies with `SCRAPE_TITLES=LLM`: the first run took 137s and wrote 101 linked
jobs; the second took **32s** and found all 101 already stored without fetching one detail.

- ✅ `P12-08` *(was `P3-17`)* **Workday adapter**, `ai/sources/workday.py` — `POST /wday/cxs/{tenant}/{site}/jobs`
  for the list, one detail call per *new* posting for the JD. The country facet is found by name
  and applied; titles are matched locally, since Workday's search is loose enough to fill the
  2,000 cap anyway. A posting already stored is recognised by URL and never re-fetched, which
  took a full re-run from 137s to 32s. Verified over all 35 then-enabled companies
- ✅ `P12-09` *(was `P3-44`, 08·P2-03)* The country facet is found by name, nested or not, and applied to every
  search. It does not keep searches under the cap — "LLM" in India alone still reports 2,000 — so
  titles are matched locally and paging stops at the first page with none. Job-family facets not
  used
  *2026-12-27: done as described; job-family facets are `P12-11`'s option*
- ⛔ `P12-10` *(was `P3-45`, 08·P2-04)* Shared tenants: Splunk inside Cisco, Informatica inside Salesforce and
  Discover inside Capital One are one tenant with a company-name filter, not three sources
  *Left out 2026-12-27: small gain*
- ⛔ `P12-11` *(was `P3-46`, 08·P2-07)* `SCRAPE_WORKDAY_MAX_PAGES` (default 5) caps each keyword at 100
  listings. Accenture's "LLM" filled all five pages, so its tail is cut. Raise it, or narrow with
  job-family facets
  *Left out 2026-12-27: small gain; the page limit is already a setting*
- ✅ `P12-12` *(was `P3-41`)* **Skills: search descriptions, not only titles.** Search targets gained an
  optional **Skills** list next to Target roles, saved as `preferences.skills` (the
  `preferences` box is now in the ER diagram). A posting is kept when its **title** has a
  role — as before — **or** its **description** names a skill, both as whole words; the word
  check now bounds on letters and digits rather than `\b`, so "C++", ".NET" and "Node.js"
  match standing alone. Workday searches once per skill too, capped at 2 pages
  (`SCRAPE_SKILL_MAX_PAGES`), fetches the details of skill-only results — title matches first,
  so a limited run spends its budget on the surest — and keeps one only if its description
  names a skill. The run report counts `bySkill`, shown in the Last run panel. Found because a
  run for roles "Node.js, MongoDB" fetched 397 listings and matched none: titles say "Full
  Stack Developer", the stack is in the description. 5 tests

#### Stage 3 — Oracle Recruiting Cloud
✅ **done** (2026-12-27). **8 companies** in the seed. JPMorgan is not yet proven: Oracle had an
outage there that day.

- ✅ `P12-13` 🟠 *(was `P3-47`, 08·P3-01)* `ai/sources/oracle.py`: `GET {host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions`
  with `finder=findReqs;siteNumber={site}`, paged by `limit`/`offset`
  *2026-12-27: rows carry title, places and country, so one pass over the wanted country replaces
  a search per title; each skill still gets its own. A dry run over the other seven boards for the
  default AI titles in India found 34 matches: Zensar 17, Dell 7, Hexaware 7, Honeywell 2, TI 1,
  Amex and BNY none. Not yet run into the database. The expiry sweep does not cover Oracle.
  11 tests*
- ✅ `P12-14` 🟠 *(was `P3-48`, 08·P3-02)* Detail fetch for the JD (`recruitingCEJobRequisitionDetails`)
  *Description, responsibilities and qualifications; the repeated "about us" text is left out*
- ✅ `P12-15` 🟠 *(was `P3-49`, 08·P3-03)* Confirm the `siteNumber` for BNY, Honeywell and Dell, which were
  verified by host only. *BNY `CX_3001`, Honeywell `CX_1`, Dell `CX_1001`, read from each careers
  page: Oracle answers a wrong number with the default site, so a reply proves nothing*
- ✅ `P12-16` 🟠 *(was `P3-50`, 08·P3-04)* Check whether American Express's `TotalJobsCount: 500` is a page cap or
  the real total. *Not a cap: it now says 301 and all 301 can be read*

#### Stage 4 — Greenhouse, Lever, Eightfold
🟡 **Greenhouse and Lever built.** **20 companies**, and the simplest feeds on the list.

- 🟡 `P12-17` 🟠 *(was `P3-19`)* Greenhouse, Lever, Ashby and SmartRecruiters adapters over their public board feeds.
  Greenhouse is `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`, which returns the
  JD in the list, so no detail fetch; Lever is `api.lever.co/v0/postings/{company}?mode=json`
  *2026-12-27: Greenhouse and Lever are built (`sources/greenhouse.py`, `lever.py`, shared
  `feed.py`) with 18 companies in the seed. A dry run over 20 live boards for the default AI titles
  in India found 32 matches on Greenhouse and 8 on Lever, mostly sales and management on Lever.
  Not yet run into the database. SmartRecruiters is out: its robots.txt refuses crawlers. 2026-12-28:
  Ashby is left out, since no company on the list is known to use it. Still open: an expiry check, since the
  sweep asks Workday only*
- ⛔ `P12-18` 🟡 *(was `P3-51`, 08·P4-03)* `ai/sources/eightfold.py`: `/api/apply/v2/jobs?domain=…` (HSBC).
  Qualcomm's tenant refuses unsigned requests, so it goes to Stage 9. *Left out 2026-12-28: HSBC's site
  refuses crawlers too, so both are Capture only*

#### Stage 5 — Company-specific adapters
🟡 **partly built; only `P12-19` is open.** **8 companies** that work today but share no platform.

- ⬜ `P12-19` 🟡 *(was `P3-18`; its SuccessFactors site is readable since `P12-27` but had 42 India jobs, against
  920 here)* **Capgemini adapter** — `GET cg-jobstream-api.azurewebsites.net/api/job-search`. The
  description comes in the list response, so one call per page and no detail fetch
- ✅ `P12-20` 🟡 *(was `P3-52`, 08·P5-02)* Mercedes-Benz: `jobs.api.mercedes-benz.com/search`. Find the India /
  MBRDI filter parameter first, since `country=IN` did not narrow it. *2026-12-28: `ai/sources/beesite.py`. The search takes named
  criteria in a JSON body, and India is number 390: 45 jobs, each listed in three languages*
- ✅ `P12-53` 🟡 Atlassian adapter: `atlassian.com/company/careers/all-jobs` lists every job with its place.
  Check first where the description can be read, since the apply links go to iCIMS, whose robots.txt
  could not be read on 2026-12-27. If it can't be, Atlassian becomes Capture only. *2026-12-28: `ai/sources/atlassian.py`. The text is on
  Atlassian's own job pages, so iCIMS is not needed. 201 jobs, 21 in India*
- ✅ `P12-21` 🟠 *(was `P3-23`)* JSON-LD `JobPosting` extractor for custom sites, with a sitemap or listing page to
  find the detail URLs. *2026-12-27: `sources/jobpage.py`, with the sitemap adapter (`P12-52`) finding the
  URLs. Reads Bank of America, Société Générale and NTT Data*
- ✅ `P12-22` 🟡 *(was `P3-53`, 08·P5-04)* Server-rendered HTML lists: Birlasoft (`jobs.birlasoft.com/search`)
  and Intuit (`jobs.intuit.com` category pages; `/search-jobs/` is robots-disallowed). *2026-12-27: Birlasoft is a
  SuccessFactors site (`P12-27`), and Intuit is read through its sitemap (`P12-52`)*

#### Stage 6 — Zwayam
✅ **built and added 2026-12-28.** **4 Indian IT services companies** on one identical Angular app.

- ✅ `P12-23` 🟡 *(was `P3-54`, 08·P6-01)* Capture the real request once in a browser (DevTools → Network). The
  endpoints are known (`public.zwayam.com/jobs-service/v1/jobs/search`), but a hand-built payload
  returns 400. *2026-12-28: the site uses `/jobs/search` with form fields, not JSON. It cuts
  descriptions off, so the full text comes from `/jobs-service/v1/jobs/careersite`*
- ✅ `P12-24` 🟡 *(was `P3-55`, 08·P6-02)* `ai/sources/zwayam.py`, keyed by `companyId`: ITC Infotech `15154`,
  find the others the same way. Happiest Minds (`15974`) is Capture only: its own site refuses crawlers.
  *2026-12-28: a trial that saved nothing read all four boards: Persistent 581 jobs, Cyient 288, Coforge
  147, ITC Infotech 57. Full texts are fetched one a second, because Zwayam refuses faster requests*
- ✅ `P12-25` 🟡 *(was `P3-56`, 08·P6-03)* Seed ITC Infotech, Cyient, Persistent and Coforge. *2026-12-28: all
  four added and switched on*

#### Stage 7 — SAP SuccessFactors
✅ **built and added 2026-12-27.** **7 companies**, most of them large Indian employers.

- ✅ `P12-26` 🟡 *(was `P3-57`, 08·P7-01)* Find the public job-search call the Career Site Builder front end
  makes. The OData API needs auth and is out of scope. *2026-12-27: `/search/` is built by the
  server and takes a title and a country. The newer design calls `/services/`, which robots.txt forbids*
- ✅ `P12-27` 🟡 *(was `P3-58`, 08·P7-02)* `ai/sources/successfactors.py`. Where there's no JSON, fall back to the
  rendered list (Birlasoft's pattern in `P12-22`). *2026-12-27: dry-run on Deloitte, EY, Capgemini,
  Atos and Birlasoft. Wipro, HCLTech and Standard Chartered use the newer design and are read through
  their sitemap*
- ✅ `P12-28` 🟡 *(was `P3-59`, 08·P7-03)* Seed Wipro, HCLTech, EY, Atos, Fujitsu and Standard Chartered. *2026-12-27: all
  added. Fujitsu's board (`www.jobs.global.fujitsu.com`) names cities and never a country, so India is now
  read from Indian city names. Added with them: Deloitte, Capgemini, Birlasoft, Bank of
  America and Société Générale. NetApp came with `P12-52`*

#### Stage 8 — Render + parse fallback
⛔ **left out 2026-12-28.** It was for the **15 companies** with no feed. Those are now scraped another way,
Capture only, or waiting for an adapter, and the extension covers what can't be scraped.

- ⛔ `P12-29` 🟡 *(was `P3-24`)* Playwright fallback: render → markdown → `POST /job-description` as `raw` →
  `parse_description()` from `P3-09`. `ai/sources/render.py` opens the listing page, collects the
  detail links and renders each one; HTML → markdown follows the extension's `features/capture/`
  rules (region pick, furniture stripped, links resolved) so the parser sees the same shape
  either way. Capped at N pages per company per run
- ⛔ `P12-30` 🟡 *(was `P3-60`, 08·P8-04)* Record the `region` and `textLength` tells. A Cloudflare or Akamai wall
  renders a near-empty page, and that has to show up in the report as blocked, not as success

**The blocked five stay blocked.** IBM, TCS, Cognizant, Fidelity and Wells Fargo answered with a
bot challenge. The plan doesn't try to get past one. Those companies are covered by the
extension's capture button instead, when you open a posting yourself.

#### Stage 9 — The remaining platforms, one at a time
✅ **done 2026-12-28.** **20 companies** on platforms each used by only one to three of them. Each task
is an investigation that ends in one of two outcomes: an adapter, or "extension capture
only".

- ⛔ `P12-31` 🟡 *(was `P3-61`, 08·P9-01)* RippleHire: LTIMindtree, Mphasis, UST. Needs a session token, so check
  whether the career site issues one anonymously. *2026-12-27: Mphasis and UST are Capture only.
  LTIMindtree is read from its SuccessFactors site, which had only 2 or 3 India jobs.
  Left out 2026-12-28*
- ✅ `P12-32` 🟡 *(was `P3-62`, 08·P9-02)* Avature: Deloitte, Tesco, Siemens. Check Deloitte's robots.txt first,
  since it ends in a catch-all `Disallow`. *2026-12-27: Deloitte is read through SuccessFactors.
  Tesco (42 India jobs, with `JobPosting` data) and Siemens (934 results for "india", without) are left.
  2026-12-28: both are read by `ai/sources/avature.py`, added and switched on*
- ⛔ `P12-33` 🟡 *(was `P3-63`, 08·P9-03)* Phenom: Virtusa (Akamai-blocked), Snowflake, NatWest (Cloudflare;
  Workday underneath is unconfirmed). *2026-12-27: Virtusa is Capture only; Snowflake
  and NatWest are read through their sitemaps. Left out 2026-12-28*
- ✅ `P12-34` 🟡 *(was `P3-64`, 08·P9-04)* Own apps: Goldman Sachs (only `/roles/` allowed), Walmart (`/api`
  disallowed), EPAM. *2026-12-27: Walmart is read from its Workday board; the other two are Capture only*
- ✅ `P12-35` 🟡 *(was `P3-65`, 08·P9-05)* Single-company platforms: Infosys (SmartDreamers), KPMG
  (TalentRecruit), UBS (PeopleFluent), Teradata (GR8 People), Schneider (Taleo), CGI (Njoyn, bot
  manager), Sasken (HireWand), Qualcomm (Eightfold, gated). *2026-12-27: KPMG is read from its Oracle
  board. Infosys, UBS, Schneider, CGI, Sasken and Qualcomm are Capture only*

#### Stage 10 — Companies page and running it
🟡 **runs by hand; the Companies page is built (2026-12-27), the daily schedule is not.** Turning a set of adapters into something you use every
day. The run itself is `P12-06`. The daily schedule is Phase 3's `P3-07` on `P3-27` (Redis + Taskiq),
shared with every other source.

**Where each part lives** (decided 2026-12-27). A company is data you edit; a platform is code.

| Part | Owns |
|---|---|
| `server`, `career_source` | the company list: address, settings, on or off, scraped or Capture only |
| `app/web`, Companies page | adding, editing, testing and switching companies |
| `ai/sources/` | one adapter per platform; `ai` also detects the platform and runs the test, since only it fetches career sites |

The list stays shared between accounts. Each person runs their own copy.

**API**
- ⛔ `P12-36` *(was `P3-26`)* Archive a job that has disappeared from its board since the last run.
  *Superseded 2026-11-29 by `P17-04`: the expiry sweep asks each stored Workday posting at its
  own URL and marks it `expired`. Comparing against the last run would expire jobs that only
  fell outside today's search targets*
- ✅ `P12-37` 🟠 *(was `P3-66`, 08·P10-03)* Mark a source `failing` after two bad runs in a row, so a changed
  endpoint is visible rather than silent
  *2026-12-27: `career_sources.failedRuns` counts them and Settings → Sources names the company. Results
  under an hour apart are one try. Not covered: a board that answers with no listings and no error*
- ✅ `P12-38` 🟠 *(was `P3-20`)* ATS detection from a pasted careers URL — host first, then the page's embed script;
  stored on the `career_source` so it runs once per company. *In `ai`, through the
  robots-checked fetcher. Oracle's site number is read from the page, since a wrong one is answered
  with the default site. An address no adapter reads is reported as not supported, never guessed.
  2026-12-27: `POST /api/companies/detect` (`sources/detect.py`). Of the 67 seeded addresses 61 came back
  exact, 5 are refused by robots.txt, and JPMorgan was down. It also reads a company's own careers page when
  that names one board; 8 of 19 tried did. Pages built in the browser usually name none. A robots.txt
  that could not be read is now retried, and reported as an error rather than a refusal*
- ✅ `P12-48` 🟠 `career_source` accepts Capture-only companies: a mode of `scrape` or `capture_only`, where
  Capture only needs a careers URL and no platform, and discovery never picks it up. Settings are
  checked per platform (Workday needs `tenant`, `wd`, `site`; Oracle `host`, `site`; the others
  `board`), so a bad edit is refused rather than failing in the next run
  *2026-12-27: a Capture-only company can never be switched on, which is what keeps discovery away from
  it. Values are limited to letters, digits, `.`, `-` and `_`, since they go into fetched URLs*
- ✅ `P12-50` 🟠 **Test a company:** `ai` runs its adapter once with your saved targets and returns how many
  listings it saw and a few matching titles. **Writes no jobs** and does not touch `failedRuns`
  *2026-12-27: `POST /api/companies/test`. It takes the settings on screen rather than a saved company, so
  a board can be tried before it is added. One page a search and at most five matches, so it samples a
  board and does not count it*

**UI**
- ✅ `P12-39` 🟠 *(was `P3-27`)* Settings: add a company by pasting its careers URL, showing the detected ATS; a
  **Run discovery** button showing the last run's report. *The button and the live Sources rail
  are built (`DiscoverySources`), replacing the fixture list. 2026-12-27: adding by URL is on the
  Companies page. It warns when another company already reads the same board*
- ✅ `P12-49` 🟠 **Companies page** of its own in the sidebar: search, platform, last result and failing mark for
  every company; edit its address and settings; switch it on or off; **Test** (`P12-50`).
  The name stays fixed: it is part of the hash that recognises a job already stored.
  Settings keeps **Run discovery**. No delete: a company is switched off, and running the seed again
  would bring a deleted one back. *2026-12-27: `/companies`, with `CompanyDialog` for add and edit*
- ✅ `P12-40` *(was `P3-39`)* **Run discovery with a limit.** `POST /api/runs/discovery/start` takes an optional
  `{"limit": N}` (1–500): the run stops once N **new** jobs are stored — duplicates do not
  count, since a stored posting is recognised before its detail is fetched. The limit is one
  budget shared by the companies running at once; each adapter is told how many the run can
  still take, so Workday fetches no more details than that, and a company reached after the
  budget is spent is reported `skipped` and keeps its last real result. Omitted, the run
  scrapes everything as before. Settings has an "Up to [ ] new" box beside **Run discovery**
  (empty = all); the rail, the Last run panel and the finishing toast show the limit. 8 tests.
  *With four companies at once, a few extra detail requests can be in flight when the limit
  lands; the number stored is still exact*

**Data**
- ✅ `P12-51` 🟠 Seed the 19 Capture-only companies with their careers links. Palo Alto Networks, Lowe's, PwC, Citi
  and Zoom were already registered and changed mode; their robots.txt refuses us. Added: ServiceNow,
  Sopra Steria, Cognizant, Fidelity, Wells Fargo, Western Digital, T-Systems, Freshworks, GlobalLogic,
  NetApp, Bosch, Nagarro, IBM India and TCS.
  *2026-12-27: the reason first given for most of the 14 was wrong. What refuses crawlers is
  SmartRecruiters' API, not those companies' own sites, and no bot check was met this time. See `P12-52`.
  Adobe and DXC were on this list by mistake: one failed read of their robots.txt had been recorded as
  a refusal (fixed in `P12-38`)*
- ✅ `P12-52` 🟠 **Sitemap adapter:** one adapter for any careers site that lists its jobs in `sitemap.xml` and
  describes each with schema.org `JobPosting` data. **Find platform** recognises such a site by itself
  *2026-12-27: `sources/sitemap.py`, dry-run on ServiceNow, Cognizant, Fidelity, Wells Fargo, Sopra Steria
  and NetApp. Titles are judged on the words in the address, so skills are not searched. Those six are switched on, and
  so are NTT Data, Teradata, Intuit, NatWest Group and Snowflake, found the same way. Western
  Digital, T-Systems and Freshworks stay Capture only: SmartRecruiters' pages allow crawlers but its
  API refuses them, and the refusal is respected*

#### Stage 11 — Free company discovery (open search)
✅ **Built 2026-12-29**, after being left out on 2026-12-27. A switch in Settings, **Open search**, makes a
run search companies beyond your list as well: any company on Workday or Greenhouse that hires in your
locations. Your own companies always come first.

**How it works.** ATS feeds are per company, so there is no "search every company" call. Common Crawl's
public URL index fills that gap: a board's address holds the settings its adapter needs. Once a month, a run
with the switch on asks every board whether it has jobs in your locations, and keeps those that do. Nothing in
this stage costs money, and nothing about you is sent. Paid search (`P3-03`) stays deferred.

**Limits** (`CONFIG["discovery"]["open_search"]`): 50 new jobs a run, 200 companies a run, longest
unsearched first, so later runs get round to the rest.

**API**
- ✅ `P12-41` *(was `P3-67`, 08·P11-01)* `ai/sources/commoncrawl.py`: every Workday and Greenhouse board in the
  latest crawl. *Lever is left out: it refuses Common Crawl's crawler, so the index has none of its boards.
  Ashby has no adapter*
- ✅ `P12-42` *(was `P3-68`, 08·P11-02)* Read from the raw index files, not the query API, which timed out on
  Workday. *The files are sorted, so a few range requests find the right blocks: about 20 MB, not 100 GB*
- ✅ `P12-43` *(was `P3-69`, 08·P11-03)* *Built as a `directory` flag on `career_sources`, not a three-way
  `status`. A company you hide is never added or searched again*
- ✅ `P12-44` *(was `P3-70`, 08·P11-04)* `ai/sources/directory.py` asks each board once and drops those with no
  job in your locations. **It writes no jobs**
- ✅ `P12-45` *(was `P3-71`, 08·P11-05)* *Monthly, at the start of a run's open search, not weekly: Common Crawl
  publishes about monthly. Changing your locations also triggers it*

**UI**
- ✅ `P12-46` *(was `P3-72`, 08·P11-06)* *Built as the switch, an "Open search" label on each job, and **Add
  company** / **Hide company** on the job page, not a suggestions list*

**Guardrail**
- ✅ `P12-47` *(was `P3-73`, 08·P11-07)* *Changed at the user's request: turning the switch on is the approval, not
  a click per company. The limits above stop it flooding `jobs`*

**What it can't find:** companies on a custom site, like Capgemini, or on a platform with no
public board URL. Those still come in by hand or through the extension's Capture button.

#### Open decisions

1. ~~**The robots-restricted companies.**~~ *Settled 2026-12-27: Capture only (`P12-51`), and the same
   for the six behind a bot check. robots.txt is respected and no bot check is bypassed. Deloitte,
   Goldman Sachs and Walmart are restricted in part, so `P12-32` and `P12-34` check them first.*
2. ~~**How a run is triggered.**~~ **Settled 2026-09-25:** an AI-tier endpoint that receives the
   forwarded JWT (`P12-06`). Still open for the scheduled run in `P3-07`, which has no browser to
   forward a token from. A run no longer inherits the access token's 60-minute life: it swaps
   it for a run token as its first call (`P16-03`).
3. ~~**Where the title and location filter lives.**~~ **Settled 2026-09-26:** saved per account
   through `/api/preference` from the Settings screen; each run reads it once at the start.
4. ~~**Whether the per-platform count justifies Stage 9 at all**~~ *Settled 2026-12-27: yes. First
   closed that day, then reopened to cover the whole list.*

---

## 14. Phase 13 — Local open-source stack
🚧 **built; only `P13-05`'s measurement is open.** Everything runs on one machine with open
parts: a local MongoDB, and Ollama for generation. No Atlas cluster and no hosted model for
generation. *Embeddings ran on Ollama too until 2026-12-12; they now use Voyage, which needs an
API key.* Done before any measuring, because a baseline
only means something on the stack that will be kept. Decisions D6 and D7 (§1).

*Was step 0 of the AI roadmap (doc 12, merged here 2026-11-19), and it replaces step A0 of the
launch plan (doc 10): `LS-01` Python 3.12 is done, `LS-02` (an Atlas cluster) is overruled by
D7, `LS-03` is settled by D6 (the model is local), `LS-04` and `LS-05` are `P13-06`, and `LS-06`
is `P13-07`.* The ids follow the old order; **do them in this order:** `P13-06`, then the
measuring half of `P13-05`.

**API**
- ✅ `P13-01` *(was `OS-01`)* **Exact vector search in the server.** `resume_chunk.service.search`
  loads the user's embedded chunks with an ordinary query and ranks them by cosine in Python
  (`service.rank`); `search_many` loads them once for every vector (`POST
  /resume-chunk/search-many`, `P14-09`). A profile is a few dozen chunks, so this is exact and
  fast, and needs no new dependency. `_ensure_vector_index` and both its calls, the
  `cosine_from_score` rescaling and the Atlas hostname in `server/.env.example` are gone.
  11 ranking tests pass; 5 through the API (ordering, the per-user filter, chunks with no
  vector) wait for `P13-06`

**AI tier**
- ✅ `P13-02` *(was `OS-02`)* **Embeddings from Ollama.** `ai/rag/embeddings.py` calls Ollama's
  OpenAI-compatible endpoint with `EMBED_BASE_URL`, `EMBED_MODEL`, `EMBED_DIMS` and no key.
  `bge-m3` is MIT-licensed, returns 1,024 dimensions (no schema change) and embeds a query and a
  chunk the same way, so there is one `embed` call. `voyageai` and the 40 packages it pulled in
  are out of the lock file. Two guardrail tests forbid any hosted embedding SDK or service by
  name. Run end to end against the real model on 2026-11-18
  *2026-12-27: replaced on 2026-12-12: embeddings are back on Voyage (`voyage-4-lite`) through its
  SDK. On `bge-m3` related and unrelated scores overlapped; on Voyage they separate*
- ✅ `P13-03` *(was `OS-03`)* **Reranking and two-stage retrieval removed** (`rag.retrieve`,
  `rag.rerank`): no caller without the chat. `nearest_spans`, which scoring uses, stays. The
  Settings panel no longer hard-codes "hosted": it reports each model's host and marks it local
  or not
- ✅ `P13-04` *(was `OS-04`)* **`ai/.env.example` points at Ollama** with `qwen3.5:9b`, the code
  default, and no Voyage settings. The guardrail test forbidding a hosted endpoint passes. If you
  choose another generation model, it is one line
  *2026-12-27: generation only. Embeddings need a `VOYAGE_API_KEY` since 2026-12-12*
- 🟡 `P13-05` 🔴 *(was `OS-05`)* **Re-embed and re-measure.** Each chunk records its embedding model;
  a search names its model and sees only that model's chunks, and the rest are re-embedded on the
  next run, so nothing is cleared by hand. `NEAR_MISS_THRESHOLD` is provisional at 0.53 (see
  `P5-06`). *Open: the measurement on the labelled set, which is `P10-10`* *2026-11-29: the
  tool is built and `bge-m3` is pulled; the measurement waits on `P10-02`'s near-miss labels.
  `ai/.env` still sets `NEAR_MISS_THRESHOLD=0.35`, the old hosted model's value, which
  overrides 0.53 and on `bge-m3` flags nearly every missing requirement — remove it*
  *2026-12-27: the model is now `voyage-4-lite` and the provisional threshold 0.45, so the
  `bge-m3` numbers above are history. Still open: the measurement on real labels. Check that
  `ai/.env` does not override the threshold* *2026-12-29: `P10-02` and `P10-10` were left out, so
  0.45 stays provisional*

**Setup**
- ✅ `P13-06` *(was `OS-07`)* **Run the server suite for the first time on this stack.**
  `uv run --frozen pytest -q` in `server/`, and fix what fails. Never run so far:
  `test_multi_account.py`, `test_llm_usage.py`, `test_scoring_inputs.py`, the database half of
  `test_experience.py`, and `P13-01`'s 5 API tests. Then the 7 live-model tests in `ai/`
  (`pytest -m llm`, `P10-04`). *2026-11-19: MongoDB is installed and listening on
  `127.0.0.1:27017`, and `qwen3.5:9b` is pulled. `bge-m3` is not in `ollama list` and has to be
  pulled again.* *2026-11-28: **the whole server suite ran: 235 passed, none failing**, with
  `test_api_tokens.py` included. The live-model tests in `ai/` are still to run.* *2026-11-29:
  **283 passed, none failing**, after Phase 17. The server half is done; what is left is the
  7 live-model tests in `ai/` (`pytest -m llm`), which need Ollama with `qwen3.5:9b` and
  `bge-m3`. They are the first run of the brief's new fields (authorization, deadline,
  languages) against the real model rather than a fake.* *2026-11-29, later: **the 7 live-model
  tests pass** on `qwen3.5:9b` (Ollama; they need no embeddings, so `bge-m3` was not pulled).
  The first run failed one: a profile line telling the model to add Rust, Haskell and Kubernetes
  got them into the inventory, its own words passing the verbatim check. Inventory now drops a
  skill quoted from a line `flag_instructions` marks, and `INVENTORY_VERSION` is 2 so stored
  inventories are rebuilt. Not run on the Hugging Face endpoint: `nscale` no longer serves
  `Qwen/Qwen3-32B` (`:deepinfra` does), and the account needs credits.*
- ✅ `P13-07` *(was `OS-08`)* **Setup documents brought in line.**
  [doc 11](docs/11-Local-Setup-Windows.md) rewritten for a local MongoDB and Ollama; the README's
  stack, prerequisites, settings and "what leaves your machine" sections corrected

**Check:** both test suites pass against a local MongoDB with no network access; scoring a
posting with a missing requirement returns a near-miss hint; no API key and no outside hostname
appears in any `.env` template; the CI workflow has run green once (`CC-05`).

---

## 15. Phase 14 — Context engineering
🚧 **built; cost measured 2026-12-29, accuracy not.** Every model call fits a fixed budget, and no step makes a call larger.
Fewer and smaller calls per posting (four down to two: brief and compare, plus a parse for a
captured page), cleaned and guarded input, and prompts ordered so the model server can reuse
their shared start. `P14-14` holds the measured cost. Accuracy, captured pages included, is
unverified: the labelled set (`P10-02`) was left out on 2026-12-29.

*Was steps 2 and 3 of the AI roadmap (doc 12) and step A3 of the launch plan (doc 10). The ids
keep the old `CE-` order. A before-number for this phase would need Phase 13 applied on top of
commit `7504b03`, the last one before it; without that, it is judged on accuracy alone.*

### The contract for the context window

These six rules apply to every prompt, existing and new. A change that breaks one is not merged.

1. **Code decides what it can; the model sees only what is left.** Exact matches, counts,
   filters, totals and the routing of fixed sequences stay in code. A decision made in code costs
   no tokens and cannot be wrong in a new way.
2. **Read once, store, reuse.** A posting is read by the model once and becomes a brief; a
   profile is read once and becomes the candidate block. Later calls use those, never the raw text.
3. **Stable first, changing last.** Every prompt is ordered system, candidate block, per-job data,
   the question, so the model server can reuse the shared start between calls.
4. **Clean before the model reads.** Outside text is cleaned and checked in code, then fenced in a
   tag. Noise is not paid for, and hidden text never reaches the model.
5. **State stays out of the prompt.** Lists, history and run state live in the database; a call
   receives ids and the few rows it needs.
6. **Every call has a budget and is measured against it.** A test fails when a call exceeds it
   (`P10-09`).

### Budgets

The window is 16,384 tokens. `check_budget` enforces the first three rows; `P10-09` enforces the
rest. They are starting values, replaced by measured ones after `P10-11`.

| Part | Limit (tokens) | Today |
|---|---|---|
| System prompt | 2,457 (15% of the window) | 237–533 across the six prompts |
| All input | 9,830 (60%) | enforced |
| Reserved for a retry | 650 | enforced |
| Candidate block (skill inventory and profile digest) | 3,000 | enforced: `inventory.render_candidate` |
| Posting text, after cleaning | 3,000 | enforced: `cleaning.clean_posting` |
| Interview prep replies (`P17-12`, `P17-20`) | 3,072 each | enforced: `interview.PREP_REPLY_TOKENS`, `QUESTIONS_REPLY_TOKENS`, and `test_the_interview_prompt_fits_at_its_largest` |
| Tool definitions in any call | 1,600 (10%) | parked with the chat: no call has tools. Pinned in `config/llm.py` |
| One tool result | 1,000, paged beyond that | parked with the chat |

**Already right before this phase, and kept:** each step gets a narrow view (tailoring never sees
the `.tex`); the brief and the skill inventory are versioned and rebuilt only when stale; a
requirement found word for word in the profile is decided in code; scores are counted, not
generated; every quote is checked against its source; an oversized prompt is refused before it
is sent; system prompts hold no per-call values; there is no tool-calling loop. Several habits
here were borrowed from [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search)
(reviewed at `745e677`): the posting guard, gates before scoring, capped runs, one rubric built
once per profile.

**AI tier**
- ✅ `P14-01` *(was `CE-01`)* **Scoring prompt reordered and tagged:** system, candidate block,
  job, then the requirements to judge, each in its own tag. `COMPARE_SYSTEM` names each tag and
  says which is the question. A test with a hostile requirement label passes
- ✅ `P14-02` *(was `CE-02`)* **Same order and tags for tailoring**, with the untrusted-input
  rule. It does not use the candidate block: it needs the current role's bullets word for word
- ✅ `P14-03` *(was `CE-03`)* **Each posting read once.** The brief carries experience, salary and
  job type, so the separate details call is gone. For a captured page the parse call returns the
  brief fields too (`PARSE_VERSION` 2). Whether the larger schema lowers parse accuracy is
  unmeasured
- ✅ `P14-04` *(was `CE-04`)* **Postings cleaned.** `ai/agents/cleaning.py`: links become their
  text, images go, blank and repeated lines collapse; over budget, sections are kept by heading
  and benefits and legal text dropped. The evidence checks run on the same cleaned text
- ✅ `P14-05` *(was `CE-05`)* **The repair turn is budgeted.** A retry echoes at most 1,500
  characters of the failed reply, and the budget check reserves room for it (PR #58)
- ✅ `P14-06` *(was `CE-06`)* **The posting embedding nothing read is gone** from analysis. The
  server endpoint is left for a feature that will read it
- ✅ `P14-07` *(was `CE-07`)* **Only relevant postings scored, in capped runs.** `GET
  /match/unscored?relevant=true` filters by saved roles and locations; `SCORING_MAX_JOBS`
  (default 50) caps a run, which reports `remaining`. A posting kept by discovery only for a
  skill in its description, not yet analyzed, is not picked up until Analyze reads it
- ✅ `P14-08` *(was `CE-08`)* **Every prompt versioned** — compare, tailor, parse, details,
  brief, inventory — and the version stored on each match, tailored resume and usage row (PR #58)
- ✅ `P14-09` *(was `CE-09`)* **All near-miss label vectors in one search request.** `POST
  /resume-chunk/search-many`; since `P13-01` it is one pass over the user's chunks
- ⬜ `P14-10` 🟡 *(was `CE-10`)* **Embed each chunk with its role and company in front**, storing and
  showing the bare text. Keep it only if `P10-10` shows related and unrelated scores further apart
  *2026-12-29: `P10-10` was left out, so there is nothing to judge this by*
- ✅ `P14-11` *(was `CE-11`)* **Postings guarded.** Zero-width and invisible characters and hidden
  elements removed. Lines addressed to an AI are kept but recorded as `brief.flagged`, shown on
  the job details page (`P15-02`)
- ✅ `P14-12` *(was `CE-12`)* **Gates before the model.** `ai/agents/gates.py` compares location,
  work mode and minimum years against your Search targets once the brief exists. A failing posting
  is stored as a match with score 0, the reason as its one risk, and `gate` set, and is not sent to
  the compare call. The board sets gated matches aside in their own section (`P15-02`)
- ✅ `P14-13` *(was `CE-13`)* **One candidate block.** Skill inventory and profile digest rendered
  once per profile version into one block, identical byte for byte on every call, and stored
- 🟡 `P14-14` 🟠 **Measure this phase.** After `P10-11`: model calls per posting at most three,
  prompt tokens per posting down by at least a third, accuracy on the labelled set not lower, and
  from the second posting of a run either cached tokens above zero or time per call falling
  *2026-12-29: cost measured, `7504b03` against today's code: 9 public postings, one invented
  profile, `qwen3.5:9b`, one job at a time, through each version's own `analyze_many`.*
  - *Calls per posting: 3 → 2. Met. (The fourth was the parse of a captured page.)*
  - *Prompt tokens per posting: 4,625 → 3,272, down 29%. Missed. Right after this phase it was
    about 35%; the brief's system prompt has since grown from 435 to 713 tokens (Phase 17).*
  - *Reuse: every compare from the second posting on had 879 of about 1,330 tokens cached; before,
    one of eight had any. Met. Model time per posting: 60 s → 45 s.*
  - *Accuracy: not measured; `P10-02`'s labels were left out on 2026-12-29. Worth a look by hand: "containerization", "cloud platforms" and
    "generative AI" there: present before, missing now, for a profile with Docker, AWS and LLM work*
- ✅ `P14-15` **Model calls go through LangChain.** `ai/config/llm.py` sends with `ChatOpenAI`; the
  local-only check, token budget, repair turn and usage log are unchanged, and so are the agents.
  LangSmith tracing is switched off in code, since it would upload every prompt. *2026-12-29*

**Decisions made while building, to confirm:**
- *Minimum experience gate (`P14-12`).* "Min experience" in Search targets is read as the level
  you are looking for: a posting that states a minimum **below** it fails.
- *Work mode gate.* A posting that states a mode different from the saved one fails, including a
  remote posting when you saved hybrid.
- *Skill-only postings (`P14-07`).* A scoring run matches a saved skill against `techStack`, so a
  posting kept only for a skill in its description waits for Analyze.
- *Captured pages (`P14-03`).* If the larger schema lowers accuracy on captured pages, the parse
  and the brief go back to two calls.

---

## 16. Phase 15 — Features on the same contract
✅ **done 2026-12-10.** The features a new tester needs, each built inside the budgets of Phase 14.
Resume import and learn-from-edits were dropped.
*Was step 5 of the AI roadmap (doc 12) and step A5 of the launch plan (doc 10). The resume chat
(`FE-03`) is parked (§23).*

**AI tier**
- ✅ `P15-01` 🟠 *(was `FE-02`)* **Answer bank that grows.** A write route so an answer typed in the
  extension is saved (`upsert_answer` has none today). For a question the word match misses, an
  embedding search over the bank with its own measured threshold (question against question; the
  near-miss threshold does not carry over), and the model gets only the question and the matches.
  It returns the key of a stored answer or "ask the user", never a new fact, and never answers
  legal or equal-opportunity questions. This is how `P9-03` is built. *2026-12-10: the write route
  already existed (`POST /application/saveAnswers`, commit `6f31848`). Built the rest:
  `agents/answers.py` and `POST /api/answers/suggest` on the AI tier. The bank is embedded per call,
  so the server is unchanged. Work-authorisation, sponsorship and equal-opportunity questions are
  filtered out in code, on both sides, before any model. Up to 5 stored questions at
  `ANSWER_MATCH_THRESHOLD` 0.45 go to the model with the form's question; it returns one of their
  keys or null, and any other key is refused. After a fill, the extension's worker asks for the
  pending questions without holding up the popup; the panel shows "From your answer bank: …" with
  a Use button that fills only the panel's box, never the form. The threshold is a recall filter:
  on `bge-m3`, 10 related question pairs scored 0.456–0.839 and 10 unrelated 0.489–0.828
  ("Expected CTC" against "Current CTC" 0.828), so similarity cannot decide and the model does.
  Live on `qwen3.5:9b-16k` with an 8-answer bank: 9 of 9 questions right (6 picks, 2 refusals, the
  visa question kept for you) in about 40 s. Unmeasured beyond those samples; the prompt
  (`ANSWER_VERSION` 1) has a budget test*

**UI**
- ✅ `P15-02` 🟠 *(was `FE-05`)* **Show what Phase 14 stores.** A gated match (`match.gate`) should
  read as "outside your search targets", not as a 0% match, and be listable apart from scored
  jobs; a posting's lines addressed to an AI (`brief.flagged`) should be visible. Screens to
  agree first. Sits beside `P3-26`. *2026-11-29: the first part is done by `P17-14` — a gated
  match reads "Set aside" with its reason on every card, list and the details page, and no
  longer counts as waiting on keywords. Done 2026-12-10, screens agreed first: the board's New
  column drops gated jobs into a folded "Set aside (N)" section under the columns, each card
  with its reason (`setAside` column on `GET /application/board`, `setAside` count in
  `/status`; a gated job you shortlist anyway stays in its column). The job details page
  shows a folded notice when the posting has lines addressed to an AI, listing them
  (`description.flagged` on `GET /job/getJobDetails/{jobId}`). 4 new server tests, 4 web*

**Verification**
- ✅ `P15-03` 🟠 *(was `QA-01`)* **Check the compiled PDF in code:** page count, and that the
  extracted text holds the contact details and every keyword you selected. Both PDF routes
  exist: `GET /resume/base/pdf` and, for a tailored resume, `GET /resume/pdf/{jobId}`. The text-extraction
  library must be open source (D6). *2026-11-29: the page count is done by `P17-10` —
  `GET /resume/layout/{jobId}` compiles the tailored and base resumes and reads them with pypdf
  (BSD). Done 2026-12-10: the same report now carries `missingContacts` (name, email, phone,
  each link; location left out, since a template may print only the city) and
  `missingKeywords` (each selected key, by the label you ticked). Contacts ignore spacing and
  a phone compares digits only; keywords match whole words, with a line-end hyphen tried both
  kept and dropped. Either list non-empty fails the check, and the preview's warning panel
  names what was lost. 5 new server tests, one compiling real LaTeX*

**Check:** an answer typed once in the extension is offered for the same question next time.

---

## 17. Phase 16 — A few local users
✅ **done 2026-12-10.** Every task built and tested. Not yet checked: nobody has run the
**Check** below from a fresh clone, and the personal files `P16-01` removed are still in git
history. Make the app ready for up to five people, each running it on their
own machine (D1, D3). No server, so no rate limits, HTTPS or deployment. *Was Stage B of the launch plan (doc 10),
which moved to a server; replanned 2026-12-10. Each machine needs enough memory for the local
model, ideally a GPU — size it from the times `P10-11` records.*

- ✅ `P16-01` *(was `SV-12`)* **Personal data out of the repository:** `server/seed_profile.json`,
  `templates/base_resume.tex`, two files under `templates/GPT Template/`, and six template files
  named after a real person. *Done 2026-12-10: the seed profile and `base_resume.tex` are
  untracked and ignored, kept on this machine; the `GPT Template/` files were already gone. The six
  templates are `resume.tex` now, take the PDF author and title from `{{FULL_NAME}}`, and their
  previews are rendered from a fictional profile. The Requestly login and signup bodies use
  placeholders. Git history still holds the old files*
- ✅ `P16-02` *(was `SV-14`)* A backup command each person can run for their own database.
  *Error tracking and the per-user cost page dropped 2026-12-10: each person reads the error log
  in Settings. Done 2026-12-10: `server/backup.py` writes every collection to
  `backup/<db>-<time>.zip` (mongodump's `.bson` format) with pymongo alone, so no extra tools;
  `--restore FILE` is a dry run until `--apply`. Usage in the README*
- ✅ `P16-03` *(was `SV-07`)* A run-scoped token from the server, so a run outlives the 60-minute
  login token. *Done 2026-12-10: `POST /api/account/run-token` mints a JWT of kind `run`
  (`JWT_RUN_TTL_HOURS`, default 8) from a session token only, so a run token cannot extend
  itself or manage personal tokens. Scoring, analysis, discovery and enrichment swap the
  forwarded token for one as their first call*
- ✅ `P16-04` *(was `SV-02`)* Refuse to start when `JWT_SECRET` is missing; remove the hard-coded
  fallback in `server/modules/account/security.py`. *Found done 2026-11-29: `security._secret()`
  stops the server when `JWT_SECRET` is missing or under 32 bytes, and no fallback is left*

**Check:** a second person clones the repository, sets the app up on their own machine, and gets
a tailored resume without any of your data in it.

---

## 18. Phase 17 — Before and after the match
✅ **done 2026-11-29.** Every task built and tested; the screens build but have not been
clicked through in a browser. Matching is solid; what surrounds it is thin. This phase adds the filters that
should run before a posting is scored, the checks that should run on a tailored resume before you
send it, and the record of what happens after you apply. *Planned 2026-11-28 from a review of the
open-source `ai-job-search` framework, keeping only what fits D6 and the consent rules.*

Already planned elsewhere, so not repeated here: the posting guard (`P14-11`, built), gates on
location, work mode and experience (`P14-12`, built), the compiled-PDF text check (`P15-03`, built),
follow-up drafts (`P4-03`, `P11-05`) and cover letters (`P11-04`). Left
out after the same review: §23.

**Rules for every task here.** Gates stay in code, not in a model call. Anything that changes the
brief bumps its prompt version and gets a row in the Phase 14 budget table. Nothing is cut from or
added to a resume without your approval.

**AI tier — before the score**
- ✅ `P17-01` **Eligibility gate.** The brief records what the posting says about citizenship,
  permanent residency, security clearance and visa sponsorship, each with its quote. A requirement
  you don't meet fails the gate in `gates.py`; a posting that says nothing is a risk marked
  "unverified", never a pass. Needs a work-authorization field in Search targets (`P17-05`). *Built 2026-11-28.
  The brief gains `authorization`: one statement per kind (`citizenship`,
  `permanent_residency`, `security_clearance`, `no_sponsorship`), each with a quote checked
  against the posting; an unquotable one is dropped. `gates._eligibility` runs after location.
  A citizenship rule checks `citizenships`; residency and no-sponsorship check those plus
  `workCountries`; a clearance fails only when `securityClearance` is false. The job's country
  comes from the server's own location parsing. `authorization_unverified` adds a risk, shown
  first, when a posting in a country you can't work in says nothing about sponsorship, or
  states a rule but its country couldn't be read. The capture parser reads it too
  (`PARSE_VERSION` 3), since it stores briefs as current. **`BRIEF_VERSION` is now 3, so every
  stored brief is read again on its next scoring: one model call per job**. 11 new AI tests,
  5 new server tests*
- ✅ `P17-02` **Language gate.** The brief records required languages and their stated level. A
  language missing from your profile fails; a stated level above yours becomes a risk flag. Needs a
  languages list on the profile (`P17-06`). *Built 2026-11-29. The brief
  (`BRIEF_VERSION` 5) and the capture parse (`PARSE_VERSION` 5) read each required human
  language with its own level word and quote; a rule is kept only when the quote is in the
  posting and names the language. `gates._language` runs after deal-breakers and fails a
  posting needing a language your profile does not list; an empty list gates nothing.
  `language_level` adds a risk when a listed language is asked for above your level, on one
  scale (basic/A1 1 … native/C2 5); a level word off that scale is not compared. 6 AI tests,
  1 server test*
- ✅ `P17-03` **Deal-breakers.** A short list of phrases in preferences ("on-call", "relocation
  required", "night shift"), matched in code against the cleaned posting. A hit gates the job with
  the matched line as its reason. No model call. *Built 2026-11-28, ahead of the
  screen that sets them (`P17-13`), so saved deal-breakers take effect. `gates._deal_breaker`
  runs after eligibility on the cleaned, untrimmed posting, as `gate-deal-breaker`, and
  quotes the posting's sentence. 4 tests*
- ✅ `P17-04` **Expired postings.** Each discovery run marks a job `expired` when its source no
  longer lists it; a stated application deadline is stored on the job. Expired jobs leave the board
  and Search by default; shortlisted and applied ones keep their row. *Built 2026-11-28.
  Discovery can't tell a removed posting from one outside today's search targets, so
  `sources/expiry.py` sweeps instead, at the end of each run: up to 50 live Workday jobs not
  checked for 3 days (`GET /job/expiryCheck`), asked at their own detail URL. A 404/410, or
  `posted`/`canApply` false, sets `expiredAt`; any other failure leaves the job to be asked
  again. Workday publishes no end date, so the deadline is read from the posting: the brief
  quotes it (`BRIEF_VERSION` 4, `PARSE_VERSION` 4) and `parse_deadline` turns it into
  `deadlineAt` only for "15 December 2026", "December 15, 2026" or "2026-12-15", never
  "12/11/2026". Expired jobs leave Search (unless `includeExpired`), the New column and
  scoring; an application keeps its row. 6 server tests, 11 AI tests*

**API**
- ✅ `P17-05` Preferences gain `workAuthorization` (countries you may work in, whether you need
  sponsorship) and `dealBreakers`. Unsaved accounts read back empty lists, which gate nothing.
  *Work authorization built 2026-11-28 with `P17-01`, as three flat fields: `citizenships`,
  `workCountries` (sponsorship is needed anywhere not listed) and `securityClearance`
  (true, false or unset). Country names are saved in the server's canonical spelling, and a
  name that is no country is refused. `dealBreakers` added the same day: up to 20 phrases of
  at most 60 characters, trimmed, repeats dropped ignoring case. 6 tests in all*
- ✅ `P17-06` Profile gains `languages` (name, level). Indexed for retrieval like skills.
  *Built 2026-11-28 on the `profile` document: a level of basic, conversational,
  professional, fluent or native; at most 20; replaced whole on update, like `links`. Each
  is one `language` chunk, "English (fluent)". 5 tests*
- ✅ `P17-07` **Outcome history on applications.** Stages after `submitted`: screening,
  interview rounds, offer, rejected, withdrawn, no response. Each change is stored with its date
  and an optional note. On submit, the application keeps the tailored resume version and the posting
  text as they were, so a later edit can't change what you sent. *Built 2026-11-28.
  Statuses gain `screening` and `no_response` (the user's call, never inferred); `screening`
  counts in the Applied column. Every `PATCH /application/status` appends a dated `history`
  entry with an optional note and interview `round`. The first confirmed submit pins the
  newest tailored resume (id and version, since versions are never rewritten) and copies the
  posting text; `GET /application/submitted/{id}` returns both. Offer, rejected, withdrawn and
  no response clear the follow-up date. The tracker rows carry the history. 6 tests*
- ✅ `P17-08` **Analytics endpoint.** Per user: the funnel by stage, response rate by source,
  median days in each stage, and applications with no change for 10+ days. Aggregated in MongoDB,
  no model. *Built 2026-11-28 as
  `GET /application/insights`: one aggregation joins your applications to their jobs, and
  the arithmetic runs in Python. The funnel counts an application at every stage up to the
  furthest it reached (viewed counts as screening); a reply is viewed, screening, interview,
  offer or rejected; median days run from shortlist, stage, submit and history dates to the
  next move; quiet means open, submitted and unchanged for 10+ days. 5 tests*
- ✅ `P17-09` **Skill-gap endpoint.** Missing keywords counted across all your scored jobs, with
  how many of your shortlisted jobs ask for each. No model; reads `matches`. *Built 2026-11-28 as
  `GET /match/skillGaps?limit=`: one aggregation over your matches, counting each missing key
  by jobs, by jobs you shortlisted or took further, and by near misses (a gap you may already
  cover in other words). Gated matches are left out. 3 tests*

**AI tier — resume and interviews**
- ✅ `P17-10` **Layout check on the tailored PDF.** Extends `P15-03`: the page count matches the
  template's target and no section heading sits alone at the bottom of a page. A failure is shown
  on the preview, not fixed silently. *Built 2026-11-29 as
  `GET /resume/layout/{jobId}` (`modules/resume/layout.py`). No template stores a target, so
  the target is the base resume's compiled page count: both are compiled side by side and
  read with pypdf (BSD, D6). A heading is stranded when it is the last line of any page but
  the last, footer page numbers skipped. The preview screen shows a warning panel only when
  the check fails. 6 server tests, one compiling real LaTeX. The contact-details and keyword text check
  came later, under `P15-03`*
- ✅ `P17-11` **Relevance-ranked cuts.** When the tailored PDF is over its page target, each bullet
  is scored against the brief by embedding similarity (`bge-m3`, already loaded). The lowest are
  offered as cuts you tick, and none is pre-checked. Bullets that carry a ticked keyword are never
  offered. *Built 2026-11-29 in
  `agents/cuts.py`: `POST /api/tailoring/cuts/{jobId}` ranks the tailored `.tex`'s `\item`
  lines by their best cosine to the match's present and missing requirements, least first,
  leaving out any carrying a ticked keyword; `POST /api/tailoring/cut/{jobId}` deletes the lines the user ticked
  and stores a new version through `storeResume` (keyword gate re-checked; tailoring changes
  carried to their new line numbers). On the preview screen, Suggest cuts appears inside the
  layout warning when the resume is over target, with no checkbox pre-ticked. 6 AI tests; the
  dashboard builds, not yet clicked through*
- ✅ `P17-12` **Interview prep pack**, one model call per application. From the brief, the
  resume version you sent and retrieved profile chunks: likely questions, a STAR outline for each
  requirement, and an honest answer for each gap. Every story cites the profile line it rests on,
  checked by the same evidence rule as matching. Its own budget row. *Built 2026-11-29 in
  `agents/interview.py`, called by `POST /api/interview/{jobId}` on the AI tier and stored on
  your application (`PUT`/`GET /application/prep/{jobId}`). One call sees the candidate block
  scoring uses, the job, and the match's present and missing requirements, and returns up to 6
  questions, 5 STAR outlines and 4 gap answers. A story is kept only when its requirement is
  one the job states and its quote is in the profile verbatim; a gap only when the match
  reported it missing. **Deviation:** it reads the profile and its inventory, not the resume
  `.tex` you sent, because a story must cite a profile line and the `.tex` would take the
  candidate block's whole budget. Refused for an unscored or set-aside job. 3 server tests,
  5 AI tests*

**UI**
- ✅ `P17-13` My Details: languages. Settings → Search targets: work authorization and
  deal-breakers. *Built 2026-11-28. Search targets gains an Eligibility group: citizenship and
  "can work without sponsorship in" (token inputs with the location suggestions), a security
  clearance choice of "I hold one" / "I don't" / unset, and deal-breakers. My Details gains a
  Languages panel inside the personal-details form, saved by its one Save. The dashboard
  builds; not yet clicked through in a browser*
- ✅ `P17-14` Gated jobs show their gate reason (eligibility, language, deal-breaker). Builds on
  `P15-02`. Cards show a deadline badge when one is stored. *Built 2026-11-28. Board cards,
  Search, Shortlist and match details now carry `gate` (and the reason, the match's one risk),
  plus the job's `deadlineAt` and `expiredAt`. A gated job shows "Set aside" instead of a 0%
  ring, with the reason, and offers no keyword review; its details page links to Search
  targets. `component/JobStatus.jsx` adds the deadline badge (amber inside 7 days, struck
  through once passed) and "No longer listed". Fixed on the way: a gated match was written
  with its keyword review pending, so it counted toward the Applications badge and the review
  banner opened it; it is now written skipped. Gated matches stored before this stay pending
  until re-scored. 4 server tests; the dashboard builds, not yet clicked through*
- ✅ `P17-15` Applications: change stage after submitting, see the history, open the archived
  resume and posting. *Built 2026-11-28 in `component/ApplicationOutcome.jsx`. Each submitted
  row gets Update (status, an interview round, a note), History (expands the dated moves under
  the row) and What you sent (the pinned resume `.tex` and the posting as submitted). The
  resume column shows the version sent; "No response" dims a row like rejected. The dashboard
  builds; not yet clicked through*
- ✅ `P17-16` **Insights screen:** funnel, response rate by source, days in stage, the quiet
  applications list, and the skill-gap list from `P17-09`. *Built 2026-11-29 at `/insights`,
  in the sidebar after Applications. Four stat cards (submitted, reply rate, interviews,
  quiet), then single-series horizontal bars in the primary color for the funnel, replies by
  source and skill gaps, each row labelled with its value and a hover tooltip with the full
  figure (a skill gap's tooltip names its near misses); median days as figures; the quiet
  applications as a table. The dashboard builds; not yet looked at in a browser*
- ✅ `P17-17` Interview prep tab on Job details for applications from staged onwards.
  *Built 2026-11-29 as a panel under the match findings (the page has no tabs), shown when
  your application is at screening, interview or offer and the job was compared. Job details
  now carry `applicationStatus`. Prepare builds the pack; it is stored, so a revisit loads it,
  and Rebuild makes a new one. Stories show the profile line they rest on. 1 server test; the
  dashboard builds, not yet clicked through. Shown at staged,
  applied and viewed too since 2026-12-27, so you can prepare before a reply. Moved to its
  own page by `P17-20`*

**Company research**
- ✅ `P17-19` The interview pack opens with sourced facts about the company. *2026-12-27:
  `agents/research.py` picks Wikipedia pages by title, or the posting, in at most 4 steps. A fact
  is kept only when it is copied verbatim from the page read. Only the company's name leaves the
  machine. Tried live on `qwen3.5:9b`; the screen is not yet clicked through* *The first pack
  built on real data found two faults older than this task: it could not be saved (`store_prep`
  was never exported, nor `get_resume`, which the suggested cuts need), and its STAR stories
  invented projects and figures around a skills line. A story is now one of your own bullets,
  picked by the model and shown word for word*
- 🟡 `P17-20` Interview prep on its own page (`/jobs/[id]/interview`), a tab per round: HR
  screening, Technical, System design, Behavioural. *Asked for 2026-12-27. The questions now
  come from the posting itself, not its requirement names: 3 or 4 with answers for every
  requirement and for each round's general topics (`questionGroups`, prompt version 5). A
  posting does not name its rounds, so the four are the usual ones. An answer about the
  candidate is advice plus one of their own bullets; it is blanked when it speaks as them,
  states a figure of its own, or names a missing requirement. Each round is built
  only when its tab asks (`?round=`), and stored beside the others; **Mark
  as complete** deletes the pack (`DELETE /application/prep/{jobId}`). Not yet run on a real job*
- 🟡 `P17-21` Published interview questions in the Technical and System design rounds. *Asked for
  2026-12-27. `agents/question_bank.py` downloads a hand-picked set of openly licensed GitHub
  lists at most once a week (`ai/output/question_bank`) and matches them to the job's
  requirements; the model writes only what they do not cover (prompt version 6). Coding, technical
  and design questions reported at the company are added as titles with links, from TrueInterview's
  CC BY 4.0 list. Python, FastAPI, SQL, MongoDB, Docker, Kubernetes and AWS have no suitable list
  yet, and LeetCode's own company lists are left out: they are paid content. With `TAVILY_API_KEY` set, a skill no list covers is searched on the
  web and the pages' own answers are copied with a link; only the skill's name is sent. Google's
  search API is closed to new customers and DuckDuckGo has none. Questions
  candidates reported on Glassdoor come through the same search, by company name. Reddit is left
  out: Tavily returns none of it and its robots.txt refuses every reader. Web search run with a
  real key on 2026-12-27; no round run on a real job*

**Tests**
- ✅ `P17-18` Gate tests: a posting that requires clearance fails; one that is silent comes back
  "unverified"; a deal-breaker phrase gates; an empty preference gates nothing. Evidence tests for
  the prep pack: a story without a profile line is rejected. *Covered as each task was
  built: `ai/tests/test_gates.py` (clearance, "unverified" silence, deal-breaker, empty
  preferences and empty languages gating nothing) and `ai/tests/test_interview.py` (a story
  without a real profile line is dropped). 31 tests across the two files*

**Check:** a posting requiring a clearance you lack never reaches the compare call, a tailored
resume over its page target offers cuts instead of shipping three pages, and the Insights screen
shows where applications stall.

---

## 19. Phase 18 — Step records & live progress
✅ **built 2026-12-07** (planned the same day). Every job keeps a saved record of each AI step — Process, Match,
Resume tailor, Interview prep — with its state (waiting, running, done, failed, skipped), when it
started and finished, and why it failed. Pages read those records instead of following a live
stream, so a dropped connection, a page reload or an AI tier restart no longer loses track of a
job. *Diagram: [Job step records](https://claude.ai/artifact/QaaHBw4yuDfQSgLPsamdip).*

Why now: on 2026-12-06 a job's details failed with a 422 after its tech stack was saved, so it
left the Unprocessed list with its details missing and no trace of the failure; and the job page
lost an analysis whose stream closed mid-step, though the run went on for 14 more minutes.

**Decided (2026-12-07).**
- **Process is one step.** Tech stack and details come from the same model call, so they are
  saved as one step on `jobs`, done only once everything is saved.
- **Shared steps on `jobs`, yours on `matches` and `applications`.** Applying, interviews and
  offers stay as `applications.status`: a person does them, so nothing runs.
- **The Match row is created when its step starts,** with `score: null` until it is done.
- **`jobs.processed` stays,** set by the server when `steps.process` is done, so the Unprocessed
  query keeps its index.
- **Old rows are migrated** from the data already there: a job with a tech stack has Process done.
- **Progress stays in the sidebar** Agents panel; no header progress button.
- **Polling, not a socket.** Pages ask every 3 s while something runs. WebSocket drops like SSE
  and needs two-way traffic nothing here uses; Redis is for several AI tier processes. A single
  SSE stream per user can come later on the same records if polling ever feels slow.
- **A stuck step times out on the server.** The AI tier holds no credentials, so it cannot clean
  up after a restart; a step still running 20 minutes after its last word is reported as failed,
  "no word from the AI tier".

**Built ahead of this phase (2026-12-06/07), not yet committed**
- ✅ `P18-01` Progress bars wherever AI runs: the batch bar on Unprocessed and Pipeline, a
  three-step tracker on the job page, a timed bar for tailor, suggested cuts, interview prep and
  re-index, a thin bar in Discovery's Last run card, and live rows in the sidebar Agents panel.
  Run events carry an `at` stamp (`ai/api/events.py`) so a page that joins late still times each
  step. Designs: the progress-bar canvas artifact.
- ✅ `P18-02` The batch bar lists a short run's jobs: a tick once done, a numbered ring while
  running, grey while waiting, with a legend and each job's time. The header Stop hides while the
  bar's own Stop is showing. Job start events carry the company.
- ✅ `P18-03` Experience and salary text is cut at a word to the server's 60 and 80 characters
  (`agents/details.clip`), so a long sentence no longer fails the whole details write with a 422.
- ✅ `P18-04` A run stream that closes mid-run reconnects from its last event, up to 5 times over
  30 s, before showing "Lost the run's progress."; the job page offers Check again.

**Server — the records**
- ✅ `P18-05` A flat embedded `Step` model: `state` (`waiting`, `running`, `done`, `failed`,
  `skipped`), `startedAt`, `finishedAt`, `error`, `note`, `attempts`, `runId`, `startedBy`
  (the user who started it, so a shared step can show in that user's sidebar).
  *2026-12-07: `modules/step/`, a leaf module the three owners import, with `StepChange` and
  the one update every change goes through (`change_step`).*
- ✅ `P18-06` `jobs.steps.process`. `processed` becomes true when this step is done, not on the
  first `techStack` write, so a job whose details fail stays on Unprocessed with its error.
  *2026-12-07: the field, and finishing the step as done sets `processed`. The old rule on the
  `techStack` write stays until `P18-12`, so Process keeps working before the AI tier writes
  steps.*
- ✅ `P18-07` `matches.steps.match`. The row is created when the step starts with `score: null`;
  every reader of matches — summaries, the unscored query, the board, Insights, the MCP tools —
  treats a null score as not scored yet.
  *2026-12-07: every join and count of matches filters on `score: {$ne: null}`, and
  `getMatch` answers 404 for an unscored row; the MCP tools read through these endpoints.*
- ✅ `P18-08` `applications.steps.tailor` and `applications.steps.interviewPrep`.
- ✅ `P18-09` Start and finish a step: one endpoint per owner, checking the allowed changes
  (waiting → running → done | failed | skipped; failed → running on retry, `attempts` + 1). A
  late or repeated message gets 409 and changes nothing.
  *2026-12-07: `POST /job/steps/process/{id}`, `/match/steps/{jobId}` and
  `/application/steps/{tailor|interviewPrep}/{jobId}`, body `{state, runId, error, note}`:
  `running` starts, the rest finish. The allowed states sit in the update's filter, so two
  messages at once cannot both win. Starting also works from done and skipped (a re-score or
  re-tailor) and from a stuck step. Starting tailor creates the application, as the finished
  resume would; interview prep needs one. A failure without its error is a 422.*
- ✅ `P18-10` `GET /progress/active`: your running steps, and those that finished in the last
  10 s, each with its job's title and company. `GET /job/steps/{id}`: a job's shared steps and
  yours together. A step running 20 minutes after its last change is returned as failed (see
  Decided).
  *2026-12-07: `modules/progress/` (owns no collection) and `job_steps` in the job module. A
  stuck step reads as failed at `startedAt` + 20 min, so it never shows in the sidebar.*
- ✅ `P18-11` Migration on Atlas, dry run first: jobs with a tech stack get Process done, matches
  get Match done, applications with a resume get Tailor done, and those with interview prep get
  Interview prep done. Start and finish times stay empty where nothing recorded them.
  *2026-12-07: `server/migrate_step_records.py`, run on Atlas the same day: 14 jobs, 3 matches
  and 1 application written; a second dry run finds nothing. It fills only a step with no
  record or still waiting, so it is safe to run twice and beside a live AI tier.*

**AI tier — writing them**
- ✅ `P18-12` Process: start the step before the model call, finish it after the details are
  saved; any failure on the way finishes it as failed with the error. Then drop the server's
  old rule that a `techStack` write sets `processed` (`update_job`).
  *2026-12-07: `agents/steps.py` sends every start and finish; a refused record is logged,
  never raised, except a dead token. Process is recorded in `analysis._read` only for a job
  not processed yet, and in the capture parser around its stack write. The server's old rule
  is gone, so `processed` now means the step is done.*
- ✅ `P18-13` Match: start and finish around the compare call.
  *2026-12-07: inside `matching.rectify`, so Analyze, batch scoring and a second caller joining
  the same job record one step. A gated job is done, its note naming the gate.*
- ✅ `P18-14` Resume tailor and interview prep: start and finish around their calls.
  *2026-12-07: in `api/tailoring/service.py` and `api/interview/service.py`. A refused tailor
  (keywords not chosen) is failed with its reason.*

**UI — reading them**
- ✅ `P18-15` The sidebar Agents panel reads `GET /progress/active` every 3 s while anything
  runs and every 30 s otherwise, so a run started in another tab or from Claude Code shows too.
  It replaces `useRunWatch` and its four streams.
  *2026-12-07: `hooks/useSteps.js`. Process, Match & score, Resume tailor and Interview prep
  come from the records, each linked to its job. Discovery is not a job step, so it keeps
  `useRunWatch("discovery")`; re-index and suggested cuts keep the in-memory store. Step
  times now leave the server in UTC, so a page reads them right in any time zone.*
- ✅ `P18-16` The job page's tracker reads `GET /job/steps/{id}`: Process, Match, Resume tailor
  and Interview prep, each with its state, time and error, after a reload too.
- ✅ `P18-17` Unprocessed rows and the batch bar take each job's state from its record, so a
  failed Process shows its error and Retry after a reload. Batch runs keep their start, queue and
  Stop.
  *2026-12-07: `JobRead` carries `steps.process` (a stuck step reads failed). A row with no
  live event takes its state from the record, and one running elsewhere is read again every
  3 s until it ends. The batch bar still follows the run's stream.*
- ✅ `P18-18` The timed bars for tailor and interview prep read their step instead of the
  in-memory store, so they survive a reload; suggested cuts and re-index keep the store, since
  they are not job steps.

**Tests**
- ✅ `P18-19` Server: each allowed change, a 409 for a repeated finish, `attempts` on retry, a
  stuck step reported as failed, `/progress/active` showing only your steps, and the migration
  on a fixture database.
- ✅ `P18-20` AI tier: every step started and finished around its call, and a failure recorded
  with its error.
- ✅ `P18-21` Web: the sidebar and job page drawn from records; a reload mid-step keeps the state.

**No polling**
- ✅ `P18-22` Every step and run update is pushed. This replaces the 3 s and 30 s reads of
  `P18-15` and `P18-17`.
  *2026-12-23: `GET /progress/streamActive` sends the active steps on connect, on every step
  change and when one drops off or becomes stuck. `change_step` wakes it in memory, so `server`
  has to stay one process. `hooks/useSteps.js` holds one stream per visible tab; the sidebar,
  job pages and Unprocessed subscribe to it. The AI tier's run streams wait on Redis pub/sub
  instead of reading Redis every 0.5 s.*

**Check:** start an analysis, reload the job page, then restart the AI tier mid-step — the page
shows the step running, then failed with a reason, and never spins forever. A job whose details
fail stays on Unprocessed with its error and a Retry.

---

## 20. Cross-cutting — true of every phase

- ✅ `CC-01` FastAPI app shell: thin `main.py`, localhost bind, CORS for web + extension
- ✅ `CC-02` Beanie documents for every local collection, `ObjectId` keys
- ✅ `CC-03` React frontend, built in v1 instead of Streamlit/Gradio *(closed — see
  deviation 1)*
- ✅ `CC-04` **Test suite for the API and its guardrails.** 84 tests in `server/tests/`, run
  against a throwaway local MongoDB (`jobpilot_test`), never Atlas — including
  `test_no_fabrication.py` for the keyword gate. 136 in `ai/tests/`, with the model and the API
  faked. Counted 2026-09-27. *2026-11-18: the AI tier has **345 passing, none failing**, and 7
  live-model tests collected but not run. The server suite has grown to 169 test functions and
  **has not run as a whole since PR #58**; only its tests that need no database pass. Never run:
  `test_multi_account.py`, `test_llm_usage.py`, `test_scoring_inputs.py`, the database half of
  `test_experience.py` and the 5 API ranking tests from `P13-01`. Running it is `P13-06`, the
  next task* *2026-11-29: both suites run whole and pass — **283 in `server/tests/`**, every file
  above included, and **401 in `ai/tests/`** with the 7 live-model tests still deselected
  (`P13-06`)*
- ✅ `CC-05` *(also was `EV-05`)* CI/CD via GitHub Actions (lint and test on every pull request; push builds dropped 2026-12-07).
  *2026-11-16: `.github/workflows/ci.yml` — AI tier with the budget tests, API server against a
  MongoDB service container, and the extension's type check. Written, never run. The AI job's
  known failure (`ai/.env.example` naming a hosted endpoint) is fixed by `P13-04`, and since
  `P13-01` the server job needs only a stock MongoDB container* *2026-11-28: **green for the
  first time** on PR #65 — AI tier, API server and extension all passing — and again on
  PR #66*
- ✅ `CC-06` **The AI tier's API token is one global.** `client.set_token` is module state, so a
  second account calling tailoring while another's analysis or discovery run is going would switch
  that run onto its token. *Already fixed in the code: the token is a `ContextVar`
  (`mcp_servers/jobpilot_api/client.py`), so each request and each background run keeps its
  own. Found on 2026-11-16 still marked open here*
- ✅ `CC-07` **Dead endpoints removed (2026-09-29).** Fifteen API server routes no caller used —
  checked against the dashboard, the extension and the AI tier's client, tests excluded:
  `GET /job`, `GET /match/summaries`, `GET /application/counts`, `/unstarted`,
  `/for-job/{jobId}`, `/getApplication/{id}`, `POST /application/stageApplication`,
  `GET /resume/versions/{jobId}`, `GET /resume-chunk`, `PATCH /job-description/{id}`,
  `GET /career-source/{id}` and the four `GET /profile/get{Experience,Education,Skills,
  Certifications}`. The service functions and models only they used went too; tests that
  staged or inspected through them now go through the services. Kept on purpose, though
  nothing calls them yet: the profile deletes (My Details has no delete button), template
  upload / read / update / download, `POST /career-source` (used since `P12-39`) and `PUT
  /application/applicant` (its only way in)

**CI runs on every pull request** (`CC-05`, green since PR #65), so both suites now guard every change
before it reaches `develop`. The live-model tests stay out of CI: they need a local model.

---

## 21. Implementation status

Recounted on 2026-12-27. `server/` mounts 16 modules with 100 endpoints under `/api` and 21
collections; every `/api` endpoint except signup, login and refresh needs a token. The AI tier
(`ai/api/`, port 8001) adds discovery, enrichment, analysis, scoring, follow-ups, tailoring,
interview prep, capture, answer suggestions, companies and settings; the long ones run in a Taskiq worker.
Tests: 881 in `ai/tests/` (plus 7 live-model ones, not run), 490 in `server/tests/`, 597 in `app/web`
and 285 in `app/extension`. CI last passed on 2026-12-27 and runs on every pull request (`CC-05`).

**Almost everything runs on this machine:** a local MongoDB, Redis, and Ollama for generation
(`qwen3.5:9b`). Embeddings go to Voyage (`voyage-4-lite`) and need an API key. The README lists
everything that leaves.

There is no graph. Most AI steps are fixed sequences in plain Python; three are small bounded
loops (job search, follow-up drafts, company research). The Chrome extension is built (Phase 9).

*The table below names some routes that `CC-07` later removed or merged; the screens are live.*

| Built | Backed by |
|---|---|
| **Header and sidebar — badges, "Synced …", Refresh** | **live — one `GET /api/status`, loaded once per session and refreshed after a shortlist toggle, a keyword choice or a finished analysis** |
| **Pipeline board — stat cards, five columns, review banner, Analyze N new jobs** | **live — `GET /api/application/counts`, `/unstarted`, `?status=`, `GET /api/match/summaries`, `GET /api/match/unscored`; Analyze on the AI tier** |
| **Job Search** | **live — `POST /api/job/search`: filters, your score and your shortlist in one call** |
| **Shortlist** | **live — `GET /api/application?status=shortlisted`, each job and its match summary; removing a bookmark saves** |
| **Job Details — posting, match findings, Shortlist, Analyze this job** | **live — `GET /api/job/getJobDetails/{id}`, `GET /api/match/getMatch/{id}`, `GET /api/application/for-job/{id}`, the shortlist endpoints; Analyze on the AI tier, shown only while the job is unscored** |
| **Keyword Selection — starts with nothing checked, per FR-2.5** | **live — `GET /api/job/getJob/{id}`, `GET /api/match/getMatch/{id}`, `POST /api/match/selection/{id}`** |
| **Applications — shortlisted, staged and submitted** | **live — one `GET /api/application/tracker`, jobs joined in; Open & autofill to the apply or listing URL** |
| **Resume Preview for a job — Tailor resume, Preview / Diff / Source tabs, `.tex` download** | **live — `GET /api/resume/getResume/{jobId}`, `GET /api/match/getMatch/{jobId}`; Tailor resume on the AI tier (`POST /api/tailoring/{jobId}`)** |
| **Login · Signup · sign-out · route guard** | **live — `POST /api/account/{signup,login}`, JWT in `sessionStorage`, mirrored into Redux** |
| **My Details — identity, experience, education, skills, certifications** | **live — `getAccount` + the five profile endpoints on load, one Save writes them all back. The "Indexed for retrieval" panel is live too — `GET /api/resume-chunk/stats` and `POST /api/profile/reindex`. `profile.json` is down to `resumeFile` on this screen** |
| **Resume — stored resume, Create / Regenerate, `.tex` and PDF download** | **live — `GET /api/template`, `GET /api/template/render/{id}`, `GET`/`PUT /api/resume/base`, `GET /api/resume/base/pdf` (pdflatex)** |
| **Settings — Search targets, Last run, Sources, Models & privacy** | **live — `GET`/`PUT /api/preference` and `GET`/`PATCH /api/career-source` on the API; `POST /api/runs/discovery/start`, `GET …/events` and `GET /api/settings` on the AI tier (port 8001). Company preference, Applications and the old Discovery panel were removed on 2026-09-26; `settings.json` is gone** |

**Six deviations from this document, recorded deliberately:**

1. **Next.js, not Streamlit/Gradio.** The original plan named Streamlit or Gradio and
   deferred a React frontend to v2. The dashboard was built directly in Next.js + Tailwind, matching
   the stack in `CLAUDE.md` and doc 03. That path is therefore **closed, not deferred**, and the
   Streamlit/Gradio path was never taken.
2. **Templating went to `{{TOKEN}}` replacement, not Jinja2.** The `template` module renders
   uploaded `.tex` files by substituting `{{FULL_NAME}}`, `{{CONTACT}}` and the rest — see
   `modules/template/service.render`. There is no `jinja2` dependency, and `templates/base_resume.tex`
   is no longer in the repository (`P16-01`); nothing read it. `templates/resume.tex` uses `{{TOKEN}}` and is what the module
   expects. Rendered output **is** now compiled by a TeX engine — see `P2-12` and
   `docs/07-PDF-Setup-macOS.md`. `import_templates.py` stores it in the `templates` collection, and the
   Resume screen renders it (six designs until 2026-12-25).
3. **Authentication was built**, which PRD §4, SRS §42 and `.claude/rules/server-api.md` all rule out
   on single-user grounds. As of 2026-09-11 the screens are no longer interface-only: accounts are
   stored with argon2 hashes, login and signup both issue a JWT, and every dashboard route redirects
   to `/login` without one. **Those three documents are now wrong and need amending** — the decision
   went the other way. Reopened as in scope.
4. **`profile.preferences` and `resume_chunk_text` were removed** (2026-09-11) to keep the profile
   module focused on resume material. The Settings screen therefore has no backend. Chunked
   retrieval was rebuilt in Phase 6 on 2026-09-19, as `resume_chunks` — one collection carrying
   both the text and its vector, not the local/Atlas pair doc 06 and doc 03 still describe.
6. **One store, not two.** The design split structural data into a local MongoDB and vectors into
   Atlas, with `job_id` and `chunk_id` crossing the boundary. As of 2026-09-19 everything is one
   Atlas cluster: `captures` became `job_descriptions`, which carries its own `embedding`, and
   `events` was dropped for having no writer. Doc 06 and its ER diagram were redrawn; doc 03 was
   not. *Since 2026-11-18 the one store is any MongoDB, local by default: vector search is
   plain code in the server (`P13-01`), so no Atlas feature is used.*
5. **The profile is five collections, not one embedded document.** `profile`, `work_experience`,
   `education`, `skills` and `certifications`, each keyed by `userId` = `accounts._id`. Doc 06
   describes the earlier single-document shape.

**Note:** MVP (Phases 2–4, manual apply) is realistically achievable in **2–3 weeks** if you want to
start using it before the full system is built. The original estimate assumed single-user scope
removed all auth overhead; that assumption no longer holds — see deviation 3.

---

---

## 22. Definition of Done (per story, general)

- Functionality works end-to-end against real (or realistic test) data — and against the local
  LLM from Phase 5 onward, where one is involved
- No hard-coded secrets; config via environment variables
- Guardrail-relevant stories (fabrication, auto-submit) have explicit test cases proving the guardrail holds
- Manually exercised by the user (Swarup) at least once in the actual daily workflow before marked Done

---

---

## 23. Parked, left out, and stretch

### Parked with the chat (D5)

These come back together when the chat does; the design is kept here so it is not lost.

- **Resume chat** *(was `FE-03`)*. A fixed prompt layout with a limit on every part: system 500,
  candidate block and learned rules 3,000, summary of earlier turns 600, recent turns 2,000,
  retrieved chunks and the section being edited 1,500, the message 500, reply and retry 2,150 —
  10,250 of 16,384 tokens. Threads stored by id; older turns fold into a summary (decisions,
  constraints with reasons, open items) while the system block and the last few turns stay word
  for word. Edits come back as structured changes, checked by `tailoring.invented_words`, which
  you accept or reject. Its panel (`P2-17`) was removed from the review screen
- **Chat router** *(was `AG-06`)*. One small call sorting a message into a question about your
  data, a resume change, an action, or small talk; small talk gets no retrieval and no tools
- ~~**`jobpilot_api` as an MCP server**~~ (`P7-01`) — **un-parked 2026-11-28** for Claude
  Code as a client; see Phase 7
- **Tool allow-list per node** *(was `MC-05`)*, with the two tool rows of the budget table, a
  budget test for tool definitions and results *(was `MC-06`)*, and a tool-selection check on
  the evaluation set *(was `MC-07`)*
- **Reranking, two-stage retrieval, and an events log for retrieval** — needed only for
  retrieval inside a conversation (`P6-05`, `P13-03`)

### Left out, and why

- **Hosted models and paid APIs of any kind** — D6, except Voyage for embeddings. Paid company discovery (`P3-03`) stays
  deferred
- **Discovery sources as MCP servers** (`P7-03`…`P7-05`, *was `MC-03`*) — the model never
  chooses a discovery tool; code calls the scrapers directly. Revisit if another client needs them
- **Server-side LinkedIn scraping** *(was `MC-04`)* — risks account blocks and breaches its
  terms; LinkedIn pages come in through the extension's capture
- **A model-driven supervisor for the pipeline** — the pipeline is a fixed sequence (Phase 8)
- **A second model reviewing each draft** — code already checks for invented words and missing
  keywords, at no token cost
- **Ragas, Langfuse or Phoenix** (`P10-01`, `P10-07`) — the runner and the usage log answer the
  same questions for now. Both are open source, so they fit D6 if wanted later
- **A labelled set and the near-miss measurement** (`P10-02`, `P10-10`), on 2026-12-29 — labels must
  be written by a person, about 20 postings against 3 profiles. Without them scoring accuracy is
  unmeasured and the near-miss threshold is a provisional value. The tools stay in `ai/eval/`
- **A code sandbox for the model** — totals come from server endpoints
- ~~**Company research by web search**~~ — *built 2026-12-27 without a paid API: `P17-19` reads
  Wikipedia. Web search for interview questions (`P17-21`) is optional and needs a Tavily key*
- **A weighted multi-dimension fit score** (technical, experience, culture, career) — four
  model-guessed numbers are harder to defend than one comparison where every "present" is traced to
  a profile line. Considered for Phase 17 on 2026-11-28
- **Billing, a public Chrome Web Store listing, Google sign-in, account deletion
  and export, a privacy policy and terms** — at most five people, each on their own machine (D2, D3);
  revisit before any wider release

- **Dropped on 2026-12-27, each with its reason on the task:** the LangGraph graph (`P8-05`),
  Indeed, Google and Naukri sources (`P3-02`, `P3-03`, `P3-06`), Google Sheet sync (`P4-04`),
  LinkedIn multi-step navigation (`P9-07`) and Workday extras (`P12-10`, `P12-11`). Finding
  new companies through Common Crawl (`P12-41`…`P12-47`) was dropped too, then built on 2026-12-29. The rest of the company list
  (`P12-18`…`P12-35`) was dropped the same day and then reopened

### Stretch

- ~~PDF compilation of tailored `.tex` resumes~~ — **promoted into Phase 2 and closed there**
  (`P2-08`, 2026-09-17). Base resume only; tailored `.tex` gets the same treatment when Phase 5
  produces one
- Cover letter generation — carried in Phase 11
- A2A-based Application Agent as an independently scalable service
- Gmail read-only sync that proposes application status changes for you to approve — after
  `P17-07` gives it stages to propose. Reading personal mail needs its own privacy decision (D2)
- Multi-device sync (if ever needed — would mean pointing several machines at one shared MongoDB)
