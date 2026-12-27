import fs from "node:fs";
import path from "node:path";

const FIXTURES = path.join(__dirname, "..", "fixtures");

export function fixture(name) {
    return JSON.parse(fs.readFileSync(path.join(FIXTURES, `${name}.json`), "utf8"));
}

const json = (body, status = 200) => ({ status, body });
const notFound = (detail = "Not found") => json({ detail }, 404);

/** `[method, tier, path pattern, handler]` — tier is "server" (:8000) or "ai" (:8001). */
function defaultRoutes() {
    const settings = fixture("settings");
    const insights = fixture("insights");
    return [
        ["POST", "server", "/account/login", () => json(fixture("session"))],
        ["POST", "server", "/account/signup", () => json(fixture("session"))],
        ["PATCH", "server", "/account/updateAccount", ({ body }) => json({ ...fixture("session").account, ...body })],
        ["GET", "server", "/account/token", () => json(settings.tokens)],
        ["POST", "server", "/account/token", ({ body }) => json({ ...settings.createdToken, name: body.name })],
        ["DELETE", "server", "/account/token/:id", () => json({ ok: true })],
        ["GET", "server", "/status", () => json(fixture("status"))],
        ["GET", "server", "/application/board", () => json(fixture("board"))],
        ["GET", "server", "/application/board/:column", () => json([])],
        ["GET", "server", "/application/tracker", () => json(fixture("tracker"))],
        ["GET", "server", "/application/shortlist", () => json(fixture("shortlist"))],
        ["POST", "server", "/application/shortlist/:id", ({ params }) => json({ id: `app-${params.id}`, jobId: params.id, status: "shortlisted" })],
        ["DELETE", "server", "/application/shortlist/:id", () => json({ ok: true })],
        ["GET", "server", "/application/insights", () => json(insights.insights)],
        ["GET", "server", "/match/skillGaps", () => json(insights.skillGaps)],
        ["POST", "server", "/job/search", () => json(fixture("search"))],
        ["GET", "server", "/job/technologies", () => json(["Python", "FastAPI", "Kubernetes"])],
        [
            "GET",
            "server",
            "/job/countries",
            () =>
                json([
                    { country: "India", code: "IN", cities: ["Bengaluru", "Hyderabad", "Pune"] },
                    { country: "Springfield", code: "SF", cities: [] },
                    { country: "Thailand", code: "TH", cities: [] },
                ]),
        ],
        ["GET", "server", "/progress/active", () => json([])],
        // 204, not an open stream: a test waiting for "networkidle" would never get there.
        ["GET", "server", "/progress/streamActive", () => ({ status: 204 })],
        ["GET", "server", "/job/steps/:id", () => {
            const step = (state) => ({ state, startedAt: null, finishedAt: null, error: null, note: null, attempts: 0 });
            return json({ process: step("done"), match: step("done"), tailor: step("waiting"), interviewPrep: step("waiting") });
        }],
        ["GET", "server", "/job/unenriched", () => json({ total: 0, jobs: [] })],
        ["GET", "server", "/job/getJobDetails/:id", ({ params }) => json({ ...fixture("jobDetails"), id: params.id })],
        ["GET", "server", "/job/getJob/:id", ({ params }) => {
            const { description, match, shortlisted, ...job } = fixture("jobDetails");
            return json({ ...job, id: params.id });
        }],
        ["GET", "server", "/match/getMatch/:id", ({ params }) => json({ ...fixture("match"), jobId: params.id })],
        ["POST", "server", "/match/selection/:id", ({ body }) => json({ state: body.skip ? "skipped" : "selected", selectedKeys: body.selectedKeys })],
        ["GET", "server", "/resume/getResume/:id", () => notFound("No resume yet")],
        ["GET", "server", "/resume/base", () => notFound("No default resume yet")],
        ["GET", "server", "/template", () => json([])],
        ["GET", "server", "/profile/getProfile", () => json(fixture("profile"))],
        ["PATCH", "server", "/profile/updateProfile", ({ body }) => json(body)],
        ["POST", "server", "/profile/createProfile", ({ body }) => json(body)],
        ["GET", "server", "/resume-chunk/stats", () => json({ chunks: 12, embedded: 12, pending: 0, lastIndexedAt: "2026-11-29T10:00:00Z" })],
        ["GET", "server", "/preference", () => json(settings.preferences)],
        ["PUT", "server", "/preference", ({ body }) => json(body)],
        ["GET", "server", "/career-source", () => json(settings.careerSources)],
        ["POST", "server", "/career-source", () => json({ id: "src-new" }, 201)],
        ["PATCH", "server", "/career-source/:id", ({ body }) => json(body)],
        ["GET", "server", "/errorLog", () => json([])],
        ["POST", "server", "/errorLog", () => json({ ok: true })],
        ["DELETE", "server", "/errorLog", () => json({ ok: true })],
        ["POST", "ai", "/companies/detect", ({ body }) =>
            json({ careersUrl: body.url, platform: "lever", config: { board: "acme" }, blocked: false, reason: null })],
        ["GET", "ai", "/settings", () => json(settings.tier)],
        ["GET", "ai", "/runs/:kind/events", () => ({ status: 204, body: null })],
    ];
}

