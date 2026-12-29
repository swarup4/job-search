# 06 — Data Model / ER

The Beanie documents behind `server/modules/`: 22 collections in one MongoDB database,
`jobpilot`, owned by `server`. The `ai` tier holds no connection string; it reaches every
collection through the server's REST API with the user's JWT forwarded.

For an interactive version, see [10 — Data Model (ER)](10-Data-Model-ER.html). It lets you filter
collections, pick a view, and see what references what.

**Every document's primary key is MongoDB's own `_id` (`ObjectId`).** Beanie maps it to `id`;
no document declares a surrogate key. Foreign keys are plain `PydanticObjectId` fields, indexed, and
never Beanie `Link`s. `ai` receives these ids as JSON over HTTP and cannot dereference a link.

**Two join keys carry the whole model.**
- `userId` ties every per-account row to `accounts._id`.
- `jobId` ties your pipeline to the shared `jobs` catalogue.

A posting belongs to nobody. What you did about a posting is yours.

---

## Entity relationships

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="er-diagram-dark.svg">
  <img alt="JobPilot ER diagram: 21 MongoDB collections. Per-account collections join accounts on userId; matches, resumes, applications and job_descriptions join the shared jobs on jobId." src="er-diagram.svg">
</picture>

The left area holds the 18 per-account collections: `accounts` and the 17 that point at it.
The right area holds the four shared ones.

| Line | Join |
|---|---|
| Blue | `userId` → `accounts._id`, drawn as one bus |
| Amber | `jobId` → `jobs._id` |
| Purple | `matchId`, `resumeId`, `submittedResumeId` and `templateId` |
| Dashed | `resume_chunks.sourceId`, a soft link to whichever profile row a chunk was cut from |

`answer_bank` has no line to `applications`. The extension matches an answer to a form field by
question key at fill time, so a foreign key would imply a link the schema does not have.
`career_sources` has no line to `jobs` either. A scraped job carries `source = career_page` and the
company name, not a source id.

The picture predates `tailored_profiles`; the Mermaid source below has it.

Also available as [`er-diagram.png`](er-diagram.png) (2×) for slides and tickets. The SVGs use
presentation attributes only, with no stylesheet and no webfonts, so they render anywhere.

<details>
<summary>Mermaid source, with every field</summary>

