interface JsdomHandle {
    reconfigure(options: { url: string }): void;
}

export const DEFAULT_URL = "http://localhost:3000/";

/** jsdom's `location` cannot be assigned across origins; vitest exposes the
 * instance so the page can be moved to an ATS host for `detect()`. */
export function setUrl(url: string): void {
    const handle = (globalThis as { jsdom?: JsdomHandle }).jsdom;
    if (!handle) throw new Error("vitest did not expose the jsdom instance");
    handle.reconfigure({ url });
}

export function html(markup: string): HTMLElement {
    document.body.innerHTML = markup;
    return document.body;
}

export function byId<T extends HTMLElement = HTMLElement>(id: string): T {
    const el = document.getElementById(id);
    if (!el) throw new Error(`#${id} not in the fixture`);
    return el as T;
}

/** A detached document at an arbitrary URL, for adapter detection without
 * touching the global page. */
export function docAt(url: string, markup = ""): Document {
    const doc = document.implementation.createHTMLDocument("fixture");
    doc.body.innerHTML = markup;
    const location = new URL(url);
    // jsdom documents refuse defineProperty, so the location is overlaid by a
    // proxy that binds methods back to the real document.
    return new Proxy(doc, {
        get(target, property) {
            if (property === "location") return location;
            const value: unknown = Reflect.get(target, property, target);
            return typeof value === "function" ? value.bind(target) : value;
        },
    });
}
