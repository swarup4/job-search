# Code Audit — 2026-12-04

Whole-repo audit (ponytail-audit) of `server/`, `ai/`, `app/web/`, `app/extension/` and the repo root.
Report only; no code was changed. Line numbers are as of commit `1672430`.

**What this repo does:** JobPilot finds job postings, scores them against your resume, writes a
tailored `.tex` resume per job, and fills application forms through a Chrome extension. Three
services: a Next.js dashboard, a FastAPI server over local MongoDB, and an AI service using local
models.

**Load assumed:** a handful of accounts on one local server (signup is open, data is per account),
few requests, background runs that can overlap.

**Verdict:** fix 1 first (one line), then 3, 4 and 5 — they affect what goes into real applications.

**Lean:** about −1,300 lines possible, −0 dependencies (every dependency in all four tiers is used).

---

## Must fix

### [x] 1. Any account can read any file on the server, including the login secret
[server/modules/resume/compile.py:58-89](../server/modules/resume/compile.py#L58-L89)

- **What this is:** turns a stored `.tex` resume into a PDF by running pdflatex.
- **Problem:** by default pdflatex can read any file path. A resume containing
  `\input{/…/server/.env}` puts that file's text into the PDF or the error message (`_first_error`
  echoes the offending line into the 422). `.env` holds `JWT_SECRET`, which signs login tokens; with
  it anyone can sign in as any account.
- **Fix:** pass `env={**os.environ, "openin_any": "p"}` to `create_subprocess_exec`. "Paranoid" mode
  blocks absolute paths and `..`. One line.
- **If skipped:** once anyone else has an account, they can read every other account's data.