```mermaid
erDiagram
    ACCOUNTS ||--o| PROFILE           : "userId"
    ACCOUNTS ||--o{ WORK_EXPERIENCE   : "userId"
    ACCOUNTS ||--o{ EDUCATION         : "userId"
    ACCOUNTS ||--o{ SKILLS            : "userId"
    ACCOUNTS ||--o{ CERTIFICATIONS    : "userId"
    ACCOUNTS ||--o| PREFERENCES       : "userId"
    ACCOUNTS ||--o| APPLICANT_PROFILE : "userId"
    ACCOUNTS ||--o{ ANSWER_BANK       : "userId"
    ACCOUNTS ||--o{ RESUME_CHUNKS     : "userId"
    ACCOUNTS ||--o| SKILL_INVENTORIES : "userId"
    ACCOUNTS ||--o{ MATCHES           : "userId"
    ACCOUNTS ||--o{ RESUMES           : "userId"
    ACCOUNTS ||--o{ APPLICATIONS      : "userId"
    ACCOUNTS ||--o{ TAILORED_PROFILES : "userId"
    ACCOUNTS ||--o| BASE_RESUMES      : "userId"
    ACCOUNTS ||--o{ API_TOKENS        : "userId"
    ACCOUNTS ||--o{ LLM_USAGE         : "userId"

    JOBS ||--o| JOB_DESCRIPTIONS : "jobId, unique where set"
    JOBS ||--o{ MATCHES          : "jobId, one per account"
    JOBS ||--o{ RESUMES          : "jobId, versioned"
    JOBS ||--o{ TAILORED_PROFILES : "jobId"
    JOBS ||--o{ APPLICATIONS     : "jobId, one per account"

    MATCHES   ||--o{ RESUMES      : "matchId, the gate that allowed it"
    RESUMES   ||--o| TAILORED_PROFILES : "resumeId, unique"
    RESUMES   |o--o| APPLICATIONS : "resumeId, the newest version"
    RESUMES   |o--o| APPLICATIONS : "submittedResumeId, the version you sent"
    TEMPLATES ||--o{ BASE_RESUMES : "templateId"

    PROFILE         |o..o{ RESUME_CHUNKS : "sourceId"
    WORK_EXPERIENCE |o..o{ RESUME_CHUNKS : "sourceId"
    EDUCATION       |o..o{ RESUME_CHUNKS : "sourceId"
    SKILLS          |o..o{ RESUME_CHUNKS : "sourceId"
    CERTIFICATIONS  |o..o{ RESUME_CHUNKS : "sourceId"

    ACCOUNTS {
        ObjectId _id PK
        string   name
        string   email UK
        string   passwordHash "argon2"
        string   role
        bool     active
        datetime createdAt
    }

    PROFILE {
        ObjectId _id PK
        ObjectId userId FK "unique"
        string   headline
        string   phone
        string   location
        string   summary
        array    links "embedded Link: label, value"
        array    languages "embedded Language"
        datetime createdAt
        datetime updatedAt
    }

    WORK_EXPERIENCE {
        ObjectId _id PK
        ObjectId userId FK
        string   title
        string   company
        string   location
        string   start "free text, as written"
        string   end
        bool     current
        array    bullets
        array    projects "embedded Project: name, bullets"
        datetime createdAt
        datetime updatedAt
    }

    EDUCATION {
        ObjectId _id PK
        ObjectId userId FK
        string   degree
        string   institution
        string   location
        string   start
        string   end
        datetime createdAt
        datetime updatedAt
    }

    SKILLS {
        ObjectId _id PK
        ObjectId userId FK
        string   name "the group"
        array    items
        datetime createdAt
        datetime updatedAt
    }

    CERTIFICATIONS {
        ObjectId _id PK
        ObjectId userId FK
        string   name
        string   issuer
        string   year
        datetime createdAt
        datetime updatedAt
    }

    PREFERENCES {
        ObjectId _id PK
        ObjectId userId FK "unique"
        array    roles
        array    skills
        array    locations
        enum     workMode "on_site | hybrid | remote"
        int      minExperience
        array    citizenships
        array    workCountries
        bool     securityClearance
        array    dealBreakers
        datetime createdAt
        datetime updatedAt
    }

    APPLICANT_PROFILE {
        ObjectId _id PK
        ObjectId userId FK "unique"
        object   address "embedded: line1, line2, city, state, postalCode, country"
        object   demographics "embedded: gender, race, veteranStatus, disabilityStatus"
        float    totalExperienceYears
        string   noticePeriod
        string   earliestStartDate
        string   currentSalary
        string   expectedSalary
        string   workAuthorization
        bool     requiresSponsorship
        bool     willingToRelocate
        string   howHeard
        string   referredBy
        datetime createdAt
        datetime updatedAt
    }

    ANSWER_BANK {
        ObjectId _id PK
        ObjectId userId FK
        string   key "unique with userId"
        string   question
        string   answer
        array    tags
        int      usedCount
        datetime createdAt
        datetime updatedAt
    }

    RESUME_CHUNKS {
        ObjectId _id PK
        ObjectId userId FK
        enum     section "headline | summary | experience | project | skill | education | certification | language"
        string   text "copy of the profile text"
        string   sourceRef
        ObjectId sourceId FK "soft: any profile collection"
        int      ordinal
        string   contentHash "unique with userId"
        array    embedding "1024 floats, compared in the server"
        datetime embeddedAt
        string   embeddingModel
    }

    SKILL_INVENTORIES {
        ObjectId _id PK
        ObjectId userId FK "unique"
        string   profileHash
        string   modelName
        array    skills "embedded SkillEntry: id, label, aliases, kind, source, evidence"
        string   candidateBlock
        datetime builtAt
    }

    MATCHES {
        ObjectId _id PK
        ObjectId userId FK
        ObjectId jobId FK "unique with userId"
        int      score "0-100"
        array    present "embedded PresentKeyword: label, chunkId"
        array    missing "embedded MissingKeyword: key, label, mentions, evidence, nearMiss"
        array    risks "embedded RiskFlag: key, title, detail; never selectable"
        string   modelName
        int      promptVersion
        string   gate
        object   review "embedded KeywordReview: state, selectedKeys, reviewedAt"
        object   steps "embedded MatchSteps"
        datetime scoredAt
    }

    RESUMES {
        ObjectId _id PK
        ObjectId userId FK
        ObjectId jobId FK
        ObjectId matchId FK
        string   filePath "ai/output/tailored/{job}-{ts}.tex"
        string   tex "the whole file"
        array    incorporated
        array    declined
        array    changes "embedded LineChange: lineNo, text, previous"
        int      version "unique with jobId"
        int      promptVersion
        array    selectedKeys "snapshot of the gate decision"
    }

    APPLICATIONS {
        ObjectId _id PK
        ObjectId userId FK
        ObjectId jobId FK "unique with userId"
        ObjectId resumeId FK "null until a resume exists"
        string   texPath "copy of resumes.filePath"
        enum     ats "workday | greenhouse | lever | linkedin_easy_apply | other"
        url      applyUrl
        enum     status "shortlisted | staged | applied | viewed | screening | interview | offer | rejected | withdrawn | no_response"
        array    fieldsFilled "embedded FieldFill: selector, label, value, source, highlighted"
        array    screeningAnswers "embedded ScreeningAnswer: question, answer, answeredByUser"
        bool     approvedByUser "set only with confirmedByUser"
        datetime shortlistedAt
        datetime stagedAt
        datetime submittedAt
        datetime lastActivityAt
        string   lastActivityNote
        datetime followUpDueAt "submittedAt + 5 days; + 7 once a draft is sent or discarded"
        object   followUpDraft "embedded FollowUpDraft, null when none waits"
        array    history "embedded StageChange"
        ObjectId submittedResumeId FK
        int      submittedResumeVersion
        string   submittedPostingText
        object   interviewPrep "embedded InterviewPrep: questionGroups by round (a published question carries its source and url), stories, gaps, research; null once marked complete"
        object   steps "embedded ApplicationSteps"
    }

    TAILORED_PROFILES {
        ObjectId _id PK
        ObjectId userId FK
        ObjectId jobId FK
        ObjectId resumeId FK
        array    work "changed roles, whole, under their work_experience id"
        array    skill "changed skill groups, whole, under their skills id"
        datetime createdAt
    }

    BASE_RESUMES {
        ObjectId _id PK
        ObjectId userId FK "unique"
        ObjectId templateId FK
        string   templateName "copy of templates.name"
        string   tex "stored verbatim"
        datetime createdAt
        datetime updatedAt
    }

    JOBS {
        ObjectId _id PK
        string   refId "the board's requisition id"
        string   title
        string   company
        string   location
        string   country
        array    cities
        array    techStack "only technologies the page names"
        bool     processed "default false; set by the first techStack write"
        object   steps "embedded JobSteps"
        enum     jobType "full_time | contract | part_time | internship"
        enum     workMode "on_site | hybrid | remote"
        string   experienceBand
        int      experienceMin
        int      experienceMax
        string   salaryText
        enum     source "linkedin | indeed | naukri | serpapi | career_page"
        bool     openSearch "its company was found by open search"
        url      listingUrl
        datetime postedAt
        datetime deadlineAt
        datetime expiredAt
        datetime checkedAt
        string   dedupHash UK "FR-1.4 content hash"
        datetime discoveredAt
        datetime updatedAt
    }

    JOB_DESCRIPTIONS {
        ObjectId _id PK
        ObjectId jobId FK "unique where set"
        string   url
        string   pageTitle
        enum     region "main | article | heuristic | body | feed"
        string   jdText "markdown"
        array    links
        object   brief "embedded JobBrief: requirements, seniority, minYears, locationRule, workMode, modelName, briefVersion, builtAt"
        int      textLength
        string   contentHash UK
        enum     status "raw | parsed | discarded"
        datetime capturedAt
    }

    CAREER_SOURCES {
        ObjectId _id PK
        string   name UK
        string   careersUrl
        enum     mode "scrape | capture_only"
        enum     platform "workday | greenhouse | lever | oracle; empty when capture_only"
        object   config "workday: tenant, wd, site; oracle: host, site; others: board"
        bool     enabled
        string   notes
        datetime lastRunAt
        object   lastResult "embedded RunResult: fetched, matched, new, duplicate, failed, blocked, error"
        bool     directory "found by open search, not on the list; enabled false = hidden"
        int      failedRuns "bad runs in a row; 0 after a good one"
        datetime createdAt
        datetime updatedAt
    }

    TEMPLATES {
        ObjectId _id PK
        string   name UK
        string   tex "with {{TOKEN}} placeholders"
        array    tokens
        bool     status "active"
        datetime createdAt
        datetime updatedAt
    }

    API_TOKENS {
        ObjectId _id PK
        ObjectId userId FK
        string   name
        string   tokenHash UK
        string   scope
        datetime createdAt
        datetime lastUsedAt
        datetime revokedAt
    }

    LLM_USAGE {
        ObjectId _id PK
        ObjectId userId FK
        string   runKind
        string   runId
        string   step
        string   model
        int      promptVersion
        int      attempt
        int      promptTokens
        int      cachedTokens
        int      completionTokens
        int      elapsedMs
        datetime at
    }
```

