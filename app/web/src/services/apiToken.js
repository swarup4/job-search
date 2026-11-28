import { axiosInstance } from "@/lib/axiosInstance";

/**
 * Personal access tokens — read-only, for clients with no dashboard to forward a
 * session, such as the jobpilot MCP server in Claude Code. Managing them needs a
 * signed-in session; a token cannot create or revoke tokens.
 */

/** GET /api/account/token — your live tokens, newest first. Never the secret. */
export function listApiTokens() {
    return axiosInstance.get("/account/token");
}

/** POST /api/account/token — the only response that carries the secret, once. */
export function createApiToken(name) {
    return axiosInstance.post("/account/token", { name });
}

/** DELETE /api/account/token/{id} — its next call fails with 401. */
export function revokeApiToken(id) {
    return axiosInstance.delete(`/account/token/${id}`);
}