### [x] 2. Signing out leaves the last person's profile on screen
[app/web/src/store/profile/profileSlice.js](../app/web/src/store/profile/profileSlice.js),
[SignOutButton.jsx:14-17](../app/web/src/component/SignOutButton.jsx#L14-L17)

- **What this is:** the browser-side store holding My Details.
- **Problem:** sign-out does not clear it. User B signing in on the same tab sees A's phone, roles
  and certifications. Saving diffs against A's data and sends a PATCH.
- **Fix:** `extraReducers: (b) => b.addCase(signedOut, () => initialState)`, as
  [statusSlice.js:33](../app/web/src/store/status/statusSlice.js#L33) already does. Copy the test in
  `statusSlice.test.js:42`.
- **If skipped:** one account's data is shown to, and saved over by, another.

### [x] 3. A ticked skill can land inside the summary or a bullet
[ai/agents/tailoring.py:335-367](../ai/agents/tailoring.py#L335-L367)

- **What this is:** places a ticked skill after the last item of its skill group.
- **Problem:** `_line_with` picks the first line anywhere in the file containing that item as plain
  text. Professional Summary comes before Technical Skills, so with last item "SQL" a line saying
  "PostgreSQL" becomes "PostgreSQL, Kubernetes". The review step never sees that line.
- **Fix:** only accept a line containing every item of the group, and match the item as a whole
  word (regex with word bounds instead of `str.replace`).
- **If skipped:** keywords land in sentences never approved for them — close to the no-fabrication
  invariant.

### [x] 4. "Authorized to work without sponsorship?" gets answered "No"
[app/extension/src/features/fieldFill/match.ts:75-76](../app/extension/src/features/fieldFill/match.ts#L75-L76)

- **What this is:** ordered label patterns; first match wins.
- **Problem:** the sponsorship rule comes before work authorization. "Are you legally authorized to
  work in the US without visa sponsorship?" matches "sponsorship"; with `requiresSponsorship=false`
  it fills "No", which reads as "not authorized". The field is marked green.
- **Fix:** swap the two lines; add this question to the table in `tests/features/fieldFill/match.test.ts`.
- **If skipped:** a knockout question is answered wrong, silently.

### [x] 5. "Years of experience with Kubernetes" gets total career years
[match.ts:74](../app/extension/src/features/fieldFill/match.ts#L74),
[match.ts:78](../app/extension/src/features/fieldFill/match.ts#L78)

- **What this is:** any "years … experience" label maps to total years of experience.
- **Problem:** a skill-specific question gets, say, "8" — a claim the profile does not support.
  Related: `available` sends "Are you available on-site 3 days a week?" to the start-date field.
- **Fix:** skip the years rule when the label contains "with", "in" or "using"; remove
  `available|availability` from the start-date rule. Add test rows for both.
- **If skipped:** submitted applications overstate a skill.

### [x] 6. US "City, ST" locations are read as other countries
[server/modules/job/location.py:65](../server/modules/job/location.py#L65)

- **What this is:** reads the last comma part of a location as a country code.
- **Problem:** every two-letter ISO code counts. Verified: "San Jose, CA" → Canada,
  "Indianapolis, IN" → India, "Boston, MA" → Morocco. US jobs drop out of a United States search;
  Indianapolis shows under India.
- **Fix:** delete `codes[country.alpha_2]`; keep alpha-3 and `LOOSE_CODES`. An unknown tail then
  gives no country, which the filter keeps. Re-parse existing jobs (`backfill_job_locations.py`
  only touches jobs with no country). Add a "City, ST" case to `tests/test_location.py`.
- **If skipped:** wrong-country jobs in search, missing US jobs.

---

## Should fix

### [ ] 7. Re-capturing a posting fails with a 500 on every retry
[ai/agents/parsing.py:201-203](../ai/agents/parsing.py#L201-L203),
[server/modules/job_description/service.py:81-87](../server/modules/job_description/service.py#L81-L87)

- **What this is:** after parsing a capture, links it to its job.
- **Problem:** if the job already has a description, the unique index on `jobId` rejects the link.
  No `DuplicateKeyError` handler exists anywhere, so it is a generic 500. The capture stays raw and
  every parse run pays for the model again. Double-clicking Shortlist and simultaneous signups hit
  the same 500.
- **Fix:** one global handler mapping `pymongo.errors.DuplicateKeyError` to 409. In parsing, skip the
  link when the job is a duplicate that already has a description, as
  [sources/base.py:150](../ai/sources/base.py#L150) does.
- **If skipped:** stuck captures, wasted model time.

### [ ] 8. A run that stops halfway leaves a job without a description forever
[ai/sources/base.py:166-167](../ai/sources/base.py#L166-L167)

- **What this is:** stores a scraped description and links it to the job.
- **Problem:** if a run stops after storing but before linking, the next run gets "duplicate" and
  skips the link; Workday also stops refetching (`workday.py:94-96`). The docstring promises a re-run
  repairs this; the test fake always returns `duplicate: False`.
- **Fix:** always call `link_description`; drop the `if not description["duplicate"]` guard. The
  server's link overwrites, so it is safe.
- **If skipped:** jobs pile up that can never be analyzed.

### [ ] 9. The saved resume lists keywords that are not in the file
[ai/agents/tailoring.py:140-150](../ai/agents/tailoring.py#L140-L150)

- **What this is:** records which ticked keywords were incorporated.
- **Problem:** `apply()` silently drops a placement whose line it can't find (e.g. two keywords
  rewriting the same bullet), but every keyword is still recorded as incorporated. Cuts (11) protect
  bullets from this wrong list.
- **Fix:** `apply()` returns the keywords it actually placed; record the rest as declined.
- **If skipped:** the selection-to-file trace — the no-fabrication proof — is wrong.

### [ ] 10. "Java" counts as required when the posting says "JavaScript"
[ai/agents/evidence.py:38-46](../ai/agents/evidence.py#L38-L46)

- **What this is:** fallback finding the posting's sentence for a requirement when the model's quote
  doesn't match.
- **Problem:** plain substring match. An invented "Java" finds the JavaScript sentence and lands on
  the Missing list. "Go" matches "Google".
- **Fix:** use the whole-word `occurrences(label, …)` instead of `in`. Add a test; none covers
  `sentence_with`.
- **If skipped:** you're asked to add skills the job never asked for.

### [ ] 11. Cuts can remove a bullet holding a ticked "C#"
[ai/agents/cuts.py:38-50](../ai/agents/cuts.py#L38-L50)

- **What this is:** strips LaTeX from a bullet, then checks for ticked keywords.
- **Problem:** only `\%` is un-escaped, so `C\#`, `R\&D`, `scikit\_learn` never match and the bullet
  is not protected.
- **Fix:** strip the backslash before any of `#&_$%{}` instead of the single `\%` case.
- **If skipped:** a ticked keyword is cut while the record still claims it.

### [ ] 12. The approval screen draws the tailored resume wrongly
[app/web/src/component/ResumePreview.jsx:12-27](../app/web/src/component/ResumePreview.jsx#L12-L27)

- **What this is:** renders the tailored `.tex` for review.
- **Problem:** uses the old `texToBlocks` parser, which only knows old `base_resume.tex` commands.
  Template-built resumes (`\timelinerole`, `\skilltag`, 4-arg `\jobtitle`) render as run-together
  paragraphs. `/resume/preview` already uses `texToResume` correctly.
- **Fix:** call `texToResume(source)`; delete `util/texToBlocks.js` and
  `tests/unit/util/texToBlocks.test.js` (~237 lines).
- **If skipped:** you approve a page that differs from the stored document.

### [ ] 13. CI never runs the web or extension tests
[.github/workflows/ci.yml](../.github/workflows/ci.yml)

- **What this is:** CI runs ai and server suites; the extension job only type-checks.
- **Problem:** 5.6k lines of web tests and 2.9k of extension tests never run, including
  `guardrails.test.ts` (no-auto-submit). A change adding `form.submit()` passes CI.
- **Fix:** add `npm test` to the extension job; add a web job running
  `npm ci && npm test && npm run build`.
- **If skipped:** the guardrail tests exist but nothing enforces them.

### [ ] 14. Double-clicking Start can launch two discovery runs
[ai/api/discovery/service.py:49-77](../ai/api/discovery/service.py#L49-L77),
[ai/api/analysis/service.py:50-72](../ai/api/analysis/service.py#L50-L72)

- **What this is:** the "already running?" check before a run.
- **Problem:** the check happens before an `await`; the slot is claimed after. Two quick POSTs both
  pass, so two scrapes race on duplicate checks; the first run's progress stream is lost.
- **Fix:** re-check the slot after the awaits, or hold a module-level `asyncio.Lock` around `start`.
- **If skipped:** occasional duplicate scrapes.

### [ ] 15. Login treats upper- and lower-case emails as different
[server/modules/account/service.py:46,58](../server/modules/account/service.py#L46)

- **What this is:** sign-up and login look up accounts by email.
- **Problem:** `EmailStr` lowercases only the domain. Sign up as `Alex@gmail.com`, log in as
  `alex@gmail.com` → "email or password is incorrect". Two accounts can differ only by case.
- **Fix:** lowercase the email in `sign_up` and `login`, or one validator on both models.
- **If skipped:** login failures that look like a wrong password.

### [ ] 16. Clicking a dropdown option has no submit guard
[app/extension/src/features/fieldFill/fill.ts:151-195](../app/extension/src/features/fieldFill/fill.ts#L151-L195)

- **What this is:** opens a custom dropdown and clicks the best option.
- **Problem:** `scan.ts:66` refuses a combobox button that could submit, but the option click has no
  check and falls back to any visible `[role='option']` on the page. A `<button role="option">`
  without a type inside the form submits the application.
- **Fix:** before `option.click()`, return `false` if the option is in a form and matches
  `button:not([type='button']), input[type='submit']`. Add a case next to `guardrails.test.ts:191`.
- **If skipped:** rare, but auto-submit is the one thing the extension must never do.

### [ ] 17. The answer bank can be read but never written
[server/modules/application/service.py:407-438](../server/modules/application/service.py#L407-L438)

- **What this is:** stored screening answers the extension reuses.
- **Problem:** `upsert_answer` has no route or caller, so the bank is always empty and the
  extension's matching ([match.ts:246](../app/extension/src/features/fieldFill/match.ts#L246)) never
  fires. `due_for_follow_up`, `staged_count` and `followUpSentAt` are never called or set.
- **Fix:** add one write route, or delete `AnswerBank`, its route and the extension matching. Either
  way delete the three dead functions and `followUpSentAt` (~27 lines).
- **If skipped:** code that looks like a feature does nothing.

### [ ] 18. One-off scripts and files that have done their job

- **What this is:**
  - server scripts, 332 lines: `backfill_job_locations.py`, `backfill_job_experience.py`,
    `backfill_job_processed.py`, `migrate_drop_description_requirements.py`,
    `migrate_pipeline_to_applications.py`
  - `app/extension/seed-test-application.py` (81 lines)
  - `templates/resume.tex` and `templates/GPT Template/` (includes a 1.7 MB zip)
  - the `templatePath` field in three models in `server/modules/resume/models.py`
- **Problem:** the roadmap records each script as run; nothing imports them. The seed script posts to
  `/job` and `/application`, which no longer exist. No code reads the template files or
  `templatePath`.
- **Fix:** delete them (git keeps history). Keep `migrate_per_user_indexes.py`,
  `seed_career_sources.py`, `import_templates.py`. Confirm other databases ran the migrations first.
- **If skipped:** ~420 lines every reader has to rule out.

### [ ] 19. Features and code paths nothing reaches

- **Web:**
  - [ ] `component/ResumeChat.jsx` (~115 lines): disabled "not connected yet" panel, mounted in
    `jobs/[id]/preview/page.jsx:211` and `ResumeReview.jsx:167`; also the subtitle clause in
    `resume/preview/page.jsx:13`.
  - [ ] `layout/Topbar.jsx:83-90`: bell button with no click action.
  - [ ] `services/profile.js`: `deleteExperience`, `deleteEducation`, `deleteSkill`,
    `deleteCertification` never called. Choose: add a Remove button (wrong roles can't be deleted
    today) or delete them.
  - [ ] `component/ui/field.jsx:56-86` `TokenList`; `ui/badge.jsx:26` `badgeVariants`;
    `ShortlistButton.jsx:13,33` local-only mode.
  - [ ] `style/globals.scss:82-126` `.dark` theme (never switched on) and 8 unused colour tokens
    (~60 lines); `next.config.mjs` `sassOptions.includePaths`.
- **Server:**
  - [ ] JD embedding write route `job_description/router.py:57-61`, `service.py:90-96`, its model
    fields (~36 lines). Roadmap P14-06 keeps it on purpose — your call.
  - [ ] `POST /resume-chunk/search` (`resume_chunk/router.py:42-45`, `service.py:153-161`), replaced
    by `search-many`.
  - [ ] `htmlString` in `job_description/models.py:142-144,165,226` (also unbounded).
- **AI:**
  - [ ] `client.store_description_embedding` (`mcp_servers/jobpilot_api/client.py:162-166`).
  - [ ] `parsing.parse_pending` + `client.list_raw_descriptions` + `parsing.py:288-295` and
    `tailoring.py:437-449` `__main__` blocks (always 401).
  - [ ] `matching.score_job` pass-through (266-268); `agents/__init__.py:7-10` re-exports;
    `config/llm.py:123` `PROVENANCE`.
- **Extension:**
  - [ ] `answerTab` message path (`background.ts:229-246,310`, `messages.ts:90,107`,
    `content.ts:252-253`).
  - [ ] popup "Show the panel" state that can never appear (`Review.tsx`, `App.tsx:152-157`,
    `background.ts:312-315`, `content.ts:247-249`).
  - [ ] `AtsAdapter.fill?` (`ats/types.ts:18-19`), `ScannedField.required` (`scan.ts:23,154`),
    identical-branch ternary (`panel/index.ts:94`).
- **If skipped:** ~600 lines to maintain with no effect.

---

## Nice to have

### [ ] 20. Copy-pasted helpers that already disagree

- **Web:** `ago()` in `util/helper.js:55-63`, `JobList.jsx:241-248`, `applications/page.jsx:393-400`,
  `jobs/[id]/page.jsx:451-458`; source/job-type/work-mode label maps in `usePipeline.js`,
  `JobList.jsx`, `jobs/[id]/page.jsx`, `insights/page.jsx`.
- **AI:** `details._flatten`, `parsing._flatten`, `tailoring._flat` copy `evidence.flatten`.
- **Server:** `JobDetailRead` and `JobSearchHit` (`job/models.py`) repeat `JobRead`'s 22 fields;
  `ApplicantProfile` repeats `ApplicantFields` (`application/models.py:233-248`).
- **Problem:** already drifted: a 12-day-old job shows a date on Pipeline but "12d ago" elsewhere; a
  SerpAPI job shows "Google" except on Insights ("serpapi"); "Full time" vs "Full-time".
- **Fix:** keep one of each and import it; make the read models extend `JobRead` /
  `ApplicantFields`. ~100 lines removed.

---

## Smaller findings

- [ ] **Open redirect** — `app/web/src/app/login/page.jsx:31-32`: accept `next` only if it starts
  with `/` and not `//`.
- [ ] **`%` or `#` in a profile link breaks LaTeX** — `server/modules/template/latex.py:57-60`: escape
  both in `_href`.
- [ ] **Scrape location is a substring match** — `ai/sources/base.py:77-78`: "India" matches
  "Indianapolis". Use the existing `_mentions` helper.
- [ ] **Workday fan-out** — `ai/sources/workday.py:94,107,166-176`: unbounded `gather` of `is_stored`
  calls; one bad posting drops the whole company. Add a `Semaphore`, catch `KeyError`/`ValueError`
  per posting.
- [ ] **Overlapping runs on the same job** — `ai/agents/matching.py:281-363`: scoring and analysis can
  both process a job; the second `write_match` resets a selection made in between. Track in-flight
  job ids.
- [ ] **Model URL never checked to be local at runtime** — `ai/config/llm.py:40-41,73-75,100-110`,
  `ai/rag/embeddings.py:24`: reject non-loopback/non-private hosts; drop the huggingface branch.
- [ ] **Stored tech stack feeds itself back** — `ai/agents/matching.py:353,650-661`: delete the
  `stack` hint.
- [ ] **False "Present" from hyphens** — `ai/agents/matching.py:508-512`: requirement "Go" + profile
  "go-to-market".
- [ ] **Short values pass the details check** — `ai/agents/details.py:111-112`: add a minimum length.
- [ ] **Cuts return 500 on an Ollama outage** — `ai/api/tailoring/service.py:51-61`: also catch
  `EmbeddingError`.
- [ ] **Expiry sweep fails the whole discovery run** — `ai/sources/run.py:134`: guard it.
- [ ] **Number swaps pass the rewrite check** — `ai/agents/tailoring.py:290-302`.
- [ ] **Module rule** — `ai/agents/cuts.py:25` imports `rag.embeddings` directly instead of `rag`.
- [ ] **Unprocessed page fires one `getJob` per replayed event** —
  `app/web/src/app/(app)/unprocessed/page.jsx:51-71`: ignore `replay` events.
- [ ] **Error-log badge downloads 200 full entries for a count** — `app/web/src/component/ErrorLog.jsx:39-41`.
- [ ] **Skip leaves the old tailored resume with no warning** —
  `app/web/src/app/(app)/jobs/[id]/preview/page.jsx:101-102`: treat `skipped` as stale.
- [ ] **Pipeline card meta split on " · "** — `hooks/usePipeline.js:101`, `JobCard.jsx:31-43`: an
  empty location shifts icons.
- [ ] **Raw `text-white`/`bg-white`** — six places plus `ui/toggle.jsx:31`.
- [ ] **Deep imports** of `@/services/auth` in `login`, `signup`, `ProfileIdentity`.
- [ ] **Amber outline stays after answering** — `app/extension/src/content.ts:207`,
  `fieldFill/highlight.ts:34-52`: remove `PENDING_CLASS` in `markFilled`.
- [ ] **Pending questions keyed by label** — `content.ts:147-151`, `background.ts:214-220,352-354`:
  two "From" fields merge. Key by selector.
- [ ] **Stale panel after an in-page step change** — `content.ts:126-145,199-201`: drop entries whose
  selector no longer exists.
- [ ] **Panel answers lost when the worker call fails** — `content.ts:158`: use `askWorker` and show
  the error.
- [ ] **Worker trusts content-script senders; refresh token readable by content scripts** —
  `background.ts:362-381`, `shared/session.ts`.
- [ ] **Duplicate host regexes** — `jobContext/index.ts:6-11` vs `ats/*.ts`; `ats/linkedin.ts:14`
  `endsWith` also matches `notlinkedin.com`.
- [ ] **No dedup tests** — `server/modules/job/service.py:31-64`, `job_description/service.py:21-45`.

---

## Already tracked, not repeated

- Personal data in the repo — roadmap P16-12.
- Open signup, refresh-token revocation, shared error log/templates, shared-job overwrite — P16-01 to
  P16-05.
- `.claude/rules/chrome-extension.md` still forbids DataTransfer; SRS FR-5.5 was amended to require
  it. The rule file is stale, not the code.

## Not checked

- No test suites or builds were run; pdflatex is not installed here (finding 1 relies on TeX Live's
  default `openin_any = a`).
- `ai/.env` is blocked by a permission rule, so configured model URLs were not checked.
- Skimmed or grepped only: web settings components and UI primitives, some server models files,
  most of `ai/eval`, some extension test bodies. Generated `requestly/apis` and design docs skipped.
