# 08 — Career-page scraping

How JobPilot pulls postings straight from company career pages into `jobs` and
`job_descriptions`, and which companies it pulls from. The target list is the 119 companies in
the "Job Search" sheet, each checked by hand on **2026-09-24**.

**The tasks and their status are not here.** They are roadmap **Phase 12** —
[05 — Roadmap](../05-Roadmap-Backlog.md#13-phase-12--career-page-scraping) — moved there on 2026-11-10. This document keeps the approach and the registry the stages are sized from.

---

## 1. The approach

**Read the JSON the page reads, not the HTML.** A branded careers site is almost always a front
end over an applicant tracking system (ATS) or the company's own search API, and that API returns
structured postings. So each company is pulled through the cheapest tier that works, and the LLM
comes in only at the last one:

| Tier | When | How | LLM |
|---|---|---|---|
| **1. Shared ATS** | The jobs live on Workday, Oracle, Greenhouse, Lever, Eightfold… | One adapter per platform, reused across every company on it | none |
| **2. Company API** | A branded site calling its own endpoint | A small adapter per company, found once via DevTools → Network | none |
| **3. JSON-LD / HTML** | Detail pages carry a `JobPosting` block, or the list is server-rendered | One plain fetch per page | none |
| **4. Render + parse** (left out 2026-12-28) | None of the above | Playwright renders the page, then roadmap `P3-09`'s `parse_description()` | ~1 call per job |

**Scraping itself costs nothing.** Every feed below is public and keyless, and Playwright runs
locally. There is no scraping service, proxy or CAPTCHA solver in this plan.

### How a posting is written

Tiers 1–3 already know the fields, so no LLM runs:

1. `create_job` with `source: career_page`, `refId` = the board's own requisition id,
   `listingUrl` = the apply URL
2. `create_description` with the JD converted to markdown
3. `link_description(description_id, job_id)`, which leaves it `parsed` so `parse_pending()`
   skips it

Tier 4 instead posts the rendered markdown as a `raw` description and lets `parse_description()`
write the job, with its usual checks: nothing it writes may be absent from the page.

**Dedup reuses `P3-04`.** `ingest()` sends its own `dedupHash` over `career_page|company|refId`
— the company is in the seed because two Workday tenants can both issue `R0001`. A daily re-run
gets `duplicate: true` back for every posting it already stored, and nothing is read twice. The
cost: a posting captured through the extension *and* scraped is stored twice.

**Filter before writing.** Accenture, Genpact, Citi, Airbus and Applied Materials each return
the 2,000-result Workday cap, and Lowe's lists 12,689. Only postings matching the target titles
and locations are written. Every write later costs up to two
local model calls: one to read the posting, one to compare it with your profile. Job descriptions
are not embedded.

### Agent search

**Run discovery** searches once with your saved targets and calls no model. **Agent search**
(`ai/agents/discovery.py`) repeats the same scrape with other job titles when that finds too little:

- After each search the local model sees what was tried, how much it found, and the titles that came
  back but did not match. It picks 1 to 5 titles to try next, or stops.
- It ends at your "up to N new" limit (10 if you set none), or after 4 searches.
- Code refuses a title already searched, and any skill that is not in your profile or targets.
- Companies, locations, robots.txt and rate limits are the same as in an ordinary run.

### Removed postings

After a run, a sweep asks each stored posting's own URL whether it is still up: at most 50 a run,
and none checked in the last 3 days. One that is gone gets `expiredAt`. It leaves Search and the New
column but keeps its application.

The sweep covers Workday postings only. A Greenhouse, Lever or Oracle posting that is taken
down is not marked as expired yet.

### Managing the companies

The dashboard's **Companies** page lists every company with its platform and last result. There you can
search, switch one on or off, edit its address and settings, or add one by pasting its careers address.
The list is shared by every account on this machine. A name cannot be changed, because it is part of
how a stored job is recognised. A company is never deleted, only switched off.

### Finding the platform

`POST /api/companies/detect` on the `ai` service takes a careers address and answers with the platform and
the settings its adapter needs. It saves nothing. **Find platform** on the Companies page calls it.

- A board's own address (Workday, Greenhouse, Lever) is read from the link alone.
- For Oracle the page is fetched, because only the page shows the real site number.
- For a company's own site the page is fetched once and searched for a board link. It must name exactly
  one. If it names none or several, the answer says so.
- A page that builds its job list in the browser usually names none. Paste the job list's own address.
- A robots.txt refusal, or a 401 or 403, suggests Capture only. A site that is down does not.

### Sites read through their sitemap

Many careers sites list every job in `sitemap.xml` and describe each one with schema.org `JobPosting`
data, both meant for search engines. One adapter, `ai/sources/sitemap.py`, reads any of them; its only
setting is the host. **Find platform** tries it when a page names no known board and has no SuccessFactors search page.

- The sitemap gives only addresses, so titles are first judged on the words in the address. Only pages
  that could match are fetched, newest first and at most 300 a run. An address that holds only a code
  (Whatfix's `/jobs/fk0zcnq/`) is fetched to learn its title.
- The place is on the job's page, so a matching job in another country is fetched on every run.
- Your skills are not searched, because that would mean reading every job on the site.
- It never follows a sitemap to another host.

### SuccessFactors sites

`ai/sources/successfactors.py` reads a SuccessFactors site through its own search page, narrowed by title
and country, so few pages are fetched. Your skills are searched too. Its only setting is the host.

The newer SuccessFactors design (Wipro, HCLTech, Standard Chartered) fills its list from an address its
robots.txt forbids. Those sites are read through their sitemap instead. HCLTech's pages give the country
but no city in a form that can be relied on.

Both adapters read job pages with `ai/sources/jobpage.py`. When a page names cities and no country, as
Fujitsu's do, India is read from the names of its large cities. A date such as 06/05/2026 is left out, because
nothing says which number is the month.

### Zwayam sites

`ai/sources/zwayam.py` reads Persistent, Cyient, Coforge and ITC Infotech, whose careers sites are the same
app over one shared search. Its settings are the host and the company's number, which **Find platform**
reads from the site's own script.

- The search belongs to Zwayam, so the company's own robots.txt is checked first. Happiest Minds uses
  Zwayam too, but its site refuses crawlers, so it stays Capture only.
- The search is not narrowed by title: the whole board is read, about ten jobs a page.
- The search cuts each description off at 300 characters, so each matching job's full text is a second
  request. A job whose text cannot be read is counted as failed, and is tried again on the next run.
- Zwayam refuses full-text requests that come quickly, so they are sent one at a time, a second apart. A
  first run on Persistent takes a few minutes. Later runs only fetch new jobs.

### Avature sites

`ai/sources/avature.py` reads Siemens and Tesco through their own search page. Its settings are the host and the
site's name in the address (`externaljobs` for Siemens, `careers` for Tesco).

- Each target title is searched as an exact phrase together with your country, and so is each skill.
- The list shows each job's place, so a job elsewhere is not opened. One that says "Multiple Locations" is.
- Tesco's job pages carry `JobPosting` data. Siemens' do not, so their labelled fields are read instead.
- Some Siemens jobs say only "Any Siemens location in the world". They name no country, so they are left out.
- Avature and SuccessFactors share their search-then-open steps in `ai/sources/search.py`.

### Mercedes-Benz

`ai/sources/beesite.py` reads the search behind `jobs.mercedes-benz.com`, a product called BeeSite. Its only setting is
the host of that search, `jobs.api.mercedes-benz.com`. **Find platform** does not recognise it.

- Descriptions come with the list, so no job page is opened.
- The search narrows by country only through its own numbers. India's (390) is known, so India takes two
  requests. Any other country reads the whole board, 27 requests on 2026-12-28.
- If India's number ever finds nothing, the whole board is read instead.
- Each job is listed once per site language, in the same words. One copy is kept.

### Atlassian

`ai/sources/atlassian.py` reads Atlassian's own careers pages and has no settings. **Find platform** does not
recognise it.

- The list page carries every job and all of its places as data. The text is on the job's own page, so
  iCIMS, which only handles applications, is never read.
- Both pages are over 1.5 MB. Only jobs with a wanted title are opened, and your skills are not searched.
- The pages give no posting date.

### Testing a board

**Test**, when adding or editing a company, calls `POST /api/companies/test` with the platform and settings
on screen, so they can be tried before saving. The adapter runs once with your saved targets, one page a
search, and answers with how many listings it read and up to five that match. It stores no job and does
not count as a run. If nothing matches, it shows other titles from the board, which helps to spot a side
board: GitLab's careers page leads to `gitlabcrm`, but its jobs are on `gitlab`.

### Failing companies

A run counts as bad when the board errors before any listing, or when three or more postings fail and
none can be read. After two bad runs in a row, Settings and the Companies page mark the company as failing; one good
run clears it. Results less than an hour apart count as one run, because Agent search can scrape a
company four times. A robots.txt refusal is not a failure. A board that simply returns no listings is
not flagged either.

### Capture-only companies

A company whose site refuses crawlers is listed with `mode: capture_only` and its careers link. The
server never lets one be switched on, and discovery only asks for companies that are, so it is never
scraped. Its jobs come in through the extension's Capture button.

### Rules every adapter follows

- **robots.txt is checked on the host the jobs come from.** `ai/sources/http.py`
  checks it inside every request, with no setting to turn it off, so a disallowed path is skipped.
  A file that cannot be read also stops the request, but is reported as an error, not a refusal.
- **One identifying User-Agent**, at most 2 concurrent requests per host (`SCRAPE_MAX_PER_HOST`), and backoff on 429/503.
- **Read-only.** No login, no form submit, and no apply step. Applying stays with the extension.
- **Every adapter ships with a recorded JSON fixture and a test.** Undocumented endpoints change
  without notice, and a failing fixture test is how we find out.
- **Code lives in `ai/sources/`**, one module per platform, and writes only through
  `mcp_servers/jobpilot_api/client.py`. The AI tier holds no credentials.

---

## 2. The company registry

Checked on 2026-09-24. "Jobs" is the global total the endpoint returned that day, before any
India filter. ⚠ marks a robots.txt restriction. Those rows are seeded **disabled**.

### 2.1 Workday — Stage 2 (41)

`https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs`

| Company | Tenant | wd | Site | Jobs | Notes |
|---|---|---|---|---|---|
| Accenture | accenture | wd103 | AccentureCareers | 2000 | capped |
| Salesforce | salesforce | wd12 | External_Career_Site | 1503 | |
| Informatica | salesforce | wd12 | External_Career_Site | 81 | inside Salesforce; filter "Informatica" |
| Adobe | adobe | wd5 | external_experienced | 582 | |
| Workday | workday | wd5 | Workday | 371 | |
| Zendesk | zendesk | wd1 | zendesk | 116 | |
| Palo Alto Networks | paloaltonetworks | wd5 | panwexternalcareers | 1511 | ⚠ site path disallowed |
| Cisco | cisco | wd5 | Cisco_Careers | 1361 | |
| Splunk | cisco | wd5 | Cisco_Careers | — | inside Cisco; filter "Splunk" |
| Northern Trust | ntrs | wd1 | northerntrust | 650 | |
| PayPal | paypal | wd1 | jobs | 280 | |
| Fiserv | fiserv | wd5 | EXT | 358 | |
| DXC Technology | dxctechnology | wd1 | DXCJobs | 1076 | |
| Target (India) | target | wd5 | targetcareers | — | total not recorded |
| Lowe's India | lowes | wd5 | LWS_External_CS | 12689 | ⚠ site path disallowed |
| Booking Holdings | priceline | wd1 | BookingHoldings | 24 | corporate roles only |
| Airbus (India) | ag | wd3 | Airbus | 2000 | capped |
| PwC (SDC/AC) | pwc | wd3 | CRM_Experienced_Careers_Site | 1691 | ⚠ site path disallowed; allowed PwC sites list no India jobs |
| Kyndryl | kyndryl | wd5 | KyndrylProfessionalCareers | 984 | also `KyndrylEarlyCareers` |
| Genpact | genpact | wd108 | External_Careers | 2000 | capped |
| State Street | statestreet | wd1 | Global | 1348 | |
| Citi | citi | wd5 | 2 | 2000 | ⚠ robots.txt disallows `/2/` — the site id itself |
| Discover | capitalone | wd12 | Capital_One | 1812 | now Capital One; filter by brand |
| Invesco | invesco | wd1 | IVZ | 245 | |
| Morgan Stanley | ms | wd5 | External | 1319 | |
| Deutsche Bank | db | wd3 | DBWebsite | 1161 | |
| Barclays | barclays | wd3 | External_Career_Site_Barclays | 826 | Pune 249, Gurugram 44 |
| Visa | visa | wd5 | Visa | 799 | |
| Mastercard | mastercard | wd1 | CorporateCareers | 1063 | Pune 185, Gurgaon 44 |
| Collins Aerospace | globalhr | wd5 | REC_RTX_Ext_Gateway | 4808 | RTX-wide; filter by business unit |
| Applied Materials | amat | wd1 | External | 2000 | capped |
| Expedia Group | expedia | wd108 | search | 168 | |
| Rakuten | rakuten | wd1 | RakutenAsia | 30 | ~24 regional sites |
| Intel | intel | wd1 | External | 616 | |
| Philips | philips | wd3 | jobs-and-careers | 856 | |
| HPE | hpe | wd5 | Jobsathpe | 1280 | |
| CrowdStrike | crowdstrike | wd5 | crowdstrikecareers | 373 | |
| Zoom | zoom | wd5 | Zoom | 91 | ⚠ site path disallowed |
| Autodesk | autodesk | wd1 | Ext | 377 | |
| BrowserStack | browserstack | wd3 | External | 35 | |
| Genesys | genesys | wd1 | Genesys | 204 | |

### 2.2 Oracle Recruiting Cloud — Stage 3 (8)

`{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?finder=findReqs;siteNumber={site}`

Counts read on 2026-12-27.

| Company | Host | Site | Jobs | Notes |
|---|---|---|---|---|
| JPMorgan Chase | jpmc.fa.oraclecloud.com | CX_1001 | 7401 | count from 2026-09-24; Oracle outage on 2026-12-27, so not tried with the adapter |
| American Express | egug.fa.us2.oraclecloud.com | CX_1 | 301 (57 India) | the 500 seen in September was not a cap: other sites report more, and every page reads |
| BNY | eofe.fa.us2.oraclecloud.com | CX_3001 | 1093 (132 India) | its public address says `BNY-Careers` |
| Texas Instruments | edbz.fa.us2.oraclecloud.com | CX | 758 (119 India) | |
| Honeywell | ibqbjb.fa.ocs.oraclecloud.com | CX_1 | 1195 (235 India) | some postings have only a short summary |
| Dell | enterpriseplatform.dell.com | CX_1001 | 644 (59 India) | |
| Hexaware | fa-etqo-saasfaprod1.fa.ocs.oraclecloud.com | CX_1 | 285 (124 India) | |
| Zensar | fa-etvl-saasfaprod1.fa.ocs.oraclecloud.com | CX_1 | 210 (201 India) | |

- **A wrong site number is not refused.** Oracle answers with the host's default site. To confirm one,
  open the careers page and read `siteNumber=` in its source.
- **One pass, then details.** The list gives title, places and country, 200 jobs a page, so only
  matching jobs cost a second request. Each target skill adds its own search.
- The search is narrowed to your countries when Oracle's location list names all of them. That list
  holds only the ten busiest places; otherwise the whole board is read.

### 2.3 Greenhouse, Lever, Eightfold — Stage 4 (20)

Greenhouse and Lever counts read on 2026-12-27. Twelve companies outside the original sheet were
added then, because their boards had India postings.

| Company | Platform | Board / endpoint | Jobs |
|---|---|---|---|
| Zscaler | Greenhouse | `zscaler` | 319 (77 India) |
| Databricks | Greenhouse | `databricks` | 717 (48 India) |
| MongoDB | Greenhouse | `mongodb` | 441 (86 India) |
| GitLab | Greenhouse | `gitlab` | 246 (19 India) |
| Rubrik | Greenhouse | `rubrik` | 234 (40 India) |
| Twilio | Greenhouse | `twilio` | 111 (10 India) |
| Anthropic | Greenhouse | `anthropic` | 738 (8 India) |
| Okta | Greenhouse | `okta` | 313 (89 India) |
| New Relic | Greenhouse | `newrelic` | 33 (4 India) |
| Elastic | Greenhouse | `elastic` | 316 (9 India) |
| Datadog | Greenhouse | `datadog` | 375 (7 India) |
| HubSpot | Greenhouse | `hubspotjobs` | 33 (none in India; disabled) |
| Thoughtworks | Greenhouse | `thoughtworks` | ⚠ 404 on 2026-12-27; not seeded |
| Coupa | Lever | `coupa` | 41 (9 India) |
| Mindtickle | Lever | `mindtickle` | 17 (16 India) |
| Paytm | Lever | `paytm` | 187 (154 India) |
| Hevo Data | Lever | `hevodata` | 39 (39 India) |
| Zeta | Lever | `zeta` | 31 (25 India) |
| Meesho | Lever | `meesho` | 63 (62 India) |
| HSBC | Eightfold | `portal.careers.hsbc.com/api/apply/v2/jobs?domain=hsbc.com` | 1596 |

### 2.4 Company-specific — Stage 5 (7)

| Company | Kind | Endpoint | Jobs |
|---|---|---|---|
| Capgemini | own API | `cg-jobstream-api.azurewebsites.net/api/job-search` | 920 India |
| Mercedes-Benz R&D | own API | `jobs.api.mercedes-benz.com/search` | 2650 global |
| Société Générale | JSON-LD | `careers.societegenerale.com/en/job-offers/…` | — |
| Bank of America | JSON-LD | `careers.bankofamerica.com/en-us/job-detail/{id}/…` | — |
| NTT Data | JSON-LD | `careers.nttdata.com/global/en/job/{id}/…` | — |
| Birlasoft | HTML list | `jobs.birlasoft.com/search/` | 28 |
| Intuit | HTML list | `jobs.intuit.com` category pages | — |

### 2.5 Platform known, feed not pulled yet — Stages 6, 7, 9 (32)

| Platform | Companies | Stage |
|---|---|---|
| Zwayam | ITC Infotech, Happiest Minds, Cyient, Persistent Systems, Coforge | 6 |
| SAP SuccessFactors | Wipro, HCLTech, EY (GDS), Atos, Fujitsu, Standard Chartered, NetApp ⚠ | 7 |
| RippleHire | LTIMindtree (incl. Mindtree), Mphasis, UST | 9 |
| Avature | Deloitte (USI) ⚠, Tesco (HSC), Siemens | 9 |
| Phenom | Virtusa, Snowflake, NatWest Group | 9 |
| Own app | Goldman Sachs ⚠, Walmart Global Tech ⚠, EPAM Systems | 9 |
| Single-company | Infosys, KPMG, UBS, Teradata, Schneider Electric, CGI, Sasken, Qualcomm | 9 |

### 2.6 Render + parse only — Stage 8 (15)

| Why | Companies |
|---|---|
| Bot challenge (Cloudflare / Akamai / 403) | IBM India, TCS, Cognizant, Fidelity, Wells Fargo, GlobalLogic |
| No ATS signature found | Atlassian, Tech Mahindra, EXL, Microland, Sony India Software, Publicis Sapient, Clari, Whatfix, Sonata Software |

### 2.7 Blocked by robots.txt — seeded disabled (7)

| Company | What robots.txt says |
|---|---|
| ServiceNow, Bosch, Sopra Steria, Western Digital, Nagarro, T-Systems, Freshworks | `api.smartrecruiters.com` disallows every crawler except LinkedInBot |

**Update 2026-12-27:** that is the API's rule, not these companies'. ServiceNow and Sopra Steria can be read
through their own sitemaps, and so can NetApp, and Cognizant, Fidelity and Wells Fargo from the
bot-challenge row above. Those six are read by the sitemap adapter. The rest of
these two groups and the five ⚠ Workday rows are registered as Capture only, 13 in all.

**All careers links checked, 2026-12-27.** Of the 34 companies still unregistered, 7 are now scraped: KPMG and
EXL (Oracle), Walmart (Workday), LTIMindtree (SuccessFactors), Clari (Salesloft's Greenhouse board),
and Fujitsu and Whatfix (their sitemaps). Eight wait for an adapter: ITC Infotech, Cyient,
Persistent, Coforge, Siemens, Tesco, Mercedes-Benz and Atlassian. The other 19 are Capture only, 32 in all.

**Update 2026-12-28:** ITC Infotech, Cyient, Persistent and Coforge are scraped through Zwayam,
Siemens and Tesco through Avature, Mercedes-Benz through its own search, and Atlassian through its own
pages. That makes 82 scraped, and
none of the 118 is waiting.

**Update 2026-12-29:** JPMorgan Chase and Kyndryl are Capture only: JPMorgan's firewall blocks automated
reads, and Kyndryl left Workday for `kyndryl.avature.net` (site `careersmarketplace`). Its robots.txt
allows that site, with wildcard rules our checker does not read, and a script loads the job list, so the
Avature adapter finds none. That makes 80 scraped and 34 Capture only.

**177 companies added, 2026-12-29.** IT services, product, semiconductor and fintech companies with
India offices that were missing from the list; not every one had an India job open that day. 82 are scraped: each one's board was found with `sources/detect.py` and
gave jobs in a dry read. 95 are Capture only: no adapter reads their site, or the site refuses crawlers. Koch
Industries is one of them: its Avature job list is readable, but its job pages sit under a wildcard
robots.txt rule that our check reads as a refusal. The seed list now has 307 companies: 174 enabled, 129
Capture only, 4 off.

**Open search, 2026-12-29** (`P12-41`…`P12-47`). A switch in Settings that searches companies outside this list
too. Common Crawl names every Workday and Greenhouse board it saw (about 7,800, or 6,200 companies). Each is
asked once a month whether it hires in your locations. Measured for India that day: 698 do, found in 13 minutes.
A run then searches up to 200 of them for at most 50 new jobs. What it cannot find: companies on Lever or on a
site of their own, and sites that refuse robots. A company listed here under another platform can still be
found again when its Workday page does not open with its name.

The API answers for all seven, with 684, 4810, 2009, 330, 892, 76 and 123 jobs. The adapter
would take an afternoon, but the rule is fixed, so they're out until the roadmap's Phase 12 open
decisions say otherwise.

**Total:** 41 + 8 + 8 + 7 + 32 + 15 + 7 = 118, plus Mindtree, which is folded into LTIMindtree.

---