</details>

---

## Module ownership

| Collection | Owning module | Scope |
|---|---|---|
| `accounts` | `account` | one per person |
| `api_tokens` | `account` | per account |
| `profile`, `work_experience`, `education`, `skills`, `certifications` | `profile` | per account |
| `preferences` | `preference` | per account |
| `applications`, `answer_bank`, `applicant_profile` | `application` | per account |
| `matches` | `match` | per account |
| `resumes`, `base_resumes` | `resume` | per account |
| `tailored_profiles` | `tailored_profile` | per account |
| `resume_chunks` | `resume_chunk` | per account |
| `skill_inventories` | `skill_inventory` | per account |
| `llm_usage` | `llm_usage` | per account |
| `jobs` | `job` | shared |
| `job_descriptions` | `job_description` | shared |
| `career_sources` | `career_source` | shared |
| `templates` | `template` | shared |

`status` and `error_log` own no collection:
- `status` gathers its counts from other modules' public interfaces.
- `error_log` reads and writes the file `logs/errors.jsonl`.

A module queries only its own collections. Cross-module reads go through the other module's
`__init__.py`; for example, `match/service.py` calls `job.get_job()`.

**Exceptions: read-only `$lookup`s that join another module's collection in one round trip.**
- `job/service.py` joins `job_descriptions`, `matches` and `applications`, for Search and Job
  details.
