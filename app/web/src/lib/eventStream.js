import { ApiError, freshToken } from "@/lib/axiosInstance";

/**
 * Reads a server-sent event stream until it closes, passing each event's data and id to
 * `onEvent`. Resolves to `{ none: true }` on 204. `tier` and `baseURL` name the server in errors.
 *
 * `fetch`, not `EventSource`: EventSource cannot send the Authorization header, and
 * putting the token in the URL would write it into every access log. `lastEventId`
 * resumes after a dropped connection without replaying what was already shown.
 */
export async function followEvents(path, { baseURL, tier, onEvent, lastEventId = null, signal }) {
    const headers = { Accept: "text/event-stream", Authorization: `Bearer ${await freshToken()}` };
    if (lastEventId != null) headers["Last-Event-ID"] = String(lastEventId);

    let response;
    try {
        response = await fetch(`${baseURL}${path}`, { headers, signal });
    } catch (failure) {
        if (failure?.name === "AbortError") return;
        throw new ApiError(`Cannot reach the ${tier} at ${baseURL}. Is it running?`, { cause: failure });
    }
    // 204: nothing to stream, and not an error.
    if (response.status === 204) return { none: true };
    if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new ApiError(body.detail ?? `The ${tier} returned ${response.status}.`, {
            status: response.status,
        });
    }

    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
        const { value, done } = await reader.read();
        if (done) return;
        buffer += value;
        let cut;
        while ((cut = buffer.indexOf("\n\n")) >= 0) {
            const block = buffer.slice(0, cut);
            buffer = buffer.slice(cut + 2);
            const fields = Object.fromEntries(
                block
                    .split("\n")
                    .filter((line) => !line.startsWith(":") && line.includes(": "))
                    .map((line) => [line.slice(0, line.indexOf(": ")), line.slice(line.indexOf(": ") + 2)])
            );
            if (fields.data) onEvent(JSON.parse(fields.data), Number(fields.id));
        }
    }
}