function compile(pattern) {
    const names = [];
    const source = pattern.replace(/:[a-zA-Z]+/g, (token) => {
        names.push(token.slice(1));
        return "([^/]+)";
    });
    const re = new RegExp(`^${source}$`);
    return (pathname) => {
        const m = pathname.match(re);
        if (!m) return null;
        return Object.fromEntries(names.map((name, i) => [name, decodeURIComponent(m[i + 1])]));
    };
}

const API_HOST = /^https?:\/\/(127\.0\.0\.1|localhost):(8000|8001)\//;

/**
 * Serves every backend call from fixtures. `override(method, path, handler, tier)` wins
 * over the defaults; `requests` records each call with its parsed body; any call with no
 * handler lands in `unmatched` and answers 501 so the gap is loud.
 */
export async function mockApi(page) {
    const overrides = [];
    const routes = defaultRoutes();
    const requests = [];
    const unmatched = [];

    const find = (list, method, tier, pathname) => {
        for (const [m, t, pattern, handler] of list) {
            if (m !== method || t !== tier) continue;
            const params = compile(pattern)(pathname);
            if (params) return { handler, params };
        }
        return null;
    };

    await page.route(/fonts\.(googleapis|gstatic)\.com/, (route) =>
        route.fulfill({ status: 200, contentType: "text/css", body: "" })
    );

    await page.route(API_HOST, async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        const tier = url.port === "8001" ? "ai" : "server";
        const pathname = url.pathname.replace(/^\/api/, "");
        const method = request.method();

        if (method === "OPTIONS") {
            return route.fulfill({ status: 204, headers: corsHeaders(request) });
        }

        let body = null;
        const raw = request.postData();
        if (raw) {
            try {
                body = JSON.parse(raw);
            } catch {
                body = raw;
            }
        }
        const entry = { method, tier, path: pathname, query: Object.fromEntries(url.searchParams), body };
        requests.push(entry);

        const hit = find(overrides, method, tier, pathname) ?? find(routes, method, tier, pathname);
        if (!hit) {
            unmatched.push(`${method} ${tier} ${pathname}`);
            return route.fulfill({
                status: 501,
                headers: corsHeaders(request),
                contentType: "application/json",
                body: JSON.stringify({ detail: `Unmocked ${method} ${pathname}` }),
            });
        }

        const result = await hit.handler({ params: hit.params, body, query: entry.query, request });
        return route.fulfill({
            status: result.status,
            headers: corsHeaders(request),
            contentType: "application/json",
            body: result.body == null ? "" : JSON.stringify(result.body),
        });
    });

    return {
        requests,
        unmatched,
        override(method, pattern, handler, tier = "server") {
            const respond = typeof handler === "function" ? handler : () => handler;
            overrides.unshift([method, tier, pattern, respond]);
        },
        /** Shorthand for an override answering with a status and a JSON body. */
        reply(method, pattern, status, body, tier = "server") {
            this.override(method, pattern, () => ({ status, body }), tier);
        },
        calls(method, pattern) {
            const match = compile(pattern);
            return requests.filter((r) => r.method === method && match(r.path));
        },
    };
}

function corsHeaders(request) {
    return {
        "access-control-allow-origin": request.headers().origin ?? "*",
        "access-control-allow-headers": "*",
        "access-control-allow-methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
    };
}