- `application/service.py` joins `jobs` and `matches`, for the board, the tracker and the
  shortlist.
- `profile/service.py` assembles the profile with an aggregation that starts from `accounts`.

Every per-account join filters on the caller's `userId`. None of them writes outside its own module.

---

## Indexes

| Collection | Index | Why |
|---|---|---|
| `accounts` | `email` **unique** | sign-in name |
| `api_tokens` | `tokenHash` **unique** · `userId` | token lookup; an account's token list |
| `llm_usage` | `(userId, at desc)` · `(userId, runId)` | recent usage totals; one run's usage |
| `profile`, `preferences`, `applicant_profile`, `skill_inventories`, `base_resumes` | `userId` **unique** | one per account |
| `work_experience`, `education`, `skills`, `certifications` | `userId` | My details reads them all at once |
| `answer_bank` | `(userId, key)` **unique** | one answer per question key per account |
| `resume_chunks` | `(userId, contentHash)` **unique** | a concurrent re-index cannot double the set |
| `resume_chunks` | `(userId, ordinal)` · `(userId, embedding)` | profile order; the "not yet embedded" queue |
| `matches` | `(userId, jobId)` **unique** | one row per account per job |
| `matches` | `(userId, review.state)` · `(userId, score desc)` | the "⚠ Pending your review" count; score order |
| `resumes` | `(userId, jobId, version desc)` **unique** | per-job versioning, per account |
| `tailored_profiles` | `resumeId` **unique** | one row per stored resume |
| `applications` | `(userId, jobId)` **unique** | one row per account per job |
| `applications` | `(userId, status, stagedAt desc)` · `(userId, followUpDueAt)` | board columns and tracker; follow-up sweep |
| `jobs` | `dedupHash` **unique** | FR-1.4: the same posting from two boards collapses to one row |
| `jobs` | `discoveredAt desc` | every list is newest first |
| `jobs` | `steps.process.startedBy` | jobs whose processing an account started |
| `job_descriptions` | `contentHash` **unique** | the same page captured twice is stored once |
| `job_descriptions` | `jobId` **unique**, partial (only where set) | one description per job; unparsed captures have none |
| `job_descriptions` | `(status, capturedAt desc)` · `url` | the parse queue; "stored already?" during discovery |
| `career_sources` | `name` **unique** · `(enabled, platform)` · `(directory, lastRunAt)` | the discovery run's company list, and open search's directory |
| `templates` | `name` **unique** · `(status, name)` | the one live template |

