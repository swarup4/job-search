/** A JWT-shaped string whose payload carries `exp` (seconds). Unsigned — the client never verifies. */
export function jwt(exp) {
    const encode = (value) =>
        btoa(JSON.stringify(value)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    return `${encode({ alg: "none" })}.${encode({ exp })}.sig`;
}

export const inAnHour = () => Math.floor(Date.now() / 1000) + 3600;

export function signedInSession({ token = jwt(inAnHour()), refreshToken = "refresh-1" } = {}) {
    const session = {
        token,
        refreshToken,
        user: { id: "u1", name: "Test User", email: "user@example.com", role: "Engineer" },
    };
    sessionStorage.setItem("jobpilot_session", JSON.stringify(session));
    return session;
}