Search filters with case-insensitive regex on `jobs` fields, so there is no text index.

There is no vector search index: `server/modules/resume_chunk` compares embeddings with an exact
cosine. Beanie manages every index above.

---

## Where the guardrails live in the schema

| Invariant | How the model enforces it |
|---|---|
| **No fabrication** (FR-2.5, NFR-8) | `matches.review` starts `pending`, and a validator rejects a non-empty `selectedKeys` while pending. `POST /match/selection` accepts only keys from `matches.missing`. `store_resume()` refuses to store with 409 unless the state is `selected`, and refuses with 422 any `incorporated` label outside the selection. `resumes.selectedKeys` keeps the snapshot that justifies each line in `changes`. `risks` are never selectable. Each `skill_inventories` entry carries verbatim `evidence` from the profile. |
| **No auto-submit** (FR-5.3, NFR-7) | `applications.status` reaches `applied` only through a transition carrying `confirmedByUser`; without it the server returns 409. That transition sets `approvedByUser`, `submittedAt` and `followUpDueAt`. No other code path writes `applied`. A `followUpDraft` is only text: nothing in the app can send it. |
| **One store** (supersedes the split store) | `server` opens the one connection, in `config/database.py`. `ai` holds no URI, which a guardrail test checks. Vectors sit next to their text on `resume_chunks`; there is no second store to keep in step. |
| **`.tex` as the artifact** (FR-4.4) | `resumes.tex` and `resumes.filePath` are the only stored output. A PDF is compiled on demand by `pdflatex` (`resume/compile.py`) for the download button and never stored. This is a deliberate reversal, recorded in that file. |
| **Localhost only** (NFR-4) | `server` and `ai` default to `127.0.0.1`. CORS admits the Next dev origin and `chrome-extension://` only. |
| **Every step pauses** (FR-7.3) | `matches.review.state` is the keyword interrupt in persisted form. `applications.status = staged` is the submit interrupt. Each leaves its waiting state only on a user action. |
| **robots.txt** (FR-1.3) | No longer a schema field. `ai/sources/http.py` checks robots.txt on every request with no switch to turn it off. The docstring there still names `DiscoveryPreferences.respect_robots`, which no longer exists. |

---

## Screen → collection map

| Screen | Reads | Writes |
|---|---|---|
| Login / Signup | `accounts` | `accounts` |
| Unprocessed · Process jobs | `jobs` not yet processed, and the state of each one's `steps.process` | `jobs`, `job_descriptions.brief` (through the ai tier) |
| Pipeline board | New: `jobs` with no `applications` row of yours. Other columns: your `applications` by `status`, joined with `jobs` and `matches` | — |
| Search | `jobs`, joined with your `matches` and `applications` | `applications` (shortlist toggle) |
| Shortlist | your `shortlisted` `applications` → `jobs` + `matches` counts | `applications` |
| Applications | your `applications` (shortlisted, staged, submitted) + `jobs` | `applications.status` and `.history` (outcomes); `.followUpDraft` (through the ai tier) and `.followUpDueAt` once you send or discard the draft |
| Insights | your `applications` + `jobs`; `matches` for skill gaps | — |
| Interview prep | `applications.interviewPrep`, `jobs` | `applications.interviewPrep`: one round at a time through the ai tier; deleted on **Mark as complete** |
| Job details | `jobs` + `job_descriptions` + your `matches` + `applications` | `jobs` (through analysis) |
| Keyword Selection ⚠ | `matches.present` / `.missing` / `.risks` | `matches.review` |
| Tailoring preview | your latest `resumes` version; the PDF is compiled from `resumes.tex` | `resumes`, `tailored_profiles` (insert only), `applications` (staged), via the ai tier |
| My details | `accounts`, `profile`, `work_experience`, `education`, `skills`, `certifications`; `resume_chunks` stats; `base_resumes` | the same, then `resume_chunks` on every edit |
| Resume | `templates`, `base_resumes` | `base_resumes` |
| Settings | `preferences`, `career_sources` | `preferences`, `career_sources.enabled` |
| Header and sidebar badges | `GET /status`: `applications`, `jobs`, `matches`, `career_sources`, `resume_chunks`, `base_resumes` | — |
| Extension: fill | `profile` (aggregate), `applicant_profile`, `answer_bank`, staged `applications`, `jobs`, `tailored_profiles` (over the profile, on a staged job), `resumes` or `base_resumes` (PDF) | `applications.fieldsFilled` / `.screeningAnswers`; `answer_bank` from your panel answers; `status = applied` on your confirmation |
| Extension: capture | — | `job_descriptions`, then `jobs` through the ai tier |

The ai tier writes `jobs`, `job_descriptions`, `matches`, `skill_inventories`,
`resume_chunks.embedding`, `resumes`, `applications.followUpDraft`, `applications.interviewPrep`,
`llm_usage` and `career_sources.lastResult`, all through the server's REST API.

---

## Deliberate absences

- **No `events` collection.** The timeline lives on `applications`: `history` gets one entry per
  status change, next to `shortlistedAt`, `stagedAt`, `submittedAt`, `lastActivityAt` and
  `lastActivityNote`.
- **No run collection.** A background run lives in Redis and is deleted a minute after it ends. What
  it produced, and the state of each AI step (`steps`), are saved here.
- **No sessions or refresh-token collection.** Access and refresh tokens are stateless HS256 JWTs.
- **No `settings` collection.** Each account's discovery targets are in `preferences`. Model names
  and scrape limits come from the ai tier's environment, through `GET /api/settings`.
- **No separate vector store.** Embeddings sit on `resume_chunks`, so a
  vector hit returns its text with no second lookup.
- **No stored PDFs.** They are compiled from `.tex` on request.
- **No error-log collection.** Errors from server, ai and web go to the JSON Lines file
  `logs/errors.jsonl`.
- **No `cover_letters`.** Out of v1 scope (PRD §5).
